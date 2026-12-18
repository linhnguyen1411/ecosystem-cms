"""Báo cáo, dashboard và sức khỏe cho CMS dịch vụ (BĐS, V-Arena, Nông Sản Xanh, IQ Kids).

Chỉ số thật (real) được tính vào KPI/biểu đồ/kênh/affiliate clicks. Sự kiện sample/smoke/kiểm thử
được tách riêng và loại mặc định. CMS chung không đo lead/liên hệ của nghiệp vụ BĐS.
"""

from __future__ import annotations

import os
import shutil
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, text
from sqlalchemy.orm import Session

from ..models import AffiliateLink, AffiliateProduct, AnalyticsEvent
from ..responses import raise_error
from .affiliate_meta import get_all_link_meta, public_meta_fields, revenue_summary
from .analytics import (
    _normalize_channel_token as normalize_channel_token,
    channel_from_event,
    event_provenance,
    is_view_event,
    normalize_utility_key,
    source_from_event,
)
from .common import VN_TZ, saigon_iso, saigon_now_iso
from .content_plan import get_content_plan, plan_summary
from .hlcp_registry import latest_hlcp_health, manifest_status
from .hlcp_summary import summary_reconciliation, summary_snapshot
from .json_store import get_json_setting, set_json_setting
from .reports import _parse_period
from .services_registry import SERVICE_KEYS, get_service, list_services, normalize_service_key

HEALTH_KEY = "service_health_v1"
HEALTH_TIMEOUT_SECONDS = 1.5
HEALTH_THRESHOLDS = {"slow_ms": 1200, "timeout_ms": 1500}
SHARED_IGNORED_EVENT_TYPES = {
    "lead_submit",
    "call_click",
    "zalo_click",
    "messenger_click",
    "viewing_book",
}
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
REPORT_DEFINITIONS = {
    "channel": (
        "Kênh truy cập đã chuẩn hóa (facebook, zalo, google, tiktok, youtube, direct, referral, email...); "
        "không chứa host staging hay tag smoke/test."
    ),
    "source": (
        "Nguồn chi tiết hơn kênh: utm_source hoặc tên miền giới thiệu đã chuẩn hóa; "
        "chỉ tính sự kiện thật."
    ),
    "service": "Gom theo dịch vụ (site_key).",
    "day": "Gom theo ngày (giờ Việt Nam, Asia/Saigon).",
    "week": "Gom theo tuần bắt đầu từ thứ Hai (giờ Việt Nam).",
    "device": "Thiết bị: mobile, desktop, tablet, unknown.",
    "content": "Nội dung/bài viết (article_id hoặc content_slug).",
    "utility": "Công cụ tiện ích đã chuẩn hóa mã (ví dụ loan/tinh_lai_vay → tinh-lai-vay).",
    "affiliate_link": "Link affiliate theo slug; chỉ đếm click thật.",
    "page": "Đường dẫn trang/landing page.",
}


def _new_bucket() -> dict:
    return {
        "events": 0,
        "views": 0,
        "actions": 0,
        "cta_clicks": 0,
        "utility_uses": 0,
        "affiliate_clicks": 0,
        "real_events": 0,
        "sample_events": 0,
        "smoke_events": 0,
        "staging_events": 0,
        "excluded_events": 0,
        "sample_views": 0,
        "smoke_views": 0,
        "staging_views": 0,
        "sample_actions": 0,
        "smoke_actions": 0,
        "staging_actions": 0,
    }


def _is_counted_real(event: AnalyticsEvent) -> bool:
    if event.event_type in SHARED_IGNORED_EVENT_TYPES:
        return False
    return event_provenance(event) == "real"


def _bump(bucket: dict, event: AnalyticsEvent) -> None:
    if event.event_type in SHARED_IGNORED_EVENT_TYPES:
        return
    provenance = event_provenance(event)
    view = is_view_event(event.event_type)
    if provenance == "real":
        bucket["real_events"] += 1
        bucket["events"] += 1
        if view:
            bucket["views"] += 1
            return
        bucket["actions"] += 1
        if event.event_type == "cta_click":
            bucket["cta_clicks"] += 1
        elif event.event_type == "utility_use":
            bucket["utility_uses"] += 1
        elif event.event_type == "affiliate_click":
            bucket["affiliate_clicks"] += 1
        return
    bucket[f"{provenance}_events"] += 1
    bucket["excluded_events"] += 1
    if view:
        bucket[f"{provenance}_views"] += 1
    else:
        bucket[f"{provenance}_actions"] += 1


