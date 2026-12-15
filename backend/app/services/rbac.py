from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ..models import (
    Entitlement,
    RolePermission,
    Team,
    TeamMember,
    TeamPermissionOverride,
    User,
    utcnow,
)
from .common import iso_or_none

ROLES = ("super_admin", "team_lead", "member", "pending_member", "independent")
SCOPE_HIERARCHY = {"all": 3, "team": 2, "own": 1, "none": 0}

PREMIUM_KEYS = {
    "website_chat",
    "crm",
    "investor_leads",
    "fb_inbox",
    "agent.sources",
    "agent.runtime",
    "agent.reports",
    "agent.notifications",
    "lead.intel",
}


def _rule(permission: str, scopes: dict[str, str], premium: bool = False) -> list[dict]:
    rows = []
    for role in ROLES:
        scope = scopes.get(role, "none")
        rows.append(
            {
                "role_key": role,
                "permission_key": permission,
                "scope": scope,
                "premium_only": bool(premium and role != "super_admin" and scope != "none"),
            }
        )
    return rows


def _default_matrix() -> list[dict]:
    rows: list[dict] = []
    rows += _rule("dashboard", {"super_admin": "all", "team_lead": "team", "member": "own", "independent": "own"})
    rows += _rule(
        "property.read",
        {"super_admin": "all", "team_lead": "team", "member": "team", "pending_member": "own", "independent": "own"},
    )
    rows += _rule(
        "property.write",
        {"super_admin": "all", "team_lead": "team", "member": "own", "pending_member": "own", "independent": "own"},
    )
    rows += _rule("property.distribute", {"super_admin": "all", "team_lead": "team"})
    rows += _rule(
        "chatbot.use",
        {"super_admin": "all", "team_lead": "team", "member": "own", "independent": "own"},
    )
    rows += _rule(
        "shortlink.manage",
        {"super_admin": "all", "team_lead": "team", "member": "own", "independent": "own"},
    )
    rows += _rule(
        "profile.edit",
        {
            "super_admin": "own",
            "team_lead": "own",
            "member": "own",
            "pending_member": "own",
            "independent": "own",
        },
    )
    rows += _rule(
        "tool.download",
        {"super_admin": "own", "team_lead": "own", "member": "own", "independent": "own"},
    )
    rows += _rule("team.members.manage", {"super_admin": "all", "team_lead": "team"})
    rows += _rule("team.permissions.edit", {"super_admin": "all", "team_lead": "team"})
    rows += _rule("rbac.matrix", {"super_admin": "all"})
    rows += _rule("entitlement", {"super_admin": "all"})
    rows += _rule("license.manage", {"super_admin": "all"})
    rows += _rule(
        "website_chat",
        {"super_admin": "all", "team_lead": "team", "member": "team"},
        premium=True,
    )
    rows += _rule(
        "crm",
        {"super_admin": "all", "team_lead": "team", "member": "team", "independent": "own"},
        premium=True,
    )
    rows += _rule(
        "investor_leads",
        {"super_admin": "all", "team_lead": "team", "member": "team", "independent": "own"},
        premium=True,
    )
    rows += _rule(
        "fb_inbox",
        {"super_admin": "all", "team_lead": "team", "member": "team", "independent": "own"},
        premium=True,
    )
    for key in (
        "agent.sources",
        "agent.runtime",
        "agent.reports",
        "agent.notifications",
        "lead.intel",
    ):
        rows += _rule(
            key,
            {"super_admin": "all", "team_lead": "team", "member": "team", "independent": "own"},
            premium=True,
        )
    rows += _rule("user.manage", {"super_admin": "all", "team_lead": "team"})
    rows += _rule("settings.system", {"super_admin": "all"})
    rows += _rule("integrations.system", {"super_admin": "all"})
    rows += _rule("seo_blog.admin", {"super_admin": "all"})
    rows += _rule("projects.admin", {"super_admin": "all"})
    rows += _rule("ai_content.admin", {"super_admin": "all"})
    rows += _rule("automation.admin", {"super_admin": "all"})
    rows += _rule(
        "appointments.manage",
        {
            "super_admin": "all",
            "team_lead": "team",
            "member": "own",
            "independent": "own",
        },
    )
    rows += _rule("platform.admin", {"super_admin": "all"})
    return rows


DEFAULT_ROLE_PERMISSIONS_MATRIX = _default_matrix()
DISTINCT_PERMISSION_KEYS = list(dict.fromkeys(row["permission_key"] for row in DEFAULT_ROLE_PERMISSIONS_MATRIX))


def narrow_scope(base: str, override: str | None) -> str:
    if not override or override not in SCOPE_HIERARCHY:
        return base
    return override if SCOPE_HIERARCHY[override] < SCOPE_HIERARCHY[base] else base


def matches_feature(active_features: set[str], perm_key: str) -> bool:
    if "*" in active_features or perm_key in active_features:
        return True
    if perm_key.startswith("agent.") and "agent.*" in active_features:
        return True
    if perm_key == "tool.download" and ({"tool.exe", "tool.*"} & active_features):
        return True
    if perm_key == "investor_leads" and ({"leads", "leads.*"} & active_features):
        return True
    return False


def serialize_entitlement(row: Entitlement) -> dict:
    return {
        "id": row.id,
        "subjectType": row.subject_type,
        "subjectId": row.subject_id,
        "plan": row.plan,
        "features": list(row.features) if isinstance(row.features, list) else [],
        "startsAt": iso_or_none(row.starts_at),
        "expiresAt": iso_or_none(row.expires_at),
        "source": row.source,
        "grantedBy": row.granted_by,
    }


