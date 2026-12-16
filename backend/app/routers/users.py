from fastapi import APIRouter, Body, Depends
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import (
    CrmCustomer,
    Entitlement,
    Lead,
    Property,
    Team,
    TeamMember,
    User,
    utcnow,
)
from ..responses import raise_error, success
from ..security import hash_password, validate_password_policy
from ..services.audit import write_audit
from ..services.auth_service import (
    public_slug_for,
    resolve_account_tier,
    resolve_account_tiers,
    to_safe_user,
)
from ..services.common import (
    generate_referral_code,
    is_valid_vn_phone,
    iso_or_none,
    new_id,
)
from ..services.rbac import serialize_entitlement

router = APIRouter()

VALID_ROLES = ("owner", "company", "member")
VALID_AGENT_TIERS = ("legendary", "diamond", "gold", "silver", "bronze", "normal")


def _body_value(body: dict, *keys):
    for key in keys:
        if key in body and body[key] is not None:
            return body[key]
    return None


def _has_any(body: dict, *keys) -> bool:
    return any(key in body for key in keys)


def _scoped_users(db: Session, ctx: AuthContext) -> list[User]:
    scope = ctx.scope_for("user.manage")
    query = db.query(User).order_by(User.created_at.asc(), User.id.asc())
    if scope == "all":
        return query.all()
    if ctx.resolved.company_wide:
        if not ctx.user.company_id:
            return [ctx.user]
        rows = query.filter(User.company_id == ctx.user.company_id).all()
        return [row for row in rows if row.role != "owner"]
    if scope == "team":
        member_ids = set(ctx.resolved.team_member_ids or [])
        if ctx.resolved.team_id:
            rows = db.query(TeamMember).filter(TeamMember.team_id == ctx.resolved.team_id).all()
            member_ids |= {row.user_id for row in rows}
        member_ids.add(ctx.user.id)
        return [row for row in query.all() if row.id in member_ids]
    return [row for row in query.all() if row.id == ctx.user.id]


def _assert_can_update_user(ctx: AuthContext, target: User, db: Session) -> None:
    is_super = ctx.resolved.role_key == "super_admin"
    if is_super:
        return
    if ctx.resolved.company_wide:
        if target.company_id != ctx.user.company_id:
            raise_error(403, "Bạn không có quyền cập nhật user này.")
        if target.id != ctx.user.id and target.role != "member":
            raise_error(403, "Company admin chỉ được cập nhật member trong company.")
        return
    if ctx.scope_for("user.manage") == "team":
        if target.role == "owner":
            raise_error(403, "Bạn không có quyền cập nhật user này.")
        if ctx.user.company_id and target.company_id and target.company_id != ctx.user.company_id:
            raise_error(403, "Bạn không có quyền cập nhật user này.")
        team_id = ctx.resolved.team_id
        if team_id:
            membership = (
                db.query(TeamMember)
                .filter(TeamMember.team_id == team_id, TeamMember.user_id == target.id)
                .first()
            )
            if not membership:
                raise_error(403, "Bạn không có quyền cập nhật user ngoài team của mình.")
        return
    raise_error(403, "Bạn không có quyền cập nhật user.")