def _finalize(bucket: dict, *, visitors: int | None = None) -> dict:
    result = dict(bucket)
    result["excluded_events"] = (
        result.get("sample_events", 0)
        + result.get("smoke_events", 0)
        + result.get("staging_events", 0)
    )
    result["data_status"] = "real" if result.get("real_events", 0) > 0 else "not_connected"
    result["data_sources"] = {
        "real": result.get("real_events", 0),
        "demo": result.get("sample_events", 0),
        "smoke": result.get("smoke_events", 0),
        "staging": result.get("staging_events", 0),
        "not_connected": result.get("real_events", 0) == 0,
    }
    if visitors is not None:
        result["visitors"] = visitors
    return result


def _data_note(real_events: int, smoke_events: int, sample_events: int, staging_events: int = 0) -> str:
    if real_events > 0:
        if smoke_events or sample_events or staging_events:
            parts = []
            if smoke_events:
                parts.append(f"{smoke_events} sự kiện smoke/kiểm thử")
            if sample_events:
                parts.append(f"{sample_events} sự kiện mẫu")
            if staging_events:
                parts.append(f"{staging_events} sự kiện staging")
            return (
                f"Có {real_events} sự kiện thật trong kỳ; đã tách riêng "
                + ", ".join(parts)
                + ", không cộng vào KPI/kênh/click affiliate."
            )
        return f"Có {real_events} sự kiện đo lường thật trong kỳ."
    if smoke_events or sample_events or staging_events:
        parts = []
        if smoke_events:
            parts.append(f"{smoke_events} sự kiện smoke/kiểm thử")
        if sample_events:
            parts.append(f"{sample_events} sự kiện mẫu")
        if staging_events:
            parts.append(f"{staging_events} sự kiện staging")
        return (
            "Chưa có sự kiện thật trong kỳ (chưa nối dữ liệu); "
            f"đã loại {', '.join(parts)} khỏi KPI."
        )
    return "Chưa có sự kiện đo lường nào cho dịch vụ này trong kỳ (chưa nối dữ liệu)."


def _meta(event: AnalyticsEvent) -> dict:
    return event.meta if isinstance(event.meta, dict) else {}


def _saigon_date(value):
    if value is None:
        return None
    if getattr(value, "tzinfo", None) is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(VN_TZ).date()


def _event_time(event: AnalyticsEvent):
    return event.received_at or event.occurred_at


def _event_day(event: AnalyticsEvent):
    return _saigon_date(_event_time(event))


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
        normalized = normalize_utility_key(value)
        if normalized:
            return normalized
    if event.entity_type == "utility" and event.entity_id:
        return normalize_utility_key(event.entity_id)
    return None


def _page_ref(event: AnalyticsEvent) -> str | None:
    meta = _meta(event)
    value = meta.get("landing_page") or meta.get("landingPage") or event.page_path
    text_value = str(value or "").strip()
    if not text_value:
        return None
    return text_value


def _cta_ref(event: AnalyticsEvent) -> str | None:
    meta = _meta(event)
    label = meta.get("cta_label") or meta.get("cta_location") or meta.get("destination")
    text_value = str(label or "").strip()
    if not text_value or text_value.lower() in ("(không rõ)", "khong ro", "unknown", "n/a"):
        return None
    return text_value[:200]


def _query_events(db: Session, start, end, site_key: str | None = None) -> list[AnalyticsEvent]:
    event_time = func.coalesce(AnalyticsEvent.received_at, AnalyticsEvent.occurred_at)
    query = db.query(AnalyticsEvent).filter(
        event_time >= start,
        event_time <= end,
    )
    if site_key and site_key != "all":
        query = query.filter(AnalyticsEvent.site_key == site_key)
    return query.order_by(event_time.asc(), AnalyticsEvent.id.asc()).all()


def _list_rows(mapping: dict[str, dict], key_name: str, *, limit: int | None = None, extra=None) -> list[dict]:
    rows = []
    for key, bucket in mapping.items():
        if bucket.get("real_events", 0) <= 0:
            continue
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
        day = _event_day(event)
        if weekly:
            day = day - timedelta(days=day.weekday())
        _bump(buckets[day.isoformat()], event)
    series = []
    cursor = _saigon_date(start)
    if weekly:
        cursor = cursor - timedelta(days=cursor.weekday())
    end_date = _saigon_date(end)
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


