"""Metadata mở rộng cho affiliate (dịch vụ, vị trí hiển thị, hoa hồng/doanh thu có bằng chứng)."""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..responses import raise_error
from .json_store import get_json_setting, set_json_setting
from .services_registry import normalize_service_key

LINK_META_KEY = "affiliate_link_meta_v1"
FIELDS = (
    "service_key",
    "position",
    "commission_note",
    "revenue_note",
    "revenue_amount",
    "revenue_evidence",
    "revenue_currency",
)
TEXT_LIMITS = {
    "position": 120,
    "commission_note": 500,
    "revenue_note": 500,
    "revenue_evidence": 500,
    "revenue_currency": 16,
}


def _store_links(db: Session) -> dict:
    data = get_json_setting(db, LINK_META_KEY, {"links": {}})
    links = data.get("links") if isinstance(data.get("links"), dict) else {}
    return links


def get_link_meta(db: Session, link_id: str | None) -> dict:
    if not link_id:
        return {}
    stored = _store_links(db).get(link_id)
    return dict(stored) if isinstance(stored, dict) else {}


def get_all_link_meta(db: Session) -> dict:
    return _store_links(db)


def normalize_meta_payload(payload: dict, existing: dict | None = None) -> dict:
    current = dict(existing or {})
    for field in FIELDS:
        if field not in payload:
            continue
        value = payload.get(field)
        if field == "service_key":
            current["service_key"] = normalize_service_key(value)
        elif field == "revenue_amount":
            if value in (None, ""):
                current["revenue_amount"] = None
            else:
                try:
                    amount = float(value)
                except (TypeError, ValueError):
                    raise_error(400, "Số tiền doanh thu phải là số hợp lệ.")
                if amount < 0:
                    raise_error(400, "Số tiền doanh thu không được âm.")
                current["revenue_amount"] = round(amount, 2)
        else:
            limit = TEXT_LIMITS.get(field, 255)
            current[field] = str(value or "").strip()[:limit]
    return current


def validate_revenue_evidence(meta: dict) -> dict:
    result = dict(meta or {})
    amount = result.get("revenue_amount")
    evidence = str(result.get("revenue_evidence") or "").strip()
    if amount not in (None, "") and not evidence:
        raise_error(
            400,
            "Chỉ ghi nhận doanh thu khi có bằng chứng thực tế (mã đối soát, chứng từ hoặc xác nhận đối tác).",
        )
    if amount not in (None, "") and not result.get("revenue_currency"):
        result["revenue_currency"] = "VND"
    return result


def save_link_meta(db: Session, link_id: str, meta: dict) -> None:
    data = get_json_setting(db, LINK_META_KEY, {"links": {}})
    links = dict(data.get("links") or {}) if isinstance(data.get("links"), dict) else {}
    if meta:
        links[link_id] = meta
    else:
        links.pop(link_id, None)
    set_json_setting(db, LINK_META_KEY, {"links": links})


def delete_link_meta(db: Session, link_id: str) -> None:
    save_link_meta(db, link_id, {})


def revenue_summary(meta: dict) -> dict:
    amount = meta.get("revenue_amount")
    evidence = str(meta.get("revenue_evidence") or "").strip()
    recorded = amount if (amount is not None and evidence) else None
    return {
        "revenue_amount": amount if amount is not None else None,
        "revenue_currency": meta.get("revenue_currency") or ("VND" if amount is not None else None),
        "revenue_recorded": recorded,
        "revenue_evidence_present": bool(evidence),
        "revenue_recorded_status": "recorded" if recorded is not None else (
            "needs_evidence" if amount is not None else "not_recorded"
        ),
    }


def public_meta_fields(meta: dict) -> dict:
    source = meta or {}
    result = {
        "service_key": source.get("service_key") or "",
        "position": source.get("position") or "",
        "commission_note": source.get("commission_note") or "",
        "revenue_note": source.get("revenue_note") or "",
    }
    result.update(revenue_summary(source))
    return result
