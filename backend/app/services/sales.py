import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AuditLog, Property, PropertyPriceHistory, Team, TeamMember, User, utcnow
from ..responses import raise_error
from .audit import write_audit
from .common import iso_or_none, normalize_phone, parse_iso_datetime

SALE_ROLES = ("member", "pending_member", "independent")
ACTIVE_STATUSES = ("pending", "available", "deposited")

POSTING_LIMITS = {
    "A": {
        "max_active": 60,
        "max_daily": 15,
        "price_edits_per_day": 5,
        "edits_per_listing_per_day": 12,
        "renews_per_day": 10,
    },
    "B": {
        "max_active": 40,
        "max_daily": 10,
        "price_edits_per_day": 4,
        "edits_per_listing_per_day": 10,
        "renews_per_day": 8,
    },
    "C": {
        "max_active": 25,
        "max_daily": 6,
        "price_edits_per_day": 2,
        "edits_per_listing_per_day": 8,
        "renews_per_day": 5,
    },
    "D": {
        "max_active": 10,
        "max_daily": 3,
        "price_edits_per_day": 1,
        "edits_per_listing_per_day": 5,
        "renews_per_day": 3,
    },
}

VN_PHONE_RE = re.compile(r"^0\d{9}$")
OTP_CODE_RE = re.compile(r"^\d{6}$")

INITIAL_PRICE_NOTE = "Giá đăng lần đầu"


def _user_data(user: User) -> dict:
    return dict(user.data) if isinstance(user.data, dict) else {}


def _raw_profile(user: User) -> dict:
    raw = _user_data(user).get("sale_profile")
    return dict(raw) if isinstance(raw, dict) else {}


def save_user_data(user: User, data: dict) -> None:
    user.data = data
    user.updated_at = utcnow()


def default_profile_status(user: User) -> str:
    if user.role in ("owner", "super_admin", "company"):
        return "approved"
    return "unverified"


def _clean_list(values, max_items: int = 30, max_length: int = 100) -> list[str]:
    if isinstance(values, str):
        values = values.split(",")
    if not isinstance(values, list):
        return []
    result: list[str] = []
    for item in values:
        text = str(item or "").strip()[:max_length]
        if text and text not in result:
            result.append(text)
        if len(result) >= max_items:
            break
    return result


def serialize_sale_profile(db: Session, user: User, *, include_limits: bool = True) -> dict:
    raw = _raw_profile(user)
    teams = (
        db.query(Team, TeamMember)
        .join(TeamMember, TeamMember.team_id == Team.id)
        .filter(TeamMember.user_id == user.id)
        .all()
    )
    profile = {
        "user_id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone or "",
        "phone_verified": bool(user.phone_verified_at),
        "phone_verified_at": iso_or_none(user.phone_verified_at),
        "bio": user.bio or "",
        "avatar_url": user.avatar_url or "",
        "status": raw.get("status") or default_profile_status(user),
        "exchange_name": raw.get("exchange_name") or "",
        "areas": raw.get("areas") or [],
        "property_types": raw.get("property_types") or [],
        "experience_years": raw.get("experience_years") or 0,
        "license_no": raw.get("license_no") or "",
        "submitted_at": raw.get("submitted_at"),
        "reviewed_by": raw.get("reviewed_by"),
        "reviewed_at": raw.get("reviewed_at"),
        "rejection_reason": raw.get("rejection_reason"),
        "teams": [
            {
                "id": team.id,
                "name": team.name,
                "membership_status": member.status,
                "is_platform_root": bool(team.is_platform_root),
            }
            for team, member in teams
        ],
        "role": user.role,
    }
    if include_limits:
        limits_info = sale_limits_for(db, user)
        profile["quality"] = {"score": limits_info["score"], "grade": limits_info["grade"]}
        profile["limits"] = limits_info["limits"]
        profile["usage"] = limits_info["usage"]
        profile["remaining"] = limits_info["remaining"]
    return profile


