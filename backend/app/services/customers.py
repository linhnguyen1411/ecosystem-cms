from decimal import Decimal
from datetime import timedelta

from sqlalchemy.orm import Session

from ..models import CrmCustomer, CustomerInteraction, Property, utcnow
from ..responses import raise_error
from .audit import write_audit
from .common import (
    is_valid_vn_phone,
    iso_or_none,
    new_id,
    normalize_phone,
    parse_iso_datetime,
    slugify_value,
)
from .properties import _maybe_float, is_public_property, serialize_property


def customer_access_resource(customer: CrmCustomer) -> dict:
    return {
        "id": customer.id,
        "company_id": customer.company_id,
        "owner_user_id": customer.owner_user_id,
        "created_by_user_id": customer.created_by_user_id,
        "team_id": customer.team_id,
        "assigned_member_ids": customer.assigned_member_ids or [],
    }


def serialize_customer(customer: CrmCustomer) -> dict:
    areas = customer.preferred_areas or []
    types = customer.property_types or []
    budget = customer.budget_max if customer.budget_max is not None else customer.budget_min
    return {
        "id": customer.id,
        "site_key": customer.site_key,
        "name": customer.name,
        "phone": customer.phone or "",
        "phone_normalized": customer.phone_normalized,
        "email": customer.email or "",
        "source": customer.source or "website",
        "demand_type": customer.demand_type or "buy",
        "budget": float(budget) if budget is not None else 0,
        "budget_min": float(customer.budget_min) if customer.budget_min is not None else None,
        "budget_max": float(customer.budget_max) if customer.budget_max is not None else None,
        "interested_area": ", ".join(str(x) for x in areas) if isinstance(areas, list) else str(areas or ""),
        "preferred_areas": areas,
        "property_type": str(types[0]) if isinstance(types, list) and types else "",
        "property_types": types,
        "status": customer.status,
        "notes": customer.notes or "",
        "ai_summary": customer.ai_summary or "",
        "lead_score": customer.lead_score,
        "assigned_sale_id": customer.assigned_sale_id,
        "company_id": customer.company_id,
        "owner_user_id": customer.owner_user_id,
        "created_by_user_id": customer.created_by_user_id,
        "team_id": customer.team_id,
        "assigned_member_ids": customer.assigned_member_ids or [],
        "legacy_id": customer.legacy_id,
        "version": customer.version or 0,
        "created_at": iso_or_none(customer.created_at),
        "updated_at": iso_or_none(customer.updated_at),
    }


def _parse_areas(body: dict) -> list[str]:
    raw = body.get("preferred_areas")
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    interested = body.get("interested_area")
    if isinstance(interested, str) and interested.strip():
        return [part.strip() for part in interested.split(",") if part.strip()]
    return []


def _parse_types(body: dict) -> list[str]:
    raw = body.get("property_types")
    if isinstance(raw, list):
        return [str(item).strip() for item in raw if str(item).strip()]
    prop_type = body.get("property_type")
    if isinstance(prop_type, str) and prop_type.strip():
        return [prop_type.strip()]
    return []


def _parse_budget(body: dict) -> tuple[Decimal | None, Decimal | None]:
    budget_min = _maybe_float(body.get("budget_min"))
    budget_max = _maybe_float(body.get("budget_max"))
    if budget_min is None and budget_max is None:
        budget = _maybe_float(body.get("budget"))
        if budget is not None:
            budget_max = budget
    return (
        Decimal(str(budget_min)) if budget_min is not None else None,
        Decimal(str(budget_max)) if budget_max is not None else None,
    )


def _find_duplicate_phone(db: Session, phone_normalized: str | None, exclude_id: str | None = None) -> CrmCustomer | None:
    if not phone_normalized:
        return None
    query = db.query(CrmCustomer).filter(CrmCustomer.phone_normalized == phone_normalized)
    if exclude_id:
        query = query.filter(CrmCustomer.id != exclude_id)
    return query.first()


def _apply_access_defaults(ctx, body: dict) -> dict:
    is_super = ctx.scope_all
    company_id = (body.get("company_id") if is_super and body.get("company_id") is not None else ctx.user.company_id)
    owner_user_id = body.get("owner_user_id") if is_super and body.get("owner_user_id") else ctx.user.id
    team_id = (body.get("team_id") or ctx.resolved.team_id) if is_super else ctx.resolved.team_id
    assigned = (
        [ctx.user.id]
        if ctx.resolved.role_key == "member"
        else (list(body.get("assigned_member_ids") or []))
    )
    return {
        "company_id": company_id,
        "owner_user_id": owner_user_id,
        "team_id": team_id,
        "assigned_member_ids": assigned,
    }


