"""Adapter HTTP chỉ đọc cho nguồn BĐS hiện có + đối chiếu với CMS.

Quy tắc:
- Chỉ dùng HTTP GET (không ghi/sửa/xoá nguồn).
- Cấu hình từ biến môi trường: BDS_SOURCE_URL, BDS_SOURCE_TOKEN, BDS_SOURCE_TIMEOUT,
  BDS_SOURCE_ENABLED. Thiếu URL hoặc tắt cờ => trạng thái disabled, không gọi mạng.
- Lỗi/timeout của nguồn được cô lập theo từng mục, không làm hỏng CMS.
- Báo cáo đối chiếu chỉ chứa số đếm, ID, tên trường lệch và đường dẫn công khai;
  không trả token, URL kết nối, họ tên, số điện thoại, email hay ghi chú khách.
"""

from __future__ import annotations

import json
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import (
    AnalyticsEvent,
    CrmCustomer,
    Lead,
    Property,
    PropertyImage,
    Redirect,
    User,
    utcnow,
)
from .common import iso_or_none

MAX_RESPONSE_BYTES = 20 * 1024 * 1024
DEFAULT_TIMEOUT = 5.0


@dataclass(frozen=True)
class SourceConfig:
    base_url: str = ""
    token: str = ""
    timeout: float = DEFAULT_TIMEOUT
    enabled: bool = False

    @property
    def configured(self) -> bool:
        return bool(self.base_url)

    @property
    def usable(self) -> bool:
        return self.enabled and self.configured

    @property
    def host(self) -> str:
        parsed = urllib.parse.urlsplit(self.base_url)
        if not parsed.hostname:
            return ""
        port = f":{parsed.port}" if parsed.port else ""
        return f"{parsed.scheme}://{parsed.hostname}{port}"

    @classmethod
    def from_env(
        cls,
        *,
        base_url: str | None = None,
        token: str | None = None,
        timeout: float | None = None,
        enabled: bool | None = None,
    ) -> "SourceConfig":
        raw_url = (base_url if base_url is not None else os.environ.get("BDS_SOURCE_URL", "")).strip()
        raw_url = raw_url.rstrip("/")
        if raw_url and not raw_url.startswith(("http://", "https://")):
            raw_url = f"https://{raw_url}"
        parsed = urllib.parse.urlsplit(raw_url)
        if raw_url and (parsed.scheme not in ("http", "https") or not parsed.hostname):
            raw_url = ""
        raw_token = (token if token is not None else os.environ.get("BDS_SOURCE_TOKEN", "")).strip()
        raw_timeout = timeout
        if raw_timeout is None:
            try:
                raw_timeout = float(os.environ.get("BDS_SOURCE_TIMEOUT", "") or DEFAULT_TIMEOUT)
            except ValueError:
                raw_timeout = DEFAULT_TIMEOUT
        raw_timeout = min(60.0, max(0.5, float(raw_timeout)))
        if enabled is None:
            flag = (os.environ.get("BDS_SOURCE_ENABLED", "") or "").strip().lower()
            enabled = flag not in ("0", "false", "no", "off")
        return cls(
            base_url=raw_url,
            token=raw_token,
            timeout=raw_timeout,
            enabled=bool(enabled) and bool(raw_url),
        )


