"""Báo cáo, dashboard và sức khỏe cho CMS dịch vụ (BĐS, V-Arena, IQ Kids, Nông Sản Xanh)."""

from __future__ import annotations

import os
import shutil
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..models import AffiliateLink, AffiliateProduct, AnalyticsEvent, utcnow
from ..responses import raise_error
from .affiliate_meta import get_all_link_meta, public_meta_fields, revenue_summary
from .analytics import (
    channel_from_event,
    event_provenance,
    is_view_event,
    source_from_event,
)
from .common import iso_or_none
from .content_plan import get_content_plan, plan_summary
from .json_store import get_json_setting, set_json_setting
from .reports import _parse_period, _period_payload
from .services_registry import SERVICE_KEYS, get_service, list_services, normalize_service_key

HEALTH_KEY = "service_health_v1"
HEALTH_TIMEOUT_SECONDS = 1.5
REPORT_GROUPS = {
    "day",
    "week",
    "service",
    "channel",
    "source",
    "device",
    "content",
    "utility",
    "affiliate_link",
    "page",
}


def _new_bucket() -> dict:
    return {
        "events": 0,
        "views": 0,
        "actions": 0,
        "cta_clicks": 0,
        "utility_uses": 0,
        "affiliate_clicks": 0,
        "leads": 0,
        "call_clicks": 0,
        "zalo_clicks": 0,
        "real_events": 0,
        "sample_events": 0,
        "sample_views": 0,
        "sample_actions": 0,
    }


def _bump(bucket: dict, event: AnalyticsEvent) -> None:
    bucket["events"] += 1
    provenance = event_provenance(event)
    bucket[f"{provenance}_events"] += 1
    if is_view_event(event.event_type):
        if provenance == "sample":
            bucket["sample_views"] += 1
            return
        bucket["views"] += 1
        return
    if provenance == "sample":
        bucket["sample_actions"] += 1
        return
    bucket["actions"] += 1
    if event.event_type == "cta_click":
        bucket["cta_clicks"] += 1
    elif event.event_type == "utility_use":
        bucket["utility_uses"] += 1
    elif event.event_type == "affiliate_click":
        bucket["affiliate_clicks"] += 1
    elif event.event_type == "lead_submit":
        bucket["leads"] += 1
    elif event.event_type == "call_click":
        bucket["call_clicks"] += 1
        bucket["cta_clicks"] += 1
    elif event.event_type == "zalo_click":
        bucket["zalo_clicks"] += 1
        bucket["cta_clicks"] += 1
    elif event.event_type == "messenger_click":
        bucket["cta_clicks"] += 1


def _finalize(bucket: dict, *, visitors: int | None = None) -> dict:
    result = dict(bucket)
    views = result.get("views", 0)
    contacts = result.get("call_clicks", 0) + result.get("zalo_clicks", 0) + result.get("leads", 0)
    result["contacts"] = contacts
    result["contact_rate"] = round(contacts / views, 4) if views else 0
    result["lead_rate"] = round(result.get("leads", 0) / views, 4) if views else 0
    real_events = result.get("real_events", 0)
    sample_events = result.get("sample_events", 0)
    result["data_status"] = (
        "real" if real_events > 0 else ("sample" if sample_events > 0 else "not_connected")
    )
    if visitors is not None:
        result["visitors"] = visitors
    return result


def _data_note(status: str, real_events: int, sample_events: int) -> str:
    if status == "real":
        if sample_events:
            return (
                f"Có {real_events} sự kiện thật và {sample_events} sự kiện mẫu (seeded); "
                "số liệu mẫu được tách riêng, không cộng vào kết luận thật."
            )
        return f"Có {real_events} sự kiện đo lường thật trong kỳ."
    if status == "sample":
        return (
            f"Chỉ có {sample_events} sự kiện mẫu (seeded), chưa nối dữ liệu đo lường thật của dịch vụ."
        )
    return "Chưa có sự kiện đo lường nào cho dịch vụ này trong kỳ (chưa nối dữ liệu)."


def _meta(event: AnalyticsEvent) -> dict:
    return event.meta if isinstance(event.meta, dict) else {}


