from datetime import datetime

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import Lead, LeadEvent, LeadTag, utcnow
from ..responses import raise_error, success
from ..services.audit import write_audit
from ..services.common import is_valid_vn_phone, iso_or_none, new_id
from ..services.leads import convert_lead_to_customer, serialize_lead

router = APIRouter()

VALID_LEAD_STATUSES = {
    "new",
    "contacted",
    "qualified",
    "closed",
    "lost",
    "called",
    "unreachable",
    "callback_scheduled",
    "unqualified",
    "converted_to_customer",
}
CALL_STATUSES = {"called", "unreachable", "callback_scheduled", "qualified", "unqualified"}


def _parse_dt(value) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(tz=None).replace(tzinfo=None)
        return parsed
    except ValueError:
        return None


def _can_see_lead(ctx: AuthContext, lead: Lead) -> bool:
    if ctx.scope_for("investor_leads") == "all":
        return True
    if ctx.resolved.role_key == "super_admin":
        return True
    assigned = lead.assigned_member_ids or []
    return ctx.user.id in assigned or lead.assigned_sale_id == ctx.user.id


@router.get("/api/investor-leads")
def list_leads(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("investor_leads")
    params = request.query_params
    include_converted = str(
        params.get("includeConverted") or params.get("include_converted") or ""
    ).lower() in ("1", "true")
    search = str(params.get("search") or "").strip().lower()
    has_page = bool(str(params.get("page") or "").strip())
    try:
        page = max(1, int(str(params.get("page") or "1")))
    except ValueError:
        page = 1
    try:
        limit = min(
            100,
            max(1, int(str(params.get("limit") or ("50" if has_page else "300")))),
        )
    except ValueError:
        limit = 50 if has_page else 100

    rows = db.query(Lead).order_by(Lead.created_at.desc(), Lead.id.desc()).all()
    items = [row for row in rows if _can_see_lead(ctx, row)]
    if not include_converted:
        items = [
            row
            for row in items
            if row.status != "converted_to_customer" and not row.converted_customer_id
        ]
    if search:
        items = [
            row
            for row in items
            if search
            in " ".join(
                str(value or "")
                for value in (row.name, row.phone, row.email, row.city, row.source, row.note)
            ).lower()
        ]
    status = str(params.get("status") or "").strip()
    if status:
        items = [row for row in items if row.status == status]

    total = len(items)
    total_pages = max(1, (total + limit - 1) // limit if total else 1)
    safe_page = min(page, total_pages)
    start = (safe_page - 1) * limit
    page_items = items[start : start + limit]
    mapped = [serialize_lead(db, row) for row in page_items]
    if has_page:
        return success(
            {
                "items": mapped,
                "pagination": {
                    "page": safe_page,
                    "limit": limit,
                    "total": total,
                    "totalPages": total_pages,
                },
            }
        )
    return success(mapped)


@router.patch("/api/investor-leads/{lead_id}/status")
def update_lead_status(
    lead_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("investor_leads")
    status = body.get("status")
    if status not in VALID_LEAD_STATUSES:
        raise_error(400, "Status không hợp lệ.")
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise_error(404, "Không tìm thấy lead.")
    if not _can_see_lead(ctx, lead):
        raise_error(403, "Bạn không có quyền cập nhật lead này.")
    lead.status = status
    lead.updated_at = utcnow()
    db.commit()
    return success()


@router.patch("/api/investor-leads/{lead_id}")
def update_lead(
    lead_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("investor_leads")
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise_error(404, "Không tìm thấy lead.")
    if not _can_see_lead(ctx, lead):
        raise_error(403, "Bạn không có quyền cập nhật lead này.")
    raw = body if isinstance(body, dict) else {}
    before = {"name": lead.name, "phone": lead.phone, "status": lead.status}

    if "name" in raw:
        name = str(raw.get("name") or "").strip()
        if not name:
            raise_error(400, "Tên lead không được để trống.")
        lead.name = name
    if "phone" in raw:
        phone = str(raw.get("phone") or "").strip()
        if phone and not is_valid_vn_phone(phone):
            raise_error(400, "Số điện thoại không hợp lệ (VD: 0947 92 43 43).")
        lead.phone = phone or None
    if "email" in raw:
        lead.email = str(raw.get("email") or "").strip() or None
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
        "magnet_slug",
        "short_link_slug",
    ):
        if field in raw:
            setattr(lead, field, str(raw.get(field) or "").strip() or None)
    if "note" in raw:
        note = str(raw.get("note") or "").strip() or None
        lead.note = note
        if note:
            lead.first_message = str(raw.get("first_message") or lead.first_message or note)
    elif "first_message" in raw:
        lead.first_message = str(raw.get("first_message") or "").strip() or None
    if "investor_score" in raw:
        try:
            score = int(float(raw.get("investor_score")))
        except (TypeError, ValueError):
            raise_error(400, "Điểm lead không hợp lệ.")
        lead.investor_score = max(0, min(100, score))
    if "status" in raw and raw.get("status") is not None:
        status = str(raw.get("status"))
        if status not in VALID_LEAD_STATUSES:
            raise_error(400, "Status không hợp lệ.")
        lead.status = status
    lead.updated_at = utcnow()
    write_audit(
        db,
        ctx.user.id,
        "update",
        "lead",
        lead.id,
        before=before,
        after={"name": lead.name, "phone": lead.phone, "status": lead.status},
    )
    db.commit()
    db.refresh(lead)
    return success(serialize_lead(db, lead))


@router.delete("/api/investor-leads/{lead_id}")
def delete_lead(
    lead_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("investor_leads")
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise_error(404, "Không tìm thấy lead.")
    if not _can_see_lead(ctx, lead):
        raise_error(403, "Bạn không có quyền xóa lead này.")
    db.query(LeadEvent).filter(LeadEvent.lead_id == lead.id).delete()
    db.query(LeadTag).filter(LeadTag.lead_id == lead.id).delete()
    write_audit(
        db,
        ctx.user.id,
        "delete",
        "lead",
        lead.id,
        before={"name": lead.name, "status": lead.status},
    )
    db.delete(lead)
    db.commit()
    return success(message="Đã xóa lead")


@router.post("/api/investor-leads/{lead_id}/convert-to-customer")
def convert_lead(
    lead_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("investor_leads")
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise_error(404, "Không tìm thấy lead.")
    if not _can_see_lead(ctx, lead):
        raise_error(403, "Bạn không có quyền chuyển đổi lead này.")
    return success(convert_lead_to_customer(db, ctx, lead))


@router.post("/api/investor-leads/{lead_id}/call")
def log_call(
    lead_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("investor_leads")
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if not lead:
        raise_error(404, "Không tìm thấy lead.")
    if not _can_see_lead(ctx, lead):
        raise_error(403, "Bạn không có quyền cập nhật lead này.")
    status = str(body.get("status") or "").strip()
    if status == "converted_to_customer":
        raise_error(
            400,
            "Không thể đặt status converted_to_customer qua call service. Dùng convertInvestorLeadToCustomer.",
        )
    if status not in CALL_STATUSES:
        raise_error(400, "Status không hợp lệ. Cho phép: called, unreachable, callback_scheduled, qualified, unqualified")
    now = utcnow()
    lead.status = status
    lead.call_count = (lead.call_count or 0) + 1
    lead.last_called_at = now
    lead.last_called_by = ctx.user.id
    if body.get("note") is not None:
        lead.call_note = str(body.get("note"))
    callback_raw = body.get("callbackAt") if body.get("callbackAt") is not None else body.get("callback_at")
    if callback_raw is not None:
        lead.callback_at = _parse_dt(callback_raw)
    lead.updated_at = now
    db.add(
        LeadEvent(
            id=new_id("lev"),
            lead_id=lead.id,
            event_type="call",
            event_data={"status": status, "note": lead.call_note},
            created_at=now,
        )
    )
    db.commit()
    return success({"leadId": lead.id, "status": lead.status, "callCount": lead.call_count})


@router.get("/api/investor-leads/{lead_id}/events")
def lead_events(
    lead_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("investor_leads")
    lead = db.query(Lead).filter(Lead.id == lead_id).first()
    if lead and not _can_see_lead(ctx, lead):
        raise_error(403, "Bạn không có quyền xem lead này.")
    rows = (
        db.query(LeadEvent)
        .filter(LeadEvent.lead_id == lead_id)
        .order_by(LeadEvent.created_at.desc())
        .all()
    )
    return success(
        [
            {
                "id": row.id,
                "lead_id": row.lead_id,
                "session_id": row.session_id,
                "event_type": row.event_type,
                "event_data": row.event_data,
                "page_path": row.page_path,
                "created_at": iso_or_none(row.created_at),
            }
            for row in rows
        ]
    )