def update_sale_profile(db: Session, user: User, body: dict) -> dict:
    data = _user_data(user)
    raw = _raw_profile(user)
    before = _raw_profile(user)

    if body.get("name") is not None:
        name = str(body.get("name") or "").strip()[:160]
        if not name:
            raise_error(400, "Họ tên không được để trống.")
        if name != user.name:
            user.name = name

    if body.get("bio") is not None:
        user.bio = str(body.get("bio") or "").strip()[:600] or None

    if body.get("phone") is not None:
        phone_text = str(body.get("phone") or "").strip()
        if phone_text:
            normalized = normalize_phone(phone_text)
            if not normalized or not VN_PHONE_RE.match(normalized):
                raise_error(400, "Số điện thoại không hợp lệ (cần 10 số, bắt đầu bằng 0).")
            old_normalized = normalize_phone(user.phone) if user.phone else None
            if normalized != old_normalized:
                user.phone = phone_text
                user.phone_verified_at = None
                data.pop("phone_verification", None)
            else:
                user.phone = phone_text
        else:
            user.phone = None
            user.phone_verified_at = None
            data.pop("phone_verification", None)

    if body.get("exchange_name") is not None:
        raw["exchange_name"] = str(body.get("exchange_name") or "").strip()[:120]
    if "areas" in body:
        raw["areas"] = _clean_list(body.get("areas"))
    if "property_types" in body:
        raw["property_types"] = _clean_list(body.get("property_types"))
    if body.get("experience_years") is not None:
        try:
            years = int(body.get("experience_years") or 0)
        except (TypeError, ValueError):
            raise_error(400, "Số năm kinh nghiệm phải là số từ 0 đến 60.")
        if years < 0 or years > 60:
            raise_error(400, "Số năm kinh nghiệm phải là số từ 0 đến 60.")
        raw["experience_years"] = years
    if body.get("license_no") is not None:
        raw["license_no"] = str(body.get("license_no") or "").strip()[:60]

    raw["status"] = raw.get("status") or default_profile_status(user)
    data["sale_profile"] = raw
    save_user_data(user, data)
    write_audit(
        db,
        user.id,
        "update",
        "sale_profile",
        user.id,
        before={key: before.get(key) for key in ("exchange_name", "areas", "property_types", "status")},
        after={key: raw.get(key) for key in ("exchange_name", "areas", "property_types", "status")},
    )
    db.commit()
    db.refresh(user)
    return serialize_sale_profile(db, user)


def _notify_sale_reviewers(db: Session, user: User, *, type: str, title: str, body: str | None, link: str) -> None:
    recipients: set[str] = set()
    root = db.query(Team).filter(Team.is_platform_root.is_(True)).first()
    if root and root.lead_user_id:
        recipients.add(root.lead_user_id)
    for row in db.query(User).filter(User.role.in_(("owner", "super_admin"))).all():
        recipients.add(row.id)
    recipients.discard(user.id)
    for recipient in sorted(recipients):
        from .notifications import create_notification

        create_notification(
            db,
            recipient,
            type=type,
            title=title,
            body=body,
            link=link,
            data={"user_id": user.id},
        )


def submit_sale_profile(db: Session, ctx, user: User) -> dict:
    data = _user_data(user)
    raw = _raw_profile(user)
    status = raw.get("status") or default_profile_status(user)
    if status == "approved":
        return serialize_sale_profile(db, user)
    if not user.phone:
        raise_error(400, "Vui lòng cập nhật số điện thoại trong hồ sơ trước khi gửi duyệt.")
    if not user.phone_verified_at:
        raise_error(400, "Vui lòng xác minh số điện thoại trước khi gửi duyệt hồ sơ.", code="PHONE_NOT_VERIFIED")
    if not raw.get("areas"):
        raise_error(400, "Vui lòng chọn khu vực phụ trách trước khi gửi duyệt hồ sơ.")
    now = utcnow()
    raw["status"] = "pending"
    raw["submitted_at"] = iso_or_none(now)
    raw.pop("rejection_reason", None)
    data["sale_profile"] = raw
    save_user_data(user, data)
    write_audit(
        db,
        user.id,
        "submit",
        "sale_profile",
        user.id,
        before={"status": status},
        after={"status": "pending"},
    )
    _notify_sale_reviewers(
        db,
        user,
        type="sale_profile_submitted",
        title="Hồ sơ sale mới chờ duyệt",
        body=f"{user.name} ({user.email}) gửi hồ sơ sale.",
        link=f"/admin/sales/{user.id}",
    )
    db.commit()
    db.refresh(user)
    return serialize_sale_profile(db, user)


