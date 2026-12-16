import math

from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import Property, PropertyImage, PropertyPriceHistory, PropertyReport, PropertyStatusHistory, utcnow
from ..responses import raise_error, success
from ..services.audit import write_audit
from ..services.properties import (
    add_status_history,
    create_property,
    is_public_property,
    property_access_resource,
    public_property_dto,
    renew_property,
    sale_status_for,
    serialize_property,
    update_property,
)
from ..services.quick_property_parser import parse_quick_property_text
from ..services.share_templates import (
    generate_share_templates,
    list_share_templates,
    public_property_url,
    review_share_template,
)
from ..services.site_config import get_hotline

router = APIRouter()


def _scope_properties(ctx: AuthContext, properties: list[Property], key: str) -> list[Property]:
    return [prop for prop in properties if ctx.can_access(property_access_resource(prop), key)]


def _matches_search(prop: Property, search: str) -> bool:
    haystack = " ".join(
        str(value or "")
        for value in (
            prop.title,
            prop.location,
            prop.property_type,
            prop.transaction_type,
            prop.legal_status,
            prop.direction,
            prop.rich_description or prop.description or "",
            prop.internal_notes or "",
            prop.status,
        )
    ).lower()
    return search in haystack


@router.get("/api/properties")
def list_properties(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.read")
    params = request.query_params
    items = (
        db.query(Property)
        .order_by(Property.created_at.desc(), Property.id.desc())
        .all()
    )
    items = _scope_properties(ctx, items, "property.read")

    cart = str(params.get("cart") or "").strip()
    cart_team_id = str(params.get("teamId") or params.get("team_id") or "").strip()
    if cart == "personal":
        items = [p for p in items if (p.owner_user_id or p.created_by_user_id) == ctx.user.id]
    elif cart == "team" or cart == "all-teams":
        team_ids = set(ctx.resolved.team_ids)
        if ctx.resolved.team_id:
            team_ids.add(ctx.resolved.team_id)
        member_ids_by_team = ctx.resolved.team_member_ids_by_team

        def owned_by_member(prop: Property, member_ids: set[str]) -> bool:
            owner = prop.owner_user_id or prop.created_by_user_id
            return bool(owner and owner in member_ids)

        if cart == "team":
            member_ids = set(member_ids_by_team.get(cart_team_id, []))
            if not cart_team_id or (cart_team_id not in team_ids and not member_ids):
                items = []
            else:
                items = [
                    p for p in items if p.team_id == cart_team_id or owned_by_member(p, member_ids)
                ]
        else:
            all_member_ids = set(ctx.resolved.team_member_ids)
            items = [
                p
                for p in items
                if (p.team_id and p.team_id in team_ids) or owned_by_member(p, all_member_ids)
            ]

    search = str(params.get("search") or "").strip().lower()
    if search:
        items = [p for p in items if _matches_search(p, search)]

    status = str(params.get("status") or "").strip()
    if status and status != "all":
        if status == "visible":
            items = [p for p in items if p.status != "hidden"]
        else:
            items = [p for p in items if p.status == status]

    prop_type = str(params.get("type") or "").strip()
    if prop_type and prop_type != "all":
        items = [p for p in items if p.property_type == prop_type]

    transaction_type = str(
        params.get("transactionType") or params.get("transaction_type") or ""
    ).strip()
    if transaction_type and transaction_type != "all":
        items = [p for p in items if (p.transaction_type or "Bán") == transaction_type]

    sort = str(params.get("sort") or "").strip()
    if sort == "price_asc":
        items.sort(key=lambda p: float(p.price or 0))
    elif sort == "price_desc":
        items.sort(key=lambda p: float(p.price or 0), reverse=True)
    elif sort == "created_at_asc":
        items.sort(key=lambda p: p.created_at or utcnow())
    elif sort in ("view_desc", "views_desc", "public_view_desc"):
        items.sort(key=lambda p: p.view_count or 0, reverse=True)
    elif sort in ("contact_desc", "contacts_desc"):
        items.sort(key=lambda p: p.contact_count or 0, reverse=True)
    elif sort in ("fresh_desc", "updated_desc"):
        items.sort(key=lambda p: p.updated_at or p.created_at or utcnow(), reverse=True)

    view = str(params.get("view") or "").strip()
    if view == "assignment":
        mapped = [
            {
                "id": p.id,
                "title": p.title,
                "company_id": p.company_id,
                "assigned_member_ids": p.assigned_member_ids or [],
            }
            for p in items
        ]
    else:
        mapped = [serialize_property(db, p) for p in items]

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


@router.get("/api/properties/project-stats")
def project_stats(
    ctx: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)
):
    ctx.require_scope("property.read")
    items = _scope_properties(ctx, db.query(Property).all(), "property.read")
    counts: dict[str, int] = {}
    visible_total = 0
    for prop in items:
        if not is_public_property(prop):
            continue
        visible_total += 1
        name = (prop.project_name or "").strip()
        if not name:
            continue
        counts[name] = counts.get(name, 0) + 1
    projects = [
        {"name": name, "count": count}
        for name, count in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0].lower()))
    ]
    return success({"visibleTotal": visible_total, "projects": projects})


