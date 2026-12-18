"""Envelope lỗi và request id cho các endpoint chuẩn hlcp/1 (`/api/v1/analytics/*`, `/api/v1/affiliate/*`, `/api/v1/config/*`)."""

from __future__ import annotations

import re
import uuid

from fastapi.responses import JSONResponse

HLCP_PATH_PREFIXES = (
    "/api/v1/analytics/",
    "/api/v1/affiliate/",
    "/api/v1/config/",
)
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{8,128}$")


def is_hlcp_path(path: str | None) -> bool:
    value = str(path or "")
    return any(value.startswith(prefix) for prefix in HLCP_PATH_PREFIXES)


class HlcpError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        *,
        details: list[dict] | None = None,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.status_code = int(status_code)
        self.code = str(code or "invalid_request")
        self.message = str(message or "request failed")[:500]
        self.details = list(details or [])[:50]
        self.headers = dict(headers or {})


def request_id_for(request) -> str:
    existing = getattr(getattr(request, "state", None), "hlcp_request_id", None)
    if existing:
        return str(existing)
    header = ""
    if request is not None:
        header = str(request.headers.get("x-request-id") or "").strip()
    request_id = header if REQUEST_ID_PATTERN.match(header) else uuid.uuid4().hex
    if request is not None:
        try:
            request.state.hlcp_request_id = request_id
        except Exception:
            pass
    return request_id


def hlcp_error_content(code: str, message: str, request_id: str, details: list[dict] | None = None) -> dict:
    error: dict = {
        "code": str(code)[:64],
        "message": str(message)[:500] or "request failed",
        "request_id": request_id,
    }
    if details:
        error["details"] = list(details)[:50]
    return {"error": error}


def hlcp_error_response(request, exc: HlcpError) -> JSONResponse:
    request_id = request_id_for(request)
    headers = {"X-Request-Id": request_id}
    headers.update(exc.headers)
    return JSONResponse(
        status_code=exc.status_code,
        content=hlcp_error_content(exc.code, exc.message, request_id, exc.details),
        headers=headers,
    )


STATUS_CODE_DEFAULTS = {
    400: ("invalid_request", "invalid request"),
    401: ("unauthorized", "unauthorized"),
    403: ("forbidden", "forbidden"),
    404: ("not_found", "resource not found"),
    405: ("invalid_request", "method not allowed"),
    409: ("conflict_duplicate", "conflict"),
    413: ("payload_too_large", "payload too large"),
    422: ("invalid_event", "unprocessable entity"),
    429: ("rate_limited", "too many requests"),
    503: ("upstream_unavailable", "service unavailable"),
}


def generic_hlcp_error(status_code: int) -> tuple[str, str]:
    return STATUS_CODE_DEFAULTS.get(int(status_code), ("internal_error", "unexpected server error"))