def _period_saigon(start, end, site_key: str) -> dict:
    return {
        "from": saigon_iso(start),
        "to": saigon_iso(end),
        "site_key": site_key,
        "timezone": "Asia/Saigon",
    }


def _health_target(service: dict) -> str:
    admin_url = str(service.get("admin_url") or "").strip()
    if admin_url:
        return admin_url
    public_url = str(service.get("public_url") or "").strip()
    if public_url:
        return public_url
    domain = str(service.get("domain") or "").strip()
    if domain:
        return domain if domain.startswith(("http://", "https://")) else f"https://{domain}"
    return ""


def _health_quality(elapsed_ms) -> str | None:
    if elapsed_ms is None:
        return None
    try:
        return "slow" if float(elapsed_ms) > HEALTH_THRESHOLDS["slow_ms"] else "ok"
    except (TypeError, ValueError):
        return None


def _health_base(service: dict) -> dict:
    target = _health_target(service)
    enabled = bool(target)
    return {
        "service_key": service["key"],
        "target": target,
        "thresholds": dict(HEALTH_THRESHOLDS),
        "quality": None,
        "uptime_note": (
            "Chưa có dữ liệu uptime lịch sử; kết quả chỉ phản ánh lần kiểm tra gần nhất (nếu có)."
        ),
        "probe_enabled": enabled,
        "probe_disabled_reason": (
            None
            if enabled
            else "Chưa cấu hình URL quản trị/công khai hoặc tên miền; nút kiểm tra bị tắt."
        ),
    }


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
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            code = int(getattr(response, "status", 0) or 0)
        ok = 200 <= code < 400
        return ok, code, None
    except urllib.error.HTTPError as exc:
        code = int(exc.code or 0)
        return 200 <= code < 400, code, f"HTTP {code}"
    except Exception as exc:  # noqa: BLE001
        message = str(exc).replace("\n", " ")[:200] or exc.__class__.__name__
        return False, None, f"{exc.__class__.__name__}: {message}"


def service_health(db: Session, service: dict, *, probe: bool = False) -> dict:
    key = service["key"]
    base = _health_base(service)
    target = base["target"]
    if probe:
        if not target:
            return {
                **base,
                "status": "not_connected",
                "status_code": None,
                "response_ms": None,
                "last_error": base["probe_disabled_reason"],
                "checked_at": None,
                "cached": False,
            }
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
            "checked_at": saigon_now_iso(),
            "quality": _health_quality(elapsed),
        }
        _save_health(db, key, result)
        return {**base, **result, "cached": False}

    stored = _health_store(db)["by_service"].get(key)
    if isinstance(stored, dict) and stored.get("target") == target:
        merged = {**base, **stored, "cached": True}
        merged["quality"] = stored.get("quality") or _health_quality(stored.get("response_ms"))
        merged["thresholds"] = dict(HEALTH_THRESHOLDS)
        return merged
    if not target:
        return {
            **base,
            "status": "not_connected",
            "status_code": None,
            "response_ms": None,
            "last_error": base["probe_disabled_reason"],
            "checked_at": None,
            "cached": False,
        }
    return {
        **base,
        "status": "not_checked",
        "status_code": None,
        "response_ms": None,
        "last_error": None,
        "checked_at": None,
        "cached": False,
        "note": "Chưa kiểm tra; bấm kiểm tra để đo online/offline và thời gian phản hồi.",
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
                "modified_at": saigon_iso(datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)),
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
        "timestamp": saigon_now_iso(),
        "thresholds": dict(HEALTH_THRESHOLDS),
        "cpu_count": os.cpu_count() or 0,
        "load_avg": load,
        "memory": health_router._memory_report(),
        "disk": disk_info,
        "uptime_seconds": round(time.time() - health_router._STARTED_AT, 1),
        "uptime_note": "Uptime là thời gian tiến trình CMS đang chạy kể từ lúc khởi động.",
        "log": _safe_log_info(),
    }


