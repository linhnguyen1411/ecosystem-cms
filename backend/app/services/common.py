import re
import secrets
import time
import unicodedata
from datetime import datetime, timedelta, timezone

VN_TZ = timezone(timedelta(hours=7))


def _strip_accents(value: str) -> str:
    value = value.lower().replace("đ", "d")
    normalized = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def slugify_value(value: str, max_length: int = 120) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", _strip_accents(str(value or ""))).strip("-")
    if len(text) <= max_length:
        return text
    truncated = text[:max_length]
    last_dash = truncated.rfind("-")
    if last_dash > 40:
        truncated = truncated[:last_dash]
    return truncated.strip("-")


def slugify_agent_profile(value: str) -> str:
    return slugify_value(value, max_length=48)


def normalize_phone(value: str | None) -> str | None:
    if value is None:
        return None
    digits = re.sub(r"\D+", "", str(value))
    if not digits:
        return None
    if digits.startswith("84") and len(digits) >= 10:
        digits = "0" + digits[2:]
    return digits


VN_PHONE_RE = re.compile(r"^0\d{8,10}$")


def is_valid_vn_phone(value: str | None) -> bool:
    normalized = normalize_phone(value)
    return bool(normalized and VN_PHONE_RE.match(normalized))


def new_id(prefix: str) -> str:
    return f"{prefix}-{int(time.time() * 1000)}-{secrets.token_hex(2)}"


def generate_referral_code() -> str:
    return f"REF-{secrets.token_hex(3).upper()}"


def iso_or_none(value) -> str | None:
    if value is None:
        return None
    if getattr(value, "tzinfo", None) is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value.isoformat() + "Z"


def saigon_iso(value) -> str | None:
    """Giờ Việt Nam (UTC+7), không microseconds — dùng cho mọi màn/báo cáo CMS chung."""
    if value is None:
        return None
    if getattr(value, "tzinfo", None) is not None:
        aware = value.astimezone(VN_TZ)
    else:
        aware = value.replace(tzinfo=timezone.utc).astimezone(VN_TZ)
    return aware.isoformat(timespec="seconds")


def saigon_now_iso() -> str:
    return datetime.now(timezone.utc).astimezone(VN_TZ).isoformat(timespec="seconds")


def parse_iso_datetime(value) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    text = str(value).strip()
    if not text:
        return None
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed
