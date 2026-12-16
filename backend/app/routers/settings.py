import hashlib
import hmac
import json
import os
import secrets
import time
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import raise_error, success
from ..services.audit import write_audit
from ..services.site_config import get_site_branding
from ..services.settings import (
    DEFAULT_SETTINGS,
    SECRET_FIELDS,
    get_app_settings,
    get_approval_policy,
    mask_settings,
    save_app_settings,
)

router = APIRouter()


def _resolve_secret(raw_value, stored_value) -> str:
    text = str(raw_value or "").strip()
    if text and not text.startswith("••••") and "…" not in text and "****" not in text:
        return text
    return str(stored_value or "").strip()


def _agent_sync_stats(db: Session) -> dict:
    settings = get_app_settings(db)
    return {
        "envEnabled": os.environ.get("AGENT_LOCAL_SYNC_ENABLED", "").strip().lower() == "true",
        "settingsEnabled": bool(settings.get("agent_sync_enabled")),
        "pending": 0,
        "failed": 0,
        "synced": 0,
        "deadLetter": 0,
    }

PUBLIC_SETTING_KEYS = (
    "site_name",
    "site_url",
    "site_domain",
    "hotline",
    "hotline_display",
    "project_display_order",
    "market_zones",
    "listing_expiry_days",
    "dedupe_enabled",
)


@router.get("/api/public/settings")
def public_settings(db: Session = Depends(get_db)):
    settings = get_app_settings(db)
    payload = {key: settings.get(key, DEFAULT_SETTINGS.get(key)) for key in PUBLIC_SETTING_KEYS}
    branding = get_site_branding(db)
    payload["site_url"] = branding["site_url"]
    payload["site_domain"] = branding["site_domain"]
    payload["site_name"] = branding["site_name"]
    payload["hotline"] = branding["hotline"]
    payload["hotline_display"] = branding["hotline_display"]
    return success(payload)


