"""Cấu hình tên miền/thương hiệu/hotline — một nguồn duy nhất, không hard-code tên miền.

Thứ tự ưu tiên:
1. Biến môi trường (SITE_URL, SITE_DOMAIN, BRAND_NAME, HOTLINE).
2. Cấu hình DB `core.settings` (khi có session db).
3. `Settings` trong app/config.py (đọc từ .env / APP_URL).
"""

from __future__ import annotations

import os
import re
from urllib.parse import urlparse

from ..config import get_settings

DEFAULT_BRAND_NAME = "House & Life"
DEFAULT_HOTLINE = "0947 92 43 43"
DEFAULT_HOUSE_SITE_URL = "https://bdsnamdanang.vn"


def phone_digits(value: object) -> str:
    return re.sub(r"\D", "", str(value or ""))


def hotline_tel(value: object) -> str:
    digits = phone_digits(value)
    if not digits:
        return ""
    if digits.startswith("0"):
        return f"+84{digits[1:]}"
    return f"+{digits}" if not digits.startswith("84") else f"+{digits}"


def zalo_url(db=None) -> str:
    explicit = _env("ZALO_URL")
    if explicit:
        return explicit
    digits = phone_digits(get_hotline(db))
    return f"https://zalo.me/{digits}" if digits else ""


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _clean_url(value) -> str:
    raw = str(value or "").strip().rstrip("/")
    if not raw:
        return ""
    if not raw.startswith(("http://", "https://")):
        raw = f"https://{raw}"
    return raw


def _clean_domain(value) -> str:
    raw = str(value or "").strip().lower()
    if not raw:
        return ""
    if "://" in raw:
        raw = urlparse(raw).hostname or ""
    raw = raw.split("/")[0].split(":")[0]
    return raw


def _db_settings(db) -> dict:
    if db is None:
        return {}
    try:
        from .settings import get_app_settings

        return get_app_settings(db) or {}
    except Exception:  # noqa: BLE001
        return {}


def get_site_url(db=None) -> str:
    explicit = _clean_url(_env("SITE_URL") or get_settings().site_url)
    if explicit:
        return explicit
    db_url = _clean_url(_db_settings(db).get("site_url"))
    if db_url:
        return db_url
    app_url = _clean_url(get_settings().app_url)
    if app_url:
        return app_url
    return "http://localhost:5173"


def get_site_domain(db=None) -> str:
    explicit = _clean_domain(
        _env("SITE_DOMAIN") or get_settings().site_domain or _db_settings(db).get("site_domain")
    )
    if explicit:
        return explicit
    host = urlparse(get_site_url(db)).hostname or ""
    return host.lower()


def get_brand_name(db=None) -> str:
    explicit = _env("BRAND_NAME") or get_settings().brand_name
    if explicit:
        return explicit
    db_name = str(_db_settings(db).get("site_name") or "").strip()
    if db_name:
        return db_name
    return DEFAULT_BRAND_NAME


def get_hotline(db=None) -> str:
    explicit = _env("HOTLINE") or get_settings().hotline
    if explicit:
        return explicit
    db_hotline = str(_db_settings(db).get("hotline") or "").strip()
    if db_hotline:
        return db_hotline
    return DEFAULT_HOTLINE


def get_site_branding(db=None) -> dict:
    url = get_site_url(db)
    domain = get_site_domain(db)
    hotline = get_hotline(db)
    return {
        "site_name": get_brand_name(db),
        "brand": domain,
        "site_url": url,
        "site_domain": domain,
        "hotline": hotline,
        "hotline_display": hotline,
    }


def hotline_is_configured(db=None) -> bool:
    digits = phone_digits(get_hotline(db))
    return 9 <= len(digits) <= 11


def get_house_site_url(db=None) -> str:
    explicit = _clean_url(
        _env("HOUSE_SITE_URL") or _env("LANDING_HOUSE_URL") or _db_settings(db).get("house_site_url")
    )
    return explicit or DEFAULT_HOUSE_SITE_URL


def get_landing_url(db=None) -> str:
    return _clean_url(
        _env("HOUSE_AND_LIFE_URL") or _env("LANDING_URL") or _db_settings(db).get("landing_url")
    )


def get_landing_service_urls() -> dict:
    return {
        "varena": _clean_url(_env("VARENA_PUBLIC_URL") or _env("HOUSE_AND_LIFE_VARENA_URL")),
        "iqkids": _clean_url(_env("IQKIDS_PUBLIC_URL") or _env("HOUSE_AND_LIFE_IQKIDS_URL")),
        "nongsan": _clean_url(_env("NONGSAN_PUBLIC_URL") or _env("HOUSE_AND_LIFE_NONGSAN_URL")),
        "giaitri": _clean_url(_env("GIAITRI_PUBLIC_URL") or _env("HOUSE_AND_LIFE_GIAITRI_URL")),
    }


def get_house_crm_webhook_url() -> str:
    raw = _env("HOUSE_CRM_LEAD_WEBHOOK")
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    if parsed.username or parsed.password:
        return ""
    return raw


def allowed_redirect_domains(db=None) -> set[str]:
    domains = {"localhost", "127.0.0.1"}
    domain = get_site_domain(db)
    if domain:
        domains.add(domain)
        if not domain.startswith("www."):
            domains.add(f"www.{domain}")
        domains.add(domain.removeprefix("www."))
    return domains
