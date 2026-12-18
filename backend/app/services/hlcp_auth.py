"""Xác thực request hlcp/1: public site key + allowlist Origin hoặc service key + HMAC + nonce."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from fastapi import Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..hlcp_errors import HlcpError
from ..models import HlcpNonce, ServiceSiteKey, utcnow
from ..rate_limit import (
    client_ip,
    hlcp_browser_event_limiter,
    hlcp_browser_ip_limiter,
    hlcp_delivery_ip_limiter,
    hlcp_server_event_limiter,
    rate_limits_enabled,
)
from .common import new_id
from .services_registry import SERVICE_KEYS, get_service

PUBLIC_KEY_PATTERN = re.compile(r"^hlcp_([a-z]+)_public$")
NONCE_PATTERN = re.compile(r"^\S{8,128}$")
TIMEZONE_SUFFIX_PATTERN = re.compile(r"(?:Z|[+-]\d{2}:\d{2})$")

HMAC_WINDOW_SECONDS = 300
NONCE_TTL_SECONDS = 600


@dataclass
class HlcpAuth:
    mode: str
    service_key: str
    origin: str | None = None


def normalize_origin(value) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlparse(raw)
    except ValueError:
        return ""
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def _service_origin(service: dict) -> list[str]:
    origins: list[str] = []
    public_url = str(service.get("public_url") or "").strip()
    if public_url:
        origin = normalize_origin(public_url)
        if origin:
            origins.append(origin)
    domain = str(service.get("domain") or "").strip().lower()
    if domain:
        origin = normalize_origin(f"https://{domain}")
        if origin:
            origins.append(origin)
    return origins


def _env_origins(service_key: str) -> list[str]:
    values: list[str] = []
    for name in (
        f"HLCP_ALLOWED_ORIGINS_{service_key.upper()}",
        "HLCP_ALLOWED_ORIGINS",
    ):
        raw = str(os.environ.get(name) or "")
        for item in raw.split(","):
            origin = normalize_origin(item.strip())
            if origin:
                values.append(origin)
    return values


def allowed_origins_for(db: Session, service_key: str, row: ServiceSiteKey | None = None) -> set[str]:
    origins: set[str] = set()
    if row is not None and isinstance(row.allowed_origins, list):
        for item in row.allowed_origins:
            origin = normalize_origin(item)
            if origin:
                origins.add(origin)
    origins.update(_env_origins(service_key))
    service = get_service(db, service_key)
    if service:
        origins.update(_service_origin(service))
    if service_key == "houseandlife":
        settings = get_settings()
        for candidate in (settings.site_url, f"https://{settings.site_domain}" if settings.site_domain else ""):
            origin = normalize_origin(candidate)
            if origin:
                origins.add(origin)
    return origins


def resolve_public_key(db: Session, public_key: str) -> ServiceSiteKey:
    key = str(public_key or "").strip()
    if not key:
        raise HlcpError(401, "unauthorized", "missing public site key")
    row = (
        db.query(ServiceSiteKey)
        .filter(ServiceSiteKey.public_key == key, ServiceSiteKey.status == "active")
        .first()
    )
    if row is not None:
        return row
    existing = db.query(ServiceSiteKey).filter(ServiceSiteKey.public_key == key).first()
    if existing is not None:
        raise HlcpError(401, "unauthorized", "invalid public site key")
    match = PUBLIC_KEY_PATTERN.match(key)
    if not match or match.group(1) not in SERVICE_KEYS:
        raise HlcpError(401, "unauthorized", "invalid public site key")
    service_key = match.group(1)
    now = utcnow()
    row = ServiceSiteKey(
        id=new_id("ssk"),
        service_key=service_key,
        public_key=key,
        allowed_origins=[],
        status="active",
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        row = (
            db.query(ServiceSiteKey)
            .filter(ServiceSiteKey.public_key == key, ServiceSiteKey.status == "active")
            .first()
        )
        if row is None:
            raise HlcpError(401, "unauthorized", "invalid public site key")
        return row
    db.refresh(row)
    return row


def _service_secret(service_key: str) -> str:
    secret = str(os.environ.get(f"HLCP_{service_key.upper()}_HMAC_SECRET") or "").strip()
    if not secret:
        raise HlcpError(401, "unauthorized", "service signing is not configured")
    return secret


def build_signature(secret: str, timestamp: str, method: str, path: str, body: bytes) -> str:
    digest = hashlib.sha256(body or b"").hexdigest()
    message = f"{timestamp}.{method.upper()}.{path}.{digest}"
    signature = hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"v1={signature}"


def _parse_timestamp(raw: str) -> datetime:
    text = str(raw or "").strip()
    if not text or not TIMEZONE_SUFFIX_PATTERN.search(text):
        raise HlcpError(401, "unauthorized", "invalid request timestamp")
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        raise HlcpError(401, "unauthorized", "invalid request timestamp")
    if parsed.tzinfo is None:
        raise HlcpError(401, "unauthorized", "invalid request timestamp")
    return parsed.astimezone(timezone.utc)


def _consume_nonce(db: Session, service_key: str, nonce: str) -> None:
    value = str(nonce or "").strip()
    if not NONCE_PATTERN.match(value):
        raise HlcpError(401, "unauthorized", "invalid request nonce")
    now = utcnow()
    db.query(HlcpNonce).filter(HlcpNonce.expires_at < now).delete(synchronize_session=False)
    existing = (
        db.query(HlcpNonce)
        .filter(HlcpNonce.service_key == service_key, HlcpNonce.nonce == value)
        .first()
    )
    if existing is not None:
        db.commit()
        raise HlcpError(401, "unauthorized", "replayed request nonce")
    db.add(
        HlcpNonce(
            service_key=service_key,
            nonce=value,
            used_at=now,
            expires_at=now + timedelta(seconds=NONCE_TTL_SECONDS),
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HlcpError(401, "unauthorized", "replayed request nonce")


def _authenticate_service(db: Session, request: Request, body: bytes) -> HlcpAuth:
    service_key = str(request.headers.get("x-hlcp-service-key") or "").strip()
    timestamp = str(request.headers.get("x-hlcp-timestamp") or "").strip()
    nonce = str(request.headers.get("x-hlcp-nonce") or "").strip()
    signature = str(request.headers.get("x-hlcp-signature") or "").strip()
    if not (service_key and timestamp and nonce and signature):
        raise HlcpError(401, "unauthorized", "missing service authentication headers")
    if service_key not in SERVICE_KEYS:
        raise HlcpError(401, "unauthorized", "invalid service key")
    secret = _service_secret(service_key)
    parsed_timestamp = _parse_timestamp(timestamp)
    now_utc = datetime.now(timezone.utc)
    if abs((now_utc - parsed_timestamp).total_seconds()) > HMAC_WINDOW_SECONDS:
        raise HlcpError(401, "unauthorized", "request timestamp is outside allowed window")
    path = request.url.path
    expected = build_signature(secret, timestamp, request.method, path, body)
    if not signature.startswith("v1=") or not hmac.compare_digest(expected, signature):
        raise HlcpError(401, "unauthorized", "invalid request signature")
    _consume_nonce(db, service_key, nonce)
    return HlcpAuth(mode="service", service_key=service_key)


def _authenticate_public(db: Session, request: Request) -> HlcpAuth:
    public_key = str(request.headers.get("x-hlcp-public-key") or "").strip()
    if not public_key:
        raise HlcpError(401, "unauthorized", "missing site key")
    row = resolve_public_key(db, public_key)
    origin = normalize_origin(request.headers.get("origin"))
    if not origin:
        raise HlcpError(403, "origin_not_allowed", "origin is not allowed for this site key")
    allowed = allowed_origins_for(db, row.service_key, row)
    if origin not in allowed:
        raise HlcpError(403, "origin_not_allowed", "origin is not allowed for this site key")
    try:
        request.state.hlcp_allowed_origin = origin
    except Exception:
        pass
    return HlcpAuth(mode="public", service_key=row.service_key, origin=origin)


def authenticate_request(db: Session, request: Request, *, body: bytes = b"") -> HlcpAuth:
    service_headers = (
        request.headers.get("x-hlcp-service-key")
        or request.headers.get("x-hlcp-signature")
        or request.headers.get("x-hlcp-timestamp")
        or request.headers.get("x-hlcp-nonce")
    )
    if service_headers:
        return _authenticate_service(db, request, body or b"")
    return _authenticate_public(db, request)


def _rate_limit_error(limiter, retry_after: int) -> HlcpError:
    return HlcpError(
        429,
        "rate_limited",
        "too many requests",
        headers={
            "Retry-After": str(retry_after),
            "RateLimit-Limit": str(limiter.limit),
            "RateLimit-Remaining": "0",
            "RateLimit-Reset": str(retry_after),
        },
    )


def enforce_ingestion_rate_limit(request: Request, auth: HlcpAuth, *, event_count: int) -> None:
    if not rate_limits_enabled():
        return
    cost = max(1, int(event_count or 1))
    ip = client_ip(request)
    if auth.mode == "public":
        checks = (
            (hlcp_browser_ip_limiter, f"{auth.service_key}:{ip}", 1),
            (hlcp_browser_event_limiter, f"{auth.service_key}:{ip}", cost),
        )
    else:
        checks = ((hlcp_server_event_limiter, auth.service_key, cost),)
    for limiter, key, amount in checks:
        allowed, _remaining, retry_after = limiter.allow(key, cost=amount)
        if not allowed:
            raise _rate_limit_error(limiter, retry_after)


def enforce_delivery_rate_limit(request: Request, auth: HlcpAuth) -> None:
    if not rate_limits_enabled():
        return
    if auth.mode == "public":
        key = f"{auth.service_key}:{client_ip(request)}"
    else:
        key = f"service:{auth.service_key}"
    allowed, _remaining, retry_after = hlcp_delivery_ip_limiter.allow(key)
    if not allowed:
        raise _rate_limit_error(hlcp_delivery_ip_limiter, retry_after)