class BdsSourceError(Exception):
    def __init__(self, message: str, *, status_code: int | None = None, section: str | None = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.section = section

    def to_dict(self) -> dict:
        data: dict[str, Any] = {"message": self.message}
        if self.status_code is not None:
            data["http_status"] = self.status_code
        if self.section:
            data["section"] = self.section
        return data


def get_source_config(
    *,
    base_url: str | None = None,
    token: str | None = None,
    timeout: float | None = None,
    enabled: bool | None = None,
) -> SourceConfig:
    return SourceConfig.from_env(
        base_url=base_url, token=token, timeout=timeout, enabled=enabled
    )


def source_status(config: SourceConfig | None = None) -> dict:
    cfg = config or get_source_config()
    if not cfg.configured:
        state = "disabled"
    elif not cfg.enabled:
        state = "disabled"
    else:
        state = "ready"
    return {
        "status": state,
        "enabled": cfg.enabled,
        "configured": cfg.configured,
        "source_host": cfg.host or None,
        "has_token": bool(cfg.token),
        "timeout_seconds": cfg.timeout,
        "read_only": True,
        "methods": ["GET"],
    }


def _extract_list(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        if payload.get("status") == "error":
            message = str(payload.get("message") or "Nguồn BĐS trả lỗi.")
            raise BdsSourceError(re.sub(r"(?i)bearer\s+\S+", "Bearer ***", message))
        data = payload.get("data", payload)
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if isinstance(data, dict):
            items = data.get("items")
            if isinstance(items, list):
                return [item for item in items if isinstance(item, dict)]
            if isinstance(data.get("records"), list):
                return [item for item in data["records"] if isinstance(item, dict)]
    return []


def _extract_data(payload: Any) -> Any:
    if isinstance(payload, dict) and "data" in payload:
        return payload["data"]
    return payload


def fetch_json(config: SourceConfig, path: str, params: dict | None = None) -> Any:
    if not config.enabled:
        raise BdsSourceError("Adapter nguồn BĐS đang tắt.")
    if not config.configured:
        raise BdsSourceError("Chưa cấu hình BDS_SOURCE_URL cho adapter nguồn BĐS.")
    url = f"{config.base_url}{path if path.startswith('/') else '/' + path}"
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Accept": "application/json",
            "User-Agent": "ecosystem-cms-bds-readonly-adapter/1.0",
        },
    )
    if config.token:
        request.add_header("Authorization", f"Bearer {config.token}")
    try:
        with urllib.request.urlopen(request, timeout=config.timeout) as response:
            status = getattr(response, "status", 200)
            if status >= 400:
                raise BdsSourceError(f"Nguồn BĐS trả HTTP {status}.", status_code=status)
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise BdsSourceError(
            f"Nguồn BĐS trả HTTP {exc.code}.", status_code=int(exc.code)
        ) from exc
    except (urllib.error.URLError, TimeoutError, socket.timeout) as exc:
        reason = getattr(exc, "reason", "timeout")
        if isinstance(reason, (TimeoutError, socket.timeout)):
            raise BdsSourceError("Nguồn BĐS phản hồi quá thời gian chờ.") from exc
        raise BdsSourceError("Không kết nối được nguồn BĐS.") from exc
    except OSError as exc:
        raise BdsSourceError("Không kết nối được nguồn BĐS.") from exc
    if len(raw) > MAX_RESPONSE_BYTES:
        raise BdsSourceError("Phản hồi nguồn BĐS vượt quá giới hạn cho phép.")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BdsSourceError("Nguồn BĐS trả dữ liệu không phải JSON hợp lệ.") from exc


def _fetch_list_section(
    config: SourceConfig,
    section: str,
    path: str,
    params: dict | None = None,
    *,
    fallback_path: str | None = None,
) -> tuple[list[dict], str | None]:
    try:
        payload = fetch_json(config, path, params)
        return _extract_list(payload), None
    except BdsSourceError as exc:
        if fallback_path:
            try:
                payload = fetch_json(config, fallback_path)
                return _extract_list(payload), f"{section}: dùng nguồn công khai thay thế"
            except BdsSourceError:
                pass
        exc.section = section
        raise


def _fetch_overview(config: SourceConfig, days: int) -> dict:
    try:
        payload = fetch_json(config, "/api/analytics/overview", {"days": days})
    except BdsSourceError as exc:
        exc.section = "reports"
        raise
    data = _extract_data(payload)
    return data if isinstance(data, dict) else {}


def fetch_source_snapshot(config: SourceConfig | None = None, *, days: int = 30) -> dict:
    cfg = config or get_source_config()
    snapshot: dict[str, Any] = {
        "status": "disabled",
        "enabled": cfg.enabled,
        "configured": cfg.configured,
        "source_host": cfg.host or None,
        "fetched_at": iso_or_none(utcnow()),
        "read_only": True,
        "days": days,
        "sections": {},
        "errors": [],
        "warnings": [],
        "records": {},
    }
    if not cfg.usable:
        if not cfg.configured:
            snapshot["errors"].append({"section": "config", "message": "Chưa cấu hình BDS_SOURCE_URL."})
        return snapshot

    section_specs = (
        ("properties", "/api/properties", None, "/api/public/properties"),
        ("customers", "/api/customers", None, None),
        ("leads", "/api/investor-leads", {"includeConverted": 1}, None),
        ("sales", "/api/sales", None, None),
    )
    failed = 0
    for section, path, params, fallback in section_specs:
        try:
            rows, warning = _fetch_list_section(
                cfg, section, path, params, fallback_path=fallback
            )
            snapshot["records"][section] = rows
            snapshot["sections"][section] = {"available": True, "count": len(rows)}
            if warning:
                snapshot["warnings"].append(warning)
        except BdsSourceError as exc:
            failed += 1
            snapshot["records"][section] = []
            snapshot["sections"][section] = {"available": False, "count": 0}
            snapshot["errors"].append(exc.to_dict())

    try:
        overview = _fetch_overview(cfg, days)
        snapshot["records"]["reports"] = overview
        totals = overview.get("totals") if isinstance(overview.get("totals"), dict) else {}
        snapshot["sections"]["reports"] = {"available": True, "count": len(totals)}
    except BdsSourceError as exc:
        failed += 1
        snapshot["records"]["reports"] = {}
        snapshot["sections"]["reports"] = {"available": False, "count": 0}
        snapshot["errors"].append(exc.to_dict())

    if failed == 0:
        snapshot["status"] = "ok"
    elif failed < len(section_specs) + 1:
        snapshot["status"] = "partial"
    else:
        snapshot["status"] = "error"
    return snapshot


