import re
from urllib.parse import unquote

from fastapi import APIRouter, Body, Depends, Request, Response
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AnalyticsEvent, Company, LeadEvent, Property, User, utcnow
from ..responses import raise_error, success
from ..services.analytics import normalize_event_type, record_event
from ..services.auth_service import public_slug_for, resolve_agent_tier
from ..services.common import iso_or_none, new_id, slugify_agent_profile, slugify_value
from ..services.leads import BUDGET_RANGES, process_lead_capture
from ..services.pillars import collect_site_seo_keywords, menu_counts
from ..services.properties import (
    PUBLIC_DETAIL_STATUSES,
    public_property_dto,
    is_public_property,
)
from ..services.settings import get_app_settings

router = APIRouter()


def _public_properties(db: Session) -> list[Property]:
    rows = (
        db.query(Property)
        .order_by(Property.created_at.desc(), Property.id.desc())
        .all()
    )
    return [prop for prop in rows if is_public_property(prop)]


def _matches_slug(prop: Property, slug: str) -> bool:
    if not slug:
        return False
    candidates = {
        str(prop.slug or "").strip().lower(),
        slugify_value(prop.title or ""),
        str(prop.id or "").strip().lower(),
    }
    if slug in candidates:
        return True
    history = prop.slug_history or []
    if any(str(item or "").strip().lower() == slug for item in history):
        return True
    prop_id = str(prop.id or "").strip().lower()
    return bool(prop_id) and slug.endswith(f"-{prop_id}")


