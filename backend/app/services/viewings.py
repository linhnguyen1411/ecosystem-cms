from sqlalchemy.orm import Session

from ..models import CrmCustomer, Lead, Property, Viewing, utcnow
from ..responses import raise_error
from .audit import write_audit
from .common import iso_or_none, new_id, parse_iso_datetime
from .customers import customer_access_resource
from .notifications import create_notification
from .properties import property_access_resource

VIEWING_STATUSES = ("scheduled", "done", "cancelled", "no_show")


def viewing_resource(db: Session, viewing: Viewing) -> dict:
    customer = (
        db.query(CrmCustomer).filter(CrmCustomer.id == viewing.customer_id).first()
        if viewing.customer_id
        else None
    )
    prop = (
        db.query(Property).filter(Property.id == viewing.property_id).first()
        if viewing.property_id
        else None
    )
    assigned: list[str] = []
    for source in (customer, prop):
        if source:
            assigned.extend(source.assigned_member_ids or [])
    return {
        "id": viewing.id,
        "company_id": (customer.company_id if customer else None)
        or (prop.company_id if prop else None),
        "team_id": (customer.team_id if customer else None) or (prop.team_id if prop else None),
        "owner_user_id": viewing.sale_id or viewing.created_by,
        "created_by_user_id": viewing.created_by,
        "assigned_member_ids": list(dict.fromkeys(assigned)),
    }


def serialize_viewing(row: Viewing) -> dict:
    return {
        "id": row.id,
        "customer_id": row.customer_id,
        "lead_id": row.lead_id,
        "property_id": row.property_id,
        "sale_id": row.sale_id,
        "scheduled_at": iso_or_none(row.scheduled_at),
        "status": row.status,
        "result_note": row.result_note,
        "created_by": row.created_by,
        "created_at": iso_or_none(row.created_at),
        "updated_at": iso_or_none(row.updated_at),
    }


def create_viewing(db: Session, ctx, body: dict) -> dict:
    property_id = str(body.get("property_id") or body.get("propertyId") or "").strip()
    if not property_id:
        raise_error(400, "Vui lòng chọn bất động sản cần xem.")
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    if not ctx.can_access(property_access_resource(prop), "property.read"):
        raise_error(403, "Bạn không có quyền tạo lịch xem cho bất động sản này.")
    customer_id = str(body.get("customer_id") or body.get("customerId") or "").strip() or None
    if customer_id:
        customer = db.query(CrmCustomer).filter(CrmCustomer.id == customer_id).first()
        if not customer:
            raise_error(404, "Không tìm thấy khách hàng")
        if not ctx.can_access(customer_access_resource(customer), "appointments.manage"):
            raise_error(403, "Bạn không có quyền tạo lịch xem cho khách hàng này.")
    lead_id = str(body.get("lead_id") or body.get("leadId") or "").strip() or None
    if lead_id:
        if not db.query(Lead).filter(Lead.id == lead_id).first():
            raise_error(404, "Không tìm thấy lead")
    scheduled_raw = body.get("scheduled_at", body.get("scheduledAt"))
    scheduled_at = parse_iso_datetime(scheduled_raw)
    if scheduled_at is None:
        raise_error(400, "Thời gian xem nhà không hợp lệ.")
    status = str(body.get("status") or "scheduled").strip().lower()
    if status not in VIEWING_STATUSES:
        raise_error(400, "Trạng thái lịch xem không hợp lệ.")
    sale_id = (
        str(body.get("sale_id") or body.get("saleId") or "").strip()
        or prop.assigned_sale_id
        or prop.owner_user_id
        or ctx.user.id
    )
    now = utcnow()
    row = Viewing(
        id=new_id("vw"),
        customer_id=customer_id,
        lead_id=lead_id,
        property_id=prop.id,
        sale_id=sale_id,
        scheduled_at=scheduled_at,
        status=status,
        result_note=str(body.get("result_note") or body.get("resultNote") or "").strip() or None,
        created_by=ctx.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    write_audit(
        db,
        ctx.user.id,
        "create",
        "viewing",
        row.id,
        after={
            "property_id": prop.id,
            "customer_id": customer_id,
            "scheduled_at": iso_or_none(scheduled_at),
        },
    )
    if sale_id and sale_id != ctx.user.id:
        create_notification(
            db,
            sale_id,
            type="viewing_scheduled",
            title="Có lịch xem mới",
            body=f"Lịch xem cho tin \"{prop.title}\" lúc {iso_or_none(scheduled_at)}.",
            link="/my/viewings",
            data={"viewing_id": row.id, "property_id": prop.id},
        )
    db.commit()
    db.refresh(row)
    return serialize_viewing(row)


def update_viewing(db: Session, ctx, viewing: Viewing, body: dict) -> dict:
    before = serialize_viewing(viewing)
    if "scheduled_at" in body or "scheduledAt" in body:
        raw = body.get("scheduled_at", body.get("scheduledAt"))
        parsed = parse_iso_datetime(raw)
        if parsed is None:
            raise_error(400, "Thời gian xem nhà không hợp lệ.")
        viewing.scheduled_at = parsed
    if "status" in body and body.get("status") is not None:
        status = str(body.get("status")).strip().lower()
        if status not in VIEWING_STATUSES:
            raise_error(400, "Trạng thái lịch xem không hợp lệ.")
        viewing.status = status
    if "result_note" in body or "resultNote" in body:
        viewing.result_note = (
            str(body.get("result_note", body.get("resultNote")) or "").strip() or None
        )
    if "sale_id" in body or "saleId" in body:
        sale_id = str(body.get("sale_id", body.get("saleId")) or "").strip()
        if sale_id:
            viewing.sale_id = sale_id
    viewing.updated_at = utcnow()
    write_audit(
        db,
        ctx.user.id,
        "update",
        "viewing",
        viewing.id,
        before={"status": before["status"], "scheduled_at": before["scheduled_at"]},
        after={
            "status": viewing.status,
            "scheduled_at": iso_or_none(viewing.scheduled_at),
        },
    )
    db.commit()
    db.refresh(viewing)
    return serialize_viewing(viewing)
