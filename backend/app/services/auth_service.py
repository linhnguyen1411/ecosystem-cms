from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Company, Entitlement, User, utcnow
from .common import iso_or_none, slugify_agent_profile
from .rbac import ResolvedPermissions, resolve_permissions

PAID_ACCOUNT_PLANS = ("pro", "enterprise", "platform_root")
ADMIN_ROLES = ("owner", "super_admin", "company")


def resolve_agent_tier(user: User) -> str:
    if user.role == "owner":
        return "legendary"
    tier = user.agent_tier or "normal"
    return "normal" if tier == "legendary" else tier


def _base_account_tier(user: User) -> str:
    return "admin" if user.role in ADMIN_ROLES else "normal"


def resolve_account_tier(db: Session, user: User) -> str:
    if user.role in ADMIN_ROLES:
        return "admin"
    now = utcnow()
    active_plan = (
        db.query(Entitlement.id)
        .filter(
            Entitlement.subject_type == "user",
            Entitlement.subject_id == user.id,
            Entitlement.starts_at <= now,
            Entitlement.expires_at > now,
            func.lower(Entitlement.plan).in_(PAID_ACCOUNT_PLANS),
        )
        .first()
    )
    return "vip" if active_plan else "normal"


def resolve_account_tiers(db: Session, users: list[User]) -> dict[str, str]:
    tiers = {user.id: _base_account_tier(user) for user in users}
    member_ids = [user.id for user in users if tiers[user.id] != "admin"]
    if not member_ids:
        return tiers
    now = utcnow()
    rows = (
        db.query(Entitlement.subject_id)
        .filter(
            Entitlement.subject_type == "user",
            Entitlement.subject_id.in_(member_ids),
            Entitlement.starts_at <= now,
            Entitlement.expires_at > now,
            func.lower(Entitlement.plan).in_(PAID_ACCOUNT_PLANS),
        )
        .distinct()
        .all()
    )
    for (subject_id,) in rows:
        tiers[subject_id] = "vip"
    return tiers


def public_slug_for(user: User) -> str:
    if user.public_slug:
        return user.public_slug
    suffix = (user.id or "")[-4:]
    return f"{slugify_agent_profile(user.name or 'agent')}-{suffix}"


def referral_code_for(user: User) -> str:
    if user.referral_code:
        return user.referral_code
    raw = "".join(ch for ch in (user.id or "USER") if ch.isalnum())[-6:].upper()
    return f"REF-{raw}"


def to_auth_user(db: Session, user: User) -> dict:
    company = None
    if user.company_id:
        company = db.query(Company).filter(Company.id == user.company_id).first()
    company_name = None
    if company and isinstance(company.data, dict):
        company_name = company.data.get("name")
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "token_version": user.token_version or 1,
        "company_id": user.company_id,
        "company_name": company_name,
        "phone": user.phone,
        "phone_verified": bool(user.phone_verified_at),
        "phone_verified_at": iso_or_none(user.phone_verified_at),
        "avatar_url": user.avatar_url,
        "bio": user.bio,
        "agent_tier": resolve_agent_tier(user),
        "account_tier": resolve_account_tier(db, user),
        "public_slug": public_slug_for(user),
        "show_public_profile": user.show_public_profile is not False,
        "must_change_password": bool(user.must_change_password),
        "referral_code": referral_code_for(user),
        "referred_by": user.referred_by,
    }


def to_safe_user(user: User, *, account_tier: str | None = None) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "company_id": user.company_id,
        "phone": user.phone or "",
        "avatar_url": user.avatar_url or "",
        "bio": user.bio or "",
        "agent_tier": resolve_agent_tier(user),
        "account_tier": account_tier or _base_account_tier(user),
        "public_slug": user.public_slug,
        "show_public_profile": user.show_public_profile is not False,
        "status": user.status or "active",
        "referral_code": user.referral_code,
        "created_at": iso_or_none(user.created_at),
        "updated_at": iso_or_none(user.updated_at),
        "must_change_password": bool(user.must_change_password),
        "token_version": user.token_version or 1,
    }


def hydrate_auth_user(db: Session, user: User, resolved: ResolvedPermissions | None = None) -> dict:
    resolved = resolved or resolve_permissions(db, user)
    auth_user = to_auth_user(db, user)
    auth_user.update(
        {
            "roleKey": resolved.role_key,
            "teamId": resolved.team_id,
            "isPlatformRootTeam": resolved.is_platform_root_team,
            "isTeamLead": resolved.is_team_lead,
            "permissions": resolved.permissions,
            "entitlements": sorted(resolved.active_entitlement_features),
        }
    )
    return auth_user