def _hash_otp(phone: str, code: str) -> str:
    secret = get_settings().auth_secret.encode("utf-8")
    return hmac.new(secret, f"{phone}:{code}".encode("utf-8"), hashlib.sha256).hexdigest()


def send_phone_code(db: Session, ctx, user: User) -> dict:
    phone = normalize_phone(user.phone) if user.phone else None
    if not phone or not VN_PHONE_RE.match(phone):
        raise_error(400, "Vui lòng cập nhật số điện thoại hợp lệ trong hồ sơ trước khi xác minh.")
    from .settings import get_app_settings

    settings = get_app_settings(db)
    resend_seconds = max(10, int(settings.get("phone_otp_resend_seconds") or 60))
    ttl_minutes = max(1, int(settings.get("phone_otp_ttl_minutes") or 10))
    data = _user_data(user)
    pending = data.get("phone_verification")
    now = utcnow()
    if isinstance(pending, dict):
        sent_at = parse_iso_datetime(pending.get("sent_at"))
        if sent_at and (now - sent_at).total_seconds() < resend_seconds:
            wait = int(resend_seconds - (now - sent_at).total_seconds())
            raise_error(429, f"Vui lòng chờ {max(1, wait)} giây trước khi gửi lại mã.", code="OTP_RATE_LIMIT")
    code = f"{secrets.randbelow(1000000):06d}"
    data["phone_verification"] = {
        "phone": phone,
        "code_hash": _hash_otp(phone, code),
        "sent_at": iso_or_none(now),
        "expires_at": iso_or_none(now + timedelta(minutes=ttl_minutes)),
        "attempts": 0,
    }
    save_user_data(user, data)
    write_audit(db, user.id, "request_phone_verification", "user", user.id)
    db.commit()
    payload = {
        "phone": phone[:3] + "***" + phone[-3:],
        "expires_in_seconds": ttl_minutes * 60,
        "resend_after_seconds": resend_seconds,
    }
    if get_settings().env != "production":
        payload["dev_code"] = code
        payload["delivery"] = "dev"
    else:
        payload["delivery"] = "manual"
    return payload


def verify_phone_code(db: Session, ctx, user: User, code_value) -> dict:
    code = str(code_value or "").strip()
    if not OTP_CODE_RE.match(code):
        raise_error(400, "Mã xác minh phải gồm 6 chữ số.")
    data = _user_data(user)
    pending = data.get("phone_verification")
    if not isinstance(pending, dict) or not pending.get("code_hash"):
        raise_error(400, "Chưa có mã xác minh. Vui lòng gửi mã trước.")
    phone = normalize_phone(user.phone) if user.phone else None
    if not phone or pending.get("phone") != phone:
        raise_error(400, "Số điện thoại đã thay đổi. Vui lòng gửi lại mã xác minh.")
    from .settings import get_app_settings

    settings = get_app_settings(db)
    max_attempts = max(1, int(settings.get("phone_otp_max_attempts") or 5))
    now = utcnow()
    expires_at = parse_iso_datetime(pending.get("expires_at"))
    if not expires_at or expires_at < now:
        data.pop("phone_verification", None)
        save_user_data(user, data)
        db.commit()
        raise_error(400, "Mã xác minh đã hết hạn. Vui lòng gửi lại mã.")
    attempts = int(pending.get("attempts") or 0)
    if attempts >= max_attempts:
        raise_error(429, "Bạn đã nhập sai mã quá nhiều lần. Vui lòng gửi lại mã mới.", code="OTP_TOO_MANY_ATTEMPTS")
    if not hmac.compare_digest(str(pending.get("code_hash")), _hash_otp(phone, code)):
        pending["attempts"] = attempts + 1
        data["phone_verification"] = pending
        save_user_data(user, data)
        db.commit()
        raise_error(400, "Mã xác minh không đúng.")
    user.phone_verified_at = now
    data.pop("phone_verification", None)
    save_user_data(user, data)
    write_audit(db, user.id, "verify_phone", "user", user.id, after={"via": "otp"})
    db.commit()
    db.refresh(user)
    return serialize_sale_profile(db, user)