def _content_ref(event: AnalyticsEvent) -> str | None:
    meta = _meta(event)
    if event.entity_type == "article" and event.entity_id:
        return str(event.entity_id)
    for key in ("article_id", "articleId", "content_id", "content_slug", "source_article"):
        value = meta.get(key)
        if value not in (None, ""):
            return str(value)
    if event.entity_type and event.entity_type not in ("property", "utility", "affiliate_link") and event.entity_id:
        return str(event.entity_id)
    return None


def _utility_ref(event: AnalyticsEvent) -> str | None:
    meta = _meta(event)
    for key in ("tool_key", "tool_id", "utility_key", "utilityKey"):
        value = meta.get(key)
        if value not in (None, ""):
            return str(value)
    if event.entity_type == "utility" and event.entity_id:
        return str(event.entity_id)
    return None


def _page_ref(event: AnalyticsEvent) -> str:
    meta = _meta(event)
    return str(meta.get("landing_page") or meta.get("landingPage") or event.page_path or "(không rõ)")


def _cta_ref(event: AnalyticsEvent) -> str:
    meta = _meta(event)
    label = meta.get("cta_label") or meta.get("cta_location") or meta.get("destination") or "(không rõ)"
    return str(label)


def _query_events(db: Session, start, end, site_key: str | None = None) -> list[AnalyticsEvent]:
    query = db.query(AnalyticsEvent).filter(
        AnalyticsEvent.occurred_at >= start,
        AnalyticsEvent.occurred_at <= end,
    )
    if site_key and site_key != "all":
        query = query.filter(AnalyticsEvent.site_key == site_key)
    return query.order_by(AnalyticsEvent.occurred_at.asc(), AnalyticsEvent.id.asc()).all()


def _list_rows(mapping: dict[str, dict], key_name: str, *, limit: int | None = None, extra=None) -> list[dict]:
    rows = []
    for key, bucket in mapping.items():
        item = {key_name: key}
        item.update(_finalize(bucket))
        if extra and key in extra:
            item.update(extra[key])
        rows.append(item)
    rows.sort(key=lambda item: (-item["events"], str(item[key_name])))
    return rows[:limit] if limit else rows


def _period_series(start, end, events: list[AnalyticsEvent], *, weekly: bool = False) -> list[dict]:
    buckets: dict[str, dict] = defaultdict(_new_bucket)
    for event in events:
        day = event.occurred_at.date()
        if weekly:
            day = day - timedelta(days=day.weekday())
        _bump(buckets[day.isoformat()], event)
    series = []
    cursor = start.date()
    if weekly:
        cursor = cursor - timedelta(days=cursor.weekday())
    end_date = end.date()
    if (end_date - cursor).days > 366:
        cursor = end_date - timedelta(days=366)
    while cursor <= end_date:
        key = cursor.isoformat()
        bucket = buckets.get(key) or _new_bucket()
        if weekly:
            week_end = cursor + timedelta(days=6)
            item = {"week_start": key, "week_end": week_end.isoformat()}
        else:
            item = {"date": key}
        item.update(_finalize(bucket))
        series.append(item)
        cursor += timedelta(days=7 if weekly else 1)
    return series


def _health_target(service: dict) -> str:
    if service.get("admin_url"):
        return str(service["admin_url"])
    domain = str(service.get("domain") or "").strip()
    if domain:
        return domain if domain.startswith(("http://", "https://")) else f"https://{domain}"
    return ""


def _health_store(db: Session) -> dict:
    data = get_json_setting(db, HEALTH_KEY, {"by_service": {}})
    by_service = data.get("by_service") if isinstance(data.get("by_service"), dict) else {}
    return {"by_service": by_service}


def _save_health(db: Session, key: str, result: dict) -> None:
    store = _health_store(db)
    by_service = dict(store["by_service"])
    by_service[key] = result
    set_json_setting(db, HEALTH_KEY, {"by_service": by_service})
    db.commit()


