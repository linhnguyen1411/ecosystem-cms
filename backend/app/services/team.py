from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Team, TeamMember, User, utcnow
from .auth_service import referral_code_for
from .common import generate_referral_code, new_id


def unique_team_referral_code(db: Session) -> str:
    for _ in range(20):
        suffix = generate_referral_code().split("-")[-1][:6]
        code = f"TEAM-{suffix}"
        exists = db.query(Team).filter(func.upper(Team.referral_code) == code).first()
        if not exists:
            return code
    return f"TEAM-{new_id('x').split('-')[-1][:6].upper()}"


def ensure_owned_team(db: Session, user: User, *, is_platform_root: bool = False) -> Team:
    team = db.query(Team).filter(Team.lead_user_id == user.id).first()
    if team:
        return team
    team_id = f"team-{user.id}"
    existing = db.query(Team).filter(Team.id == team_id).first()
    if existing and existing.lead_user_id == user.id:
        return existing
    if existing:
        team_id = f"team-{user.id}-{new_id('x').split('-')[-1]}"
    team = Team(
        id=team_id,
        lead_user_id=user.id,
        referral_code=unique_team_referral_code(db),
        is_platform_root=bool(is_platform_root),
        name=user.name or None,
        company_id=user.company_id,
        created_at=utcnow(),
    )
    db.add(team)
    db.flush()
    return team


def resolve_referrer_and_team(db: Session, raw_code: str) -> tuple[Team, User | None] | None:
    norm = str(raw_code or "").strip().upper()
    if not norm:
        return None
    without_prefix = norm[4:] if norm.startswith("REF-") else norm
    with_prefix = norm if norm.startswith("REF-") else f"REF-{norm}"

    candidates = (
        db.query(User)
        .filter(~User.status.in_(("suspended", "inactive")))
        .all()
    )
    matched: User | None = None
    for candidate in candidates:
        stored = referral_code_for(candidate).upper()
        stored_wo = stored[4:] if stored.startswith("REF-") else stored
        clean_id = "".join(ch for ch in (candidate.id or "") if ch.isalnum()).upper()
        clean_slice = clean_id[-6:]
        if (
            stored == norm
            or stored == with_prefix
            or stored == without_prefix
            or stored_wo == without_prefix
            or clean_id == without_prefix
            or clean_slice == without_prefix
            or clean_id == norm
        ):
            matched = candidate
            break

    if not matched and without_prefix in ("UOWNER", "OWNER", "ADMIN"):
        matched = (
            next((u for u in candidates if u.id == "u-owner"), None)
            or next((u for u in candidates if u.role == "owner"), None)
            or next((u for u in candidates if "admin" in (u.email or "").lower()), None)
        )

    if matched:
        canonical = referral_code_for(matched)
        if not matched.referral_code:
            matched.referral_code = canonical
            db.add(matched)
        team = ensure_owned_team(db, matched, is_platform_root=(matched.role == "owner"))
        return team, matched

    for code in (norm, with_prefix, without_prefix):
        team = db.query(Team).filter(func.upper(Team.referral_code) == code).first()
        if team:
            lead = db.query(User).filter(User.id == team.lead_user_id).first()
            return team, lead
    return None


def join_team_with_referral_code(db: Session, user: User, raw_code: str) -> dict:
    norm = str(raw_code or "").strip().upper()
    if not norm:
        return {"success": False, "message": "Vui lòng cung cấp mã giới thiệu."}

    if user.role in ("owner", "super_admin"):
        return {"success": False, "message": "Tài khoản Quản trị viên tối cao không cần gia nhập team."}

    own_led_team = db.query(Team).filter(Team.lead_user_id == user.id).first()
    if own_led_team and (own_led_team.referral_code or "").upper() == norm:
        return {"success": False, "message": "Không thể tự nhập mã giới thiệu của chính mình."}

    own_code = referral_code_for(user).upper()
    if own_code == norm or own_code.removeprefix("REF-") == norm.removeprefix("REF-"):
        return {"success": False, "message": "Không thể tự nhập mã giới thiệu của chính mình."}

    memberships = db.query(TeamMember).filter(TeamMember.user_id == user.id).all()

    resolved = resolve_referrer_and_team(db, norm)
    if not resolved:
        return {"success": False, "message": "Mã giới thiệu không tồn tại hoặc không hợp lệ."}
    target_team, lead = resolved

    if target_team.lead_user_id == user.id or (lead and lead.id == user.id):
        return {"success": False, "message": "Không thể tự nhập mã giới thiệu của chính mình."}

    existing_membership = next((m for m in memberships if m.team_id == target_team.id), None)
    if existing_membership and existing_membership.status == "approved":
        return {
            "success": False,
            "message": "Bạn đã là thành viên chính thức của team này rồi.",
        }

    now = utcnow()
    if existing_membership:
        existing_membership.status = "pending"
        existing_membership.approved_by = target_team.lead_user_id
        existing_membership.joined_at = now
        db.add(existing_membership)
    else:
        db.add(
            TeamMember(
                team_id=target_team.id,
                user_id=user.id,
                status="pending",
                approved_by=target_team.lead_user_id,
                joined_at=now,
            )
        )

    if lead and lead.company_id and not user.company_id:
        user.company_id = lead.company_id
    user.referred_by = target_team.referral_code or norm
    user.updated_at = now
    db.add(user)

    is_root = bool(target_team.is_platform_root)
    lead_name = lead.name if lead and lead.name else ("Platform Root Team" if is_root else "Trưởng nhóm")
    message = (
        "Đã gửi yêu cầu gia nhập Platform Team (Đang chờ duyệt)!"
        if is_root
        else f"Đã gửi yêu cầu gia nhập team của {lead_name} (Đang chờ duyệt)!"
    )
    return {
        "success": True,
        "message": message,
        "team": {
            "id": target_team.id,
            "referralCode": target_team.referral_code or norm,
            "leadName": lead_name,
            "leadEmail": (lead.email if lead else "") or "",
            "isPlatformRoot": is_root,
        },
        "status": "pending",
    }