def _image_count_for_property(db: Session, prop: Property, counts: dict[str, int]) -> int:
    count = counts.get(prop.id, 0)
    if count:
        return count
    return 1 if prop.cover_image else (int(prop.images_count or 0))


def collect_cms_snapshot(db: Session, *, days: int = 30) -> dict:
    now = utcnow()
    start = now - timedelta(days=days)

    image_counts = {
        str(property_id): int(cnt)
        for property_id, cnt in db.query(
            PropertyImage.property_id, func.count(PropertyImage.id)
        )
        .group_by(PropertyImage.property_id)
        .all()
    }
    properties = []
    for prop in db.query(Property).order_by(Property.id.asc()).all():
        properties.append(
            {
                "id": prop.id,
                "slug": prop.slug,
                "title": prop.title,
                "status": prop.status,
                "price": float(prop.price or 0),
                "area": float(prop.area_m2 or 0),
                "legal_status": prop.legal_status or "",
                "property_type": prop.property_type or "",
                "transaction_type": prop.transaction_type or "Bán",
                "image_count": _image_count_for_property(db, prop, image_counts),
            }
        )

    customers = [
        {
            "id": row.id,
            "status": row.status,
            "demand_type": row.demand_type or "buy",
            "source": row.source or "",
            "assigned_sale_id": row.assigned_sale_id or "",
            "phone_present": bool(row.phone or row.phone_normalized),
        }
        for row in db.query(CrmCustomer).order_by(CrmCustomer.id.asc()).all()
    ]

    leads = [
        {
            "id": row.id,
            "status": row.status,
            "source": row.source or "",
            "property_id": row.property_id or "",
            "assigned_sale_id": row.assigned_sale_id or "",
            "converted_customer_id": row.converted_customer_id or "",
            "phone_present": bool(row.phone),
        }
        for row in db.query(Lead).order_by(Lead.id.asc()).all()
    ]

    sales = []
    for user in db.query(User).order_by(User.id.asc()).all():
        if user.role in ("owner", "super_admin", "company"):
            continue
        data = user.data if isinstance(user.data, dict) else {}
        profile = data.get("sale_profile") if isinstance(data.get("sale_profile"), dict) else {}
        sales.append(
            {
                "id": user.id,
                "status": profile.get("status") or "unverified",
                "phone_verified": bool(user.phone_verified_at),
                "exchange_name": profile.get("exchange_name") or "",
            }
        )

    event_rows = (
        db.query(AnalyticsEvent.event_type, func.count(AnalyticsEvent.id))
        .filter(AnalyticsEvent.occurred_at >= start, AnalyticsEvent.occurred_at <= now)
        .group_by(AnalyticsEvent.event_type)
        .all()
    )
    by_event_type = {str(event_type or ""): int(count) for event_type, count in event_rows}
    lead_records = (
        db.query(func.count(Lead.id))
        .filter(Lead.created_at >= start, Lead.created_at <= now)
        .scalar()
        or 0
    )
    crm_customers = (
        db.query(func.count(CrmCustomer.id))
        .filter(CrmCustomer.created_at >= start, CrmCustomer.created_at <= now)
        .scalar()
        or 0
    )
    reports = {
        "totals": {
            "events": sum(by_event_type.values()),
            "lead_records": int(lead_records),
            "crm_customers": int(crm_customers),
            "call_clicks": by_event_type.get("call_click", 0),
            "zalo_clicks": by_event_type.get("zalo_click", 0),
            "utility_uses": by_event_type.get("utility_use", 0),
        },
        "by_event_type": by_event_type,
    }

    redirects = {
        str(row.from_path): str(row.to_path or "")
        for row in db.query(Redirect).all()
        if row.from_path
    }

    return {
        "records": {
            "properties": properties,
            "customers": customers,
            "leads": leads,
            "sales": sales,
            "reports": reports,
        },
        "sections": {
            "properties": {"available": True, "count": len(properties)},
            "customers": {"available": True, "count": len(customers)},
            "leads": {"available": True, "count": len(leads)},
            "sales": {"available": True, "count": len(sales)},
            "reports": {"available": True, "count": len(reports["totals"])},
        },
        "redirects": redirects,
    }


