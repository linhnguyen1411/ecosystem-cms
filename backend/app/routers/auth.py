import logging
import math
import re
import secrets
import threading
import time

from fastapi import APIRouter, Body, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import Team, TeamMember, User, utcnow
from ..rate_limit import (
    clear_login_failures,
    email_lockout_guard_enabled,
    is_email_locked,
    record_failed_login,
)
from ..responses import raise_error, success
from ..security import (
    build_token_for_user,
    hash_password,
    needs_rehash,
    validate_password_policy,
    verify_password,
    verify_plaintext_legacy,
)
from ..services.auth_service import (
    hydrate_auth_user,
    public_slug_for,
    referral_code_for,
    to_auth_user,
    to_safe_user,
)
from ..services.site_config import get_site_url
from ..services.common import (
    generate_referral_code,
    is_valid_vn_phone,
    iso_or_none,
    new_id,
    normalize_phone,
    slugify_agent_profile,
)
from ..services.email import send_password_reset_email
from ..services.team import join_team_with_referral_code

logger = logging.getLogger(__name__)

router = APIRouter()

_RESET_TOKEN_TTL_SECONDS = 30 * 60
_RESET_TOKENS: dict[str, dict] = {}
_RESET_TOKENS_LOCK = threading.Lock()
_LOCAL_BASE_PATTERN = re.compile(
    r"^https?://(localhost|127\.0\.0\.1|\[::1\])(?::\d+)?(?:/|$)", re.IGNORECASE
)


def _resolve_referrer_team(db: Session, code: str) -> Team | None:
    team = db.query(Team).filter(func.upper(Team.referral_code) == code.upper()).first()
    if team:
        return team
    user = db.query(User).filter(func.upper(User.referral_code) == code.upper()).first()
    if user:
        return db.query(Team).filter(Team.lead_user_id == user.id).first()
    return None