@router.get("/api/settings")
def get_settings_route(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    data = mask_settings(get_app_settings(db))
    branding = get_site_branding(db)
    data["site_url"] = data.get("site_url") or branding["site_url"]
    data["site_domain"] = data.get("site_domain") or branding["site_domain"]
    return success(data)


@router.put("/api/settings")
def update_settings_route(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    if not isinstance(body, dict):
        body = {}
    else:
        body = dict(body)
    if isinstance(body.get("approval_policy"), dict):
        body["approval_policy"] = get_approval_policy({"approval_policy": body["approval_policy"]})
    before = mask_settings(get_app_settings(db))
    try:
        updated = save_app_settings(db, body, actor_id=ctx.user.id)
    except (RuntimeError, ValueError) as exc:
        db.rollback()
        raise_error(400, str(exc) or "Không lưu được cấu hình hệ thống.")
    write_audit(
        db,
        ctx.user.id,
        "update_settings",
        "settings",
        "app",
        before={"keys": sorted(key for key in body if key not in SECRET_FIELDS)},
        after={"keys": sorted(key for key in updated if key not in SECRET_FIELDS)},
    )
    db.commit()
    return success(mask_settings(updated))


@router.post("/api/settings/telegram/test")
def test_telegram_route(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    raw = body if isinstance(body, dict) else {}
    stored = get_app_settings(db)
    token = str(stored.get("telegram_bot_token") or "").strip()
    chat_id = str(stored.get("telegram_chat_id") or "").strip()
    if not token or not chat_id:
        raise_error(400, "Chưa cấu hình Telegram bot token hoặc chat ID. Hãy lưu cấu hình trước.")
    text = str(raw.get("text") or "Tin nhắn thử từ hệ thống CMS House & Life.").strip()
    payload = urllib_parse.urlencode({"chat_id": chat_id, "text": text}).encode("utf-8")
    request = urllib_request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib_request.urlopen(request, timeout=8) as response:
            result = json.loads(response.read().decode("utf-8") or "{}")
    except urllib_error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        try:
            message = json.loads(detail).get("description") or f"Telegram HTTP {exc.code}"
        except ValueError:
            message = f"Telegram HTTP {exc.code}"
        raise_error(400, f"Không gửi được tin Telegram: {message}")
    except Exception as exc:  # noqa: BLE001
        raise_error(400, f"Không gửi được tin Telegram: {exc}")
    if not result.get("ok"):
        raise_error(400, f"Không gửi được tin Telegram: {result.get('description') or 'lỗi không xác định'}")
    return success({"sent": True, "message": "Đã gửi tin Telegram thử."}, message="Đã gửi tin Telegram thử.")


@router.post("/api/settings/agent-sync/test")
def test_agent_sync_route(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    raw = body if isinstance(body, dict) else {}
    stored = get_app_settings(db)
    base_url = str(raw.get("agent_sync_vps_url") or stored.get("agent_sync_vps_url") or "").strip().rstrip("/")
    key_id = str(raw.get("agent_sync_key_id") or stored.get("agent_sync_key_id") or "").strip()
    secret = _resolve_secret(raw.get("agent_sync_secret"), stored.get("agent_sync_secret"))
    if not base_url or not key_id or not secret:
        raise_error(400, "Thiếu VPS URL, Key ID hoặc Secret. Hãy lưu cấu hình Đồng bộ VPS trước.")
    try:
        timeout_ms = int(raw.get("agent_sync_timeout_ms") or stored.get("agent_sync_timeout_ms") or 15000)
    except (TypeError, ValueError):
        timeout_ms = 15000
    timeout_s = max(1.0, min(20.0, timeout_ms / 1000.0))
    if "/api/agent-ingest/" in base_url:
        parsed = urllib_parse.urlparse(base_url)
        health_url = f"{parsed.scheme}://{parsed.netloc}/api/agent-ingest/v1/health"
    else:
        health_url = f"{base_url}/api/agent-ingest/v1/health"
    path = urllib_parse.urlparse(health_url).path
    timestamp = str(int(time.time()))
    nonce = secrets.token_hex(16)
    body_hash = hashlib.sha256(b"").hexdigest()
    canonical = "\n".join(["GET", path, timestamp, nonce, body_hash])
    signature = hmac.new(secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    request = urllib_request.Request(
        health_url,
        headers={
            "X-Agent-Key-Id": key_id,
            "X-Agent-Timestamp": timestamp,
            "X-Agent-Nonce": nonce,
            "X-Agent-Signature": signature,
        },
        method="GET",
    )
    try:
        with urllib_request.urlopen(request, timeout=timeout_s) as response:
            payload = json.loads(response.read().decode("utf-8") or "{}")
    except urllib_error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")
        try:
            message = json.loads(detail).get("message") or f"VPS health HTTP {exc.code}"
        except ValueError:
            message = f"VPS health HTTP {exc.code}"
        raise_error(400, message)
    except Exception as exc:  # noqa: BLE001
        raise_error(400, f"Không kết nối được VPS: {exc}")
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    healthy = data.get("healthy") is True or data.get("dbReady") is True
    message = (
        "Kết nối VPS OK — ingest healthy."
        if healthy
        else "Đã xác thực HMAC nhưng VPS báo chưa healthy (DB)."
    )
    return success({"healthy": healthy}, message=message)


@router.get("/api/settings/agent-sync/status")
def agent_sync_status_route(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    return success(_agent_sync_stats(db))


@router.post("/api/settings/agent-sync/flush")
def agent_sync_flush_route(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    raw = body if isinstance(body, dict) else {}
    try:
        limit = max(1, min(200, int(raw.get("limit") or 20)))
    except (TypeError, ValueError):
        limit = 20
    flush = {"processed": 0, "synced": 0, "failed": 0, "limit": limit}
    return success({"flush": flush, "stats": _agent_sync_stats(db)})