def _can_review_sale(db: Session, ctx, target: User) -> bool:
    scope = ctx.scope_for("user.manage")
    if scope == "all":
        return True
    if scope == "team":
        if ctx.resolved.company_wide:
            return bool(target.company_id) and target.company_id == ctx.user.company_id
        team_ids = set(ctx.resolved.team_ids)
        if ctx.resolved.team_id:
            team_ids.add(ctx.resolved.team_id)
        if not team_ids:
            return False
        membership = (
            db.query(TeamMember)
            .filter(TeamMember.user_id == target.id, TeamMember.team_id.in_(team_ids))
            .first()
        )
        return membership is not None
    return target.id == ctx.user.id


def list_sales_profiles(db: Session, ctx, *, status_filter: str | None = None, search: str | None = None) -> list[dict]:
    ctx.require_scope("user.manage")
    rows = db.query(User).order_by(User.created_at.desc(), User.id.desc()).all()
    scoped: list[User] = []
    for user in rows:
        if user.role in ("owner", "super_admin"):
            continue
        if not _can_review_sale(db, ctx, user):
            continue
        if status_filter and status_filter != "all":
            profile_status = _raw_profile(user).get("status") or default_profile_status(user)
            if profile_status != status_filter:
                continue
        if search:
            needle = search.strip().lower()
            haystack = f"{user.name or ''} {user.email or ''} {user.phone or ''}".lower()
            if needle not in haystack:
                continue
        scoped.append(user)
    return [serialize_sale_profile(db, user) for user in scoped]


def _get_sale_target(db: Session, ctx, user_id: str) -> User:
    ctx.require_scope("user.manage")
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise_error(404, "Không tìm thấy người dùng.")
    if not _can_review_sale(db, ctx, target):
        raise_error(403, "Bạn không có quyền quản lý hồ sơ sale này.")
    return target


def approve_sale_profile(db: Session, ctx, user_id: str) -> dict:
    target = _get_sale_target(db, ctx, user_id)
    data = _user_data(target)
    raw = _raw_profile(target)
    before_status = raw.get("status") or default_profile_status(target)
    now = utcnow()
    raw["status"] = "approved"
    raw["reviewed_by"] = ctx.user.id
    raw["reviewed_at"] = iso_or_none(now)
    raw.pop("rejection_reason", None)
    data["sale_profile"] = raw
    save_user_data(target, data)
    write_audit(
        db,
        ctx.user.id,
        "approve",
        "sale_profile",
        target.id,
        before={"status": before_status},
        after={"status": "approved"},
    )
    from .notifications import create_notification

    create_notification(
        db,
        target.id,
        type="sale_profile_approved",
        title="Hồ sơ sale đã được duyệt",
        body="Bạn có thể gửi duyệt tin đăng công khai.",
        link="/my/profile",
        data={"approved_by": ctx.user.id},
    )
    db.commit()
    db.refresh(target)
    return serialize_sale_profile(db, target)


def reject_sale_profile(db: Session, ctx, user_id: str, body: dict | None = None) -> dict:
    body = body or {}
    reason = str(body.get("reason") or body.get("rejection_reason") or "").strip()
    if not reason:
        raise_error(400, "Vui lòng nhập lý do từ chối hồ sơ.")
    target = _get_sale_target(db, ctx, user_id)
    data = _user_data(target)
    raw = _raw_profile(target)
    before_status = raw.get("status") or default_profile_status(target)
    raw["status"] = "rejected"
    raw["reviewed_by"] = ctx.user.id
    raw["reviewed_at"] = iso_or_none(utcnow())
    raw["rejection_reason"] = reason[:500]
    data["sale_profile"] = raw
    save_user_data(target, data)
    write_audit(
        db,
        ctx.user.id,
        "reject",
        "sale_profile",
        target.id,
        before={"status": before_status},
        after={"status": "rejected", "reason": reason},
    )
    from .notifications import create_notification

    create_notification(
        db,
        target.id,
        type="sale_profile_rejected",
        title="Hồ sơ sale bị từ chối",
        body=reason,
        link="/my/profile",
        data={"reason": reason, "rejected_by": ctx.user.id},
    )
    db.commit()
    db.refresh(target)
    return serialize_sale_profile(db, target)