def _click_stats() -> dict:
    return {
        "clicks": 0,
        "real_clicks": 0,
        "sample_clicks": 0,
        "smoke_clicks": 0,
        "staging_clicks": 0,
        "last_click_at": None,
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
        bucket = click_rows.setdefault(slug, _click_stats())
        provenance = event_provenance(event)
        if provenance == "real":
            bucket["clicks"] += 1
            bucket["real_clicks"] += 1
            bucket["last_click_at"] = saigon_iso(_event_time(event))
        else:
            bucket[f"{provenance}_clicks"] += 1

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
        stats = click_rows.get(link.slug) or _click_stats()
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
        "total_clicks": sum(row["real_clicks"] for row in links_payload),
        "sample_clicks_total": sum(row["sample_clicks"] for row in links_payload),
        "smoke_clicks_total": sum(row["smoke_clicks"] for row in links_payload),
        "staging_clicks_total": sum(row["staging_clicks"] for row in links_payload),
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
    type_counts: Counter = Counter()
    by_channel: dict[str, dict] = defaultdict(_new_bucket)
    by_source: dict[str, dict] = defaultdict(_new_bucket)
    by_device: dict[str, dict] = defaultdict(_new_bucket)
    by_page: dict[str, dict] = defaultdict(_new_bucket)
    by_content: dict[str, dict] = defaultdict(_new_bucket)
    by_utility: dict[str, dict] = defaultdict(_new_bucket)
    by_cta: dict[str, dict] = defaultdict(_new_bucket)

    for event in events:
        _bump(totals, event)
        if not _is_counted_real(event):
            continue
        type_counts[event.event_type] += 1
        visitor = event.session_id or event.visitor_id
        if visitor:
            visitors.add(str(visitor))
        _bump(by_channel[channel_from_event(event)], event)
        _bump(by_source[source_from_event(event)], event)
        _bump(by_device[str(event.device or "unknown").lower()], event)
        page_ref = _page_ref(event)
        if page_ref:
            _bump(by_page[page_ref], event)
        content_ref = _content_ref(event)
        if content_ref:
            _bump(by_content[content_ref], event)
        utility_ref = _utility_ref(event)
        if utility_ref:
            _bump(by_utility[utility_ref], event)
        if event.event_type == "cta_click":
            cta_ref = _cta_ref(event)
            if cta_ref:
                _bump(by_cta[cta_ref], event)

    totals_payload = _finalize(totals, visitors=len(visitors))
    status = totals_payload["data_status"]
    plan = get_content_plan(db)
    affiliate = _affiliate_section(db, key, events)
    health = service_health(db, service, probe=probe)
    hlcp_manifest = manifest_status(db, key)
    hlcp_health = latest_hlcp_health(db, key)
    summary = summary_snapshot(
        db,
        key,
        service,
        period_from=_saigon_date(start).isoformat(),
        period_to=_saigon_date(end).isoformat(),
    )
    reconciliation = summary_reconciliation(totals_payload, summary)
    summary_status = summary.get("status")
    summary_state = summary.get("data_state")
    if status == "not_connected" and summary_status in ("ok", "stale") and summary_state in ("real", "partial"):
        status = summary_state
    base_note = _data_note(
        totals_payload["real_events"],
        totals_payload["smoke_events"],
        totals_payload["sample_events"],
        totals_payload["staging_events"],
    )
    data_note = base_note
    if summary_status not in ("not_configured", "not_connected"):
        data_note = f"{base_note} {summary.get('note') or ''}".strip()
    sources_payload = {
        "cms_events": {
            "source": "cms_events",
            "source_label": "CMS events (hlcp/1 ingestion)",
            "data_status": totals_payload["data_status"],
            "events": totals_payload["events"],
            "real_events": totals_payload["real_events"],
            "views": totals_payload["views"],
            "visitors": totals_payload.get("visitors"),
            "affiliate_clicks": totals_payload["affiliate_clicks"],
        },
        "satellite_summary": summary,
    }

    return {
        "service": service,
        "generated_at": saigon_now_iso(),
        "period": {
            **_period_saigon(start, end, key),
            "days": max(1, (end.date() - start.date()).days),
        },
        "data_status": status,
        "data_sources": totals_payload.get("data_sources"),
        "data_note": data_note,
        "totals": totals_payload,
        "sources": sources_payload,
        "reconciliation": reconciliation,
        "hlcp": {
            "manifest": hlcp_manifest,
            "health": hlcp_health,
            "summary": summary,
        },
        "by_event_type": [
            {"event_type": event_type, "count": count}
            for event_type, count in sorted(type_counts.items(), key=lambda pair: (-pair[1], pair[0]))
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
    for event in events_all:
        _bump(totals, event)
        if not _is_counted_real(event):
            continue
        visitor = event.session_id or event.visitor_id
        if visitor:
            visitors.add(str(visitor))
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
        admin_url = service.get("admin_url") or ""
        admin_enabled = bool(service.get("admin_enabled"))
        service_cards.append(
            {
                "key": service["key"],
                "name": service["name"],
                "brand": service.get("brand") or service["name"],
                "domain": service.get("domain") or "",
                "public_url": service.get("public_url") or "",
                "status": service.get("status") or "planned",
                "kind": service.get("kind") or "satellite",
                "admin_url": admin_url,
                "admin_enabled": admin_enabled,
                "admin_ready": bool(admin_url and admin_enabled),
                "connected": dashboard["data_status"] in ("real", "partial"),
                "service": service,
                "data_status": dashboard["data_status"],
                "data_sources": dashboard.get("data_sources"),
                "data_note": dashboard["data_note"],
                "totals": dashboard["totals"],
                "sources": dashboard.get("sources"),
                "reconciliation": dashboard.get("reconciliation"),
                "health": dashboard["health"],
                "hlcp": dashboard["hlcp"],
                "content_plan_summary": dashboard["content_plan_summary"],
            }
        )

    plan = get_content_plan(db)
    return {
        "generated_at": saigon_now_iso(),
        "period": {
            **_period_saigon(start, end, "all"),
            "days": max(1, (end.date() - start.date()).days),
        },
        "data_status": status,
        "data_sources": totals_payload.get("data_sources"),
        "data_note": _data_note(
            totals_payload["real_events"],
            totals_payload["smoke_events"],
            totals_payload["sample_events"],
            totals_payload["staging_events"],
        ),
        "totals": totals_payload,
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

    available_channels = sorted(
        {
            channel_from_event(event)
            for event in events
            if _is_counted_real(event) and channel_from_event(event)
        }
    )

    raw_channel = str(channel or "").strip()
    channel_filter = None
    if raw_channel:
        channel_filter = normalize_channel_token(raw_channel)
        if not channel_filter:
            raise_error(400, "Bộ lọc kênh không hợp lệ hoặc là giá trị kiểm thử.")
        events = [event for event in events if channel_from_event(event) == channel_filter]
    if group == "affiliate_link":
        events = [event for event in events if event.event_type == "affiliate_click"]

    buckets: dict[str, dict] = defaultdict(_new_bucket)
    for event in events:
        if not _is_counted_real(event):
            continue
        meta = _meta(event)
        key: str | None
        if group == "day":
            key = _event_day(event).isoformat()
        elif group == "week":
            day = _event_day(event)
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
            key = _content_ref(event)
        elif group == "utility":
            key = _utility_ref(event)
        elif group == "page":
            key = _page_ref(event)
        else:  # affiliate_link
            key = str(meta.get("slug") or event.entity_id or "").strip() or None
        if key is None or key == "":
            continue
        _bump(buckets[key], event)

    key_name = "affiliate_link" if group == "affiliate_link" else group
    rows = _list_rows(buckets, key_name)
    if group in ("day", "week"):
        rows.sort(key=lambda row: row[key_name])
    totals = _new_bucket()
    for event in events:
        _bump(totals, event)
    totals_payload = _finalize(totals)
    status = totals_payload["data_status"]
    return {
        "generated_at": saigon_now_iso(),
        "period": {
            **_period_saigon(start, end, normalized_service),
            "days": max(1, (end.date() - start.date()).days),
        },
        "service_key": normalized_service,
        "group_by": group,
        "channel": channel_filter,
        "available_channels": available_channels,
        "definitions": dict(REPORT_DEFINITIONS),
        "data_status": status,
        "data_sources": totals_payload.get("data_sources"),
        "data_note": _data_note(
            totals_payload["real_events"],
            totals_payload["smoke_events"],
            totals_payload["sample_events"],
            totals_payload["staging_events"],
        ),
        "totals": totals_payload,
        "rows": rows,
    }
