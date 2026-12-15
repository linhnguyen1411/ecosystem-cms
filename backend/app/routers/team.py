from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import (
    RolePermission,
    Team,
    TeamMember,
    TeamPermissionOverride,
    User,
)
from ..responses import raise_error, success
from ..services.common import iso_or_none
from ..services.rbac import DEFAULT_ROLE_PERMISSIONS_MATRIX, narrow_scope
from ..services.team import ensure_owned_team, unique_team_referral_code

router = APIRouter()


@router.get("/api/team/directory")
def team_directory(ctx: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    user = ctx.user
    led_team = db.query(Team).filter(Team.lead_user_id == user.id).first()
    memberships = db.query(TeamMember).filter(TeamMember.user_id == user.id).all()
    user_map = {row.id: row for row in db.query(User).all()}

    team_ids = list(
        dict.fromkeys(
            [m.team_id for m in memberships] + ([led_team.id] if led_team else [])
        )
    )
    teams = []
    for team_id in team_ids:
        team = db.query(Team).filter(Team.id == team_id).first()
        members = db.query(TeamMember).filter(TeamMember.team_id == team_id).all()
        lead = user_map.get(team.lead_user_id) if team else None
        membership = next((m for m in memberships if m.team_id == team_id), None)
        is_lead_team = bool(led_team and led_team.id == team_id)
        status = "approved" if is_lead_team else (membership.status if membership else "pending")
        is_root = bool(team.is_platform_root) if team else False
        lead_name = (
            lead.name
            if lead and lead.name
            else ("Platform Root Team" if is_root else "Trưởng nhóm")
        )
        team_payload = {
            "id": team_id,
            "referralCode": team.referral_code if team else "",
            "isPlatformRoot": is_root,
            "leadUserId": team.lead_user_id if team else "",
            "leadName": lead_name,
            "role": "lead" if is_lead_team else "member",
            "status": status,
            "members": [],
        }
        for member in members:
            member_user = user_map.get(member.user_id)
            team_payload["members"].append(
                {
                    "userId": member.user_id,
                    "name": (member_user.name if member_user and member_user.name else "Thành viên"),
                    "avatarUrl": (member_user.avatar_url or "") if member_user else "",
                    "status": member.status,
                }
            )
        teams.append(team_payload)
    return success([item for item in teams if item["referralCode"]])


@router.post("/api/team/ensure-own")
def team_ensure_own(ctx: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    team = ensure_owned_team(db, ctx.user)
    db.commit()
    db.refresh(team)
    members = db.query(TeamMember).filter(TeamMember.team_id == team.id).all()
    return success(
        {
            "id": team.id,
            "referralCode": team.referral_code,
            "pendingCount": sum(1 for m in members if m.status == "pending"),
            "memberCount": sum(1 for m in members if m.status == "approved"),
        }
    )


@router.post("/api/team/leave")
def team_leave(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    raw = body if isinstance(body, dict) else {}
    team_id = str(raw.get("teamId") or raw.get("team_id") or "").strip()
    if not team_id:
        raise_error(400, "Thiếu teamId.")
    led_team = db.query(Team).filter(Team.lead_user_id == ctx.user.id).first()
    if led_team and led_team.id == team_id:
        raise_error(400, "Bạn là chủ team này, không thể tự rời. Hãy chuyển quyền hoặc xoá team trước.")
    membership = (
        db.query(TeamMember)
        .filter(TeamMember.team_id == team_id, TeamMember.user_id == ctx.user.id)
        .first()
    )
    if not membership:
        raise_error(404, "Bạn không thuộc team này.")
    db.delete(membership)
    db.commit()
    return success(message="Đã rời team.")


@router.get("/api/team/members")
def team_members(
    teamId: str | None = Query(default=None),
    view: str | None = Query(default=None),
    include_all: str | None = Query(default=None, alias="all"),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("team.members.manage")
    is_super = ctx.resolved.role_key == "super_admin"
    requested = str(teamId or "").strip()
    if is_super:
        team_id = requested or ctx.resolved.team_id
    else:
        team_id = ctx.resolved.team_id
    if not team_id:
        led = db.query(Team).filter(Team.lead_user_id == ctx.user.id).first()
        if led:
            team_id = led.id
        elif is_super:
            root = db.query(Team).filter(Team.is_platform_root.is_(True)).first()
            if root:
                team_id = root.id

    view_all = is_super and (include_all == "true" or view == "all")
    if view_all:
        members = db.query(TeamMember).order_by(TeamMember.joined_at.desc()).all()
    else:
        if not team_id:
            return success([])
        members = (
            db.query(TeamMember)
            .filter(TeamMember.team_id == team_id)
            .order_by(TeamMember.joined_at.desc())
            .all()
        )

    user_map = {row.id: row for row in db.query(User).all()}
    teams_map = {row.id: row for row in db.query(Team).all()}
    enriched = []
    for member in members:
        user = user_map.get(member.user_id)
        team = teams_map.get(member.team_id)
        lead = user_map.get(team.lead_user_id) if team else None
        enriched.append(
            {
                "userId": member.user_id,
                "teamId": member.team_id,
                "teamReferralCode": team.referral_code if team else "",
                "leadName": (
                    lead.name
                    if lead and lead.name
                    else ("Platform Root Team" if team and team.is_platform_root else "Trưởng nhóm")
                ),
                "name": user.name if user and user.name else "Thành viên",
                "email": user.email if user else "",
                "phone": (user.phone or "") if user else "",
                "avatarUrl": (user.avatar_url or "") if user else "",
                "status": member.status,
                "joinedAt": iso_or_none(member.joined_at),
                "approvedBy": member.approved_by,
            }
        )
    return success(enriched)


@router.patch("/api/team/members/{user_id}")
def update_team_member(
    user_id: str,
    body: dict = Body(default={}),
    teamId: str | None = Query(default=None),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("team.members.manage")
    raw = body if isinstance(body, dict) else {}
    status = raw.get("status")
    if status not in ("approved", "suspended", "pending"):
        raise_error(
            400,
            'Trạng thái không hợp lệ. Chỉ chấp nhận "approved", "suspended" hoặc "pending".',
        )
    is_super = ctx.resolved.role_key == "super_admin"
    requested = str(raw.get("teamId") or raw.get("team_id") or teamId or "").strip()
    team_id = requested or ctx.resolved.team_id
    if not team_id:
        led = db.query(Team).filter(Team.lead_user_id == ctx.user.id).first()
        if led:
            team_id = led.id
    if not is_super:
        led = db.query(Team).filter(Team.lead_user_id == ctx.user.id).first()
        if not led or led.id != team_id:
            raise_error(403, "Bạn không phải chủ team này.")

    membership = (
        db.query(TeamMember)
        .filter(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
        .first()
    )
    if not membership:
        raise_error(404, "Thành viên không thuộc team của bạn hoặc không tồn tại.")

    membership.status = status
    membership.approved_by = ctx.user.id
    db.add(membership)
    db.commit()
    db.refresh(membership)
    message = (
        "Đã duyệt thành viên vào team."
        if status == "approved"
        else "Đã chuyển về chờ duyệt." if status == "pending" else "Đã tạm đình chỉ thành viên."
    )
    return success(
        {
            "teamId": membership.team_id,
            "userId": membership.user_id,
            "status": membership.status,
            "approvedBy": membership.approved_by,
            "joinedAt": iso_or_none(membership.joined_at),
        },
        message=message,
    )


@router.delete("/api/team/members/{user_id}")
def delete_team_member(
    user_id: str,
    body: dict = Body(default={}),
    teamId: str | None = Query(default=None),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("team.members.manage")
    raw = body if isinstance(body, dict) else {}
    is_super = ctx.resolved.role_key == "super_admin"
    requested = str(raw.get("teamId") or raw.get("team_id") or teamId or "").strip()
    team_id = requested or ctx.resolved.team_id
    if not is_super:
        led = db.query(Team).filter(Team.lead_user_id == ctx.user.id).first()
        if not led:
            raise_error(403, "Bạn không phải chủ team này.")
        team_id = led.id
    if not team_id:
        raise_error(400, "Thiếu teamId.")
    if user_id == ctx.user.id:
        raise_error(400, "Không thể tự xoá chính mình khỏi team.")
    membership = (
        db.query(TeamMember)
        .filter(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
        .first()
    )
    if not membership:
        raise_error(404, "Thành viên không thuộc team này.")
    db.delete(membership)
    db.commit()
    return success(message="Đã xoá thành viên khỏi team.")


@router.post("/api/team/rotate-referral-code")
def rotate_referral_code(
    ctx: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)
):
    ctx.require_scope("team.members.manage")
    team_id = ctx.resolved.team_id
    if not team_id:
        raise_error(404, "Bạn không thuộc team nào.")
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise_error(404, "Bạn không thuộc team nào.")
    new_code = unique_team_referral_code(db)
    team.referral_code = new_code
    db.add(team)
    db.commit()
    return success(
        {"referralCode": new_code},
        message="Mã giới thiệu của team đã được làm mới thành công.",
    )


@router.get("/api/team/permissions")
def get_team_permissions(
    ctx: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)
):
    ctx.require_scope("team.permissions.edit")
    team_id = ctx.resolved.team_id
    if not team_id:
        raise_error(404, "Bạn không thuộc team nào.")
    rows = (
        db.query(TeamPermissionOverride)
        .filter(TeamPermissionOverride.team_id == team_id)
        .all()
    )
    return success({row.permission_key: row.scope for row in rows})


@router.put("/api/team/permissions")
def update_team_permissions(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("team.permissions.edit")
    team_id = ctx.resolved.team_id
    if not team_id:
        raise_error(404, "Bạn không thuộc team nào.")
    raw = body if isinstance(body, dict) else {}
    raw_overrides = raw.get("overrides") if isinstance(raw.get("overrides"), dict) else {}

    db_rules = db.query(RolePermission).all()
    rules = (
        [
            {
                "role_key": row.role_key,
                "permission_key": row.permission_key,
                "scope": row.scope,
            }
            for row in db_rules
        ]
        if db_rules
        else DEFAULT_ROLE_PERMISSIONS_MATRIX
    )
    member_base_map = {
        row["permission_key"]: row["scope"] for row in rules if row["role_key"] == "member"
    }

    saved: dict[str, str] = {}
    for permission_key, desired in raw_overrides.items():
        base_scope = member_base_map.get(str(permission_key), "none")
        effective = narrow_scope(base_scope, str(desired))
        row = (
            db.query(TeamPermissionOverride)
            .filter(
                TeamPermissionOverride.team_id == team_id,
                TeamPermissionOverride.permission_key == str(permission_key),
            )
            .first()
        )
        if row:
            row.scope = effective
        else:
            row = TeamPermissionOverride(
                team_id=team_id,
                permission_key=str(permission_key),
                scope=effective,
            )
        db.add(row)
        saved[str(permission_key)] = effective
    db.commit()
    return success(saved, message="Cập nhật phân quyền giới hạn cho team thành công.")