@dataclass
class ResolvedPermissions:
    role_key: str
    team_id: str | None = None
    team_ids: list[str] = field(default_factory=list)
    team_member_ids: list[str] = field(default_factory=list)
    team_member_ids_by_team: dict[str, list[str]] = field(default_factory=dict)
    is_platform_root_team: bool = False
    is_team_lead: bool = False
    company_wide: bool = False
    status: str = "active"
    permissions: dict[str, dict] = field(default_factory=dict)
    active_entitlement_features: set[str] = field(default_factory=set)


def _active_entitlement_features(db: Session, subject_type: str, subject_id: str) -> set[str]:
    now = utcnow()
    rows = (
        db.query(Entitlement)
        .filter(
            Entitlement.subject_type == subject_type,
            Entitlement.subject_id == subject_id,
            Entitlement.starts_at <= now,
            Entitlement.expires_at >= now,
        )
        .all()
    )
    features: set[str] = set()
    for row in rows:
        for feature in row.features or []:
            features.add(str(feature))
    return features


def resolve_permissions(db: Session, user: User) -> ResolvedPermissions:
    role_key = "independent"
    team_id: str | None = None
    is_platform_root_team = False
    is_team_lead = False
    status = "active"

    if user.role in ("owner", "super_admin"):
        role_key = "super_admin"
        is_platform_root_team = True
        led_team = db.query(Team).filter(Team.lead_user_id == user.id).first()
        if led_team:
            team_id = led_team.id
        else:
            root_team = db.query(Team).filter(Team.is_platform_root.is_(True)).first()
            if root_team:
                team_id = root_team.id
    else:
        led_team = db.query(Team).filter(Team.lead_user_id == user.id).first()
        if led_team:
            role_key = "team_lead"
            team_id = led_team.id
            is_platform_root_team = bool(led_team.is_platform_root)
            is_team_lead = True
            status = "active"
        else:
            memberships = db.query(TeamMember).filter(TeamMember.user_id == user.id).all()
            membership = next((m for m in memberships if m.status == "approved"), None) or (
                memberships[0] if memberships else None
            )
            if membership:
                team_id = membership.team_id
                parent = db.query(Team).filter(Team.id == membership.team_id).first()
                is_platform_root_team = bool(parent and parent.is_platform_root)
                if membership.status == "approved":
                    role_key = "member"
                    status = "active"
                elif membership.status == "suspended":
                    role_key = "pending_member"
                    status = "suspended"
                else:
                    role_key = "pending_member"
                    status = "pending"
            elif user.role == "company":
                role_key = "team_lead"
                is_team_lead = True
                status = "active"
            else:
                role_key = "independent"
                status = "active"

    active_features: set[str] = set()
    if role_key == "super_admin":
        active_features.add("*")
    else:
        active_features |= _active_entitlement_features(db, "user", user.id)
        if team_id and (role_key == "team_lead" or (role_key == "member" and status == "active")):
            active_features |= _active_entitlement_features(db, "team", team_id)

    db_rules = db.query(RolePermission).all()
    if db_rules:
        rules = [
            {
                "role_key": row.role_key,
                "permission_key": row.permission_key,
                "scope": row.scope,
                "premium_only": bool(row.premium_only),
            }
            for row in db_rules
        ]
    else:
        rules = DEFAULT_ROLE_PERMISSIONS_MATRIX
    role_rules = [r for r in rules if r["role_key"] == role_key]
    rule_map = {
        r["permission_key"]: {"scope": r["scope"], "premium_only": bool(r["premium_only"])}
        for r in role_rules
    }

    overrides: dict[str, str] = {}
    if team_id and role_key != "super_admin":
        for row in db.query(TeamPermissionOverride).filter(TeamPermissionOverride.team_id == team_id).all():
            overrides[row.permission_key] = row.scope

    permissions: dict[str, dict] = {}
    for key in DISTINCT_PERMISSION_KEYS:
        base = rule_map.get(key) or {"scope": "none", "premium_only": False}
        effective_scope = narrow_scope(base["scope"], overrides.get(key))
        premium_only = bool(base["premium_only"])
        has_access = False
        requires_premium = False
        if effective_scope == "none":
            has_access = False
        elif premium_only:
            if role_key == "super_admin" or matches_feature(active_features, key):
                has_access = True
            else:
                has_access = False
                requires_premium = True
        else:
            has_access = True
        permissions[key] = {
            "key": key,
            "scope": effective_scope,
            "premiumOnly": premium_only,
            "hasAccess": has_access,
            "requiresPremiumUpgrade": requires_premium,
        }

    approved_memberships = (
        db.query(TeamMember)
        .filter(TeamMember.user_id == user.id, TeamMember.status == "approved")
        .all()
    )
    team_ids = list(dict.fromkeys([m.team_id for m in approved_memberships] + ([team_id] if team_id else [])))

    team_member_ids_by_team: dict[str, list[str]] = {}
    team_member_id_set: set[str] = {user.id}
    if role_key != "super_admin":
        for tid in team_ids:
            member_ids: set[str] = {
                row.user_id
                for row in db.query(TeamMember)
                .filter(TeamMember.team_id == tid, TeamMember.status == "approved")
                .all()
            }
            team = db.query(Team).filter(Team.id == tid).first()
            if team and team.lead_user_id:
                member_ids.add(team.lead_user_id)
            member_ids.add(user.id)
            team_member_ids_by_team[tid] = sorted(member_ids)
            team_member_id_set |= member_ids

    return ResolvedPermissions(
        role_key=role_key,
        team_id=team_id,
        team_ids=team_ids,
        team_member_ids=sorted(team_member_id_set),
        team_member_ids_by_team=team_member_ids_by_team,
        is_platform_root_team=is_platform_root_team,
        is_team_lead=is_team_lead,
        company_wide=(user.role == "company"),
        status=status,
        permissions=permissions,
        active_entitlement_features=active_features,
    )