@router.post("/api/properties")
def create_property_route(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.write")
    created = create_property(db, ctx, body)
    return success(created)


def _quick_parse_route(body: dict) -> dict:
    raw_text = str(
        body.get("rawText") or body.get("raw_text") or body.get("text") or body.get("content") or ""
    ).strip()
    if not raw_text:
        raise_error(400, "Vui lòng cung cấp nội dung bài đăng thô.")
    return success(parse_quick_property_text(raw_text))


@router.post("/api/admin/properties/quick-parse")
def quick_parse_admin_route(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
):
    ctx.require_scope("property.write")
    return _quick_parse_route(body)


@router.post("/api/properties/quick-parse")
def quick_parse_route(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
):
    ctx.require_scope("property.write")
    return _quick_parse_route(body)


@router.post("/api/properties/{property_id}/renew")
def renew_property_route(
    property_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.write")
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    if not ctx.can_manage(property_access_resource(prop), "property.write"):
        raise_error(403, "Bạn không có quyền cập nhật bất động sản này.")
    return success(renew_property(db, ctx, prop, body))


@router.get("/api/properties/{property_id}")
def get_property(
    property_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.read")
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    if not ctx.can_access(property_access_resource(prop), "property.read"):
        raise_error(403, "Bạn không có quyền xem bất động sản này.")
    return success(serialize_property(db, prop, include_history=True))


def _latest_rejection_reason(db: Session, prop: Property) -> str | None:
    row = (
        db.query(PropertyStatusHistory)
        .filter(
            PropertyStatusHistory.property_id == prop.id,
            PropertyStatusHistory.to_status == "rejected",
        )
        .order_by(PropertyStatusHistory.changed_at.desc(), PropertyStatusHistory.id.desc())
        .first()
    )
    return row.reason if row and row.reason else None


@router.get("/api/properties/{property_id}/preview")
def preview_property(
    property_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.read")
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    if not ctx.can_access(property_access_resource(prop), "property.read"):
        raise_error(403, "Bạn không có quyền xem trước bất động sản này.")
    return success(
        {
            "preview": public_property_dto(db, prop),
            "preview_mode": True,
            "property_id": prop.id,
            "status": prop.status,
            "sale_status": sale_status_for(prop.status),
            "is_public": is_public_property(prop),
            "has_pending_edits": prop.status == "pending",
            "rejection_reason": _latest_rejection_reason(db, prop),
            "public_url": public_property_url(db, prop),
            "hotline": get_hotline(db),
        }
    )


@router.get("/api/properties/{property_id}/share-templates")
def get_share_templates_route(
    property_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.read")
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    if not ctx.can_access(property_access_resource(prop), "property.read"):
        raise_error(403, "Bạn không có quyền xem mẫu nội dung của bất động sản này.")
    return success(list_share_templates(prop))


@router.post("/api/properties/{property_id}/share-templates/generate")
def generate_share_templates_route(
    property_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.write")
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    if not ctx.can_manage(property_access_resource(prop), "property.write"):
        raise_error(403, "Bạn không có quyền tạo mẫu nội dung cho bất động sản này.")
    return success(generate_share_templates(db, ctx, prop))


def _review_template_route(
    property_id: str, template_id: str, action: str, reason: str | None,
    ctx: AuthContext, db: Session,
):
    ctx.require_scope("property.distribute")
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    if not ctx.can_access(property_access_resource(prop), "property.distribute"):
        raise_error(403, "Bạn không có quyền duyệt mẫu nội dung này.")
    return success(review_share_template(db, ctx, prop, template_id, action, reason))


@router.post("/api/properties/{property_id}/share-templates/{template_id}/approve")
def approve_share_template_route(
    property_id: str,
    template_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return _review_template_route(property_id, template_id, "approve", None, ctx, db)


@router.post("/api/properties/{property_id}/share-templates/{template_id}/reject")
def reject_share_template_route(
    property_id: str,
    template_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return _review_template_route(
        property_id,
        template_id,
        "reject",
        str(body.get("reason") or body.get("rejection_reason") or ""),
        ctx,
        db,
    )


@router.put("/api/properties/{property_id}")
def update_property_route(
    property_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.write")
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    if not ctx.can_manage(property_access_resource(prop), "property.write"):
        raise_error(403, "Bạn không có quyền cập nhật bất động sản này.")
    updated = update_property(db, ctx, prop, body)
    return success(updated)


@router.delete("/api/properties/{property_id}")
def delete_property_route(
    property_id: str,
    request: Request,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.write")
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    if not ctx.can_manage(property_access_resource(prop), "property.write"):
        raise_error(403, "Bạn không có quyền xóa bất động sản này.")

    hard = str(request.query_params.get("hard") or "").lower() in ("1", "true") or body.get("hard") is True
    if hard:
        owner = prop.owner_user_id or prop.created_by_user_id
        is_owner = bool(owner and owner == ctx.user.id)
        is_admin = (
            ctx.resolved.role_key == "super_admin"
            or ctx.user.role == "company"
            or ctx.resolved.company_wide
        )
        if not is_owner and not is_admin:
            raise_error(403, "Chỉ người đăng tin hoặc quản trị viên có quyền xóa vĩnh viễn bất động sản.")
        db.query(PropertyImage).filter(PropertyImage.property_id == prop.id).delete()
        db.query(PropertyPriceHistory).filter(PropertyPriceHistory.property_id == prop.id).delete()
        db.query(PropertyStatusHistory).filter(PropertyStatusHistory.property_id == prop.id).delete()
        db.query(PropertyReport).filter(PropertyReport.property_id == prop.id).delete()
        write_audit(db, ctx.user.id, "delete", "property", prop.id, before={"title": prop.title})
        db.delete(prop)
        db.commit()
        return success({"id": property_id}, message="Đã xóa vĩnh viễn.")

    previous_status = prop.status
    now = utcnow()
    prop.status = "hidden"
    prop.last_updated_by = ctx.user.id
    prop.version = (prop.version or 0) + 1
    prop.updated_at = now
    add_status_history(
        db, prop.id, previous_status, "hidden", ctx.user.id, str(body.get("reason") or "Người đăng ẩn tin")
    )
    write_audit(
        db,
        ctx.user.id,
        "hide",
        "property",
        prop.id,
        before={"status": previous_status},
        after={"status": "hidden"},
    )
    db.commit()
    db.refresh(prop)
    return success(serialize_property(db, prop, include_history=True), message="Soft deleted property.")


@router.get("/api/properties/{property_id}/assignments")
def property_assignments(
    property_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.read")
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    if not ctx.can_access(property_access_resource(prop), "property.read"):
        raise_error(403, "Bạn không có quyền xem bất động sản này.")
    return success(
        {
            "id": prop.id,
            "title": prop.title,
            "company_id": prop.company_id,
            "assigned_member_ids": prop.assigned_member_ids or [],
        }
    )
