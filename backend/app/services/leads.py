from sqlalchemy.orm import Session

from ..models import CrmCustomer, Lead, LeadEvent, LeadTag, Property, utcnow
from .analytics import record_event
from .common import iso_or_none, new_id, normalize_phone
from .customers import serialize_customer

BUDGET_RANGES: dict[str, tuple[int | None, int | None]] = {
    "under-3": (None, 3_000_000_000),
    "3-5": (3_000_000_000, 5_000_000_000),
    "5-10": (5_000_000_000, 10_000_000_000),
    "over-10": (10_000_000_000, None),
}

BUDGET_LABELS = {"under-3": "2", "3-5": "4", "5-10": "7", "over-10": "12"}
INTEREST_TYPES = {"dat-nen": "Đất nền", "can-ho": "Căn Hộ", "nha-pho": "Nhà Phố", "du-an": "Đất nền"}


def calculate_investor_score(payload: dict) -> tuple[int, dict]:
    score = 10
    breakdown: dict[str, int] = {"base": 10}
    budget_range = str(payload.get("budget_range") or "")
    budget_points = {"over-10": 50, "5-10": 30, "3-5": 15}.get(budget_range, 0)
    if budget_points:
        score += budget_points
        breakdown["budget"] = budget_points
    city = str(payload.get("city") or "").lower()
    if "hà nội" in city or "ha noi" in city:
        score += 30
        breakdown["location"] = 30
    if payload.get("interest_type"):
        score += 20
        breakdown["interest"] = 20
    source = str(payload.get("source") or "")
    if source in ("exit_intent", "lead_magnet"):
        score += 10
        breakdown["intent"] = 10
    return score, breakdown


def _resolve_property_from_page(db: Session, page_path: str | None) -> Property | None:
    raw = str(page_path or "").split("?")[0].strip("/")
    if not raw:
        return None
    segments = raw.split("/")
    if segments[0] in ("p", "bds-da-nang"):
        segments = segments[1:]
    slug = str(segments[0] if segments else "").lower()
    if not slug:
        return None
    try:
        from urllib.parse import unquote

        slug = unquote(slug)
    except Exception:
        pass
    return db.query(Property).filter((Property.slug == slug) | (Property.id == slug)).first()


def _build_crm_notes(lead: Lead) -> str:
    lines = [f"[INVESTOR LEAD] Điểm: {lead.investor_score}. Nguồn: {lead.source or 'website'}."]
    if lead.phone:
        lines.append(f"Điện thoại: {lead.phone}")
    if lead.budget_range:
        lines.append(f"Ngân sách: {lead.budget_range}")
    if lead.city:
        lines.append(f"Khu vực: {lead.city}")
    content = (lead.note or lead.first_message or "").strip()
    if content:
        lines.append(f"Nhu cầu: {content}")
    return "\n".join(lines)


