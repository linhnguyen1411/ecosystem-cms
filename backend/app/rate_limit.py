"""In-memory rate limiting and login email lockout mirroring legacy Node limiters."""

from __future__ import annotations

import math
import threading
import time
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from .config import get_settings

DISABLED_ENVS = {"test", "testing"}

LOGIN_IP_MESSAGE = "Địa chỉ mạng của bạn đã thử đăng nhập quá nhiều lần. Vui lòng thử lại sau 15 phút."
REGISTER_MESSAGE = "Quá nhiều yêu cầu đăng ký từ địa chỉ mạng của bạn. Vui lòng thử lại sau 15 phút."
PUBLIC_API_MESSAGE = "Quá nhiều yêu cầu từ địa chỉ mạng của bạn. Vui lòng thử lại sau."
CHAT_SEND_MESSAGE = "Bạn đang gửi tin nhắn quá nhanh. Vui lòng đợi trong giây lát."
CHAT_HISTORY_MESSAGE = "Yêu cầu tải lịch sử chat vượt quá giới hạn. Vui lòng đợi giây lát."
HOUSE_LEAD_FORM_MESSAGE = "Bạn gửi nhu cầu quá nhiều lần. Vui lòng thử lại sau ít phút."
LIFE_REGISTRATION_MESSAGE = "Bạn đăng ký quá nhiều lần. Vui lòng thử lại sau ít phút."


class FixedWindowLimiter:
    def __init__(self, limit: int, window_seconds: int):
        self.limit = limit
        self.window_seconds = window_seconds
        self._entries: dict[str, tuple[float, int]] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._entries.clear()

    def allow(self, key: str, now: float | None = None, cost: int = 1) -> tuple[bool, int, int]:
        """Return (allowed, remaining, retry_after_seconds)."""
        current = time.time() if now is None else now
        amount = max(1, int(cost or 1))
        with self._lock:
            start, count = self._entries.get(key, (current, 0))
            if current - start >= self.window_seconds:
                start, count = current, 0
            if count + amount > self.limit:
                self._entries[key] = (start, count)
                retry_after = max(1, math.ceil(self.window_seconds - (current - start)))
                return False, max(0, self.limit - count), retry_after
            count += amount
            self._entries[key] = (start, count)
            if len(self._entries) > 20000:
                self._prune(current)
            return True, max(0, self.limit - count), 0

    def _prune(self, current: float) -> None:
        expired = [
            key
            for key, (start, _count) in self._entries.items()
            if current - start >= self.window_seconds
        ]
        for key in expired:
            self._entries.pop(key, None)


login_ip_prod_limiter = FixedWindowLimiter(10, 15 * 60)
login_ip_dev_limiter = FixedWindowLimiter(1000, 15 * 60)
register_ip_limiter = FixedWindowLimiter(10, 15 * 60)
public_api_limiter = FixedWindowLimiter(120, 60)
public_chat_send_limiter = FixedWindowLimiter(30, 60)
public_chat_history_limiter = FixedWindowLimiter(120, 60)
house_lead_form_limiter = FixedWindowLimiter(6, 600)
life_registration_limiter = FixedWindowLimiter(12, 600)
hlcp_browser_ip_limiter = FixedWindowLimiter(120, 60)
hlcp_browser_event_limiter = FixedWindowLimiter(600, 60)
hlcp_server_event_limiter = FixedWindowLimiter(600, 60)
hlcp_delivery_ip_limiter = FixedWindowLimiter(120, 60)

_ALL_LIMITERS = (
    login_ip_prod_limiter,
    login_ip_dev_limiter,
    register_ip_limiter,
    public_api_limiter,
    public_chat_send_limiter,
    public_chat_history_limiter,
    house_lead_form_limiter,
    life_registration_limiter,
    hlcp_browser_ip_limiter,
    hlcp_browser_event_limiter,
    hlcp_server_event_limiter,
    hlcp_delivery_ip_limiter,
)


def reset_rate_limits() -> None:
    for limiter in _ALL_LIMITERS:
        limiter.reset()
    clear_all_login_failures()


def _env() -> str:
    return str(get_settings().env or "").strip().lower()


def rate_limits_enabled() -> bool:
    return _env() not in DISABLED_ENVS


def client_ip(request: Request) -> str:
    host = request.client.host if request.client else "unknown"
    try:
        hops = int(get_settings().trust_proxy_hops or 0)
    except (TypeError, ValueError):
        hops = 0
    if hops > 0:
        forwarded = request.headers.get("x-forwarded-for") or ""
        chain = [item.strip() for item in forwarded.split(",") if item.strip()]
        if chain:
            return chain[max(0, len(chain) - hops)]
    return host


