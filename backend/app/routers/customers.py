import math

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import CrmCustomer, CustomerInteraction
from ..responses import raise_error, success
from ..services.audit import write_audit
from ..services.customers import (
    add_interaction,
    create_customer,
    customer_access_resource,
    list_interactions,
    match_properties_for_customer,
    serialize_customer,
    update_customer,
)

router = APIRouter()


def _matches_search(customer: CrmCustomer, search: str) -> bool:
    areas = " ".join(str(x) for x in (customer.preferred_areas or []))
    types = " ".join(str(x) for x in (customer.property_types or []))
    haystack = " ".join(
        str(value or "")
        for value in (
            customer.name,
            customer.phone,
            customer.email,
            areas,
            types,
            customer.notes,
            customer.ai_summary,
        )
    ).lower()
    return search in haystack


@router.get("/api/customers")
def list_customers(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("crm")
    params = request.query_params
    rows = (
        db.query(CrmCustomer)
        .order_by(CrmCustomer.created_at.desc(), CrmCustomer.id.desc())
        .all()
    )
    items = [
        row
        for row in rows
        if ctx.can_access(customer_access_resource(row), "crm")
    ]
    search = str(params.get("search") or "").strip().lower()
    if search:
        items = [c for c in items if _matches_search(c, search)]
    status = str(params.get("status") or "").strip().lower()
    if status:
        items = [c for c in items if str(c.status or "").lower() == status]
    sort = str(params.get("sort") or "").strip()
    if sort == "score_desc":
        items.sort(key=lambda c: c.lead_score or 0, reverse=True)
    elif sort == "created_at_asc":
        items.sort(key=lambda c: c.created_at)
    elif sort in ("created_at_desc", "created_at") or sort:
        if sort != "score_desc":
            items.sort(key=lambda c: c.created_at, reverse=True)

    view = str(params.get("view") or "").strip()
    if view == "assignment":
        mapped = [
            {
                "id": c.id,
                "name": c.name,
                "company_id": c.company_id,
                "assigned_member_ids": c.assigned_member_ids or [],
            }
            for c in items
        ]
    else:
        mapped = [serialize_customer(c) for c in items]

    has_page = bool(str(params.get("page") or "").strip())
    if not has_page:
        return success(mapped)
    try:
        page = max(1, int(str(params.get("page"))))
    except ValueError:
        page = 1
    try:
        limit = min(100, max(1, int(str(params.get("limit") or "50"))))
    except ValueError:
        limit = 50
    total = len(mapped)
    total_pages = max(1, math.ceil(total / limit) if total else 1)
    safe_page = min(page, total_pages)
    start = (safe_page - 1) * limit
    return success(
        {
            "items": mapped[start : start + limit],
            "pagination": {
                "page": safe_page,
                "limit": limit,
                "total": total,
                "totalPages": total_pages,
            },
        }
    )


@router.post("/api/customers")
def create_customer_route(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("crm")
    return success(create_customer(db, ctx, body))


@router.put("/api/customers/{customer_id}")
def update_customer_route(
    customer_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("crm")
    customer = db.query(CrmCustomer).filter(CrmCustomer.id == customer_id).first()
    if not customer:
        raise_error(404, "Không tìm thấy khách hàng")
    if not ctx.can_manage(customer_access_resource(customer), "crm"):
        raise_error(403, "Bạn không có quyền cập nhật khách hàng này.")
    return success(update_customer(db, ctx, customer, body))


@router.delete("/api/customers/{customer_id}")
def delete_customer_route(
    customer_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("crm")
    customer = db.query(CrmCustomer).filter(CrmCustomer.id == customer_id).first()
    if not customer:
        raise_error(404, "Không tìm thấy khách hàng")
    if not ctx.can_manage(customer_access_resource(customer), "crm"):
        raise_error(403, "Bạn không có quyền xóa khách hàng này.")
    db.query(CustomerInteraction).filter(CustomerInteraction.customer_id == customer.id).delete()
    write_audit(db, ctx.user.id, "delete", "customer", customer.id, before={"name": customer.name})
    db.delete(customer)
    db.commit()
    return success(message="Đã xóa khách hàng thành công")


@router.get("/api/customers/{customer_id}/interactions")
def list_customer_interactions_route(
    customer_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("crm")
    customer = db.query(CrmCustomer).filter(CrmCustomer.id == customer_id).first()
    if not customer:
        raise_error(404, "Không tìm thấy khách hàng")
    if not ctx.can_access(customer_access_resource(customer), "crm"):
        raise_error(403, "Bạn không có quyền xem khách hàng này.")
    return success(list_interactions(db, customer.id))


@router.post("/api/customers/{customer_id}/interactions")
def add_customer_interaction_route(
    customer_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("crm")
    customer = db.query(CrmCustomer).filter(CrmCustomer.id == customer_id).first()
    if not customer:
        raise_error(404, "Không tìm thấy khách hàng")
    if not ctx.can_access(customer_access_resource(customer), "crm"):
        raise_error(403, "Bạn không có quyền cập nhật khách hàng này.")
    return success(add_interaction(db, ctx, customer, body))


@router.get("/api/customers/{customer_id}/matches")
def customer_matches_route(
    customer_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("crm")
    customer = db.query(CrmCustomer).filter(CrmCustomer.id == customer_id).first()
    if not customer:
        raise_error(404, "Không tìm thấy khách hàng")
    if not ctx.can_access(customer_access_resource(customer), "crm"):
        raise_error(403, "Bạn không có quyền xem khách hàng này.")
    try:
        limit = max(1, min(100, int(str(request.query_params.get("limit") or "20"))))
    except ValueError:
        limit = 20
    return success(match_properties_for_customer(db, customer, limit=limit))
