"""Service layer cho endpoint chuẩn hlcp/1: ingestion event/batch, config, placement."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..hlcp_errors import HlcpError
from ..models import AnalyticsEvent, iso, utcnow
from . import deal_vault
from .analytics import _is_test_host, event_provenance, hash_ip
from .hlcp_auth import HlcpAuth
from .hlcp_rollups import record_event_rollup
from .hlcp_schema import CLOCK_SKEW_SECONDS, validate_event
from .satellite_bridge import STATUS_MAP
from .services_registry import SERVICE_KEYS, get_service
from .site_config import get_brand_name


def _find_existing(db: Session, service_key: str, event_id: str) -> AnalyticsEvent | None:
    return (
        db.query(AnalyticsEvent)
        .filter(
            AnalyticsEvent.site_key == service_key,
            AnalyticsEvent.event_id == event_id,
        )
        .first()
    )


def _received_iso(event: AnalyticsEvent, fallback: datetime) -> str:
    return iso(event.received_at or event.occurred_at or fallback)


def _store_normalized(
    db: Session,
    normalized: dict,
    *,
    client_ip: str | None,
    now: datetime,
) -> tuple[dict, AnalyticsEvent | None]:
    service_key = normalized["service_key"]
    existing = _find_existing(db, service_key, normalized["event_id"])
    if existing is not None:
        if existing.payload_hash == normalized["payload_hash"]:
            return (
                {
                    "protocol": "hlcp/1",
                    "event_id": normalized["event_id"],
                    "status": "duplicate",
                    "received_at": _received_iso(existing, now),
                },
                existing,
            )
        raise HlcpError(
            409, "conflict_duplicate", "event_id already exists with different payload"
        )

    page = normalized["page"]
    obj = normalized["object"]
    attribution = normalized["attribution"]
    device = normalized["device"]
    metadata = dict(normalized["metadata"])
    if attribution.get("content") not in (None, ""):
        metadata.setdefault("utm_content", attribution["content"])
    if attribution.get("term") not in (None, ""):
        metadata.setdefault("utm_term", attribution["term"])

    occurred_at = normalized["occurred_at"]
    environment = normalized["environment"]
    page_host = str(page.get("host") or "")
    referrer_host = str(page.get("referrer_host") or "")
    clock_skew = abs((now - occurred_at).total_seconds()) > CLOCK_SKEW_SECONDS
    is_internal = bool(
        environment != "production"
        or _is_test_host(page_host)
        or _is_test_host(referrer_host)
    )
    event = AnalyticsEvent(
        occurred_at=occurred_at,
        received_at=now,
        site_key=service_key,
        session_id=normalized.get("session_id"),
        visitor_id=normalized.get("anonymous_id"),
        user_id=None,
        event_type=normalized["event_name"],
        event_id=normalized["event_id"],
        event_source=normalized["event_source"],
        environment=environment,
        clock_skew=clock_skew,
        is_internal=is_internal,
        is_smoke=False,
        payload_hash=normalized["payload_hash"],
        entity_type=obj.get("type"),
        entity_id=obj.get("id"),
        page_path=page.get("path"),
        referrer=referrer_host or None,
        utm_source=attribution.get("source"),
        utm_medium=attribution.get("medium"),
        utm_campaign=attribution.get("campaign"),
        device=device.get("class"),
        meta=metadata or None,
        ip_hash=hash_ip(client_ip) if client_ip else None,
    )
    provenance = event_provenance(event)
    event.is_smoke = provenance == "smoke"
    db.add(event)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = _find_existing(db, service_key, normalized["event_id"])
        if existing is not None and existing.payload_hash == normalized["payload_hash"]:
            return (
                {
                    "protocol": "hlcp/1",
                    "event_id": normalized["event_id"],
                    "status": "duplicate",
                    "received_at": _received_iso(existing, now),
                },
                existing,
            )
        raise HlcpError(
            409, "conflict_duplicate", "event_id already exists with different payload"
        )
    provenance = event_provenance(event)
    event.is_smoke = provenance == "smoke"
    record_event_rollup(db, event, provenance)
    ack = {
        "protocol": "hlcp/1",
        "event_id": normalized["event_id"],
        "status": "accepted",
        "received_at": iso(now),
    }
    return ack, event


def ingest_event(
    db: Session,
    auth: HlcpAuth,
    payload,
    *,
    client_ip: str | None,
    now: datetime | None = None,
) -> dict:
    received_now = now or utcnow()
    normalized = validate_event(
        payload, auth_mode=auth.mode, auth_service_key=auth.service_key
    )
    ack, _event = _store_normalized(
        db, normalized, client_ip=client_ip, now=received_now
    )
    db.commit()
    return ack


def ingest_batch(
    db: Session,
    auth: HlcpAuth,
    events: list[dict],
    *,
    client_ip: str | None,
    now: datetime | None = None,
) -> dict:
    results: list[dict] = []
    accepted = duplicate = rejected = 0
    for item in events:
        event_id = str(item.get("event_id") or "")
        received_now = now or utcnow()
        try:
            normalized = validate_event(
                item, auth_mode=auth.mode, auth_service_key=auth.service_key
            )
            ack, _event = _store_normalized(
                db, normalized, client_ip=client_ip, now=received_now
            )
            if ack["status"] == "accepted":
                db.commit()
                accepted += 1
            else:
                duplicate += 1
            results.append({"event_id": event_id, "status": ack["status"]})
        except HlcpError as exc:
            db.rollback()
            if exc.status_code == 403:
                raise
            rejected += 1
            error_code = exc.code if exc.code else "invalid_event"
            results.append(
                {
                    "event_id": event_id,
                    "status": "rejected",
                    "error_code": error_code,
                }
            )
    return {
        "protocol": "hlcp/1",
        "results": results,
        "accepted": accepted,
        "duplicate": duplicate,
        "rejected": rejected,
    }


def _safe_int(value) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        try:
            number = int(float(value))
        except (TypeError, ValueError):
            return None
    return number if number >= 0 else None


def _date_time_or_none(value) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return text


def build_hlcp_placement(
    db: Session, placement_code: str, auth: HlcpAuth | None = None
) -> dict:
    code = str(placement_code or "").strip()
    mapping = deal_vault.placement_map()
    if not code or code not in mapping:
        raise HlcpError(404, "not_found", "placement not found")
    owner_key = mapping[code]["service_key"]
    if auth is not None and auth.service_key != owner_key:
        raise HlcpError(
            403, "forbidden", "credential does not match placement service_key"
        )
    service = get_service(db, owner_key)
    features = (
        service.get("features")
        if service and isinstance(service.get("features"), dict)
        else {}
    )
    available = bool(
        service
        and service.get("status") == "active"
        and features.get("affiliate_placements")
    )
    items: list[dict] = []
    cart_id = None
    generated_at = None
    if available:
        widget, _etag = deal_vault.build_widget(db, code)
        cart = widget.get("cart") if isinstance(widget.get("cart"), dict) else None
        cart_id = cart.get("id") if cart else None
        generated_at = widget.get("generated_at")
        for row in (widget.get("items") or [])[:20]:
            product_id = str(row.get("id") or "")[:128]
            name = str(row.get("name") or "")[:300]
            click_url = str(row.get("click_url") or "")[:1000]
            if not product_id or not name or not click_url:
                continue
            stock = _safe_int(row.get("stock"))
            item: dict = {
                "product_id": product_id,
                "name": name,
                "click_url": click_url,
                "in_stock": True if stock is None else stock > 0,
            }
            shop_name = str(row.get("shop_name") or "").strip()[:200]
            if shop_name:
                item["shop_name"] = shop_name
            price = _safe_int(row.get("current_price"))
            if price is not None:
                item["price_vnd"] = price
            original = _safe_int(row.get("original_price"))
            if original is not None:
                item["original_price_vnd"] = original
            image = str(row.get("image") or "").strip()[:1000]
            if image:
                item["image_url"] = image
            expires = _date_time_or_none(row.get("promo_expires_at"))
            if expires:
                item["expires_at"] = expires
            items.append(item)
    updated_at = (
        generated_at.strip()
        if isinstance(generated_at, str) and generated_at.strip()
        else iso(utcnow())
    )
    return {
        "protocol": "hlcp/1",
        "placement_code": code,
        "service_key": owner_key,
        "cart_id": cart_id,
        "data_state": "real" if items else "empty",
        "items": items,
        "disclosure": deal_vault.DISCLOSURE[:500],
        "updated_at": updated_at,
    }


def build_config_payload(
    db: Session, service_key: str, auth: HlcpAuth | None = None
) -> dict:
    key = str(service_key or "").strip().lower()
    if auth is not None and key != auth.service_key:
        raise HlcpError(403, "forbidden", "credential does not match service_key")
    if key not in SERVICE_KEYS:
        raise HlcpError(404, "not_found", "service not found")
    service = get_service(db, key)
    if service is None:
        raise HlcpError(404, "not_found", "service not found")
    status = STATUS_MAP.get(service.get("status") or "", "disabled")
    config = service.get("config") if isinstance(service.get("config"), dict) else {}
    try:
        config_version = max(1, int(config.get("config_version") or 1))
    except (TypeError, ValueError):
        config_version = 1
    features = (
        service.get("features") if isinstance(service.get("features"), dict) else {}
    )
    affiliate_enabled = bool(features.get("affiliate_placements")) and status == "active"
    updated_at = service.get("updated_at")
    if not isinstance(updated_at, str) or not updated_at.strip():
        updated_at = iso(utcnow())
    payload: dict = {
        "protocol": "hlcp/1",
        "service_key": key,
        "service_status": status,
        "config_version": config_version,
        "updated_at": updated_at,
        "feature_flags": {"affiliate_placements": affiliate_enabled},
    }
    public_url = str(service.get("public_url") or "").strip()
    if public_url:
        payload["public_url"] = public_url
    admin_url = str(service.get("admin_url") or "").strip()
    if admin_url:
        payload["admin_url"] = admin_url
    brand_name = str(service.get("brand") or service.get("name") or key).strip()[:120]
    owner = str(get_brand_name(db) or "").strip()[:120]
    brand: dict = {}
    if brand_name:
        brand["name"] = brand_name
    if owner:
        brand["owner"] = owner
    if brand:
        payload["brand"] = brand
    payload["placements"] = [
        {"placement_code": row["code"], "enabled": affiliate_enabled}
        for row in deal_vault.placements_for(key)[:40]
    ]
    return payload
