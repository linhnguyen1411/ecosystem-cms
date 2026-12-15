from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import Property, PropertyReport
from ..responses import raise_error, success
from ..services.audit import write_audit
from ..services.moderation import (
    _notify_property_moderators,
    approve_property,
    build_sale_quality,
    create_property_report,
    find_duplicate_candidates,
    mark_duplicate,
    moderation_queue,
    reject_property,
    serialize_report,
    submit_property,
    unmark_duplicate,
)
from ..services.properties import property_access_resource
from ..services.settings import (
    AGENT_TIERS,
    APPROVAL_ROLE_KEYS,
    get_app_settings,
    get_approval_policy,
    save_app_settings,
)

router = APIRouter()


def _get_property(db: Session, property_id: str) -> Property:
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    return prop


def _require_property_manage(ctx: AuthContext, prop: Property) -> None:
    if not ctx.can_manage(property_access_resource(prop), "property.write"):
        raise_error(403, "Bạn không có quyền cập nhật bất động sản này.")


def _require_distribute(ctx: AuthContext, prop: Property) -> None:
    if not ctx.can_access(property_access_resource(prop), "property.distribute"):
        raise_error(403, "Bạn không có quyền kiểm duyệt bất động sản này.")


@router.post("/api/properties/{property_id}/submit")
def submit_property_route(
    property_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.write")
    prop = _get_property(db, property_id)
    _require_property_manage(ctx, prop)
    return success(submit_property(db, ctx, prop, body))


@router.post("/api/properties/{property_id}/approve")
def approve_property_route(
    property_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    prop = _get_property(db, property_id)
    _require_distribute(ctx, prop)
    return success(approve_property(db, ctx, prop, body))


@router.post("/api/properties/{property_id}/reject")
def reject_property_route(
    property_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    prop = _get_property(db, property_id)
    _require_distribute(ctx, prop)
    return success(reject_property(db, ctx, prop, body))


@router.get("/api/moderation/queue")
def moderation_queue_route(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    params = request.query_params
    try:
        stale_days = max(1, int(str(params.get("stale_days") or params.get("staleDays") or "30")))
    except ValueError:
        stale_days = 30
    try:
        limit = max(1, min(500, int(str(params.get("limit") or "200"))))
    except ValueError:
        limit = 200
    return success(moderation_queue(db, ctx, stale_days=stale_days, limit=limit))


@router.get("/api/moderation/policy")
def moderation_policy_route(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    return success(get_approval_policy(get_app_settings(db)))


@router.put("/api/moderation/policy")
def update_moderation_policy_route(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if not ctx.scope_all:
        raise_error(403, "Chỉ Super Admin mới được sửa chính sách duyệt tin.")
    raw = body if isinstance(body, dict) else {}
    raw_roles = raw.get("require_roles", raw.get("requireRoles", []))
    raw_tiers = raw.get("exempt_tiers", raw.get("exemptTiers", []))
    if not isinstance(raw_roles, list) or not isinstance(raw_tiers, list):
        raise_error(400, "Danh sách vai trò và cấp bậc miễn duyệt phải là mảng.")
    invalid_roles = [item for item in raw_roles if item not in APPROVAL_ROLE_KEYS]
    if invalid_roles:
        raise_error(400, f"Loại tài khoản không hợp lệ: {', '.join(map(str, invalid_roles))}.")
    invalid_tiers = [item for item in raw_tiers if item not in AGENT_TIERS]
    if invalid_tiers:
        raise_error(400, f"Cấp bậc không hợp lệ: {', '.join(map(str, invalid_tiers))}.")
    policy = {
        "require_roles": [role for role in APPROVAL_ROLE_KEYS if role in raw_roles],
        "exempt_tiers": [tier for tier in AGENT_TIERS if tier in raw_tiers],
    }
    before = get_approval_policy(get_app_settings(db))
    updated = save_app_settings(db, {"approval_policy": policy}, actor_id=ctx.user.id)
    write_audit(
        db,
        ctx.user.id,
        "update_moderation_policy",
        "settings",
        "approval_policy",
        before=before,
        after=policy,
    )
    db.commit()
    return success(get_approval_policy(updated), message="Đã lưu chính sách duyệt tin.")


@router.get("/api/properties/{property_id}/duplicates")
def duplicate_candidates_route(
    property_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.read")
    prop = _get_property(db, property_id)
    if not ctx.can_access(property_access_resource(prop), "property.read"):
        raise_error(403, "Bạn không có quyền xem bất động sản này.")
    return success(find_duplicate_candidates(db, prop))


@router.post("/api/properties/{property_id}/duplicate")
def mark_duplicate_route(
    property_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    prop = _get_property(db, property_id)
    _require_distribute(ctx, prop)
    return success(mark_duplicate(db, ctx, prop, body))


@router.delete("/api/properties/{property_id}/duplicate")
def unmark_duplicate_route(
    property_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    prop = _get_property(db, property_id)
    _require_distribute(ctx, prop)
    return success(unmark_duplicate(db, ctx, prop))


@router.get("/api/reports")
def list_reports_route(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    params = request.query_params
    query = db.query(PropertyReport).order_by(PropertyReport.created_at.desc(), PropertyReport.id.desc())
    status = str(params.get("status") or "").strip().lower()
    if status and status != "all":
        query = query.filter(PropertyReport.status == status)
    rows = query.all()
    mapped = []
    for report in rows:
        prop = db.query(Property).filter(Property.id == report.property_id).first()
        if prop and not ctx.can_access(property_access_resource(prop), "property.distribute"):
            continue
        dto = serialize_report(report)
        dto["property_title"] = prop.title if prop else None
        dto["property_slug"] = prop.slug if prop else None
        mapped.append(dto)
    return success(mapped)


@router.put("/api/reports/{report_id}")
def update_report_route(
    report_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    report = db.query(PropertyReport).filter(PropertyReport.id == report_id).first()
    if not report:
        raise_error(404, "Không tìm thấy báo cáo")
    prop = db.query(Property).filter(Property.id == report.property_id).first()
    if prop:
        _require_distribute(ctx, prop)
    next_status = str(body.get("status") or "").strip().lower()
    if next_status not in ("open", "resolved", "dismissed"):
        raise_error(400, "Trạng thái báo cáo không hợp lệ.")
    previous = report.status
    report.status = next_status
    write_audit(
        db,
        ctx.user.id,
        "update_report",
        "property_report",
        report.id,
        before={"status": previous},
        after={"status": next_status},
    )
    db.commit()
    db.refresh(report)
    return success(serialize_report(report))


@router.post("/api/public/reports")
def create_public_report(body: dict = Body(default={}), db: Session = Depends(get_db)):
    reason = str(body.get("reason") or "").strip()
    if not reason:
        raise_error(400, "Vui lòng nhập lý do báo cáo tin.")
    property_id = str(body.get("property_id") or body.get("propertyId") or "").strip()
    slug = str(body.get("slug") or "").strip().lower()
    prop = None
    if property_id:
        prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop and slug:
        prop = (
            db.query(Property)
            .filter((Property.slug == slug) | (Property.id == slug))
            .first()
        )
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    report = create_property_report(db, prop, reason, reporter_user_id=body.get("reporter_user_id"))
    _notify_property_moderators(
        db,
        prop,
        "",
        type="property_reported",
        title="Có báo cáo mới về tin đăng",
        body=f"{prop.title}: {reason}",
        data={"property_id": prop.id, "report_id": report.id},
    )
    db.commit()
    db.refresh(report)
    return success(serialize_report(report))


def _get_sale_quality_target(ctx: AuthContext, user_id: str) -> None:
    if user_id == ctx.user.id:
        return
    ctx.require_scope("property.read")
    if ctx.scope_all:
        return
    if user_id in set(ctx.resolved.team_member_ids):
        return
    raise_error(403, "Bạn không có quyền xem điểm chất lượng của người dùng này.")


@router.get("/api/sales/quality")
def my_sale_quality_route(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return success(build_sale_quality(db, ctx.user.id))


@router.get("/api/sales/{user_id}/quality")
def sale_quality_route(
    user_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _get_sale_quality_target(ctx, user_id)
    return success(build_sale_quality(db, user_id))