@router.get("/api/public/properties")
def public_properties(request: Request, response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    settings = get_app_settings(db)
    data = [public_property_dto(db, prop) for prop in _public_properties(db)]
    meta: dict = {
        "marketZones": settings.get("market_zones") or [],
    }
    order = settings.get("project_display_order") or []
    if order:
        meta["projectDisplayOrder"] = order
    portfolio = str(
        request.query_params.get("portfolio")
        or request.query_params.get("projectSlug")
        or request.query_params.get("project")
        or ""
    ).strip()
    if portfolio:
        meta["portfolioSlug"] = portfolio
    return {"status": "success", "data": data, "meta": meta}


@router.get("/api/public/listing/{slug}")
def public_listing(slug: str, db: Session = Depends(get_db)):
    from urllib.parse import unquote

    raw = unquote(str(slug or "")).strip().lower()
    rows = (
        db.query(Property)
        .filter(Property.status.in_(list(PUBLIC_DETAIL_STATUSES)))
        .all()
    )
    prop = next((item for item in rows if _matches_slug(item, raw)), None)
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")

    metadata = prop.meta if isinstance(prop.meta, dict) else {}
    dedupe = metadata.get("dedupe") if isinstance(metadata.get("dedupe"), dict) else {}
    canonical = None
    canonical_id = dedupe.get("canonical_property_id") if dedupe.get("status") == "duplicate" else None
    if canonical_id:
        canonical = db.query(Property).filter(Property.id == canonical_id).first()

    def similar_score(candidate: Property) -> bool:
        if candidate.id == prop.id:
            return False
        if (candidate.project_name or "") and prop.project_name and (
            candidate.project_name.strip().lower() == prop.project_name.strip().lower()
        ):
            return True
        if (candidate.block or "") and prop.block and (
            candidate.block.strip().lower() == prop.block.strip().lower()
        ):
            return True
        if float(prop.price or 0) > 0 and candidate.price is not None:
            diff = abs(float(candidate.price) - float(prop.price))
            if diff <= float(prop.price) * 0.35:
                return True
        return False

    similar = [
        public_property_dto(db, item)
        for item in _public_properties(db)
        if similar_score(item)
    ][:6]

    return success(
        {
            "property": public_property_dto(db, prop),
            "canonical_path": f"/{canonical.slug}" if canonical else None,
            "redirect_approved": bool(dedupe.get("redirect_approved")),
            "noindex": bool(dedupe.get("status") == "duplicate" or prop.status in ("sold", "deposited", "expired")),
            "similar": similar,
        }
    )


@router.get("/api/public/homepage")
def public_homepage(db: Session = Depends(get_db)):
    settings = get_app_settings(db)
    data = {
        "properties": [public_property_dto(db, prop) for prop in _public_properties(db)],
        "latestPosts": [],
        "leadMagnets": [],
    }
    order = settings.get("project_display_order") or []
    if order:
        data["projectDisplayOrder"] = order
    return success(data)


@router.get("/api/public/seo")
def public_seo(db: Session = Depends(get_db)):
    return success({"keywords": collect_site_seo_keywords(_public_properties(db))})


@router.get("/api/public/menu-counts")
def public_menu_counts(db: Session = Depends(get_db)):
    return success(menu_counts(_public_properties(db)))


_TEST_AGENT_MARKER = re.compile(r"(^|[\s._-])(test|demo|sample|fake|dummy|admin)([\s._-]|$)")
_PLACEHOLDER_EMAIL = re.compile(r"@(example\.(com|org|net)|test\.(com|local)|localhost)$")


def _is_test_or_placeholder_agent(user: User) -> bool:
    name = str(user.name or "").lower()
    email = str(user.email or "").lower()
    phone_digits = re.sub(r"\D", "", str(user.phone or ""))
    if _TEST_AGENT_MARKER.search(name) or _TEST_AGENT_MARKER.search(email):
        return True
    if _PLACEHOLDER_EMAIL.search(email):
        return True
    if phone_digits and re.fullmatch(r".*0{6,}.*", phone_digits):
        return True
    return False


def _count_public_agent_properties(db: Session, user_id: str) -> int:
    rows = (
        db.query(Property)
        .filter(or_(Property.created_by_user_id == user_id, Property.owner_user_id == user_id))
        .all()
    )
    return sum(
        1
        for prop in rows
        if (prop.created_by_user_id or prop.owner_user_id) == user_id and is_public_property(prop)
    )


def _company_name(db: Session, user: User) -> str | None:
    if not user.company_id:
        return None
    company = db.query(Company).filter(Company.id == user.company_id).first()
    if company and isinstance(company.data, dict):
        return company.data.get("name")
    return None


def _public_agent_profile(db: Session, user: User, property_count: int) -> dict | None:
    if user.status != "active":
        return None
    if user.show_public_profile is not True:
        return None
    if user.role in ("company", "super_admin", "owner", "admin"):
        return None
    if _is_test_or_placeholder_agent(user):
        return None
    if property_count <= 0:
        return None
    slug = public_slug_for(user)
    return {
        "id": user.id,
        "name": user.name,
        "role": user.role,
        "phone": user.phone,
        "avatar_url": user.avatar_url,
        "bio": user.bio,
        "agent_tier": resolve_agent_tier(user),
        "public_slug": slug,
        "company_name": _company_name(db, user),
        "property_count": property_count,
        "profile_url": f"/moi-gioi/{slug}",
    }


@router.get("/api/public/agents")
def public_agents(db: Session = Depends(get_db)):
    agents = []
    for user in db.query(User).all():
        profile = _public_agent_profile(db, user, _count_public_agent_properties(db, user.id))
        if profile:
            agents.append(profile)
    agents.sort(key=lambda item: (-item["property_count"], str(item["name"] or "").lower()))
    return success(agents)


@router.get("/api/public/agents/by-user/{user_id}")
def public_agent_by_user(user_id: str, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise_error(404, "Không tìm thấy môi giới.")
    profile = _public_agent_profile(db, user, _count_public_agent_properties(db, user.id))
    if not profile:
        raise_error(404, "Hồ sơ môi giới không công khai.")
    return success(profile)


@router.get("/api/public/agents/{slug}")
def public_agent_by_slug(slug: str, db: Session = Depends(get_db)):
    normalized = slugify_agent_profile(unquote(str(slug or "")))
    matched = None
    for user in db.query(User).all():
        if public_slug_for(user).lower() == normalized:
            matched = user
            break
    if not matched:
        raise_error(404, "Không tìm thấy môi giới.")
    profile = _public_agent_profile(db, matched, _count_public_agent_properties(db, matched.id))
    if not profile:
        raise_error(404, "Hồ sơ môi giới không công khai.")
    properties = [
        public_property_dto(db, prop)
        for prop in _public_properties(db)
        if (prop.created_by_user_id or prop.owner_user_id) == matched.id
    ]
    return success({**profile, "properties": properties})


@router.post("/api/public/track-view")
def track_view(request: Request, body: dict = Body(default={}), db: Session = Depends(get_db)):
    property_id = str(body.get("propertyId") or body.get("property_id") or body.get("id") or "").strip()
    slug = str(body.get("slug") or "").strip().lower()
    tracking_type = str(body.get("type") or "").strip().lower()
    if tracking_type == "site" or (not property_id and not slug):
        record_event(
            db,
            "page_view",
            page_path=str(body.get("page_path") or body.get("pagePath") or "/")[:255],
            referrer=request.headers.get("referer"),
        )
        db.commit()
        return success({"tracked": True})
    prop = None
    if property_id:
        prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop and slug:
        rows = db.query(Property).all()
        prop = next((item for item in rows if _matches_slug(item, slug)), None)
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    now = utcnow()
    prop.view_count = (prop.view_count or 0) + 1
    metadata = dict(prop.meta or {})
    metadata["last_public_view_at"] = iso_or_none(now)
    prop.meta = metadata
    db.add(
        AnalyticsEvent(
            occurred_at=now,
            site_key="bds",
            event_type="property_view",
            entity_type="property",
            entity_id=prop.id,
            page_path=str(body.get("page_path") or f"/{prop.slug}"),
            referrer=request.headers.get("referer"),
        )
    )
    db.commit()
    return success({"propertyId": prop.id, "view_count": prop.view_count})


def _budget_range(raw: str | None) -> str | None:
    text = str(raw or "").strip().lower()
    if not text:
        return None
    if text in BUDGET_RANGES:
        return text
    if "dưới" in text or "duoi" in text:
        return "under-3"
    if "trên" in text or "tren" in text or text.startswith(">"):
        return "over-10"
    if "5" in text and "10" in text:
        return "5-10"
    if "10" in text:
        return "over-10"
    if "5" in text:
        return "5-10"
    if "3" in text:
        return "3-5"
    return None


@router.post("/api/public/contact")
def public_contact(body: dict = Body(default={}), db: Session = Depends(get_db)):
    name = str(body.get("name") or "").strip()
    phone = str(body.get("phone") or "").strip()
    if not name or not phone:
        raise_error(400, "Vui lòng nhập tên và số điện thoại.")
    payload = {
        "name": name,
        "phone": phone,
        "email": str(body.get("email") or "").strip() or None,
        "city": str(body.get("area") or "").strip() or None,
        "budget_range": _budget_range(body.get("budget")),
        "source": "contact_form_legacy",
        "channel": "website",
        "form_type": "simple",
        "page_path": str(body.get("page_path") or ""),
        "note": str(body.get("note") or "").strip() or None,
        "property_id": body.get("property_id") or body.get("propertyId"),
    }
    lead, score, breakdown = process_lead_capture(db, payload)
    return success(
        {
            "id": lead.id,
            "investor_score": lead.investor_score,
            "access_token": lead.access_token,
        }
    )


@router.post("/api/public/leads")
def public_leads(body: dict = Body(default={}), db: Session = Depends(get_db)):
    name = str(body.get("name") or "").strip()
    phone = str(body.get("phone") or "").strip()
    if not name or not phone:
        raise_error(400, "Vui lòng nhập họ tên và số điện thoại.")
    payload = {
        "name": name,
        "phone": phone,
        "email": str(body.get("email") or "").strip() or None,
        "city": str(body.get("city") or "").strip() or None,
        "interest_type": body.get("interest_type"),
        "budget_range": body.get("budget_range"),
        "source": body.get("source") or "website",
        "channel": body.get("channel") or "website",
        "utm_source": body.get("utm_source"),
        "utm_medium": body.get("utm_medium"),
        "utm_campaign": body.get("utm_campaign"),
        "page_path": body.get("page_path"),
        "magnet_slug": body.get("magnet_slug"),
        "short_link_slug": body.get("short_link_slug") or body.get("shortLinkSlug"),
        "session_id": body.get("session_id"),
        "tags": body.get("tags") if isinstance(body.get("tags"), list) else None,
        "form_type": body.get("form_type") or "simple",
        "property_id": body.get("property_id"),
        "article_id": body.get("article_id"),
        "utility_key": body.get("utility_key"),
        "affiliate_link_id": body.get("affiliate_link_id"),
        "note": body.get("note"),
    }
    lead, score, breakdown = process_lead_capture(db, payload)
    return success(
        {
            "id": lead.id,
            "investor_score": lead.investor_score,
            "access_token": lead.access_token,
            "score_breakdown": breakdown,
        }
    )


@router.post("/api/public/leads/event")
def public_lead_event(request: Request, body: dict = Body(default={}), db: Session = Depends(get_db)):
    raw_event_type = str(body.get("event_type") or "unknown")
    event_data = body.get("event_data") if isinstance(body.get("event_data"), dict) else {}
    event = LeadEvent(
        id=new_id("lev"),
        lead_id=body.get("lead_id") or None,
        session_id=body.get("session_id"),
        event_type=raw_event_type,
        event_data=body.get("event_data"),
        page_path=body.get("page_path"),
        created_at=utcnow(),
    )
    db.add(event)
    # Mirror legacy client events (phone/zalo/tool clicks) into unified analytics.
    # generate_lead is already recorded as lead_submit by lead capture.
    if raw_event_type != "generate_lead" and raw_event_type != "unknown":
        mapped = normalize_event_type(raw_event_type)
        if mapped == "utility_use" and event_data.get("tool_action") == "view":
            mapped = "utility_view"
        entity_type = None
        entity_id = None
        property_id = event_data.get("property_id") or event_data.get("propertyId") or body.get("property_id")
        article_id = event_data.get("article_id") or event_data.get("articleId") or body.get("article_id")
        tool_id = event_data.get("tool_id") or event_data.get("utility_key") or event_data.get("tool_key")
        if property_id:
            entity_type, entity_id = "property", str(property_id)
        elif article_id:
            entity_type, entity_id = "article", str(article_id)
        elif tool_id:
            entity_type, entity_id = "utility", str(tool_id)
        referrer = request.headers.get("referer")
        record_event(
            db,
            mapped,
            entity_type=entity_type,
            entity_id=entity_id,
            page_path=body.get("page_path"),
            referrer=referrer,
            metadata=dict(event_data) if event_data else None,
            session_id=body.get("session_id"),
        )
    db.commit()
    db.refresh(event)
    return success(
        {
            "id": event.id,
            "lead_id": event.lead_id,
            "session_id": event.session_id,
            "event_type": event.event_type,
            "event_data": event.event_data,
            "page_path": event.page_path,
            "created_at": iso_or_none(event.created_at),
        }
    )