def _text(value: Any) -> str:
    return str(value or "").strip()


def _number(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return round(float(value), 4)
    except (TypeError, ValueError):
        return None


def _bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def _normalize_property(record: dict) -> dict:
    gallery = record.get("gallery_images")
    if isinstance(gallery, list):
        image_count = len([item for item in gallery if item])
    else:
        image_count = int(record.get("images_count") or 0)
        if not image_count and (record.get("cover_image") or record.get("images")):
            image_count = 1
    return {
        "id": _text(record.get("id") or record.get("property_id")),
        "slug": _text(record.get("slug")),
        "status": _text(record.get("status") or record.get("sale_status")),
        "price": _number(record.get("price")),
        "area": _number(record.get("area", record.get("area_m2"))),
        "legal_status": _text(record.get("legal_status")),
        "property_type": _text(record.get("property_type") or record.get("type")),
        "transaction_type": _text(record.get("transaction_type")) or "Bán",
        "image_count": image_count,
    }


def _normalize_customer(record: dict) -> dict:
    return {
        "id": _text(record.get("id") or record.get("customer_id")),
        "status": _text(record.get("status")),
        "demand_type": _text(record.get("demand_type")) or "buy",
        "source": _text(record.get("source")),
        "assigned_sale_id": _text(record.get("assigned_sale_id")),
        "phone_present": bool(record.get("phone") or record.get("phone_normalized")),
    }


def _normalize_lead(record: dict) -> dict:
    return {
        "id": _text(record.get("id") or record.get("lead_id")),
        "status": _text(record.get("status")),
        "source": _text(record.get("source")),
        "property_id": _text(record.get("property_id")),
        "assigned_sale_id": _text(record.get("assigned_sale_id")),
        "converted_customer_id": _text(record.get("converted_customer_id")),
        "phone_present": bool(record.get("phone")),
    }


def _normalize_sale(record: dict) -> dict:
    return {
        "id": _text(record.get("user_id") or record.get("id")),
        "status": _text(record.get("status")),
        "phone_verified": _bool(record.get("phone_verified")),
        "exchange_name": _text(record.get("exchange_name")),
    }


def _normalize_reports(value: Any) -> dict:
    data = _extract_data(value)
    if not isinstance(data, dict):
        return {"id": "overview", "totals": {}}
    totals = data.get("totals") if isinstance(data.get("totals"), dict) else {}
    by_event = data.get("by_event_type")
    event_map: dict[str, int] = {}
    if isinstance(by_event, list):
        for item in by_event:
            if isinstance(item, dict) and item.get("event_type"):
                try:
                    event_map[str(item["event_type"])] = int(item.get("count") or 0)
                except (TypeError, ValueError):
                    event_map[str(item["event_type"])] = 0
    elif isinstance(by_event, dict):
        for key, count in by_event.items():
            try:
                event_map[str(key)] = int(count or 0)
            except (TypeError, ValueError):
                event_map[str(key)] = 0
    return {"id": "overview", "totals": totals, "by_event_type": event_map}


def reconcile_records(
    expected_rows: list[dict],
    actual_rows: list[dict],
    fields: tuple[str, ...] = (),
    *,
    sample_limit: int = 20,
) -> dict:
    expected_by_id = {
        _text(row.get("id")): row for row in expected_rows if _text(row.get("id"))
    }
    actual_by_id = {_text(row.get("id")): row for row in actual_rows if _text(row.get("id"))}
    missing = sorted(expected_by_id.keys() - actual_by_id.keys())
    extra = sorted(actual_by_id.keys() - expected_by_id.keys())
    mismatch_count = 0
    field_mismatches: dict[str, int] = {}
    samples: list[dict] = []
    for record_id in sorted(expected_by_id.keys() & actual_by_id.keys()):
        differing: list[str] = []
        for field in fields:
            if field not in expected_by_id[record_id]:
                continue
            if expected_by_id[record_id].get(field) != actual_by_id[record_id].get(field):
                differing.append(field)
        if not differing:
            continue
        mismatch_count += 1
        for field in differing:
            field_mismatches[field] = field_mismatches.get(field, 0) + 1
        if len(samples) < sample_limit:
            samples.append({"key": record_id, "fields": differing})
    return {
        "source": len(expected_by_id),
        "target": len(actual_by_id),
        "missing_count": len(missing),
        "missing": missing[:sample_limit],
        "extra_count": len(extra),
        "extra": extra[:sample_limit],
        "mismatch_count": mismatch_count,
        "field_mismatches": dict(sorted(field_mismatches.items())),
        "samples": samples,
    }


PROPERTY_FIELDS = (
    "slug",
    "status",
    "price",
    "area",
    "legal_status",
    "property_type",
    "transaction_type",
    "image_count",
)
CUSTOMER_FIELDS = ("status", "demand_type", "source", "assigned_sale_id", "phone_present")
LEAD_FIELDS = (
    "status",
    "source",
    "property_id",
    "assigned_sale_id",
    "converted_customer_id",
    "phone_present",
)
SALE_FIELDS = ("status", "phone_verified", "exchange_name")
REPORT_FIELDS = ("events", "lead_records", "crm_customers", "call_clicks", "zalo_clicks", "utility_uses")


def check_urls(source_props: list[dict], cms_props: list[dict], redirects: dict, sample_limit: int = 20) -> dict:
    cms_by_id = {item["id"]: item for item in cms_props if item.get("id")}
    mismatches: list[dict] = []
    uncovered = 0
    for source in source_props:
        source_id = source.get("id") or ""
        source_slug = source.get("slug") or ""
        if not source_id or not source_slug:
            continue
        target = cms_by_id.get(source_id)
        if not target:
            continue
        actual_slug = target.get("slug") or ""
        if actual_slug == source_slug:
            continue
        covered = bool(actual_slug) and redirects.get(f"/{source_slug}") == f"/{actual_slug}"
        if not covered:
            uncovered += 1
        if len(mismatches) < sample_limit:
            mismatches.append(
                {
                    "id": source_id,
                    "source_slug": source_slug,
                    "cms_slug": actual_slug or None,
                    "covered_by_redirect": covered,
                }
            )
    source_slugs = {item.get("slug") for item in source_props if item.get("slug")}
    cms_slugs = {item.get("slug") for item in cms_props if item.get("slug")}
    return {
        "source_properties": len(source_props),
        "cms_properties": len(cms_props),
        "source_slug_count": len(source_slugs),
        "cms_slug_count": len(cms_slugs),
        "slug_mismatch_count": len(mismatches),
        "uncovered_slug_mismatch_count": uncovered,
        "mismatches": mismatches,
        "missing_cms_slug_count": sum(
            1
            for source in source_props
            if source.get("id") in cms_by_id and not (cms_by_id[source["id"]].get("slug") or "")
        ),
        "redirect_count": len(redirects),
    }


def compare_snapshots(
    source_snapshot: dict,
    cms_snapshot: dict,
    *,
    sample_limit: int = 20,
) -> dict:
    source_records = source_snapshot.get("records") or {}
    cms_records = cms_snapshot.get("records") or {}
    source_sections = source_snapshot.get("sections") or {}

    normalized_source = {
        "properties": [_normalize_property(item) for item in source_records.get("properties") or []],
        "customers": [_normalize_customer(item) for item in source_records.get("customers") or []],
        "leads": [_normalize_lead(item) for item in source_records.get("leads") or []],
        "sales": [_normalize_sale(item) for item in source_records.get("sales") or []],
    }
    sections: dict[str, dict] = {}
    field_specs = (
        ("properties", PROPERTY_FIELDS),
        ("customers", CUSTOMER_FIELDS),
        ("leads", LEAD_FIELDS),
        ("sales", SALE_FIELDS),
    )
    for name, fields in field_specs:
        if not source_sections.get(name, {}).get("available"):
            sections[name] = {"available": False, "reason": "source_unavailable"}
            continue
        result = reconcile_records(
            normalized_source[name],
            cms_records.get(name) or [],
            fields,
            sample_limit=sample_limit,
        )
        result["available"] = True
        sections[name] = result

    reports_source = _normalize_reports(source_records.get("reports") or {})
    reports_cms = _normalize_reports(cms_records.get("reports") or {})
    if source_sections.get("reports", {}).get("available"):
        expected_reports = [{"id": "overview", **reports_source["totals"]}]
        actual_reports = [{"id": "overview", **reports_cms["totals"]}]
        report_result = reconcile_records(
            expected_reports, actual_reports, REPORT_FIELDS, sample_limit=sample_limit
        )
        report_result["available"] = True
        source_types = reports_source["by_event_type"]
        cms_types = reports_cms["by_event_type"]
        report_result["by_event_type"] = {
            "source_total": sum(source_types.values()),
            "cms_total": sum(cms_types.values()),
            "source_types": len(source_types),
            "cms_types": len(cms_types),
            "differing_types": sorted(
                key
                for key in set(source_types) | set(cms_types)
                if source_types.get(key, 0) != cms_types.get(key, 0)
            )[:sample_limit],
        }
        sections["reports"] = report_result
    else:
        sections["reports"] = {"available": False, "reason": "source_unavailable"}

    urls = (
        check_urls(
            normalized_source["properties"],
            cms_records.get("properties") or [],
            cms_snapshot.get("redirects") or {},
            sample_limit=sample_limit,
        )
        if source_sections.get("properties", {}).get("available")
        else {"available": False, "reason": "source_unavailable"}
    )

    blockers: list[str] = []
    warnings: list[str] = list(source_snapshot.get("warnings") or [])
    for error in source_snapshot.get("errors") or []:
        section = error.get("section") or "source"
        blockers.append(f"source.{section}: {error.get('message') or 'Không đọc được nguồn BĐS'}")
    for name, result in sections.items():
        if not result.get("available"):
            blockers.append(f"source.{name}: nguồn BĐS không khả dụng")
            continue
        if result.get("missing_count"):
            blockers.append(f"{name}: thiếu {result['missing_count']} bản ghi từ nguồn BĐS")
        if result.get("mismatch_count"):
            blockers.append(f"{name}: {result['mismatch_count']} bản ghi lệch trường")
        if result.get("extra_count"):
            warnings.append(f"{name}: CMS có thêm {result['extra_count']} bản ghi không có ở nguồn")
    if isinstance(urls, dict) and urls.get("available", True):
        uncovered = int(urls.get("uncovered_slug_mismatch_count") or 0)
        covered = int(urls.get("slug_mismatch_count") or 0) - uncovered
        if covered:
            warnings.append(f"urls: {covered} slug lệch đã có redirect 301 che")
        if uncovered:
            blockers.append(f"urls: {uncovered} slug lệch chưa có redirect 301")
        if int(urls.get("missing_cms_slug_count") or 0):
            blockers.append(f"urls: thiếu slug CMS cho {urls['missing_cms_slug_count']} tin")
    return {
        "mode": "read_only",
        "read_only": True,
        "ok": not blockers,
        "source": {
            "status": source_snapshot.get("status"),
            "enabled": source_snapshot.get("enabled"),
            "configured": source_snapshot.get("configured"),
            "source_host": source_snapshot.get("source_host"),
            "fetched_at": source_snapshot.get("fetched_at"),
            "days": source_snapshot.get("days"),
            "sections": source_sections,
            "errors": source_snapshot.get("errors") or [],
        },
        "sections": sections,
        "urls": urls,
        "blockers": blockers,
        "warnings": warnings,
        "generated_at": iso_or_none(utcnow()),
    }


def reconcile_with_source(
    db: Session,
    *,
    config: SourceConfig | None = None,
    days: int = 30,
    sample_limit: int = 20,
) -> dict:
    cfg = config or get_source_config()
    source_snapshot = fetch_source_snapshot(cfg, days=days)
    if not cfg.usable:
        return {
            "mode": "read_only",
            "read_only": True,
            "ok": False,
            "source": {
                "status": source_snapshot.get("status"),
                "enabled": source_snapshot.get("enabled"),
                "configured": source_snapshot.get("configured"),
                "source_host": source_snapshot.get("source_host"),
                "fetched_at": source_snapshot.get("fetched_at"),
                "days": days,
                "sections": source_snapshot.get("sections") or {},
                "errors": source_snapshot.get("errors") or [],
            },
            "sections": {},
            "urls": {},
            "blockers": ["source: adapter nguồn BĐS chưa cấu hình hoặc đang tắt"],
            "warnings": [],
            "generated_at": iso_or_none(utcnow()),
        }
    cms_snapshot = collect_cms_snapshot(db, days=days)
    report = compare_snapshots(source_snapshot, cms_snapshot, sample_limit=sample_limit)
    report["generated_at"] = iso_or_none(utcnow())
    return report