@router.get("/api/users")
def list_users(ctx: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    ctx.require_scope("user.manage")
    users = _scoped_users(db, ctx)
    tiers = resolve_account_tiers(db, users)
    return success([to_safe_user(user, account_tier=tiers.get(user.id)) for user in users])


@router.get("/api/users/{user_id}/overview")
def user_overview(
    user_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("user.manage")
    if ctx.resolved.role_key != "super_admin":
        raise_error(403, "Chỉ Super Admin mới có quyền xem đầy đủ thông tin người dùng.")
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise_error(404, "Không tìm thấy người dùng.")

    now = utcnow()
    entitlements = (
        db.query(Entitlement)
        .filter(Entitlement.subject_type == "user", Entitlement.subject_id == target.id)
        .order_by(Entitlement.expires_at.desc())
        .all()
    )
    active = next(
        (row for row in entitlements if row.starts_at <= now and row.expires_at > now),
        None,
    )
    public_slug = public_slug_for(target)
    enabled = target.status == "active" and target.show_public_profile is not False
    public_profile = {
        "enabled": enabled,
        "slug": public_slug,
        "url": f"/moi-gioi/{public_slug}",
        "reason": (
            "inactive"
            if target.status != "active"
            else "disabled" if target.show_public_profile is False else "enabled"
        ),
    }

    properties = (
        db.query(Property)
        .filter(or_(Property.created_by_user_id == target.id, Property.owner_user_id == target.id))
        .order_by(Property.created_at.desc())
        .all()
    )
    items = [
        {
            "id": prop.id,
            "title": prop.title,
            "type": prop.property_type,
            "transaction_type": prop.transaction_type or "Bán",
            "location": prop.location,
            "price": float(prop.price or 0),
            "sale_status": prop.status or "available",
            "created_at": iso_or_none(prop.created_at),
        }
        for prop in properties[:50]
    ]
    return success(
        {
            "user": to_safe_user(target, account_tier=resolve_account_tier(db, target)),
            "publicProfile": public_profile,
            "wallet": None,
            "activeEntitlement": serialize_entitlement(active) if active else None,
            "entitlements": [serialize_entitlement(row) for row in entitlements],
            "licenseKeys": [],
            "transactions": [],
            "topUpRequests": [],
            "properties": {"total": len(properties), "items": items},
        }
    )


@router.post("/api/users")
def create_user(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("user.manage")
    is_super = ctx.resolved.role_key == "super_admin"
    if not is_super and ctx.user.role != "company":
        raise_error(403, "Chỉ quản trị viên công ty hoặc super admin mới được tạo user.")
    raw = body if isinstance(body, dict) else {}
    name = str(raw.get("name") or "").strip()
    email = str(raw.get("email") or "").strip().lower()
    password = str(raw.get("password") or "").strip()
    if not name or not email or not password:
        raise_error(400, "Tên, email và password là bắt buộc.")
    raw_phone = str(raw.get("phone") or "").strip()
    if raw_phone and not is_valid_vn_phone(raw_phone):
        raise_error(400, "Số điện thoại không hợp lệ (VD: 0947 92 43 43).")
    ok, message = validate_password_policy(password, email)
    if not ok:
        raise_error(400, message or "Mật khẩu không đạt yêu cầu bảo mật.")
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise_error(409, "Email đã tồn tại.")

    role = str(raw.get("role") or "member").strip() if is_super else "member"
    if role not in VALID_ROLES:
        raise_error(400, "Role không hợp lệ.")
    if not is_super and ctx.user.role == "company" and role != "member":
        raise_error(403, "Company admin chỉ được tạo member.")

    company_id = None
    if is_super:
        company_id = raw.get("company_id") if "company_id" in raw else raw.get("companyId")
        if company_id is not None:
            company_id = str(company_id).strip() or None
        if company_id is None and role != "owner":
            company_id = ctx.user.company_id
    else:
        company_id = ctx.user.company_id
    if role == "owner":
        company_id = None

    now = utcnow()
    user = User(
        id=new_id("usr"),
        email=email,
        role=role,
        company_id=company_id,
        version=0,
        data={},
        password_hash=hash_password(password),
        token_version=1,
        referral_code=generate_referral_code(),
        status="inactive" if raw.get("status") == "inactive" else "active",
        name=name,
        phone=str(raw.get("phone") or "").strip() or None,
        show_public_profile=False,
        must_change_password=False,
        agent_tier="legendary" if role == "owner" else "normal",
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()
    write_audit(
        db,
        ctx.user.id,
        "create_user",
        "user",
        user.id,
        after=to_safe_user(user, account_tier=resolve_account_tier(db, user)),
    )
    db.commit()
    db.refresh(user)
    return success(to_safe_user(user, account_tier=resolve_account_tier(db, user)))


@router.put("/api/users/{user_id}")
def update_user(
    user_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("user.manage")
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise_error(404, "Không tìm thấy user.")
    _assert_can_update_user(ctx, target, db)

    raw = body if isinstance(body, dict) else {}
    is_super = ctx.resolved.role_key == "super_admin"
    is_self = ctx.user.id == target.id
    before = to_safe_user(target, account_tier=resolve_account_tier(db, target))

    next_name = str(raw.get("name")).strip() if raw.get("name") is not None else target.name
    next_email = (
        str(raw.get("email")).strip().lower() if raw.get("email") is not None else target.email
    )
    if not next_name or not next_email:
        raise_error(400, "Tên và email là bắt buộc.")
    conflict = (
        db.query(User)
        .filter(User.id != target.id, func.lower(User.email) == next_email)
        .first()
    )
    if conflict:
        raise_error(409, "Email đã tồn tại.")

    next_role = target.role
    if is_super and raw.get("role") is not None:
        candidate_role = str(raw.get("role")).strip()
        if candidate_role not in VALID_ROLES:
            raise_error(400, "Role không hợp lệ.")
        next_role = candidate_role

    next_company_id = target.company_id
    if is_super and _has_any(raw, "company_id", "companyId"):
        value = _body_value(raw, "company_id", "companyId")
        next_company_id = str(value).strip() or None if value is not None else None
    if next_role == "owner":
        next_company_id = None

    next_status = target.status
    if raw.get("status") in ("inactive", "active"):
        if is_self and raw.get("status") == "inactive":
            raise_error(400, "Bạn không thể tự vô hiệu hóa tài khoản của mình.")
        if is_super or (ctx.user.role == "company" and target.role == "member"):
            next_status = raw.get("status")

    active_owner_count = (
        db.query(func.count(User.id))
        .filter(User.role == "owner", User.status == "active")
        .scalar()
        or 0
    )
    if target.role == "owner" and next_role != "owner" and active_owner_count <= 1:
        raise_error(400, "Không thể hạ quyền owner cuối cùng.")
    if target.role == "owner" and next_status == "inactive" and active_owner_count <= 1:
        raise_error(400, "Không thể vô hiệu hóa owner cuối cùng.")

    next_agent_tier = target.agent_tier or "normal"
    if is_super and _has_any(raw, "agent_tier", "agentTier"):
        tier = str(_body_value(raw, "agent_tier", "agentTier") or "").strip()
        if tier not in VALID_AGENT_TIERS:
            raise_error(400, "Bậc agent không hợp lệ.")
        if tier == "legendary" and next_role != "owner":
            raise_error(400, "Bậc Administrator chỉ dành cho chủ sở hữu.")
        next_agent_tier = tier
    if next_role == "owner":
        next_agent_tier = "legendary"
    elif next_agent_tier == "legendary":
        next_agent_tier = "normal"

    password_changed = bool(raw.get("password"))
    next_password_hash = target.password_hash
    if password_changed:
        plain = str(raw.get("password")).strip()
        ok, message = validate_password_policy(plain, next_email)
        if not ok:
            raise_error(400, message or "Mật khẩu không đạt yêu cầu bảo mật.")
        next_password_hash = hash_password(plain)

    role_changed = next_role != target.role
    status_changed = next_status != target.status
    should_bump = password_changed or role_changed or status_changed
    next_token_version = (
        (target.token_version or 1) + 1 if should_bump else (target.token_version or 1)
    )

    if raw.get("phone") is not None:
        raw_phone = str(raw.get("phone") or "").strip()
        if raw_phone and not is_valid_vn_phone(raw_phone):
            raise_error(400, "Số điện thoại không hợp lệ (VD: 0947 92 43 43).")
        target.phone = raw_phone or None
    target.name = next_name
    target.email = next_email
    target.password_hash = next_password_hash
    target.role = next_role
    target.company_id = next_company_id
    target.status = next_status
    target.agent_tier = next_agent_tier
    target.token_version = next_token_version
    target.updated_at = utcnow()
    db.add(target)
    db.flush()
    write_audit(
        db,
        ctx.user.id,
        "update_user",
        "user",
        target.id,
        before=before,
        after=to_safe_user(target, account_tier=resolve_account_tier(db, target)),
    )
    db.commit()
    db.refresh(target)
    return success(to_safe_user(target, account_tier=resolve_account_tier(db, target)))


@router.delete("/api/users/{user_id}")
def delete_user(
    user_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("user.manage")
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise_error(404, "Không tìm thấy user.")
    _assert_can_update_user(ctx, target, db)
    if target.id == ctx.user.id:
        raise_error(400, "Bạn không thể xóa tài khoản của chính mình.")
    if target.role == "owner":
        active_owner_count = (
            db.query(func.count(User.id))
            .filter(User.role == "owner", User.status == "active")
            .scalar()
            or 0
        )
        if active_owner_count <= 1:
            raise_error(400, "Không thể xóa owner cuối cùng.")
    leading_team = db.query(Team).filter(Team.lead_user_id == target.id).first()
    if leading_team:
        raise_error(400, "Người dùng đang là trưởng nhóm. Hãy chuyển quyền trưởng nhóm trước khi xóa.")
    before = to_safe_user(target, account_tier=resolve_account_tier(db, target))
    db.query(TeamMember).filter(TeamMember.user_id == target.id).delete()
    write_audit(db, ctx.user.id, "delete_user", "user", target.id, before=before)
    db.delete(target)
    db.commit()
    return success(message="Đã xóa người dùng")


@router.post("/api/member-permissions/bulk")
def member_permissions_bulk(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("team.permissions.edit")
    raw = body if isinstance(body, dict) else {}
    member_id = str(raw.get("member_id") or raw.get("memberId") or "").strip()
    collection = str(raw.get("collection") or "").strip()
    assign = raw.get("assign") is not False
    resource_ids = (
        [str(item) for item in raw.get("resource_ids")]
        if isinstance(raw.get("resource_ids"), list)
        else None
    )
    if not member_id or collection not in ("customers", "properties", "posts", "leads"):
        raise_error(400, "Thiếu member_id hoặc collection không hợp lệ.")

    is_super = ctx.resolved.role_key == "super_admin"
    is_company_admin = ctx.user.role == "company" and ctx.resolved.company_wide
    lead_team_id = (
        ctx.resolved.team_id
        if ctx.resolved.role_key == "team_lead" and not ctx.resolved.company_wide
        else None
    )
    if not is_super and not is_company_admin and not lead_team_id:
        raise_error(403, "Chỉ admin hoặc trưởng team mới được cấp quyền tài nguyên.")

    if lead_team_id and not is_super and not is_company_admin:
        approved = (
            db.query(TeamMember)
            .filter(
                TeamMember.team_id == lead_team_id,
                TeamMember.user_id == member_id,
                TeamMember.status == "approved",
            )
            .first()
        )
        if not approved:
            raise_error(403, "Người được cấp quyền phải là thành viên đã duyệt của team bạn.")

    if collection == "leads":
        query = db.query(Lead)
        if resource_ids:
            query = query.filter(Lead.id.in_(resource_ids))
        rows = query.order_by(Lead.created_at.desc()).limit(500).all()
        updated = 0
        for row in rows:
            current = list(row.assigned_member_ids or [])
            has = member_id in current
            if assign == has:
                continue
            row.assigned_member_ids = (
                list(dict.fromkeys(current + [member_id]))
                if assign
                else [item for item in current if item != member_id]
            )
            row.updated_at = utcnow()
            db.add(row)
            updated += 1
        db.commit()
        return success(
            {
                "updated": updated,
                "collection": collection,
                "member_id": member_id,
                "assign": assign,
                "items": [
                    {
                        "id": row.id,
                        "name": row.name,
                        "assigned_member_ids": row.assigned_member_ids or [],
                    }
                    for row in rows
                ],
            }
        )

    if collection == "posts":
        return success(
            {
                "updated": 0,
                "collection": collection,
                "member_id": member_id,
                "assign": assign,
                "items": [],
            }
        )

    model = CrmCustomer if collection == "customers" else Property
    rows = db.query(model).all()
    team_member_ids = set(ctx.resolved.team_member_ids or [])

    def in_lead_scope(item) -> bool:
        if not lead_team_id:
            return True
        if getattr(item, "team_id", None):
            return item.team_id == lead_team_id
        owner = getattr(item, "owner_user_id", None) or getattr(item, "created_by_user_id", None)
        return bool(owner and owner in team_member_ids)

    def in_scope(item) -> bool:
        if is_super:
            return True
        if lead_team_id:
            return in_lead_scope(item)
        if is_company_admin:
            return getattr(item, "company_id", None) == ctx.user.company_id
        owner = getattr(item, "owner_user_id", None) or getattr(item, "created_by_user_id", None)
        return owner == ctx.user.id

    updated = 0
    for item in rows:
        if resource_ids and item.id not in resource_ids:
            continue
        if not is_super and not lead_team_id and getattr(item, "company_id", None) != ctx.user.company_id:
            continue
        if not in_lead_scope(item):
            continue
        current = list(item.assigned_member_ids or [])
        has = member_id in current
        if assign == has:
            continue
        item.assigned_member_ids = (
            list(dict.fromkeys(current + [member_id]))
            if assign
            else [value for value in current if value != member_id]
        )
        if not getattr(item, "company_id", None) and ctx.user.company_id:
            item.company_id = ctx.user.company_id
        db.add(item)
        updated += 1
    db.commit()

    items = []
    for item in rows:
        if not in_scope(item):
            continue
        payload = {
            "id": item.id,
            "company_id": item.company_id,
            "team_id": item.team_id,
            "owner_user_id": item.owner_user_id,
            "created_by_user_id": item.created_by_user_id,
            "assigned_member_ids": item.assigned_member_ids or [],
        }
        if collection == "properties":
            payload["title"] = item.title
        else:
            payload["name"] = item.name
        items.append(payload)
    return success(
        {
            "updated": updated,
            "collection": collection,
            "member_id": member_id,
            "assign": assign,
            "items": items,
        }
    )