def _is_local_ip(ip: str) -> bool:
    return "127.0.0.1" in ip or "::1" in ip or ip == "localhost"


def _too_many(message: str, limit: int, remaining: int, retry_after: int) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={"status": "error", "message": message},
        headers={
            "Retry-After": str(retry_after),
            "RateLimit-Limit": str(limit),
            "RateLimit-Remaining": str(remaining),
            "RateLimit-Reset": str(retry_after),
        },
    )


# ---------------------------------------------------------------------------
# Per-email progressive login lockout
# ---------------------------------------------------------------------------

_EMAIL_RESET_SECONDS = 2 * 60 * 60
_email_lock = threading.Lock()
_email_failures: dict[str, dict[str, Any]] = {}


def _norm_email(email: str) -> str:
    return str(email or "").strip().lower()


def email_lockout_guard_enabled() -> bool:
    return _env() not in ("development", "test", "testing")


def record_failed_login(email: str, now: float | None = None) -> dict:
    normalized = _norm_email(email)
    if not normalized:
        return {"isLocked": False, "remainingSec": 0}
    current = time.time() if now is None else now
    with _email_lock:
        entry = _email_failures.get(normalized) or {"failures": 0, "lastFailureTime": current}
        if current - entry["lastFailureTime"] > _EMAIL_RESET_SECONDS:
            entry["failures"] = 0
            entry.pop("lockedUntil", None)
        entry["failures"] += 1
        entry["lastFailureTime"] = current
        failures = entry["failures"]
        lockout_seconds = 0
        if failures >= 10:
            lockout_seconds = 60 * 60
        elif failures >= 7:
            lockout_seconds = 30 * 60
        elif failures >= 5:
            lockout_seconds = 15 * 60
        if lockout_seconds > 0:
            entry["lockedUntil"] = current + lockout_seconds
        _email_failures[normalized] = entry
        locked_until = entry.get("lockedUntil")
        return {
            "isLocked": bool(locked_until and locked_until > current),
            "remainingSec": math.ceil(locked_until - current) if locked_until else 0,
        }


def is_email_locked(email: str, now: float | None = None) -> dict:
    normalized = _norm_email(email)
    if not normalized:
        return {"isLocked": False, "remainingSec": 0}
    current = time.time() if now is None else now
    with _email_lock:
        entry = _email_failures.get(normalized)
        locked_until = entry.get("lockedUntil") if entry else None
        if locked_until and current < locked_until:
            return {"isLocked": True, "remainingSec": math.ceil(locked_until - current)}
        return {"isLocked": False, "remainingSec": 0}


def clear_login_failures(email: str) -> None:
    normalized = _norm_email(email)
    if normalized:
        with _email_lock:
            _email_failures.pop(normalized, None)


def clear_all_login_failures() -> None:
    with _email_lock:
        _email_failures.clear()


# ---------------------------------------------------------------------------
# Middleware
# ---------------------------------------------------------------------------


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if not rate_limits_enabled():
            return await call_next(request)
        method = request.method.upper()
        if method == "OPTIONS":
            return await call_next(request)
        path = request.url.path
        env = _env()
        ip = client_ip(request)
        checks: list[tuple[FixedWindowLimiter, str]] = []

        if path == "/api/public" or path.startswith("/api/public/"):
            checks.append((public_api_limiter, PUBLIC_API_MESSAGE))
            if method == "POST" and path == "/api/public/chat":
                checks.append((public_chat_send_limiter, CHAT_SEND_MESSAGE))
            elif method == "GET" and path == "/api/public/chat/history":
                checks.append((public_chat_history_limiter, CHAT_HISTORY_MESSAGE))
            if method == "POST" and path == "/api/public/house-and-life/house-lead":
                checks.append((house_lead_form_limiter, HOUSE_LEAD_FORM_MESSAGE))
            elif method == "POST" and path == "/api/public/house-and-life/life-registration":
                checks.append((life_registration_limiter, LIFE_REGISTRATION_MESSAGE))

        if method == "POST" and path == "/api/auth/login":
            if env == "production":
                checks.append((login_ip_prod_limiter, LOGIN_IP_MESSAGE))
            elif not _is_local_ip(ip):
                checks.append((login_ip_dev_limiter, LOGIN_IP_MESSAGE))

        if method == "POST" and path == "/api/auth/register":
            checks.append((register_ip_limiter, REGISTER_MESSAGE))

        for limiter, message in checks:
            allowed, remaining, retry_after = limiter.allow(ip)
            if not allowed:
                return _too_many(message, limiter.limit, remaining, retry_after)
        return await call_next(request)