def admin_verify_phone(db: Session, ctx, user_id: str, body: dict | None = None) -> dict:
    target = _get_sale_target(db, ctx, user_id)
    phone = normalize_phone(target.phone) if target.phone else None
    if not phone or not VN_PHONE_RE.match(phone):
        raise_error(400, "Người dùng chưa có số điện thoại hợp lệ.")
    data = _user_data(target)
    data.pop("phone_verification", None)
    save_user_data(target, data)
    now = utcnow()
    already = bool(target.phone_verified_at)
    target.phone_verified_at = target.phone_verified_at or now
    note = str((body or {}).get("note") or "").strip()[:300] or None
    write_audit(
        db,
        ctx.user.id,
        "verify_phone",
        "user",
        target.id,
        before={"phone_verified": already},
        after={"phone_verified": True, "via": "admin", "note": note},
    )
    if not already:
        from .notifications import create_notification

        create_notification(
            db,
            target.id,
            type="phone_verified",
            title="Số điện thoại đã được xác minh",
            body="Quản trị viên đã xác minh số điện thoại của bạn.",
            link="/my/profile",
            data={"verified_by": ctx.user.id},
        )
    db.commit()
    db.refresh(target)
    return serialize_sale_profile(db, target)


def _quality_summary(db: Session, user_id: str) -> tuple[int, str]:
    from .moderation import build_sale_quality

    quality = build_sale_quality(db, user_id)
    return quality["score"], quality["grade"]


def _usage_for(db: Session, user: User) -> dict:
    now = utcnow()
    cutoff = now - timedelta(hours=24)
    owner_match = or_(Property.owner_user_id == user.id, Property.created_by_user_id == user.id)
    active = (
        db.query(Property)
        .filter(owner_match, Property.status.in_(ACTIVE_STATUSES))
        .count()
    )
    created_24h = (
        db.query(Property)
        .filter(owner_match, Property.created_at >= cutoff)
        .count()
    )
    renewals_24h = (
        db.query(AuditLog)
        .filter(
            AuditLog.actor_id == user.id,
            AuditLog.action == "renew",
            AuditLog.entity_type == "property",
            AuditLog.created_at >= cutoff,
        )
        .count()
    )
    edits_24h = (
        db.query(AuditLog)
        .filter(
            AuditLog.actor_id == user.id,
            AuditLog.action == "update",
            AuditLog.entity_type == "property",
            AuditLog.created_at >= cutoff,
        )
        .count()
    )
    price_rows = (
        db.query(PropertyPriceHistory)
        .filter(
            PropertyPriceHistory.changed_by == user.id,
            PropertyPriceHistory.changed_at >= cutoff,
        )
        .all()
    )
    price_edits_24h = sum(1 for row in price_rows if (row.note or "") != INITIAL_PRICE_NOTE)
    return {
        "active": active,
        "created_24h": created_24h,
        "renewals_24h": renewals_24h,
        "edits_24h": edits_24h,
        "price_edits_24h": price_edits_24h,
    }


def sale_limits_for(db: Session, user: User) -> dict:
    score, grade = _quality_summary(db, user.id)
    limits = dict(POSTING_LIMITS.get(grade, POSTING_LIMITS["C"]))
    usage = _usage_for(db, user)
    remaining = {
        "max_active": max(0, limits["max_active"] - usage["active"]),
        "max_daily": max(0, limits["max_daily"] - usage["created_24h"]),
        "renews_per_day": max(0, limits["renews_per_day"] - usage["renewals_24h"]),
    }
    return {
        "score": score,
        "grade": grade,
        "limits": limits,
        "usage": usage,
        "remaining": remaining,
    }