def process_lead_capture(db: Session, payload: dict) -> tuple[Lead, int, dict]:
    score, breakdown = calculate_investor_score(payload)
    now = utcnow()
    phone = str(payload.get("phone") or "").strip()
    name = str(payload.get("name") or "").strip()
    source = str(payload.get("source") or "website")
    property_id = payload.get("property_id")
    if not property_id and payload.get("page_path"):
        prop = _resolve_property_from_page(db, payload.get("page_path"))
        if prop:
            property_id = prop.id
    budget_range = str(payload.get("budget_range") or "") or None
    budget_min, budget_max = BUDGET_RANGES.get(budget_range or "", (None, None))
    lead = None
    phone_norm = normalize_phone(phone)
    if phone_norm:
        candidates = db.query(Lead).filter(Lead.phone.isnot(None)).all()
        lead = next(
            (row for row in candidates if normalize_phone(row.phone) == phone_norm),
            None,
        )
    access_token = new_id("tok").replace("-", "")
    if lead:
        lead.name = name or lead.name
        if payload.get("email"):
            lead.email = payload.get("email")
        for field in (
            "city",
            "interest_type",
            "budget_range",
            "source",
            "channel",
            "utm_source",
            "utm_medium",
            "utm_campaign",
            "page_path",
            "property_id",
            "magnet_slug",
            "short_link_slug",
        ):
            if payload.get(field) and not getattr(lead, field, None):
                setattr(lead, field, payload.get(field))
        if budget_range:
            lead.budget_min = budget_min
            lead.budget_max = budget_max
        incoming_note = str(payload.get("note") or "").strip()
        if incoming_note and not (lead.note or lead.first_message):
            lead.note = incoming_note
            lead.first_message = lead.first_message or incoming_note
        lead.investor_score = max(lead.investor_score or 0, score)
        lead.access_token = access_token
        lead.last_seen_at = now
        lead.updated_at = now
    else:
        lead = Lead(
            id=new_id("lead"),
            site_key="bds",
            name=name,
            phone=phone or None,
            email=payload.get("email") or None,
            city=payload.get("city"),
            interest_type=payload.get("interest_type"),
            budget_range=budget_range,
            budget_min=budget_min,
            budget_max=budget_max,
            source=source,
            channel=payload.get("channel") or source,
            utm_source=payload.get("utm_source"),
            utm_medium=payload.get("utm_medium"),
            utm_campaign=payload.get("utm_campaign"),
            page_path=payload.get("page_path"),
            property_id=property_id,
            article_id=payload.get("article_id"),
            utility_key=payload.get("utility_key"),
            affiliate_link_id=payload.get("affiliate_link_id"),
            magnet_slug=payload.get("magnet_slug"),
            short_link_slug=payload.get("short_link_slug"),
            investor_score=score,
            status="new",
            access_token=access_token,
            emails_sent=0,
            first_message=payload.get("note"),
            note=payload.get("note"),
            meta={"score_breakdown": breakdown},
            call_count=0,
            first_seen_at=now,
            last_seen_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(lead)
    db.flush()

    db.add(
        LeadEvent(
            id=new_id("lev"),
            lead_id=lead.id,
            session_id=payload.get("session_id"),
            event_type="generate_lead",
            event_data={
                "form_type": payload.get("form_type") or "simple",
                "magnet_slug": payload.get("magnet_slug"),
                "score": score,
                "property_id": property_id,
            },
            page_path=payload.get("page_path"),
            created_at=now,
        )
    )
    db.add(
        LeadEvent(
            id=new_id("lev"),
            lead_id=lead.id,
            session_id=payload.get("session_id"),
            event_type="contact_submit" if not payload.get("magnet_slug") else "download_report",
            event_data={"magnet_slug": payload.get("magnet_slug")} if payload.get("magnet_slug") else None,
            page_path=payload.get("page_path"),
            created_at=now,
        )
    )
    for tag in payload.get("tags") or []:
        tag_text = str(tag).strip()
        if not tag_text:
            continue
        exists = (
            db.query(LeadTag)
            .filter(LeadTag.lead_id == lead.id, LeadTag.tag == tag_text)
            .first()
        )
        if not exists:
            db.add(LeadTag(id=new_id("ltag"), lead_id=lead.id, tag=tag_text, created_at=now))

    customer = None
    phone_norm = normalize_phone(phone)
    if phone_norm:
        customer = (
            db.query(CrmCustomer)
            .filter(CrmCustomer.phone_normalized == phone_norm)
            .first()
        )
    if not customer:
        status = "hot" if score >= 80 else ("warm" if score >= 50 else "new")
        customer = CrmCustomer(
            id=f"crm-{lead.id}",
            site_key="bds",
            name=lead.name,
            phone=lead.phone,
            phone_normalized=phone_norm,
            email=lead.email,
            demand_type="buy",
            status=status,
            source="website",
            budget_max=None,
            preferred_areas=[lead.city] if lead.city else [],
            property_types=[INTEREST_TYPES.get(lead.interest_type or "", "Đất nền")],
            notes=_build_crm_notes(lead),
            ai_summary=f"Lead đầu tư — điểm {score}. Nguồn: {lead.source or 'website'}.",
            lead_score=min(score, 100),
            legacy_id=f"crm-{lead.id}",
            assigned_member_ids=[],
            version=0,
            created_at=now,
            updated_at=now,
        )
        db.add(customer)
    else:
        customer.lead_score = max(customer.lead_score or 0, min(score, 100))
        customer.updated_at = now

    entity_type = None
    entity_id = None
    if property_id:
        entity_type, entity_id = "property", str(property_id)
    elif payload.get("article_id"):
        entity_type, entity_id = "article", str(payload.get("article_id"))
    elif payload.get("utility_key"):
        entity_type, entity_id = "utility", str(payload.get("utility_key"))
    record_event(
        db,
        "lead_submit",
        site_key=lead.site_key or "bds",
        entity_type=entity_type,
        entity_id=entity_id,
        page_path=lead.page_path or payload.get("page_path"),
        utm_source=lead.utm_source or payload.get("utm_source"),
        utm_medium=lead.utm_medium or payload.get("utm_medium"),
        utm_campaign=lead.utm_campaign or payload.get("utm_campaign"),
        session_id=payload.get("session_id"),
        metadata={
            "lead_id": lead.id,
            "source": lead.source,
            "channel": lead.channel,
            "budget_range": lead.budget_range,
            "property_id": lead.property_id,
            "article_id": lead.article_id,
            "utility_key": lead.utility_key,
            "magnet_slug": lead.magnet_slug,
            "form_type": payload.get("form_type") or "simple",
        },
    )

    db.commit()
    db.refresh(lead)
    return lead, score, breakdown


def _build_promote_detail(lead: Lead, tags: list[str]) -> dict:
    meta = lead.meta if isinstance(lead.meta, dict) else {}
    raw_detail = meta.get("promote_detail") or meta.get("promoteDetail")
    detail = dict(raw_detail) if isinstance(raw_detail, dict) else {}
    content = (lead.note or lead.first_message or "").strip()
    phone = lead.phone or detail.get("primaryPhone")
    if content:
        detail.setdefault("needSummary", content)
        detail.setdefault("summary", content.splitlines()[0][:300])
        detail.setdefault("originalContent", content)
    detail.setdefault(
        "priority",
        "high" if (lead.investor_score or 0) >= 80 else ("medium" if (lead.investor_score or 0) >= 50 else "low"),
    )
    detail.setdefault("leadScore", lead.investor_score)
    detail.setdefault("phone", phone)
    detail.setdefault("primaryPhone", phone)
    if phone:
        phones = [str(item) for item in (detail.get("phones") or []) if str(item).strip()]
        if str(phone) not in phones:
            phones.insert(0, str(phone))
        detail["phones"] = phones
    if lead.email:
        emails = [str(item) for item in (detail.get("emails") or []) if str(item).strip()]
        if lead.email not in emails:
            emails.append(lead.email)
        detail["emails"] = emails
    if lead.city:
        detail.setdefault("city", lead.city)
        detail.setdefault("location", lead.city)
    if lead.budget_range:
        detail.setdefault("budgetRange", lead.budget_range)
    if lead.interest_type:
        detail.setdefault("intent", lead.interest_type)
    if lead.source:
        detail.setdefault("sourceName", lead.source)
    page_path = str(lead.page_path or "").strip()
    if page_path.startswith(("http://", "https://")):
        detail.setdefault("sourcePostUrl", page_path)
    if tags:
        detail.setdefault("tags", tags)
    return detail


def serialize_lead(db: Session, lead: Lead) -> dict:
    tags = [row.tag for row in db.query(LeadTag).filter(LeadTag.lead_id == lead.id).all()]
    return {
        "id": lead.id,
        "site_key": lead.site_key,
        "name": lead.name,
        "phone": lead.phone or "",
        "email": lead.email or "",
        "city": lead.city,
        "interest_type": lead.interest_type,
        "budget_range": lead.budget_range,
        "budget_min": lead.budget_min,
        "budget_max": lead.budget_max,
        "source": lead.source,
        "channel": lead.channel,
        "source_channel": lead.channel,
        "utm_source": lead.utm_source,
        "utm_medium": lead.utm_medium,
        "utm_campaign": lead.utm_campaign,
        "page_path": lead.page_path,
        "property_id": lead.property_id,
        "article_id": lead.article_id,
        "utility_key": lead.utility_key,
        "affiliate_link_id": lead.affiliate_link_id,
        "magnet_slug": lead.magnet_slug,
        "short_link_slug": lead.short_link_slug,
        "investor_score": lead.investor_score,
        "status": lead.status,
        "assigned_sale_id": lead.assigned_sale_id,
        "assigned_member_ids": lead.assigned_member_ids or [],
        "first_message": lead.first_message,
        "note": lead.note,
        "promote_detail": _build_promote_detail(lead, tags),
        "call_count": lead.call_count or 0,
        "last_called_at": iso_or_none(lead.last_called_at),
        "last_called_by": lead.last_called_by,
        "callback_at": iso_or_none(lead.callback_at),
        "call_note": lead.call_note,
        "converted_customer_id": lead.converted_customer_id,
        "converted_at": iso_or_none(lead.converted_at),
        "converted_by": lead.converted_by,
        "first_seen_at": iso_or_none(lead.first_seen_at),
        "last_seen_at": iso_or_none(lead.last_seen_at),
        "tags": tags,
        "legacy_id": lead.legacy_id,
        "metadata": lead.meta,
        "created_at": iso_or_none(lead.created_at),
        "updated_at": iso_or_none(lead.updated_at),
    }


def convert_lead_to_customer(db: Session, ctx, lead: Lead) -> dict:
    if lead.converted_customer_id:
        existing = db.query(CrmCustomer).filter(CrmCustomer.id == lead.converted_customer_id).first()
        if existing:
            return serialize_customer(existing)
    now = utcnow()
    phone_norm = normalize_phone(lead.phone)
    customer = None
    if phone_norm:
        customer = db.query(CrmCustomer).filter(CrmCustomer.phone_normalized == phone_norm).first()
    notes = _build_crm_notes(lead)
    ai_summary = f"Lead đầu tư — điểm {lead.investor_score}. Nguồn: {lead.source or 'website'}."
    score = min(lead.investor_score or 0, 100)
    outcome = "merged" if customer else "created"
    if customer:
        merged_notes = "\n\n---\n\n".join(part for part in [customer.notes or "", notes] if part)
        customer.notes = merged_notes[:12000]
        customer.ai_summary = customer.ai_summary or ai_summary
        customer.lead_score = max(customer.lead_score or 0, score)
        customer.updated_at = now
    else:
        budget_label = BUDGET_LABELS.get(lead.budget_range or "", "")
        from decimal import Decimal

        customer = CrmCustomer(
            id=new_id("c-lead"),
            site_key="bds",
            name=lead.name or "Khách từ Investor Lead",
            phone=lead.phone,
            phone_normalized=phone_norm,
            email=lead.email,
            demand_type="buy",
            status="warm",
            source="website",
            budget_max=Decimal(budget_label) if budget_label else None,
            preferred_areas=[lead.city] if lead.city else [],
            property_types=[INTEREST_TYPES.get(lead.interest_type or "", "Đất nền")],
            notes=notes,
            ai_summary=ai_summary,
            lead_score=score,
            created_by_user_id=ctx.user.id,
            owner_user_id=ctx.user.id,
            company_id=ctx.user.company_id,
            team_id=ctx.resolved.team_id,
            assigned_member_ids=[],
            legacy_id=f"crm-{lead.id}",
            version=0,
            created_at=now,
            updated_at=now,
        )
        db.add(customer)
    customer_id = customer.id
    lead.converted_customer_id = customer_id
    lead.converted_at = now
    lead.converted_by = ctx.user.id
    lead.status = "converted_to_customer"
    lead.updated_at = now
    db.add(
        LeadEvent(
            id=new_id("lev"),
            lead_id=lead.id,
            event_type="converted_to_customer",
            event_data={
                "customerId": customer_id,
                "outcome": outcome,
                "convertedBy": ctx.user.id,
                "convertedAt": iso_or_none(now),
                "phone": phone_norm or lead.phone,
            },
            created_at=now,
        )
    )
    db.commit()
    db.refresh(customer)
    return serialize_customer(customer)