def create_customer(db: Session, ctx, body: dict) -> dict:
    phone_raw = str(body.get("phone") or "").strip()
    if phone_raw and not is_valid_vn_phone(phone_raw):
        raise_error(400, "Số điện thoại không hợp lệ (VD: 0947 92 43 43).")
    phone_norm = normalize_phone(phone_raw)
    duplicate = _find_duplicate_phone(db, phone_norm)
    if duplicate:
        raise_error(409, f"Số điện thoại đã tồn tại trong CRM (khách hàng: {duplicate.name}).")
    budget_min, budget_max = _parse_budget(body)
    status = str(body.get("status") or "").strip()
    if not status:
        status = "pending_supplement" if not phone_norm else "new"
    now = utcnow()
    access = _apply_access_defaults(ctx, body)
    customer = CrmCustomer(
        id=new_id("c"),
        site_key="bds",
        name=str(body.get("name") or "").strip() or "Khách hàng mới",
        phone=phone_raw or None,
        phone_normalized=phone_norm,
        email=str(body.get("email") or "").strip() or None,
        demand_type=str(body.get("demand_type") or "buy"),
        status=status,
        source=str(body.get("source") or "website"),
        budget_min=budget_min,
        budget_max=budget_max,
        preferred_areas=_parse_areas(body),
        property_types=_parse_types(body),
        notes=str(body.get("notes") or ""),
        ai_summary=str(body.get("ai_summary") or "Chưa phân tích"),
        lead_score=int(_maybe_float(body.get("lead_score")) or 50),
        assigned_sale_id=body.get("assigned_sale_id"),
        created_by_user_id=ctx.user.id,
        owner_user_id=access["owner_user_id"],
        company_id=access["company_id"],
        team_id=access["team_id"],
        assigned_member_ids=access["assigned_member_ids"],
        version=0,
        created_at=now,
        updated_at=now,
    )
    db.add(customer)
    write_audit(db, ctx.user.id, "create", "customer", customer.id, after={"name": customer.name})
    db.commit()
    db.refresh(customer)
    return serialize_customer(customer)


def update_customer(db: Session, ctx, customer: CrmCustomer, body: dict) -> dict:
    before = serialize_customer(customer)
    if "phone" in body:
        phone_raw = str(body.get("phone") or "").strip()
        if phone_raw and not is_valid_vn_phone(phone_raw):
            raise_error(400, "Số điện thoại không hợp lệ (VD: 0947 92 43 43).")
        phone_norm = normalize_phone(phone_raw)
        duplicate = _find_duplicate_phone(db, phone_norm, exclude_id=customer.id)
        if duplicate:
            raise_error(409, f"Số điện thoại đã tồn tại trong CRM (khách hàng: {duplicate.name}).")
        customer.phone = phone_raw or None
        customer.phone_normalized = phone_norm
    for field in ("name", "email", "demand_type", "status", "source", "notes", "ai_summary", "assigned_sale_id"):
        if field in body and body[field] is not None:
            value = body[field]
            if field != "source":
                value = str(value)
                if field not in ("notes", "ai_summary"):
                    value = value.strip()
            if field in ("email", "assigned_sale_id") and not value:
                value = None
            setattr(customer, field, value)
    if "lead_score" in body:
        parsed = _maybe_float(body.get("lead_score"))
        if parsed is not None:
            customer.lead_score = int(parsed)
    if "budget" in body or "budget_min" in body or "budget_max" in body:
        budget_min, budget_max = _parse_budget(body)
        if "budget_min" in body:
            customer.budget_min = budget_min
        if "budget_max" in body or "budget" in body:
            customer.budget_max = budget_max
    if "preferred_areas" in body or "interested_area" in body:
        customer.preferred_areas = _parse_areas(body)
    if "property_types" in body or "property_type" in body:
        customer.property_types = _parse_types(body)
    if "assigned_member_ids" in body and isinstance(body["assigned_member_ids"], list):
        customer.assigned_member_ids = body["assigned_member_ids"]
    if "company_id" in body and ctx.scope_all:
        customer.company_id = body["company_id"]
    if "owner_user_id" in body and ctx.scope_all:
        customer.owner_user_id = body["owner_user_id"]
    if "team_id" in body and ctx.scope_all:
        customer.team_id = body["team_id"]
    customer.version = (customer.version or 0) + 1
    customer.updated_at = utcnow()
    write_audit(
        db,
        ctx.user.id,
        "update",
        "customer",
        customer.id,
        before={"name": before["name"], "status": before["status"]},
        after={"name": customer.name, "status": customer.status},
    )
    db.commit()
    db.refresh(customer)
    return serialize_customer(customer)


INTERACTION_KINDS = ("call", "zalo", "meeting", "note", "viewing")


def serialize_interaction(row: CustomerInteraction) -> dict:
    return {
        "id": row.id,
        "customer_id": row.customer_id,
        "sale_id": row.sale_id,
        "channel": row.channel,
        "kind": row.kind,
        "note": row.note,
        "happened_at": iso_or_none(row.happened_at),
        "next_follow_up_at": iso_or_none(row.next_follow_up_at),
        "created_at": iso_or_none(row.created_at),
    }


