from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import Entitlement, RolePermission, User, utcnow
from ..responses import raise_error, success
from ..services.common import new_id, parse_iso_datetime
from ..services.rbac import (
    DEFAULT_ROLE_PERMISSIONS_MATRIX,
    serialize_entitlement,
)

router = APIRouter()

LICENSE_PLAN_FEATURES = {
    "pro": [
        "tool.exe",
        "agent.sources",
        "agent.runtime",
        "agent.reports",
        "agent.notifications",
        "lead.intel",
        "crm",
        "investor_leads",
    ],
    "enterprise": [
        "tool.exe",
        "agent.*",
        "lead.intel",
        "crm",
        "investor_leads",
        "fb_inbox",
        "automation.*",
        "team.manage",
    ],
}


@router.get("/api/rbac/matrix")
def get_rbac_matrix(
    ctx: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)
):
    ctx.require_scope("rbac.matrix")
    rows = (
        db.query(RolePermission)
        .order_by(RolePermission.role_key.asc(), RolePermission.permission_key.asc())
        .all()
    )
    if rows:
        return success(
            [
                {
                    "roleKey": row.role_key,
                    "permissionKey": row.permission_key,
                    "scope": row.scope,
                    "premiumOnly": bool(row.premium_only),
                }
                for row in rows
            ]
        )
    return success(
        [
            {
                "roleKey": row["role_key"],
                "permissionKey": row["permission_key"],
                "scope": row["scope"],
                "premiumOnly": bool(row["premium_only"]),
            }
            for row in DEFAULT_ROLE_PERMISSIONS_MATRIX
        ]
    )


@router.put("/api/rbac/matrix")
def update_rbac_matrix(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("rbac.matrix")
    raw = body if isinstance(body, dict) else {}
    role_key = raw.get("roleKey")
    permission_key = raw.get("permissionKey")
    scope = raw.get("scope")
    premium_only = bool(raw.get("premiumOnly"))
    if not role_key or not permission_key or not scope:
        raise_error(400, "Thiếu thông tin roleKey, permissionKey hoặc scope.")
    if not db.query(RolePermission).first():
        for entry in DEFAULT_ROLE_PERMISSIONS_MATRIX:
            db.add(
                RolePermission(
                    role_key=entry["role_key"],
                    permission_key=entry["permission_key"],
                    scope=entry["scope"],
                    premium_only=bool(entry["premium_only"]),
                )
            )
        db.flush()
    row = (
        db.query(RolePermission)
        .filter(
            RolePermission.role_key == str(role_key),
            RolePermission.permission_key == str(permission_key),
        )
        .first()
    )
    if row:
        row.scope = str(scope)
        row.premium_only = premium_only
    else:
        row = RolePermission(
            role_key=str(role_key),
            permission_key=str(permission_key),
            scope=str(scope),
            premium_only=premium_only,
        )
    db.add(row)
    db.commit()
    return success(message="Cập nhật phân quyền ma trận thành công.")


@router.get("/api/entitlements")
def list_entitlements(
    ctx: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)
):
    ctx.require_scope("entitlement")
    rows = db.query(Entitlement).order_by(Entitlement.expires_at.desc()).all()
    return success([serialize_entitlement(row) for row in rows])


@router.post("/api/entitlements")
def create_entitlement(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("entitlement")
    raw = body if isinstance(body, dict) else {}
    subject_type = raw.get("subjectType")
    subject_id = raw.get("subjectId")
    plan = raw.get("plan")
    features = raw.get("features")
    expires_raw = raw.get("expiresAt")
    if (
        not subject_type
        or not subject_id
        or not plan
        or not isinstance(features, list)
        or not expires_raw
    ):
        raise_error(
            400,
            "Dữ liệu gói dịch vụ không đầy đủ (subjectType, subjectId, plan, features, expiresAt).",
        )
    expires_at = parse_iso_datetime(expires_raw)
    if expires_at is None:
        raise_error(
            400,
            "Dữ liệu gói dịch vụ không đầy đủ (subjectType, subjectId, plan, features, expiresAt).",
        )
    starts_at = parse_iso_datetime(raw.get("startsAt")) or utcnow()
    row = Entitlement(
        id=new_id("ent"),
        subject_type="team" if subject_type == "team" else "user",
        subject_id=str(subject_id),
        plan=str(plan),
        features=[str(item) for item in features],
        starts_at=starts_at,
        expires_at=expires_at,
        source="super_admin",
        granted_by=ctx.user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return success(serialize_entitlement(row), message="Cấp gói tính năng thành công.")


@router.post("/api/entitlements/grant-plan")
def grant_entitlement_plan(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("entitlement")
    raw = body if isinstance(body, dict) else {}
    subject_id = raw.get("subjectId")
    plan_key = str(raw.get("plan") or "")
    if not subject_id or plan_key not in LICENSE_PLAN_FEATURES:
        raise_error(400, "Gói dịch vụ không hợp lệ.")
    now = utcnow()
    expires_at = parse_iso_datetime(raw.get("expiresAt"))
    if expires_at is None or expires_at <= now:
        raise_error(400, "Ngày kết thúc gói phải ở tương lai.")
    target = db.query(User).filter(User.id == str(subject_id)).first()
    if not target:
        raise_error(404, "Không tìm thấy user cần cấp gói.")
    (
        db.query(Entitlement)
        .filter(
            Entitlement.subject_type == "user",
            Entitlement.subject_id == target.id,
            Entitlement.expires_at >= now,
        )
        .delete(synchronize_session=False)
    )
    row = Entitlement(
        id=new_id("ent"),
        subject_type="user",
        subject_id=target.id,
        plan=plan_key,
        features=list(LICENSE_PLAN_FEATURES[plan_key]),
        starts_at=now,
        expires_at=expires_at,
        source="super_admin",
        granted_by=ctx.user.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return success(
        {"entitlement": serialize_entitlement(row), "licenseKeyCreated": False},
        message="Cấp gói dịch vụ thành công.",
    )


@router.delete("/api/entitlements/{entitlement_id}")
def delete_entitlement(
    entitlement_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("entitlement")
    row = db.query(Entitlement).filter(Entitlement.id == entitlement_id).first()
    if not row:
        raise_error(404, "Không tìm thấy gói hoặc thu hồi thất bại.")
    db.delete(row)
    db.commit()
    return success(message="Thu hồi gói tính năng thành công.")