def _probe_url(url: str, timeout: float = HEALTH_TIMEOUT_SECONDS) -> tuple[bool, int | None, str | None]:
    request = urllib.request.Request(
        url,
        method="GET",
        headers={"User-Agent": "ecosystem-cms-health/1.0"},
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            code = int(getattr(response, "status", 0) or 0)
        ok = 200 <= code < 400
        return ok, code, None
    except urllib.error.HTTPError as exc:
        code = int(exc.code or 0)
        return 200 <= code < 400, code, f"HTTP {code}"
    except Exception as exc:  # noqa: BLE001
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        message = str(exc).replace("\n", " ")[:200] or exc.__class__.__name__
        return False, None, f"{exc.__class__.__name__}: {message}"


def service_health(db: Session, service: dict, *, probe: bool = False) -> dict:
    key = service["key"]
    target = _health_target(service)
    now = iso_or_none(utcnow())
    if probe:
        if not target:
            result = {
                "service_key": key,
                "status": "not_connected",
                "target": "",
                "status_code": None,
                "response_ms": None,
                "last_error": "Chưa cấu hình tên miền hoặc URL quản trị cho dịch vụ.",
                "checked_at": now,
            }
        else:
            started = time.perf_counter()
            ok, code, error = _probe_url(target)
            elapsed = round((time.perf_counter() - started) * 1000, 1)
            result = {
                "service_key": key,
                "status": "online" if ok else "offline",
                "target": target,
                "status_code": code,
                "response_ms": elapsed,
                "last_error": error if not ok else None,
                "checked_at": now,
            }
        _save_health(db, key, result)
        return result

    stored = _health_store(db)["by_service"].get(key)
    if isinstance(stored, dict) and stored.get("target") == target:
        return {**stored, "cached": True}
    if not target:
        return {
            "service_key": key,
            "status": "not_connected",
            "target": "",
            "status_code": None,
            "response_ms": None,
            "last_error": "Chưa cấu hình tên miền hoặc URL quản trị cho dịch vụ.",
            "checked_at": None,
            "cached": False,
        }
    return {
        "service_key": key,
        "status": "not_checked",
        "target": target,
        "status_code": None,
        "response_ms": None,
        "last_error": None,
        "checked_at": None,
        "cached": False,
        "note": "Chưa kiểm tra; dùng probe=1 để đo online/offline và thời gian phản hồi.",
    }


def _safe_log_info() -> dict:
    candidates = [os.environ.get("CMS_LOG_FILE"), os.environ.get("LOG_FILE")]
    for candidate in candidates:
        raw = str(candidate or "").strip()
        if not raw:
            continue
        path = Path(raw)
        try:
            if not path.is_file():
                continue
            stat = path.stat()
            return {
                "available": True,
                "file": path.name,
                "size_bytes": stat.st_size,
                "modified_at": iso_or_none(
                    __import__("datetime").datetime.utcfromtimestamp(stat.st_mtime)
                ),
                "note": "Chỉ lấy dung lượng/thời gian cập nhật log, không đọc nội dung.",
            }
        except OSError:
            continue
    return {
        "available": False,
        "note": "Chưa cấu hình đường dẫn log an toàn (CMS_LOG_FILE) hoặc file không đọc được.",
    }


def cms_health(db: Session) -> dict:
    from ..routers import health as health_router

    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        db_ok = False
    try:
        disk = shutil.disk_usage(os.getcwd())
        disk_info = {
            "total_gb": round(disk.total / (1024 ** 3), 2),
            "used_gb": round(disk.used / (1024 ** 3), 2),
            "free_gb": round(disk.free / (1024 ** 3), 2),
            "free_percent": round(disk.free / disk.total * 100, 1) if disk.total else None,
        }
    except OSError:
        disk_info = None
    load = None
    try:
        load = [round(value, 2) for value in os.getloadavg()]
    except (AttributeError, OSError):
        load = None
    return {
        "status": "online" if db_ok else "degraded",
        "db": "ok" if db_ok else "error",
        "timestamp": iso_or_none(utcnow()),
        "cpu_count": os.cpu_count() or 0,
        "load_avg": load,
        "memory": health_router._memory_report(),
        "disk": disk_info,
        "uptime_seconds": round(time.time() - health_router._STARTED_AT, 1),
        "log": _safe_log_info(),
    }


def _affiliate_section(db: Session, service_key: str, events: list[AnalyticsEvent]) -> dict:
    products = db.query(AffiliateProduct).all()
    links = db.query(AffiliateLink).all()
    meta_map = get_all_link_meta(db)
    product_service = {
        row.id: (public_meta_fields(row.meta if isinstance(row.meta, dict) else {})["service_key"] or "bds")
        for row in products
    }

    click_rows: dict[str, dict] = {}
    for event in events:
        if event.event_type != "affiliate_click":
            continue
        meta = _meta(event)
        link = next((row for row in links if row.id == event.entity_id), None)
        slug = str(meta.get("slug") or (link.slug if link else event.entity_id or "(không rõ)"))
        bucket = click_rows.setdefault(
            slug,
            {"clicks": 0, "real_clicks": 0, "sample_clicks": 0, "last_click_at": None},
        )
        bucket["clicks"] += 1
        bucket[f"{event_provenance(event)}_clicks"] += 1
        bucket["last_click_at"] = iso_or_none(event.occurred_at)

    links_payload = []
    recorded_total = 0.0
    evidence_count = 0
    recorded_currency = None
    for link in links:
        meta = meta_map.get(link.id) or {}
        link_service = meta.get("service_key") or product_service.get(link.product_id or "") or "bds"
        if link_service != service_key:
            continue
        product = next((row for row in products if row.id == link.product_id), None)
        revenue = revenue_summary(meta)
        if revenue["revenue_recorded"] is not None:
            recorded_total += float(revenue["revenue_recorded"])
            evidence_count += 1
            recorded_currency = revenue["revenue_currency"] or "VND"
        stats = click_rows.get(link.slug) or {
            "clicks": 0,
            "real_clicks": 0,
            "sample_clicks": 0,
            "last_click_at": None,
        }
        links_payload.append(
            {
                "link_id": link.id,
                "slug": link.slug,
                "product_id": link.product_id,
                "product_name": product.name if product else None,
                "provider": product.provider if product else None,
                "context_key": link.context_key,
                "service_key": link_service,
                "position": meta.get("position") or "",
                "status": link.status,
                "commission_note": meta.get("commission_note") or "",
                "revenue_note": meta.get("revenue_note") or "",
                "revenue_recorded": revenue["revenue_recorded"],
                "revenue_evidence_present": revenue["revenue_evidence_present"],
                "revenue_recorded_status": revenue["revenue_recorded_status"],
                "revenue_currency": revenue["revenue_currency"],
                **stats,
            }
        )
    links_payload.sort(key=lambda row: (-row["clicks"], row["slug"] or ""))

    products_payload = []
    for product in products:
        meta = product.meta if isinstance(product.meta, dict) else {}
        flat = public_meta_fields(meta)
        product_key = flat["service_key"] or "bds"
        if product_key != service_key:
            continue
        products_payload.append(
            {
                "id": product.id,
                "name": product.name,
                "provider": product.provider,
                "url": product.url,
                "status": product.status,
                "service_key": product_key,
                "commission_note": flat["commission_note"],
                "revenue_note": flat["revenue_note"],
                "revenue_recorded": flat["revenue_recorded"],
                "revenue_evidence_present": flat["revenue_evidence_present"],
                "seeded": bool(meta.get("seeded")),
            }
        )

    return {
        "links": links_payload,
        "products": products_payload,
        "total_clicks": sum(row["clicks"] for row in links_payload),
        "recorded_revenue_total": round(recorded_total, 2) if evidence_count else None,
        "recorded_revenue_currency": recorded_currency,
        "links_with_revenue_evidence": evidence_count,
        "revenue_note": (
            "Chỉ cộng doanh thu có bằng chứng thực tế (revenue_evidence); "
            "sản phẩm/link chưa có bằng chứng hiển thị chưa ghi nhận."
        ),
    }


def build_dashboard(
    db: Session,
    service: dict,
    *,
    days_raw=None,
    from_raw=None,
    to_raw=None,
    probe: bool = False,
) -> dict:
    start, end = _parse_period(days_raw, from_raw, to_raw)
    key = service["key"]
    events = _query_events(db, start, end, key)

    totals = _new_bucket()
    visitors: set[str] = set()
    by_channel: dict[str, dict] = defaultdict(_new_bucket)
    by_source: dict[str, dict] = defaultdict(_new_bucket)
    by_device: dict[str, dict] = defaultdict(_new_bucket)
    by_page: dict[str, dict] = defaultdict(_new_bucket)
    by_content: dict[str, dict] = defaultdict(_new_bucket)
    by_utility: dict[str, dict] = defaultdict(_new_bucket)
    by_cta: dict[str, dict] = defaultdict(_new_bucket)

    for event in events:
        _bump(totals, event)
        visitor = event.session_id or event.visitor_id
        if visitor:
            visitors.add(str(visitor))
        _bump(by_channel[channel_from_event(event)], event)
        _bump(by_source[source_from_event(event)], event)
        _bump(by_device[str(event.device or "unknown").lower()], event)
        _bump(by_page[_page_ref(event)], event)
        content_ref = _content_ref(event)
        if content_ref:
            _bump(by_content[content_ref], event)
        utility_ref = _utility_ref(event)
        if utility_ref:
            _bump(by_utility[utility_ref], event)
        if event.event_type in ("cta_click", "call_click", "zalo_click", "messenger_click"):
            _bump(by_cta[_cta_ref(event)], event)

    totals_payload = _finalize(totals, visitors=len(visitors))
    status = totals_payload["data_status"]
    plan = get_content_plan(db)
    affiliate = _affiliate_section(db, key, events)
    health = service_health(db, service, probe=probe)

    return {
        "service": service,
        "period": {**_period_payload(start, end, key), "days": max(1, (end.date() - start.date()).days)},
        "data_status": status,
        "data_note": _data_note(status, totals_payload["real_events"], totals_payload["sample_events"]),
        "totals": totals_payload,
        "by_event_type": [
            {"event_type": event_type, "count": count}
            for event_type, count in sorted(
                ((name, sum(1 for event in events if event.event_type == name)) for name in {e.event_type for e in events}),
                key=lambda pair: (-pair[1], pair[0]),
            )
        ],
        "by_day": _period_series(start, end, events),
        "by_week": _period_series(start, end, events, weekly=True),
        "by_channel": _list_rows(by_channel, "channel", limit=20),
        "by_source": _list_rows(by_source, "source", limit=20),
        "by_device": _list_rows(by_device, "device", limit=10),
        "top_pages": _list_rows(by_page, "page_path", limit=20),
        "top_content": _list_rows(by_content, "content_id", limit=20),
        "top_utilities": _list_rows(by_utility, "tool_key", limit=20),
        "top_cta": _list_rows(by_cta, "cta", limit=20),
        "affiliate": affiliate,
        "health": health,
        "content_plan_summary": plan_summary(plan, key),
    }


def build_overview(
    db: Session,
    *,
    days_raw=None,
    from_raw=None,
    to_raw=None,
    probe: bool = False,
) -> dict:
    start, end = _parse_period(days_raw, from_raw, to_raw)
    services = [item for item in list_services(db) if item["key"] in SERVICE_KEYS]
    events_all = _query_events(db, start, end, "all")
    totals = _new_bucket()
    visitors: set[str] = set()
    by_channel: dict[str, dict] = defaultdict(_new_bucket)
    by_day_buckets: dict[str, dict] = defaultdict(_new_bucket)
    by_service_map: dict[str, dict] = defaultdict(_new_bucket)
    for event in events_all:
        _bump(totals, event)
        visitor = event.session_id or event.visitor_id
        if visitor:
            visitors.add(str(visitor))
        _bump(by_channel[channel_from_event(event)], event)
        _bump(by_day_buckets[event.occurred_at.date().isoformat()], event)
        _bump(by_service_map[str(event.site_key or "unknown")], event)
    totals_payload = _finalize(totals, visitors=len(visitors))
    status = totals_payload["data_status"]

    service_cards = []
    for service in services:
        dashboard = build_dashboard(
            db,
            service,
            days_raw=days_raw,
            from_raw=from_raw,
            to_raw=to_raw,
            probe=probe,
        )
        service_cards.append(
            {
                "key": service["key"],
                "name": service["name"],
                "brand": service.get("brand") or service["name"],
                "domain": service.get("domain") or "",
                "status": service.get("status") or "planned",
                "kind": service.get("kind") or "satellite",
                "admin_url": service.get("admin_url") or "",
                "admin_enabled": bool(service.get("admin_enabled")),
                "service": service,
                "data_status": dashboard["data_status"],
                "data_note": dashboard["data_note"],
                "totals": dashboard["totals"],
                "by_channel": dashboard["by_channel"][:5],
                "affiliate": {
                    "total_clicks": dashboard["affiliate"]["total_clicks"],
                    "links": len(dashboard["affiliate"]["links"]),
                    "products": len(dashboard["affiliate"]["products"]),
                    "recorded_revenue_total": dashboard["affiliate"]["recorded_revenue_total"],
                    "links_with_revenue_evidence": dashboard["affiliate"]["links_with_revenue_evidence"],
                },
                "health": dashboard["health"],
                "content_plan_summary": dashboard["content_plan_summary"],
            }
        )

    plan = get_content_plan(db)
    return {
        "generated_at": iso_or_none(utcnow()),
        "period": {**_period_payload(start, end, "all"), "days": max(1, (end.date() - start.date()).days)},
        "data_status": status,
        "data_note": _data_note(status, totals_payload["real_events"], totals_payload["sample_events"]),
        "totals": totals_payload,
        "by_service": [
            {"service_key": key, **_finalize(bucket)}
            for key, bucket in sorted(by_service_map.items(), key=lambda kv: (-kv[1]["events"], kv[0]))
        ],
        "by_channel": _list_rows(by_channel, "channel", limit=20),
        "by_day": _period_series(start, end, events_all),
        "services": service_cards,
        "health": {
            "cms": cms_health(db),
            "services": [card["health"] for card in service_cards],
        },
        "content_plan_summary": plan_summary(plan),
    }


def build_reports(
    db: Session,
    *,
    days_raw=None,
    from_raw=None,
    to_raw=None,
    service_key: str = "all",
    group_by: str = "service",
    channel: str | None = None,
) -> dict:
    group = str(group_by or "service").strip().lower()
    if group not in REPORT_GROUPS:
        raise_error(400, "Nhóm báo cáo không hợp lệ.")
    normalized_service = "all" if str(service_key or "all").strip().lower() == "all" else normalize_service_key(service_key)
    if normalized_service not in ("all",) and get_service(db, normalized_service) is None:
        raise_error(404, "Không tìm thấy dịch vụ.")
    start, end = _parse_period(days_raw, from_raw, to_raw)
    events = _query_events(db, start, end, normalized_service)
    channel_filter = str(channel or "").strip().lower()
    if channel_filter:
        events = [event for event in events if channel_from_event(event) == channel_filter]
    if group == "affiliate_link":
        events = [event for event in events if event.event_type == "affiliate_click"]

    buckets: dict[str, dict] = defaultdict(_new_bucket)
    for event in events:
        meta = _meta(event)
        if group == "day":
            key = event.occurred_at.date().isoformat()
        elif group == "week":
            day = event.occurred_at.date()
            key = (day - timedelta(days=day.weekday())).isoformat()
        elif group == "service":
            key = str(event.site_key or "unknown")
        elif group == "channel":
            key = channel_from_event(event)
        elif group == "source":
            key = source_from_event(event)
        elif group == "device":
            key = str(event.device or "unknown").lower()
        elif group == "content":
            key = _content_ref(event) or "(không rõ)"
        elif group == "utility":
            key = _utility_ref(event) or "(không rõ)"
        elif group == "page":
            key = _page_ref(event)
        else:  # affiliate_link
            key = str(meta.get("slug") or event.entity_id or "(không rõ)")
        _bump(buckets[key], event)

    key_name = "affiliate_link" if group == "affiliate_link" else group
    rows = _list_rows(buckets, key_name, extra=None)
    if group in ("day", "week"):
        rows.sort(key=lambda row: row[key_name])
    totals = _new_bucket()
    for event in events:
        _bump(totals, event)
    totals_payload = _finalize(totals)
    status = totals_payload["data_status"]
    return {
        "generated_at": iso_or_none(utcnow()),
        "period": {
            **_period_payload(start, end, normalized_service),
            "days": max(1, (end.date() - start.date()).days),
        },
        "service_key": normalized_service,
        "group_by": group,
        "channel": channel_filter or None,
        "data_status": status,
        "data_note": _data_note(status, totals_payload["real_events"], totals_payload["sample_events"]),
        "totals": totals_payload,
        "rows": rows,
    }