def assert_sale_can_publish(db: Session, ctx, prop: Property | None = None) -> None:
    if ctx.resolved.role_key not in SALE_ROLES:
        return
    from .settings import get_app_settings

    settings = get_app_settings(db)
    raw = _raw_profile(ctx.user)
    status = raw.get("status") or default_profile_status(ctx.user)
    if settings.get("require_sale_approval", True) and status != "approved":
        if status == "pending":
            message = "Hồ sơ sale đang chờ quản trị viên duyệt. Bạn chưa thể gửi duyệt tin đăng."
        elif status == "rejected":
            message = "Hồ sơ sale bị từ chối. Vui lòng cập nhật và gửi duyệt lại hồ sơ."
        else:
            message = "Vui lòng hoàn tất hồ sơ sale và chờ quản trị viên duyệt trước khi đăng tin."
        raise_error(403, message, code="SALE_NOT_APPROVED")
    if settings.get("require_phone_verified_to_publish", True) and not ctx.user.phone_verified_at:
        raise_error(
            403,
            "Vui lòng xác minh số điện thoại trước khi gửi duyệt tin đăng.",
            code="PHONE_NOT_VERIFIED",
        )


def enforce_create_quota(db: Session, ctx) -> None:
    if ctx.resolved.role_key not in SALE_ROLES:
        return
    info = sale_limits_for(db, ctx.user)
    grade = info["grade"]
    if info["usage"]["active"] >= info["limits"]["max_active"]:
        raise_error(
            429,
            f"Bạn đã đạt hạn mức {info['limits']['max_active']} tin đang hoạt động (hạng chất lượng {grade}). "
            "Vui lòng ẩn hoặc đóng tin cũ trước khi đăng mới.",
            code="POSTING_LIMIT_ACTIVE",
        )
    if info["usage"]["created_24h"] >= info["limits"]["max_daily"]:
        raise_error(
            429,
            f"Bạn đã đăng {info['limits']['max_daily']} tin trong 24 giờ qua (hạng chất lượng {grade}). "
            "Vui lòng thử lại sau.",
            code="POSTING_LIMIT_DAILY",
        )


def enforce_update_quota(db: Session, ctx, prop: Property, *, price_changed: bool) -> None:
    if ctx.resolved.role_key not in SALE_ROLES:
        return
    now = utcnow()
    cutoff = now - timedelta(hours=24)
    _, grade = _quality_summary(db, ctx.user.id)
    limits = POSTING_LIMITS.get(grade, POSTING_LIMITS["C"])
    edits = (
        db.query(AuditLog)
        .filter(
            AuditLog.actor_id == ctx.user.id,
            AuditLog.action == "update",
            AuditLog.entity_type == "property",
            AuditLog.entity_id == prop.id,
            AuditLog.created_at >= cutoff,
        )
        .count()
    )
    if edits >= limits["edits_per_listing_per_day"]:
        raise_error(
            429,
            f"Tin này đã được chỉnh sửa {limits['edits_per_listing_per_day']} lần trong 24 giờ (hạng chất lượng {grade}). "
            "Vui lòng thử lại sau.",
            code="EDIT_LIMIT",
        )
    if price_changed:
        rows = (
            db.query(PropertyPriceHistory)
            .filter(
                PropertyPriceHistory.property_id == prop.id,
                PropertyPriceHistory.changed_by == ctx.user.id,
                PropertyPriceHistory.changed_at >= cutoff,
            )
            .all()
        )
        price_edits = sum(1 for row in rows if (row.note or "") != INITIAL_PRICE_NOTE)
        if price_edits >= limits["price_edits_per_day"]:
            raise_error(
                429,
                f"Bạn đã đổi giá tin này {limits['price_edits_per_day']} lần trong 24 giờ (hạng chất lượng {grade}). "
                "Hãy kiểm tra kỹ trước khi đổi giá tiếp.",
                code="PRICE_EDIT_LIMIT",
            )


def enforce_renew_quota(db: Session, ctx) -> None:
    if ctx.resolved.role_key not in SALE_ROLES:
        return
    info = sale_limits_for(db, ctx.user)
    if info["usage"]["renewals_24h"] >= info["limits"]["renews_per_day"]:
        raise_error(
            429,
            f"Bạn đã gia hạn {info['limits']['renews_per_day']} tin trong 24 giờ (hạng chất lượng {info['grade']}). "
            "Vui lòng thử lại sau.",
            code="RENEW_LIMIT",
        )
