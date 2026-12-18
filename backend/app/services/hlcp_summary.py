"""CMS đọc summary hlcp/1 từ vệ tinh bằng HMAC service-to-service, cache bản gần nhất/stale.

CMS chỉ gọi `GET /api/cms/summary` công khai của vệ tinh (không chọc database nghiệp vụ, không dùng
token owner). Lỗi/timeout không xóa số đã lưu: giữ bản gần nhất, đánh dấu `stale` và hiển thị cả
nguồn CMS events lẫn summary vệ tinh.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid
from datetime import timedelta
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from .common import parse_iso_datetime, saigon_iso
from .hlcp_auth import build_signature
from .hlcp_registry import _manifest_row, _service_base_url, _url_host
from .hlcp_schema import validate_against_schema
from .json_store import get_json_setting, set_json_setting
from ..models import utcnow

SUMMARY_PATH = "/api/cms/summary"
SUMMARY_SETTING_KEY = "hlcp_summary_v1"
SUMMARY_TIMEOUT_SECONDS = 5.0
SUMMARY_CACHE_TTL_SECONDS = 60
SUMMARY_MAX_BODY_BYTES = 256 * 1024
SUMMARY_CALLER_SERVICE_KEY = "houseandlife"

REGISTERED_SUMMARY_METRICS = frozenset(
    {
        "visits",
        "page_views",
        "signups",
        "active_users",
        "conversions",
        "affiliate_clicks",
        "leads_submitted",
        "clubs_created",
        "matches_recorded",
        "tournaments_created",
        "parent_signups",
        "orders_submitted",
        "order_value_vnd",
        "games_started",
        "games_completed",
    }
)


def _stored(db: Session) -> dict:
    data = get_json_setting(db, SUMMARY_SETTING_KEY, {"by_service": {}})
    by_service = data.get("by_service") if isinstance(data.get("by_service"), dict) else {}
    return {"by_service": by_service}


def clear_summary_cache(db: Session) -> None:
    set_json_setting(db, SUMMARY_SETTING_KEY, {"by_service": {}})
    db.commit()


def _save_entry(db: Session, service_key: str, entry: dict) -> None:
    store = _stored(db)
    by_service = dict(store["by_service"])
    by_service[service_key] = entry
    set_json_setting(db, SUMMARY_SETTING_KEY, {"by_service": by_service})
    db.commit()


def _summary_secret(service_key: str) -> str:
    return str(
        os.environ.get(f"HLCP_{service_key.upper()}_HMAC_SECRET") or ""
    ).strip()


def _summary_target(db: Session, service_key: str, service: dict) -> str:
    row = _manifest_row(db, service_key)
    if row is not None and isinstance(row.payload, dict):
        summary_url = str(row.payload.get("summary_url") or "").strip()
        if summary_url.startswith("https://"):
            manifest_host = _url_host(row.payload.get("public_url")) or _url_host(service.get("public_url"))
            if not manifest_host or _url_host(summary_url) == manifest_host:
                return summary_url
    base = _service_base_url(service)
    if base:
        return f"{base}{SUMMARY_PATH}"
    return ""


def _default_http_get(url: str, headers: dict, timeout: float) -> tuple[int, bytes]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(url, method="GET", headers=headers)
    try:
        with opener.open(request, timeout=timeout) as response:  # noqa: S310
            status = int(getattr(response, "status", 200) or 200)
            body = response.read(SUMMARY_MAX_BODY_BYTES)
            return status, body
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(SUMMARY_MAX_BODY_BYTES)
        except Exception:  # noqa: BLE001
            body = b""
        return int(exc.code or 0), body


def _signed_headers(secret: str, url: str) -> dict:
    timestamp = utcnow().isoformat() + "Z"
    nonce = uuid.uuid4().hex
    path = urlparse(url).path or SUMMARY_PATH
    signature = build_signature(secret, timestamp, "GET", path, b"")
    return {
        "Accept": "application/json",
        "User-Agent": "ecosystem-cms-hlcp-summary/1.0",
        "X-HLCP-Service-Key": SUMMARY_CALLER_SERVICE_KEY,
        "X-HLCP-Timestamp": timestamp,
        "X-HLCP-Nonce": nonce,
        "X-HLCP-Signature": signature,
    }


def _validate_payload(service_key: str, period_from: str, period_to: str, payload) -> str | None:
    if not isinstance(payload, dict):
        return "invalid_summary_payload"
    details = validate_against_schema("summary.schema.json", payload)
    if details:
        return "invalid_summary_payload"
    if payload.get("service_key") != service_key:
        return "service_key_mismatch"
    if payload.get("period_from") != period_from or payload.get("period_to") != period_to:
        return "period_mismatch"
    metrics = payload.get("metrics")
    if not isinstance(metrics, dict):
        return "invalid_summary_payload"
    if any(metric not in REGISTERED_SUMMARY_METRICS for metric in metrics):
        return "metric_not_in_catalog"
    return None


def _summary_note(status: str, *, service_key: str, stale: bool, error: str | None, period_match: bool, last_good_at: str | None) -> str:
    if status == "ok":
        return (
            "Summary vệ tinh lấy trực tiếp qua GET /api/cms/summary (HMAC service-to-service); "
            "nguồn chuẩn cho đăng ký/câu lạc bộ/trận đấu/đơn hàng."
        )
    if status == "stale":
        parts = [
            f"Không cập nhật được summary vệ tinh ({error or 'network_error'}); "
            f"đang hiển thị bản gần nhất lúc {last_good_at or '(không rõ)'} và đánh dấu stale."
        ]
        if not period_match:
            parts.append("Bản gần nhất thuộc kỳ khác kỳ đang xem.")
        parts.append("Không xóa số liệu đã lưu trước đó.")
        return " ".join(parts)
    if status == "not_configured":
        return (
            f"Chưa cấu hình secret HMAC service-to-service cho dịch vụ {service_key} "
            "(biến môi trường HLCP_<SERVICE>_HMAC_SECRET); chưa gọi summary vệ tinh."
        )
    if status == "not_connected":
        return "Chưa cấu hình URL công khai/summary cho dịch vụ; chưa gọi summary vệ tinh."
    if status == "invalid":
        return f"Summary vệ tinh trả payload không hợp lệ ({error or 'invalid'}); không dùng làm số liệu."
    return f"Chưa gọi được summary vệ tinh ({error or 'network_error'}); chưa có số liệu từ nguồn này."


def _serialize(
    service_key: str,
    *,
    status: str,
    target: str | None,
    period_from: str,
    period_to: str,
    entry: dict | None,
    cached: bool,
    error: str | None,
) -> dict:
    entry = entry if isinstance(entry, dict) else {}
    summary = entry.get("summary") if isinstance(entry.get("summary"), dict) else None
    summary_from = summary.get("period_from") if summary else None
    summary_to = summary.get("period_to") if summary else None
    period_match = bool(
        summary and summary_from == period_from and summary_to == period_to
    )
    stale = status == "stale"
    return {
        "status": status,
        "source": "satellite_summary",
        "source_label": "Summary vệ tinh (GET /api/cms/summary)",
        "endpoint": target or entry.get("endpoint") or None,
        "requested_period_from": period_from,
        "requested_period_to": period_to,
        "period_from": summary_from or period_from,
        "period_to": summary_to or period_to,
        "period_match": period_match,
        "data_state": summary.get("data_state") if summary else None,
        "updated_at": summary.get("updated_at") if summary else None,
        "fetched_at": entry.get("last_good_at"),
        "last_good_at": entry.get("last_good_at"),
        "last_attempt_at": entry.get("last_attempt_at"),
        "stale": stale,
        "cached": bool(cached),
        "error": error,
        "metrics": summary.get("metrics") if summary else None,
        "note": _summary_note(
            status,
            service_key=service_key,
            stale=stale,
            error=error,
            period_match=period_match,
            last_good_at=entry.get("last_good_at"),
        ),
    }


def _is_fresh(entry: dict | None, period_from: str, period_to: str, now) -> bool:
    if not isinstance(entry, dict):
        return False
    last_attempt = parse_iso_datetime(entry.get("last_attempt_at"))
    if last_attempt is None:
        return False
    if (now - last_attempt) > timedelta(seconds=SUMMARY_CACHE_TTL_SECONDS):
        return False
    attempted_period = entry.get("attempted_period") if isinstance(entry.get("attempted_period"), dict) else {}
    return attempted_period.get("from") == period_from and attempted_period.get("to") == period_to


def summary_snapshot(
    db: Session,
    service_key: str,
    service: dict,
    *,
    period_from: str,
    period_to: str,
    fetcher=None,
    now=None,
    force: bool = False,
) -> dict:
    key = str(service_key or "").strip().lower()
    current = now or utcnow()
    stored = _stored(db)["by_service"].get(key)
    entry = stored if isinstance(stored, dict) else {}

    target = _summary_target(db, key, service)
    if not target:
        if entry.get("summary"):
            return _serialize(
                key,
                status="stale",
                target=None,
                period_from=period_from,
                period_to=period_to,
                entry=entry,
                cached=True,
                error="summary_url_missing",
            )
        return _serialize(
            key,
            status="not_connected",
            target=None,
            period_from=period_from,
            period_to=period_to,
            entry=entry,
            cached=False,
            error="summary_url_missing",
        )

    secret = _summary_secret(key)
    if not secret:
        if entry.get("summary"):
            return _serialize(
                key,
                status="stale",
                target=target,
                period_from=period_from,
                period_to=period_to,
                entry=entry,
                cached=True,
                error="hmac_secret_missing",
            )
        return _serialize(
            key,
            status="not_configured",
            target=target,
            period_from=period_from,
            period_to=period_to,
            entry=entry,
            cached=False,
            error="hmac_secret_missing",
        )

    if not force and _is_fresh(entry, period_from, period_to, current):
        last_ok = bool(entry.get("last_attempt_ok"))
        summary = entry.get("summary") if isinstance(entry.get("summary"), dict) else None
        if last_ok and summary:
            return _serialize(
                key,
                status="ok",
                target=target,
                period_from=period_from,
                period_to=period_to,
                entry=entry,
                cached=True,
                error=None,
            )
        if summary:
            return _serialize(
                key,
                status="stale",
                target=target,
                period_from=period_from,
                period_to=period_to,
                entry=entry,
                cached=True,
                error=entry.get("last_error"),
            )
        return _serialize(
            key,
            status="invalid" if entry.get("last_error") in ("invalid_summary_payload", "service_key_mismatch", "period_mismatch", "metric_not_in_catalog") else "unreachable",
            target=target,
            period_from=period_from,
            period_to=period_to,
            entry=entry,
            cached=True,
            error=entry.get("last_error"),
        )

    url = target
    query = f"from={period_from}&to={period_to}"
    fetch_url = f"{url}{'&' if '?' in url else '?'}{query}"
    headers = _signed_headers(secret, url)
    fetch = fetcher or _default_http_get
    attempt_at = saigon_iso(current)
    next_entry = dict(entry)
    next_entry["endpoint"] = target
    next_entry["last_attempt_at"] = attempt_at
    next_entry["attempted_period"] = {"from": period_from, "to": period_to}
    error: str | None = None
    payload: dict | None = None
    try:
        result = fetch(fetch_url, headers, SUMMARY_TIMEOUT_SECONDS)
        if not (isinstance(result, tuple) and len(result) == 2):
            raise ValueError("invalid fetch result")
        http_status, body = result
        http_status = int(http_status or 0)
        if not (200 <= http_status < 300):
            error = f"http_{http_status}" if http_status else "network_error"
        else:
            if isinstance(body, bytes):
                text = body.decode("utf-8")
            else:
                text = str(body or "")
            parsed = json.loads(text)
            error = _validate_payload(key, period_from, period_to, parsed)
            if error is None:
                payload = parsed
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, (UnicodeDecodeError, ValueError, TypeError, RecursionError)):
            error = error or "invalid_summary_payload"
        else:
            message = str(exc).replace("\n", " ")[:120]
            error = error or f"{exc.__class__.__name__}: {message}".strip()

    if payload is not None:
        next_entry["summary"] = payload
        next_entry["last_good_at"] = saigon_iso(current)
        next_entry["last_attempt_ok"] = True
        next_entry["last_error"] = None
        _save_entry(db, key, next_entry)
        return _serialize(
            key,
            status="ok",
            target=target,
            period_from=period_from,
            period_to=period_to,
            entry=next_entry,
            cached=False,
            error=None,
        )

    next_entry["last_attempt_ok"] = False
    next_entry["last_error"] = error or "network_error"
    _save_entry(db, key, next_entry)
    has_good = isinstance(next_entry.get("summary"), dict) and bool(next_entry.get("summary"))
    status = "stale" if has_good else ("invalid" if (error or "").startswith("invalid") or error in ("service_key_mismatch", "period_mismatch", "metric_not_in_catalog") else "unreachable")
    return _serialize(
        key,
        status=status,
        target=target,
        period_from=period_from,
        period_to=period_to,
        entry=next_entry,
        cached=False,
        error=next_entry["last_error"],
    )


def summary_reconciliation(totals_payload: dict, snapshot: dict) -> dict:
    metrics = snapshot.get("metrics") if isinstance(snapshot.get("metrics"), dict) else {}
    rows = []

    def compare(metric_name: str, cms_metric: str, cms_value) -> None:
        summary_value = metrics.get(metric_name)
        if summary_value is None:
            return
        if not isinstance(summary_value, int):
            return
        cms_int = int(cms_value or 0)
        rows.append(
            {
                "metric": metric_name,
                "cms_events": {
                    "source": "cms_events",
                    "source_label": "CMS events (hlcp/1 ingestion)",
                    "metric": cms_metric,
                    "value": cms_int,
                },
                "satellite_summary": {
                    "source": "satellite_summary",
                    "source_label": "Summary vệ tinh (GET /api/cms/summary)",
                    "metric": metric_name,
                    "value": summary_value,
                },
                "match": cms_int == summary_value,
                "delta": summary_value - cms_int,
            }
        )

    compare("visits", "visitors", totals_payload.get("visitors"))
    compare("page_views", "views", totals_payload.get("views"))
    compare("affiliate_clicks", "affiliate_clicks", totals_payload.get("affiliate_clicks"))
    return {
        "method_note": (
            "Chỉ đối chiếu nhóm số liệu CMS events là nguồn chuẩn (visits, views, affiliate clicks); "
            "nếu lệch, dashboard hiển thị cả hai nguồn kèm nhãn, không tự chọn một bên. "
            "Đăng ký/câu lạc bộ/trận đấu/đơn hàng do summary vệ tinh là nguồn chuẩn, chỉ hiển thị "
            "theo nhãn summary."
        ),
        "rows": rows,
        "has_discrepancy": any(not row["match"] for row in rows),
    }
