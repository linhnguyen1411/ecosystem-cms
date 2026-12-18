"""Đọc manifest, kiểm tra registry/catalog, probe health và lưu lịch sử hlcp/1."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from ..hlcp_errors import HlcpError
from ..models import (
    AnalyticsEvent,
    ServiceHealthSample,
    ServiceManifest,
    iso,
    utcnow,
)
from . import deal_vault
from .analytics import event_provenance
from .common import parse_iso_datetime, saigon_iso
from .hlcp_schema import EVENT_CATALOG, validate_against_schema
from .services_registry import SERVICE_KEYS, get_service

MANIFEST_PATH = "/.well-known/house-life-service.json"
MANIFEST_TIMEOUT_SECONDS = 5.0
MANIFEST_STALE_AFTER = timedelta(days=7)
MANIFEST_UNREACHABLE_STALE_AFTER = timedelta(hours=24)

HEALTH_PATH = "/api/health"
HEALTH_HISTORY_DAYS = 30
HEALTH_DOWN_CONSECUTIVE = 3
HEALTH_TIMEOUT_SECONDS = 5.0
HEALTH_LATENCY_DEGRADED_MS = 1500.0
HEALTH_MAX_BODY_BYTES = 256 * 1024


def _default_fetcher(url: str) -> tuple[int, bytes]:
    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            "User-Agent": "ecosystem-cms-hlcp/1.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=MANIFEST_TIMEOUT_SECONDS) as response:  # noqa: S310
            status = int(getattr(response, "status", 200) or 200)
            body = response.read(HEALTH_MAX_BODY_BYTES)
            return status, body
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(HEALTH_MAX_BODY_BYTES)
        except Exception:  # noqa: BLE001
            body = b""
        return int(exc.code or 0), body


def _service_base_url(service: dict) -> str:
    public_url = str(service.get("public_url") or "").strip()
    if public_url:
        return public_url.rstrip("/")
    return ""


def _url_host(value) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        return (urlparse(text).hostname or "").lower()
    except ValueError:
        return ""


def _registry_host(service: dict) -> str:
    public_host = _url_host(service.get("public_url"))
    if public_host:
        return public_host
    domain = str(service.get("domain") or "").strip().lower()
    return domain


def _manifest_row(db: Session, service_key: str) -> ServiceManifest | None:
    return (
        db.query(ServiceManifest)
        .filter(ServiceManifest.service_key == service_key)
        .first()
    )


def _manifest_summary(payload: dict | None) -> dict | None:
    if not isinstance(payload, dict):
        return None
    keys = (
        "protocol",
        "service_key",
        "display_name",
        "environment",
        "version",
        "public_url",
        "admin_url",
        "health_url",
        "summary_url",
        "capabilities",
        "analytics_events",
        "affiliate_placements",
        "data_state",
        "updated_at",
    )
    return {key: payload.get(key) for key in keys if key in payload}


def _serialize_manifest_row(
    row: ServiceManifest | None, service_key: str, *, now: datetime | None = None
) -> dict:
    if row is None:
        return {
            "service_key": service_key,
            "status": "not_checked",
            "reason": None,
            "claimed_data_state": None,
            "effective_data_state": None,
            "warnings": [],
            "fetched_at": None,
            "last_valid_at": None,
            "manifest": None,
        }
    current = now or utcnow()
    payload = row.payload if isinstance(row.payload, dict) else None
    status = row.status
    reason = row.reason
    if status == "ok":
        stale = False
        if row.fetched_at is not None and (current - row.fetched_at) > MANIFEST_STALE_AFTER:
            stale = True
        if payload is not None:
            updated = parse_iso_datetime(payload.get("updated_at"))
            if updated is not None and (current - updated) > MANIFEST_STALE_AFTER:
                stale = True
        if stale:
            status = "stale"
            reason = "manifest_stale_7d"
    claimed = payload.get("data_state") if payload else None
    warnings = row.warnings if isinstance(row.warnings, list) else []
    return {
        "service_key": service_key,
        "status": status,
        "reason": reason,
        "claimed_data_state": claimed,
        "effective_data_state": row.effective_data_state,
        "warnings": list(warnings),
        "fetched_at": saigon_iso(row.fetched_at),
        "last_valid_at": saigon_iso(row.last_valid_at),
        "manifest": _manifest_summary(payload),
    }


def manifest_status(db: Session, service_key: str, *, now: datetime | None = None) -> dict:
    key = str(service_key or "").strip().lower()
    if key not in SERVICE_KEYS:
        raise HlcpError(404, "not_found", "service not found")
    return _serialize_manifest_row(_manifest_row(db, key), key, now=now)


def _has_non_real_sources(db: Session, service_key: str) -> tuple[bool, bool]:
    events = (
        db.query(AnalyticsEvent)
        .filter(AnalyticsEvent.site_key == service_key)
        .order_by(AnalyticsEvent.id.desc())
        .limit(500)
        .all()
    )
    has_real = False
    has_non_real = False
    for event in events:
        provenance = event_provenance(event)
        if provenance == "real":
            has_real = True
        else:
            has_non_real = True
    if not has_non_real:
        try:
            deals = deal_vault._load(db).get("deals") or {}
        except Exception:  # noqa: BLE001
            deals = {}
        for deal in deals.values():
            if not isinstance(deal, dict):
                continue
            if deal.get("service_key") == service_key and deal_vault.deal_is_test(deal):
                has_non_real = True
                break
    return has_real, has_non_real


def _effective_data_state(
    db: Session, service_key: str, claimed
) -> tuple[str | None, list[str]]:
    state = claimed if isinstance(claimed, str) else None
    warnings: list[str] = []
    if state == "real":
        has_real, has_non_real = _has_non_real_sources(db, service_key)
        if has_non_real and not has_real:
            state = "demo"
            warnings.append("data_state_downgraded")
        elif has_non_real and has_real:
            state = "partial"
            warnings.append("data_state_downgraded")
    return state, warnings


def _validate_manifest_payload(
    db: Session, service_key: str, service: dict, payload
) -> tuple[str | None, str | None, list[str], str | None]:
    """Trả (status, reason, warnings, effective_data_state). status None nghĩa là hợp lệ."""
    if not isinstance(payload, dict):
        return "invalid", "manifest_invalid", ["payload must be a JSON object"], None
    if "protocol" in payload and payload.get("protocol") != "hlcp/1":
        return "invalid", "version_unsupported", ["protocol must be hlcp/1"], None
    details = validate_against_schema("service-manifest.schema.json", payload)
    if details:
        warnings = [f"{item.get('field')}: {item.get('reason')}" for item in details[:20]]
        return "invalid", "manifest_invalid", warnings, None
    if payload.get("service_key") != service_key:
        return "invalid", "manifest_mismatch", ["service_key_mismatch"], None

    registry_host = _registry_host(service)
    manifest_host = _url_host(payload.get("public_url"))
    if registry_host and manifest_host and manifest_host != registry_host:
        return "invalid", "manifest_mismatch", ["public_url_mismatch"], None
    health_host = _url_host(payload.get("health_url"))
    if health_host and manifest_host and health_host != manifest_host:
        return "invalid", "manifest_mismatch", ["health_url_mismatch"], None
    summary_url = payload.get("summary_url")
    if summary_url:
        summary_host = _url_host(summary_url)
        if manifest_host and summary_host and summary_host != manifest_host:
            return "invalid", "manifest_mismatch", ["summary_url_mismatch"], None
    capabilities = payload.get("capabilities") or []
    if "summary" in capabilities and not summary_url:
        return "invalid", "manifest_invalid", ["summary_url_required"], None

    events = payload.get("analytics_events") or []
    if any(name not in EVENT_CATALOG for name in events):
        return "invalid", "manifest_invalid", ["analytics_events_not_in_catalog"], None
    placements = deal_vault.placement_map()
    declared_placements = payload.get("affiliate_placements") or []
    if any(code not in placements for code in declared_placements):
        return "invalid", "manifest_invalid", ["affiliate_placements_not_in_catalog"], None

    effective, warnings = _effective_data_state(db, service_key, payload.get("data_state"))
    return None, None, warnings, effective


def _save_manifest(
    db: Session,
    row: ServiceManifest | None,
    service_key: str,
    *,
    status: str,
    reason: str | None,
    payload: dict | None,
    effective_data_state: str | None,
    warnings: list[str],
    fetched_at: datetime,
    last_valid_at: datetime | None,
) -> ServiceManifest:
    now = utcnow()
    if row is None:
        row = ServiceManifest(
            service_key=service_key,
            status=status,
            reason=reason,
            payload=payload,
            effective_data_state=effective_data_state,
            warnings=warnings,
            fetched_at=fetched_at,
            last_valid_at=last_valid_at,
            updated_at=now,
        )
        db.add(row)
    else:
        row.status = status
        row.reason = reason
        row.payload = payload
        row.effective_data_state = effective_data_state
        row.warnings = warnings
        row.fetched_at = fetched_at
        row.last_valid_at = last_valid_at
        row.updated_at = now
    db.commit()
    db.refresh(row)
    return row


def refresh_manifest(
    db: Session,
    service_key: str,
    *,
    fetcher=None,
    now: datetime | None = None,
) -> dict:
    key = str(service_key or "").strip().lower()
    if key not in SERVICE_KEYS:
        raise HlcpError(404, "not_found", "service not found")
    service = get_service(db, key)
    if service is None:
        raise HlcpError(404, "not_found", "service not found")
    current = now or utcnow()
    existing = _manifest_row(db, key)
    base = _service_base_url(service)
    if not base:
        row = _save_manifest(
            db,
            existing,
            key,
            status="unreachable",
            reason="public_url_missing",
            payload=existing.payload if existing else None,
            effective_data_state=existing.effective_data_state if existing else None,
            warnings=["public_url_missing"],
            fetched_at=current,
            last_valid_at=existing.last_valid_at if existing else None,
        )
        return _serialize_manifest_row(row, key, now=current)

    url = f"{base}{MANIFEST_PATH}"
    fetch = fetcher or _default_fetcher
    try:
        result = fetch(url)
        if not (isinstance(result, tuple) and len(result) == 2):
            raise ValueError("invalid fetch result")
        http_status, body = result
        http_status = int(http_status or 0)
    except Exception:  # noqa: BLE001
        status, reason = _failure_status(existing, current, "network_error")
        row = _save_manifest(
            db,
            existing,
            key,
            status=status,
            reason=reason,
            payload=existing.payload if existing else None,
            effective_data_state=existing.effective_data_state if existing else None,
            warnings=[reason] if reason else ["network_error"],
            fetched_at=current,
            last_valid_at=existing.last_valid_at if existing else None,
        )
        return _serialize_manifest_row(row, key, now=current)

    if not (200 <= http_status < 300):
        reason = f"http_{http_status}" if http_status else "network_error"
        status, stored_reason = _failure_status(existing, current, reason)
        row = _save_manifest(
            db,
            existing,
            key,
            status=status,
            reason=stored_reason,
            payload=existing.payload if existing else None,
            effective_data_state=existing.effective_data_state if existing else None,
            warnings=[reason],
            fetched_at=current,
            last_valid_at=existing.last_valid_at if existing else None,
        )
        return _serialize_manifest_row(row, key, now=current)

    try:
        if isinstance(body, bytes):
            text = body.decode("utf-8")
        else:
            text = str(body or "")
        payload = json.loads(text)
    except (UnicodeDecodeError, ValueError, TypeError, RecursionError):
        row = _save_manifest(
            db,
            existing,
            key,
            status="invalid",
            reason="manifest_invalid",
            payload=existing.payload if existing else None,
            effective_data_state=existing.effective_data_state if existing else None,
            warnings=["invalid_json"],
            fetched_at=current,
            last_valid_at=existing.last_valid_at if existing else None,
        )
        return _serialize_manifest_row(row, key, now=current)

    status, reason, warnings, effective = _validate_manifest_payload(
        db, key, service, payload
    )
    if status is not None:
        row = _save_manifest(
            db,
            existing,
            key,
            status=status,
            reason=reason,
            payload=existing.payload if existing else None,
            effective_data_state=existing.effective_data_state if existing else None,
            warnings=warnings,
            fetched_at=current,
            last_valid_at=existing.last_valid_at if existing else None,
        )
        return _serialize_manifest_row(row, key, now=current)

    row = _save_manifest(
        db,
        existing,
        key,
        status="ok",
        reason=None,
        payload=payload,
        effective_data_state=effective,
        warnings=warnings,
        fetched_at=current,
        last_valid_at=current,
    )
    return _serialize_manifest_row(row, key, now=current)


def _failure_status(
    existing: ServiceManifest | None, now: datetime, reason: str
) -> tuple[str, str]:
    last_valid_at = existing.last_valid_at if existing else None
    last_attempt = (
        (existing.fetched_at or existing.updated_at) if existing is not None else None
    )
    if last_valid_at is not None and (now - last_valid_at) > MANIFEST_UNREACHABLE_STALE_AFTER:
        return "stale", "unreachable_over_24h"
    if (
        last_valid_at is None
        and last_attempt is not None
        and (now - last_attempt) > MANIFEST_UNREACHABLE_STALE_AFTER
    ):
        return "stale", "unreachable_over_24h"
    return "unreachable", reason


def refresh_all_manifests(
    db: Session, *, fetcher=None, now: datetime | None = None
) -> dict:
    results = {}
    for key in SERVICE_KEYS:
        try:
            results[key] = refresh_manifest(db, key, fetcher=fetcher, now=now)
        except HlcpError as exc:
            results[key] = {
                "service_key": key,
                "status": "unreachable",
                "reason": exc.code,
                "manifest": None,
            }
    return results


# ---------------------------------------------------------------------------
# Health probe theo hlcp/1
# ---------------------------------------------------------------------------


def _health_target_url(db: Session, service_key: str, service: dict) -> str:
    row = _manifest_row(db, service_key)
    if row is not None and isinstance(row.payload, dict):
        health_url = str(row.payload.get("health_url") or "").strip()
        if health_url.startswith("https://"):
            return health_url
    base = _service_base_url(service)
    if base:
        return f"{base}{HEALTH_PATH}"
    return ""


def _record_health_sample(
    db: Session,
    service_key: str,
    *,
    status: str,
    http_status: int | None,
    latency_ms: float | None,
    payload: dict | None,
    error: str | None,
    now: datetime,
) -> ServiceHealthSample:
    sample = ServiceHealthSample(
        service_key=service_key,
        status=status,
        http_status=http_status,
        latency_ms=round(latency_ms, 2) if latency_ms is not None else None,
        payload=payload,
        error=error[:200] if error else None,
        checked_at=now,
        created_at=now,
    )
    db.add(sample)
    cutoff = now - timedelta(days=HEALTH_HISTORY_DAYS)
    db.query(ServiceHealthSample).filter(
        ServiceHealthSample.service_key == service_key,
        ServiceHealthSample.checked_at < cutoff,
    ).delete(synchronize_session=False)
    db.commit()
    db.refresh(sample)
    return sample


def _recent_health_samples(
    db: Session, service_key: str, *, limit: int = HEALTH_DOWN_CONSECUTIVE
) -> list[ServiceHealthSample]:
    return (
        db.query(ServiceHealthSample)
        .filter(ServiceHealthSample.service_key == service_key)
        .order_by(ServiceHealthSample.checked_at.desc(), ServiceHealthSample.id.desc())
        .limit(limit)
        .all()
    )


def _aggregate_health(samples: list[ServiceHealthSample]) -> dict:
    if not samples:
        return {
            "status": "not_checked",
            "checked_at": None,
            "http_status": None,
            "latency_ms": None,
            "error": None,
            "consecutive_errors": 0,
        }
    latest = samples[0]
    consecutive_errors = 0
    for sample in samples:
        if sample.error and sample.payload is None:
            consecutive_errors += 1
        else:
            break
    latency_ms = (
        float(latest.latency_ms) if latest.latency_ms is not None else None
    )
    payload = latest.payload if isinstance(latest.payload, dict) else None
    if payload is not None and latest.error is None:
        declared = str(payload.get("status") or latest.status or "degraded")
        status = declared if declared in ("ok", "degraded", "down") else "degraded"
        if status == "ok" and len(samples) >= HEALTH_DOWN_CONSECUTIVE:
            slow = all(
                sample.latency_ms is not None
                and float(sample.latency_ms) > HEALTH_LATENCY_DEGRADED_MS
                for sample in samples
            )
            if slow:
                status = "degraded"
    elif latest.error and latest.payload is None:
        status = "down" if consecutive_errors >= HEALTH_DOWN_CONSECUTIVE else "degraded"
    else:
        status = latest.status if latest.status in ("ok", "degraded", "down") else "degraded"
    return {
        "status": status,
        "checked_at": saigon_iso(latest.checked_at),
        "http_status": latest.http_status,
        "latency_ms": latency_ms,
        "error": latest.error,
        "consecutive_errors": consecutive_errors,
    }


def latest_hlcp_health(
    db: Session, service_key: str, *, now: datetime | None = None
) -> dict:
    key = str(service_key or "").strip().lower()
    if key not in SERVICE_KEYS:
        raise HlcpError(404, "not_found", "service not found")
    current = now or utcnow()
    samples = _recent_health_samples(db, key, limit=HEALTH_DOWN_CONSECUTIVE)
    summary = _aggregate_health(samples)
    start = current - timedelta(days=HEALTH_HISTORY_DAYS)
    samples_30d = (
        db.query(ServiceHealthSample)
        .filter(
            ServiceHealthSample.service_key == key,
            ServiceHealthSample.checked_at >= start,
        )
        .count()
    )
    return {
        "service_key": key,
        **summary,
        "samples_30d": samples_30d,
        "history_days": HEALTH_HISTORY_DAYS,
    }


def health_history(
    db: Session, service_key: str, *, days: int = HEALTH_HISTORY_DAYS, now: datetime | None = None
) -> dict:
    key = str(service_key or "").strip().lower()
    if key not in SERVICE_KEYS:
        raise HlcpError(404, "not_found", "service not found")
    current = now or utcnow()
    window = max(1, min(int(days or HEALTH_HISTORY_DAYS), 90))
    start = current - timedelta(days=window)
    rows = (
        db.query(ServiceHealthSample)
        .filter(
            ServiceHealthSample.service_key == key,
            ServiceHealthSample.checked_at >= start,
        )
        .order_by(ServiceHealthSample.checked_at.asc(), ServiceHealthSample.id.asc())
        .all()
    )
    return {
        "service_key": key,
        "days": window,
        "samples": [
            {
                "status": row.status,
                "http_status": row.http_status,
                "latency_ms": float(row.latency_ms) if row.latency_ms is not None else None,
                "error": row.error,
                "checked_at": saigon_iso(row.checked_at),
            }
            for row in rows
        ],
    }


def probe_service_health(
    db: Session,
    service_key: str,
    *,
    fetcher=None,
    now: datetime | None = None,
) -> dict:
    key = str(service_key or "").strip().lower()
    if key not in SERVICE_KEYS:
        raise HlcpError(404, "not_found", "service not found")
    service = get_service(db, key)
    if service is None:
        raise HlcpError(404, "not_found", "service not found")
    current = now or utcnow()
    target = _health_target_url(db, key, service)
    if not target:
        return {
            "service_key": key,
            "status": "not_connected",
            "reason": "health_url_missing",
            "http_status": None,
            "latency_ms": None,
            "error": None,
            "checked_at": None,
            "consecutive_errors": 0,
            "payload": None,
        }
    fetch = fetcher or _default_fetcher
    started = time.perf_counter()
    try:
        result = fetch(target)
        if not (isinstance(result, tuple) and len(result) == 2):
            raise ValueError("invalid fetch result")
        http_status, body = result
        http_status = int(http_status or 0)
    except Exception as exc:  # noqa: BLE001
        elapsed = (time.perf_counter() - started) * 1000
        error = f"{exc.__class__.__name__}: {str(exc)[:120]}".strip()
        sample = _record_health_sample(
            db,
            key,
            status="down",
            http_status=None,
            latency_ms=elapsed,
            payload=None,
            error=error or "network_error",
            now=current,
        )
        return _health_probe_result(db, key, sample)
    elapsed = (time.perf_counter() - started) * 1000

    parsed = None
    if isinstance(body, bytes):
        try:
            parsed = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            parsed = None
    elif body:
        try:
            parsed = json.loads(str(body))
        except ValueError:
            parsed = None

    valid_payload = None
    error = None
    observed = "degraded"
    if isinstance(parsed, dict) and not validate_against_schema(
        "health.schema.json", parsed
    ):
        if parsed.get("service_key") == key:
            valid_payload = parsed
            observed = str(parsed.get("status") or "degraded")
        else:
            error = "service_key_mismatch"
    elif not (200 <= http_status < 300):
        observed = "down" if http_status >= 500 else "degraded"
        error = f"http_{http_status}" if http_status else "network_error"
    else:
        error = "invalid_health_payload"

    if not (200 <= http_status < 300):
        if valid_payload is not None:
            observed = "down" if (http_status >= 500 or observed == "down") else observed
        error = f"http_{http_status}" if http_status else "network_error"

    sample = _record_health_sample(
        db,
        key,
        status=observed,
        http_status=http_status,
        latency_ms=elapsed,
        payload=valid_payload,
        error=error,
        now=current,
    )
    return _health_probe_result(db, key, sample)


def _health_probe_result(
    db: Session, service_key: str, sample: ServiceHealthSample
) -> dict:
    samples = _recent_health_samples(db, service_key, limit=HEALTH_DOWN_CONSECUTIVE)
    summary = _aggregate_health(samples)
    return {
        "service_key": service_key,
        **summary,
        "observed_status": sample.status,
        "sample_checked_at": saigon_iso(sample.checked_at),
        "payload": sample.payload if isinstance(sample.payload, dict) else None,
    }
