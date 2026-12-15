import re
from dataclasses import dataclass

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from .database import get_db
from .models import User
from .responses import raise_error
from .security import verify_token
from .services.auth_service import to_auth_user
from .services.rbac import ResolvedPermissions, resolve_permissions

MUST_CHANGE_ALLOWED_PATHS = {
    "/api/auth/me",
    "/api/auth/profile",
    "/api/auth/change-password",
}


def _extract_token(request: Request) -> str | None:
    header = request.headers.get("authorization") or ""
    match = re.match(r"^Bearer\s+(.+)$", header, re.IGNORECASE)
    if not match:
        return None
    return match.group(1).strip() or None


@dataclass
class AuthContext:
    user: User
    resolved: ResolvedPermissions
    auth_user: dict

    @property
    def scope_all(self) -> bool:
        return self.resolved.role_key == "super_admin"

    def permission(self, key: str) -> dict:
        return self.resolved.permissions.get(
            key,
            {
                "key": key,
                "scope": "none",
                "premiumOnly": False,
                "hasAccess": False,
                "requiresPremiumUpgrade": False,
            },
        )

    def scope_for(self, key: str) -> str:
        entry = self.permission(key)
        return entry["scope"] if entry["hasAccess"] else "none"

    def require_scope(self, key: str) -> str:
        entry = self.permission(key)
        if not entry["hasAccess"]:
            if entry.get("requiresPremiumUpgrade"):
                raise_error(403, "Tính năng này yêu cầu gói cao cấp.")
            raise_error(403, "Bạn không có quyền thực hiện thao tác này.")
        return entry["scope"]

    def _owner_id(self, resource) -> str | None:
        return _res_get(resource, "owner_user_id") or _res_get(resource, "created_by_user_id")

    def can_access(self, resource, key: str) -> bool:
        scope = self.scope_for(key)
        if scope == "all":
            return True
        if scope == "team":
            if self.resolved.company_wide:
                company_id = _res_get(resource, "company_id")
                return bool(company_id) and company_id == self.user.company_id
            team_ids = set(self.resolved.team_ids)
            if self.resolved.team_id:
                team_ids.add(self.resolved.team_id)
            team_id = _res_get(resource, "team_id")
            if team_id and team_id in team_ids:
                return True
            owner = self._owner_id(resource)
            if owner == self.user.id:
                return True
            if owner and owner in set(self.resolved.team_member_ids):
                return True
            assigned = _res_get(resource, "assigned_member_ids") or []
            return self.user.id in assigned
        if scope == "own":
            return self._owner_id(resource) == self.user.id
        return False

    def can_manage(self, resource, key: str) -> bool:
        scope = self.scope_for(key)
        if scope == "all":
            return True
        if scope == "team":
            if self.resolved.company_wide:
                company_id = _res_get(resource, "company_id")
                return bool(company_id) and company_id == self.user.company_id
            return self._owner_id(resource) == self.user.id
        if scope == "own":
            return self._owner_id(resource) == self.user.id
        return False


def _res_get(resource, field: str):
    if isinstance(resource, dict):
        return resource.get(field)
    return getattr(resource, field, None)


def _load_context(db: Session, token: str | None, *, check_version: bool = True) -> AuthContext | None:
    decoded = verify_token(token)
    if not decoded:
        return None
    user = db.query(User).filter(User.id == decoded.get("sub")).first()
    if not user or user.status != "active":
        return None
    if check_version:
        expected_version = user.token_version or 1
        token_version = decoded.get("token_version", 1)
        if token_version != expected_version:
            raise_error(401, "Phiên đăng nhập đã hết hiệu lực do thay đổi mật khẩu hoặc bảo mật.")
    resolved = resolve_permissions(db, user)
    return AuthContext(user=user, resolved=resolved, auth_user=to_auth_user(db, user))


def get_current_auth(request: Request, db: Session = Depends(get_db)) -> AuthContext:
    token = _extract_token(request)
    if not token:
        raise_error(401, "Bạn cần đăng nhập để truy cập hệ thống.")
    decoded = verify_token(token)
    if not decoded:
        raise_error(401, "Bạn cần đăng nhập để truy cập hệ thống.")
    user = db.query(User).filter(User.id == decoded.get("sub")).first()
    if not user or user.status != "active":
        raise_error(401, "Bạn cần đăng nhập để truy cập hệ thống.")
    expected_version = user.token_version or 1
    token_version = decoded.get("token_version", 1)
    if token_version != expected_version:
        raise_error(401, "Phiên đăng nhập đã hết hiệu lực do thay đổi mật khẩu hoặc bảo mật.")
    if user.must_change_password and request.url.path not in MUST_CHANGE_ALLOWED_PATHS:
        raise_error(
            403,
            "Bạn phải đổi mật khẩu trước khi tiếp tục sử dụng hệ thống.",
            code="MUST_CHANGE_PASSWORD",
        )
    resolved = resolve_permissions(db, user)
    return AuthContext(user=user, resolved=resolved, auth_user=to_auth_user(db, user))


def get_optional_auth(request: Request, db: Session = Depends(get_db)) -> AuthContext | None:
    token = _extract_token(request)
    if not token:
        return None
    try:
        return _load_context(db, token, check_version=False)
    except Exception:
        return None
