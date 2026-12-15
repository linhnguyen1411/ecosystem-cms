from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import Viewing, utcnow
from ..responses import raise_error, success
from ..services.audit import write_audit
from ..services.viewings import create_viewing, serialize_viewing, update_viewing, viewing_resource

router = APIRouter()


@router.get("/api/viewings")
def list_viewings(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("appointments.manage")
    params = request.query_params
    rows = db.query(Viewing).order_by(Viewing.scheduled_at.asc(), Viewing.id.asc()).all()
    items = [
        row
        for row in rows
        if ctx.can_access(viewing_resource(db, row), "appointments.manage")
    ]
    status = str(params.get("status") or "").strip().lower()
    if status and status != "all":
        items = [row for row in items if row.status == status]
    for field, attr in (
        ("property_id", "property_id"),
        ("propertyId", "property_id"),
        ("customer_id", "customer_id"),
        ("customerId", "customer_id"),
        ("lead_id", "lead_id"),
        ("leadId", "lead_id"),
        ("sale_id", "sale_id"),
        ("saleId", "sale_id"),
    ):
        value = str(params.get(field) or "").strip()
        if value:
            items = [row for row in items if getattr(row, attr) == value]
    if str(params.get("upcoming") or "").strip().lower() in ("1", "true", "yes"):
        now = utcnow()
        items = [row for row in items if row.status == "scheduled" and row.scheduled_at >= now]
    return success([serialize_viewing(row) for row in items])


@router.post("/api/viewings")
def create_viewing_route(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("appointments.manage")
    return success(create_viewing(db, ctx, body))


@router.put("/api/viewings/{viewing_id}")
def update_viewing_route(
    viewing_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("appointments.manage")
    viewing = db.query(Viewing).filter(Viewing.id == viewing_id).first()
    if not viewing:
        raise_error(404, "Không tìm thấy lịch xem")
    if not ctx.can_access(viewing_resource(db, viewing), "appointments.manage"):
        raise_error(403, "Bạn không có quyền cập nhật lịch xem này.")
    return success(update_viewing(db, ctx, viewing, body))


@router.delete("/api/viewings/{viewing_id}")
def delete_viewing_route(
    viewing_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("appointments.manage")
    viewing = db.query(Viewing).filter(Viewing.id == viewing_id).first()
    if not viewing:
        raise_error(404, "Không tìm thấy lịch xem")
    if not ctx.can_access(viewing_resource(db, viewing), "appointments.manage"):
        raise_error(403, "Bạn không có quyền xóa lịch xem này.")
    write_audit(
        db,
        ctx.user.id,
        "delete",
        "viewing",
        viewing.id,
        before={"property_id": viewing.property_id, "customer_id": viewing.customer_id},
    )
    db.delete(viewing)
    db.commit()
    return success(message="Đã xóa lịch xem")