@router.post("/api/auth/register")
def register(body: dict = Body(default={}), db: Session = Depends(get_db)):
    name = str(body.get("name") or "").strip()
    email = str(body.get("email") or "").strip().lower()
    password = str(body.get("password") or "")
    phone = str(body.get("phone") or "").strip() or None
    referral_code = str(body.get("referralCode") or body.get("referral_code") or "").strip().upper()

    if not name or not email or not password:
        raise_error(400, "Vui lòng nhập đầy đủ họ tên, email và mật khẩu.")
    ok, message = validate_password_policy(password)
    if not ok:
        raise_error(400, message or "Mật khẩu không đạt yêu cầu bảo mật.")

    existing = db.query(User).filter(func.lower(User.email) == email).first()
    if existing:
        raise_error(400, "Email đã được sử dụng.")

    target_team = None
    if referral_code:
        target_team = _resolve_referrer_team(db, referral_code)
        if not target_team:
            raise_error(400, "Mã giới thiệu không hợp lệ.")

    now = utcnow()
    user = User(
        id=new_id("usr"),
        email=email,
        role="member",
        version=0,
        data={},
        password_hash=hash_password(password),
        token_version=1,
        referral_code=generate_referral_code(),
        status="active",
        name=name,
        phone=phone,
        show_public_profile=False,
        must_change_password=False,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()
    if target_team:
        db.add(
            TeamMember(
                team_id=target_team.id,
                user_id=user.id,
                status="pending",
                approved_by=None,
                joined_at=now,
            )
        )
    db.commit()
    db.refresh(user)
    token = build_token_for_user(user)
    return success(
        {"token": token, "user": to_safe_user(user)},
        message="Đăng ký tài khoản thành công.",
    )


@router.post("/api/auth/login")
def login(body: dict = Body(default={}), db: Session = Depends(get_db)):
    identifier = str(body.get("email") or body.get("identifier") or "").strip()
    plain_password = str(body.get("password") or "")
    if identifier and email_lockout_guard_enabled():
        lock_status = is_email_locked(identifier)
        if lock_status["isLocked"]:
            minutes = max(1, math.ceil(lock_status["remainingSec"] / 60))
            raise_error(
                429,
                "Tài khoản tạm thời bị khóa do thử đăng nhập quá nhiều lần không thành công. "
                f"Vui lòng thử lại sau {minutes} phút.",
            )
    if not identifier or not plain_password:
        raise_error(401, "Email hoặc mật khẩu không đúng.")
    id_lower = identifier.lower()

    active_users = db.query(User).filter(User.status == "active").all()
    user = None
    for candidate in active_users:
        email_lower = (candidate.email or "").strip().lower()
        name_lower = (candidate.name or "").strip().lower()
        username = ""
        if isinstance(candidate.data, dict):
            username = str(candidate.data.get("username") or "").strip().lower()
        if (
            email_lower == id_lower
            or email_lower.startswith(f"{id_lower}@")
            or name_lower == id_lower
            or username == id_lower
            or candidate.id == identifier
        ):
            user = candidate
            break

    if not user:
        record_failed_login(identifier)
        raise_error(401, "Email hoặc mật khẩu không đúng.")

    is_valid = False
    if user.password_hash:
        is_valid = verify_password(plain_password, user.password_hash)
        if is_valid and needs_rehash(user.password_hash):
            user.password_hash = hash_password(plain_password)
            if isinstance(user.data, dict) and "password" in user.data:
                data = dict(user.data)
                data.pop("password", None)
                user.data = data
            db.commit()
    elif isinstance(user.data, dict) and user.data.get("password"):
        is_valid = verify_plaintext_legacy(plain_password, str(user.data["password"]))
        if is_valid:
            user.password_hash = hash_password(plain_password)
            data = dict(user.data)
            data.pop("password", None)
            user.data = data
            db.commit()

    if not is_valid:
        record_failed_login(identifier)
        raise_error(401, "Email hoặc mật khẩu không đúng.")

    clear_login_failures(identifier)
    auth_user = hydrate_auth_user(db, user)
    token = build_token_for_user(user)
    return success({"token": token, "user": auth_user})


@router.get("/api/auth/me")
def me(ctx: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    return success(hydrate_auth_user(db, ctx.user, ctx.resolved))


@router.post("/api/auth/forgot-password")
def forgot_password(body: dict = Body(default={}), db: Session = Depends(get_db)):
    email = str(body.get("email") or "").strip().lower()
    generic_message = "Nếu email tồn tại trong hệ thống, liên kết đặt lại mật khẩu đã được gửi."
    if not email:
        return success(message=generic_message)
    user = (
        db.query(User)
        .filter(func.lower(User.email) == email, User.status == "active")
        .first()
    )
    if not user:
        return success(message=generic_message)

    token = secrets.token_hex(32)
    now = time.time()
    with _RESET_TOKENS_LOCK:
        expired = [key for key, value in _RESET_TOKENS.items() if value["expires_at"] <= now]
        for key in expired:
            _RESET_TOKENS.pop(key, None)
        _RESET_TOKENS[token] = {
            "user_id": user.id,
            "expires_at": now + _RESET_TOKEN_TTL_SECONDS,
        }

    settings = get_settings()
    base = (settings.app_url or get_site_url()).rstrip("/")
    reset_url = f"{base}/dang-nhap?reset={token}"
    try:
        send_password_reset_email(user.email, user.name or "", reset_url)
    except Exception:
        logger.exception("Failed to send password reset email")

    data = None
    if settings.env != "production" and _LOCAL_BASE_PATTERN.match(base):
        data = {"reset_url": reset_url}
    return success(data, message=generic_message)


@router.post("/api/auth/reset-password")
def reset_password(body: dict = Body(default={}), db: Session = Depends(get_db)):
    token = str(body.get("token") or "").strip()
    password = str(body.get("password") or "")
    with _RESET_TOKENS_LOCK:
        entry = _RESET_TOKENS.get(token)
        if not entry or entry["expires_at"] <= time.time():
            _RESET_TOKENS.pop(token, None)
            raise_error(400, "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn.")
        user_id = entry["user_id"]

    ok, message = validate_password_policy(password)
    if not ok:
        raise_error(400, message or "Mật khẩu không đạt yêu cầu bảo mật.")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        with _RESET_TOKENS_LOCK:
            _RESET_TOKENS.pop(token, None)
        raise_error(400, "Tài khoản không tồn tại.")

    user.password_hash = hash_password(password)
    user.must_change_password = False
    user.token_version = (user.token_version or 1) + 1
    user.updated_at = utcnow()
    if isinstance(user.data, dict) and "password" in user.data:
        data = dict(user.data)
        data.pop("password", None)
        user.data = data
    db.commit()
    with _RESET_TOKENS_LOCK:
        _RESET_TOKENS.pop(token, None)
    return success(message="Đặt lại mật khẩu thành công. Vui lòng đăng nhập.")


@router.put("/api/auth/profile")
def update_profile(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    user = ctx.user
    next_name = str(body.get("name")).strip() if body.get("name") is not None else user.name
    next_email = (
        str(body.get("email")).strip().lower() if body.get("email") is not None else user.email
    )
    next_phone = (
        str(body.get("phone")).strip() if body.get("phone") is not None else (user.phone or "")
    )
    next_bio = (
        str(body.get("bio")).strip()[:600] if body.get("bio") is not None else (user.bio or "")
    )
    next_avatar = (
        str(body.get("avatar_url")).strip()
        if body.get("avatar_url") is not None
        else user.avatar_url
    )
    if body.get("show_public_profile") is not None:
        next_show_public = body.get("show_public_profile") is not False
    else:
        next_show_public = user.show_public_profile is not False

    next_public_slug = user.public_slug
    if body.get("public_slug") is not None:
        next_public_slug = slugify_agent_profile(str(body.get("public_slug") or ""))
        if not next_public_slug:
            raise_error(400, "Đường dẫn hồ sơ không hợp lệ.")
        conflict = (
            db.query(User)
            .filter(
                User.id != user.id,
                func.lower(User.public_slug) == next_public_slug.lower(),
            )
            .first()
        )
        if conflict:
            raise_error(409, "Đường dẫn hồ sơ đã được sử dụng.")
    elif not next_public_slug:
        next_public_slug = public_slug_for(user)

    if not next_name or not next_email:
        raise_error(400, "Tên và email là bắt buộc.")
    if body.get("phone") is not None and next_phone and not is_valid_vn_phone(next_phone):
        raise_error(400, "Số điện thoại không hợp lệ (VD: 0947 92 43 43).")
    email_conflict = (
        db.query(User)
        .filter(User.id != user.id, func.lower(User.email) == next_email)
        .first()
    )
    if email_conflict:
        raise_error(409, "Email đã được sử dụng.")

    new_password = str(body.get("new_password") or "").strip()
    if new_password:
        current_password = str(body.get("current_password") or "")
        is_current_valid = False
        if user.password_hash:
            is_current_valid = verify_password(current_password, user.password_hash)
        elif isinstance(user.data, dict) and user.data.get("password"):
            is_current_valid = verify_plaintext_legacy(current_password, str(user.data["password"]))
        if not is_current_valid:
            raise_error(400, "Mật khẩu hiện tại không đúng.")
        ok, message = validate_password_policy(new_password, next_email)
        if not ok:
            raise_error(400, message or "Mật khẩu không đạt yêu cầu bảo mật.")
        user.password_hash = hash_password(new_password)
        user.token_version = (user.token_version or 1) + 1
        user.must_change_password = False
        if isinstance(user.data, dict) and "password" in user.data:
            data = dict(user.data)
            data.pop("password", None)
            user.data = data

    user.name = next_name
    user.email = next_email
    normalized_next_phone = normalize_phone(next_phone) if next_phone else None
    normalized_current_phone = normalize_phone(user.phone) if user.phone else None
    if normalized_next_phone != normalized_current_phone:
        user.phone_verified_at = None
        if isinstance(user.data, dict) and "phone_verification" in user.data:
            data = dict(user.data)
            data.pop("phone_verification", None)
            user.data = data
    user.phone = next_phone or None
    user.bio = next_bio or None
    user.avatar_url = next_avatar or None
    user.public_slug = next_public_slug
    user.show_public_profile = next_show_public
    user.updated_at = utcnow()
    db.commit()
    db.refresh(user)
    return success(to_auth_user(db, user))


@router.post("/api/auth/change-password")
def change_password(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    user = ctx.user
    current_password = str(body.get("current_password") or "")
    new_password = str(body.get("new_password") or body.get("password") or "")
    is_current_valid = False
    if user.password_hash:
        is_current_valid = verify_password(current_password, user.password_hash)
    elif isinstance(user.data, dict) and user.data.get("password"):
        is_current_valid = verify_plaintext_legacy(current_password, str(user.data["password"]))
    if not is_current_valid:
        raise_error(400, "Mật khẩu hiện tại không đúng.")
    ok, message = validate_password_policy(new_password, user.email)
    if not ok:
        raise_error(400, message or "Mật khẩu không đạt yêu cầu bảo mật.")
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.token_version = (user.token_version or 1) + 1
    user.updated_at = utcnow()
    if isinstance(user.data, dict) and "password" in user.data:
        data = dict(user.data)
        data.pop("password", None)
        user.data = data
    db.commit()
    return success(message="Đổi mật khẩu thành công. Vui lòng đăng nhập lại.")


def _team_info_base(db: Session, team_id: str) -> dict:
    team = db.query(Team).filter(Team.id == team_id).first()
    lead = db.query(User).filter(User.id == team.lead_user_id).first() if team else None
    is_root = bool(team.is_platform_root) if team else False
    return {
        "id": team_id,
        "referralCode": team.referral_code if team else "",
        "leadName": (lead.name if lead and lead.name else ("Platform Root Team" if is_root else "Trưởng nhóm")),
        "leadEmail": (lead.email if lead else "") or "",
        "isPlatformRoot": is_root,
    }


@router.get("/api/auth/my-team")
def my_team(ctx: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    user = ctx.user
    led_team = db.query(Team).filter(Team.lead_user_id == user.id).first()
    memberships = (
        db.query(TeamMember)
        .filter(TeamMember.user_id == user.id)
        .order_by(TeamMember.joined_at.asc())
        .all()
    )
    membership = next((m for m in memberships if m.status == "approved"), None) or (
        memberships[0] if memberships else None
    )

    team_info = None
    if membership:
        base = _team_info_base(db, membership.team_id)
        team_info = {
            "id": membership.team_id,
            "status": membership.status,
            "joinedAt": iso_or_none(membership.joined_at),
            "referralCode": base["referralCode"],
            "leadName": base["leadName"],
            "leadEmail": base["leadEmail"],
            "isPlatformRoot": base["isPlatformRoot"],
        }

    member_teams = []
    for item in memberships:
        base = _team_info_base(db, item.team_id)
        member_teams.append(
            {
                **base,
                "status": item.status,
                "joinedAt": iso_or_none(item.joined_at),
                "role": "lead" if led_team and led_team.id == item.team_id else "member",
            }
        )

    led_team_info = None
    if led_team:
        base = _team_info_base(db, led_team.id)
        led_team_info = {
            **base,
            "status": "approved",
            "joinedAt": iso_or_none(led_team.created_at),
            "role": "lead",
        }
    all_teams = list(member_teams)
    if led_team_info and not any(item["id"] == led_team_info["id"] for item in member_teams):
        all_teams = [led_team_info] + member_teams

    is_super = ctx.resolved.role_key == "super_admin" or user.role in ("owner", "super_admin")
    return success(
        {
            "inTeam": bool(membership),
            "membership": (
                {"status": membership.status, "joinedAt": iso_or_none(membership.joined_at)}
                if membership
                else None
            ),
            "team": team_info,
            "teams": all_teams,
            "isTeamLead": bool(led_team),
            "ledTeam": (
                {"id": led_team.id, "referralCode": led_team.referral_code} if led_team else None
            ),
            "myReferralCode": referral_code_for(user),
            "referredBy": user.referred_by or None,
            "canJoinTeam": not is_super,
        }
    )


@router.post("/api/auth/join-team")
def join_team(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    referral_code = str(
        body.get("referralCode") or body.get("code") or body.get("referral_code") or ""
    ).strip().upper()
    if not referral_code:
        raise_error(400, "Vui lòng nhập mã giới thiệu.")
    user = db.query(User).filter(User.id == ctx.user.id).first()
    if not user:
        raise_error(404, "Không tìm thấy thông tin tài khoản.")
    result = join_team_with_referral_code(db, user, referral_code)
    if not result.get("success"):
        raise_error(400, result.get("message") or "Mã giới thiệu không tồn tại hoặc không hợp lệ.")
    db.commit()
    db.refresh(user)
    return success(
        {
            "team": result.get("team"),
            "status": result.get("status"),
            "user": hydrate_auth_user(db, user),
        },
        message=result.get("message"),
    )
