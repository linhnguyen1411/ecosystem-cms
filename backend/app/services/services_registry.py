"""Registry dịch vụ dùng chung cho CMS dịch vụ (BĐS là mũi nhọn)."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from ..models import SiteProduct
from ..responses import raise_error

SERVICE_KEYS = ("houseandlife", "bds", "varena", "iqkids", "nongsan", "giaitri")

DEFAULT_SERVICES = (
    {
        "key": "houseandlife",
        "name": "House & Life",
        "kind": "brand",
        "status": "active",
        "path": "/house-and-life",
        "config": {
            "path": "/house-and-life",
            "features": {},
            "public_url": "",
            "admin_url": "",
            "admin_enabled": False,
            "hotline": "",
            "notes": "",
        },
    },
    {
        "key": "bds",
        "name": "Bất động sản",
        "kind": "flagship",
        "status": "active",
        "path": "/",
        "config": {
            "path": "/",
            "features": {},
            "public_url": "",
            "admin_url": "",
            "admin_enabled": False,
            "hotline": "",
            "notes": "",
        },
    },
    {
        "key": "varena",
        "name": "V-Arena",
        "kind": "satellite",
        "status": "planned",
        "path": "/varena",
        "config": {
            "path": "/varena",
            "features": {},
            "public_url": "",
            "admin_url": "",
            "admin_enabled": False,
            "hotline": "",
            "notes": "",
        },
    },
    {
        "key": "iqkids",
        "name": "IQ Kids",
        "kind": "satellite",
        "status": "active",
        "domain": "iqkids.houseandlife.vn",
        "path": "/iqkids",
        "config": {
            "path": "/iqkids",
            "features": {},
            "public_url": "https://iqkids.houseandlife.vn",
            "admin_url": "https://iqkids.houseandlife.vn/admin",
            "admin_enabled": True,
            "hotline": "",
            "notes": "",
        },
    },
    {
        "key": "nongsan",
        "name": "Nông Sản Xanh",
        "kind": "satellite",
        "status": "planned",
        "path": "/nongsan",
        "config": {
            "path": "/nongsan",
            "features": {},
            "public_url": "",
            "admin_url": "",
            "admin_enabled": False,
            "hotline": "",
            "notes": "",
        },
    },
    {
        "key": "giaitri",
        "name": "Giải trí",
        "kind": "satellite",
        "status": "planned",
        "path": "/giaitri",
        "config": {
            "path": "/giaitri",
            "features": {},
            "public_url": "",
            "admin_url": "",
            "admin_enabled": False,
            "hotline": "",
            "notes": "",
        },
    },
)

DEFAULT_SERVICE_MAP = {item["key"]: item for item in DEFAULT_SERVICES}
SERVICE_KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
ALLOWED_KINDS = {"brand", "flagship", "satellite", "internal"}
ALLOWED_STATUSES = {"active", "inactive", "planned"}


def normalize_domain(value: str | None, *, allow_empty: bool = True) -> str:
    raw = str(value or "").strip().lower().rstrip("/")
    if not raw:
        return ""
    if "://" in raw:
        raw = urlparse(raw).hostname or ""
    raw = raw.split("/")[0].split(":")[0]
    if raw and not re.match(r"^[a-z0-9.-]+$", raw):
        raise_error(400, "Tên miền không hợp lệ.")
    if not raw and not allow_empty:
        raise_error(400, "Tên miền không hợp lệ.")
    return raw


def normalize_admin_url(value: str | None) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise_error(400, "URL quản trị riêng phải bắt đầu bằng http:// hoặc https://.")
    if parsed.username or parsed.password:
        raise_error(400, "URL quản trị riêng không được chứa thông tin đăng nhập.")
    return raw[:500]


def normalize_public_url(value: str | None) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise_error(400, "URL công khai phải bắt đầu bằng http:// hoặc https://.")
    if parsed.username or parsed.password:
        raise_error(400, "URL công khai không được chứa thông tin đăng nhập.")
    return raw.rstrip("/")[:500]


def normalize_service_key(value: str | None) -> str:
    key = str(value or "").strip().lower()
    if not key:
        return ""
    if not SERVICE_KEY_PATTERN.match(key):
        raise_error(400, "Mã dịch vụ không hợp lệ.")
    return key


def normalize_service_config(existing: dict | None, updates: dict) -> dict:
    config = dict(existing or {})
    if "admin_url" in updates:
        config["admin_url"] = normalize_admin_url(updates.get("admin_url"))
    if "public_url" in updates:
        config["public_url"] = normalize_public_url(updates.get("public_url"))
    if "admin_enabled" in updates:
        raw = updates.get("admin_enabled")
        if not isinstance(raw, bool):
            raise_error(400, "Trạng thái bật/tắt nút quản trị phải là true/false.")
        config["admin_enabled"] = raw
    if "hotline" in updates:
        config["hotline"] = str(updates.get("hotline") or "").strip()[:40]
    if "path" in updates:
        path = str(updates.get("path") or "").strip() or "/"
        if not path.startswith("/") or "//" in path:
            raise_error(400, "Đường dẫn dịch vụ phải bắt đầu bằng /.")
        config["path"] = path[:200]
    if "features" in updates:
        features = updates.get("features")
        if features is None:
            features = {}
        if not isinstance(features, dict):
            raise_error(400, "Tính năng dịch vụ phải là JSON object.")
        config["features"] = features
    if "notes" in updates:
        config["notes"] = str(updates.get("notes") or "").strip()[:500]
    if "brand" in updates:
        config["brand"] = str(updates.get("brand") or "").strip()[:120]
    return config


def _serialize_service(
    *,
    key: str,
    name: str,
    domain: str,
    kind: str,
    status: str,
    config: dict,
    row: SiteProduct | None,
    configured: bool,
) -> dict:
    merged = dict(DEFAULT_SERVICE_MAP.get(key, {}).get("config") or {})
    merged.update(config or {})
    features = merged.get("features") if isinstance(merged.get("features"), dict) else {}
    return {
        "id": row.id if row else None,
        "key": key,
        "name": name,
        "domain": domain or "",
        "kind": kind,
        "status": status,
        "path": merged.get("path") or "/",
        "features": features,
        "public_url": merged.get("public_url") or "",
        "admin_url": merged.get("admin_url") or "",
        "admin_enabled": bool(merged.get("admin_enabled")),
        "hotline": merged.get("hotline") or "",
        "notes": merged.get("notes") or "",
        "brand": merged.get("brand") or name,
        "config": merged,
        "configured": configured,
        "created_at": row.created_at.isoformat() + "Z" if row and row.created_at else None,
        "updated_at": row.updated_at.isoformat() + "Z" if row and row.updated_at else None,
    }


def serialize_product_as_service(row: SiteProduct) -> dict:
    return _serialize_service(
        key=row.key,
        name=row.name,
        domain=row.domain or "",
        kind=row.kind,
        status=row.status,
        config=row.config if isinstance(row.config, dict) else {},
        row=row,
        configured=True,
    )


def list_services(db: Session) -> list[dict]:
    rows = db.query(SiteProduct).order_by(SiteProduct.key.asc()).all()
    by_key = {row.key: row for row in rows}
    result: list[dict] = []
    for default in DEFAULT_SERVICES:
        key = default["key"]
        row = by_key.get(key)
        if row:
            result.append(serialize_product_as_service(row))
        else:
            result.append(
                _serialize_service(
                    key=key,
                    name=default["name"],
                    domain=default.get("domain") or "",
                    kind=default["kind"],
                    status=default["status"],
                    config=default["config"],
                    row=None,
                    configured=False,
                )
            )
    known = set(SERVICE_KEYS)
    for row in rows:
        if row.key in known:
            continue
        result.append(serialize_product_as_service(row))
    return result


def get_service(db: Session, key: str) -> dict | None:
    normalized = normalize_service_key(key)
    if not normalized:
        return None
    row = db.query(SiteProduct).filter(SiteProduct.key == normalized).first()
    if row:
        return serialize_product_as_service(row)
    default = DEFAULT_SERVICE_MAP.get(normalized)
    if not default:
        return None
    return _serialize_service(
        key=normalized,
        name=default["name"],
        domain=default.get("domain") or "",
        kind=default["kind"],
        status=default["status"],
        config=default["config"],
        row=None,
        configured=False,
    )


def known_service_keys(db: Session) -> set[str]:
    keys = set(SERVICE_KEYS)
    for row in db.query(SiteProduct.key).all():
        if row[0]:
            keys.add(row[0])
    return keys