def list_interactions(db: Session, customer_id: str) -> list[dict]:
    rows = (
        db.query(CustomerInteraction)
        .filter(CustomerInteraction.customer_id == customer_id)
        .order_by(CustomerInteraction.happened_at.desc(), CustomerInteraction.id.desc())
        .all()
    )
    return [serialize_interaction(row) for row in rows]


def add_interaction(db: Session, ctx, customer: CrmCustomer, body: dict) -> dict:
    kind = str(body.get("kind") or "note").strip().lower()
    if kind not in INTERACTION_KINDS:
        raise_error(400, "Loại tương tác không hợp lệ.")
    now = utcnow()
    happened_raw = body.get("happened_at", body.get("happenedAt"))
    happened_at = parse_iso_datetime(happened_raw) if happened_raw not in (None, "") else now
    if happened_at is None:
        raise_error(400, "Thời gian liên hệ không hợp lệ.")
    follow_raw = body.get("next_follow_up_at", body.get("nextFollowUpAt"))
    next_follow = parse_iso_datetime(follow_raw) if follow_raw not in (None, "") else None
    if follow_raw not in (None, "") and next_follow is None:
        raise_error(400, "Thời gian nhắc theo dõi không hợp lệ.")
    note = str(body.get("note") or "").strip() or None
    row = CustomerInteraction(
        id=new_id("ci"),
        customer_id=customer.id,
        sale_id=ctx.user.id,
        channel=str(body.get("channel") or kind).strip() or kind,
        kind=kind,
        note=note,
        happened_at=happened_at,
        next_follow_up_at=next_follow,
        created_at=now,
    )
    db.add(row)
    customer.version = (customer.version or 0) + 1
    customer.updated_at = now
    write_audit(
        db,
        ctx.user.id,
        "add_interaction",
        "customer",
        customer.id,
        after={"interaction_id": row.id, "kind": kind},
    )
    db.commit()
    db.refresh(row)
    return serialize_interaction(row)


def _normalize_text(value) -> str:
    return slugify_value(str(value or ""), max_length=240).replace("-", " ")


def _area_haystack(prop: Property) -> str:
    return " ".join(
        _normalize_text(value)
        for value in (
            prop.area_name,
            prop.district,
            prop.ward,
            prop.street,
            prop.location,
            prop.market_zone,
            prop.project_name,
        )
        if value
    )


def match_properties_for_customer(db: Session, customer: CrmCustomer, *, limit: int = 20) -> list[dict]:
    budget_min = float(customer.budget_min) if customer.budget_min is not None else None
    budget_max = float(customer.budget_max) if customer.budget_max is not None else None
    areas = [
        _normalize_text(area)
        for area in (customer.preferred_areas or [])
        if str(area or "").strip()
    ]
    types = {
        _normalize_text(item)
        for item in (customer.property_types or [])
        if str(item or "").strip()
    }
    now = utcnow()
    fresh_cutoff = now - timedelta(days=30)
    stale_cutoff = now - timedelta(days=90)
    rows = db.query(Property).all()
    scored: list[dict] = []
    for prop in rows:
        if not is_public_property(prop):
            continue
        price = float(prop.price or 0)
        score = 0
        reasons: list[str] = []
        budget_matched = False
        if budget_max is not None and budget_max > 0:
            if price > budget_max * 1.1:
                continue
            if price <= budget_max:
                score += 40
                budget_matched = True
                reasons.append("trong_ngan_sach")
            else:
                score += 20
                reasons.append("gan_ngan_sach")
        elif budget_min is not None and budget_min > 0:
            if price < budget_min:
                continue
            score += 30
            budget_matched = True
            reasons.append("tren_ngan_sach_toi_thieu")

        area_matched = False
        if areas:
            haystack = _area_haystack(prop)
            if any(area in haystack for area in areas if area):
                score += 30
                area_matched = True
                reasons.append("dung_khu_vuc")
        else:
            area_matched = True

        type_matched = False
        if types:
            prop_type = _normalize_text(prop.property_type)
            if prop_type and any(
                item == prop_type or item in prop_type or prop_type in item for item in types
            ):
                score += 20
                type_matched = True
                reasons.append("dung_loai_tai_san")
        else:
            type_matched = True

        if prop.updated_at and prop.updated_at >= fresh_cutoff:
            score += 10
            reasons.append("moi_cap_nhat")
        elif prop.updated_at and prop.updated_at >= stale_cutoff:
            score += 5

        if budget_max is not None and price <= budget_max and type_matched and areas and not area_matched:
            score -= 10

        if score <= 0:
            continue
        scored.append(
            {
                "property": serialize_property(db, prop),
                "score": score,
                "reasons": reasons,
                "matched": {
                    "budget": budget_matched or (budget_max is None and budget_min is None),
                    "area": area_matched,
                    "type": type_matched,
                    "price": price,
                },
            }
        )
    scored.sort(key=lambda item: (-item["score"], item["matched"]["price"], item["property"]["id"]))
    return scored[: max(1, min(limit, 100))]
