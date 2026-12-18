"""Cầu nối công khai cho dịch vụ vệ tinh (V-Arena): cấu hình theo contract
`2026-12-satellite-v1` và vị trí affiliate placement.

Mọi dữ liệu trả về lấy từ cấu hình dịch vụ thật trong `core.site_products`,
kế hoạch nội dung thật và kho deal thật (`deal_vault`); không bịa deal/giá.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..responses import raise_error
from . import deal_vault
from .content_plan import get_content_plan, plan_summary
from .services_registry import get_service, normalize_service_key
from .site_config import get_brand_name

SATELLITE_PLACEMENTS: dict[str, dict[str, dict[str, str]]] = {
    "varena": {
        "varena:home": {
            "canonical": "varena:trang-chinh",
            "label": "Trang chủ V-ARENA",
            "intent": "home",
        },
        "varena:tool-result": {
            "canonical": "varena:ket-qua-cong-cu",
            "label": "Kết quả công cụ CLB",
            "intent": "tool-result",
        },
    },
    "iqkids": {
        "iqkids:parent-article-end": {
            "canonical": "iqkids:cuoi-bai",
            "label": "Cuối bài viết cho phụ huynh",
            "intent": "end_article",
        },
        "iqkids:result": {
            "canonical": "iqkids:ket-qua-cong-cu",
            "label": "Kết quả học tập",
            "intent": "result",
        },
    },
}

STATUS_MAP = {"active": "active", "inactive": "paused", "planned": "disabled"}


def _content_plan_state(db: Session, service_key: str) -> str:
    summary = plan_summary(get_content_plan(db), service_key)
    if summary["total"] <= 0:
        return "empty"
    if summary["published"] > 0:
        return "published"
    if summary["pending_approval"] > 0:
        return "pending_approval"
    return "planned"


def _placements_for(service_key: str, *, enabled: bool) -> dict[str, dict]:
    result: dict[str, dict] = {}
    defined = SATELLITE_PLACEMENTS.get(service_key)
    if defined:
        for code, meta in defined.items():
            result[code] = {
                "placementCode": code,
                "enabled": enabled,
                "label": meta["label"],
                "intent": meta["intent"],
            }
        return result
    for row in deal_vault.placements_for(service_key):
        result[row["code"]] = {
            "placementCode": row["code"],
            "enabled": enabled,
            "label": row["label"],
            "intent": row["page_type"],
        }
    return result


def satellite_config(db: Session, service_key: str) -> dict:
    normalized = normalize_service_key(service_key)
    service = get_service(db, normalized) if normalized else None
    if service is None:
        raise_error(404, "Không tìm thấy dịch vụ.")
    service_status = STATUS_MAP.get(service.get("status") or "", "disabled")
    features = service.get("features") if isinstance(service.get("features"), dict) else {}
    affiliate_enabled = bool(features.get("affiliate_placements")) and service_status == "active"
    domain = str(service.get("domain") or "").strip()
    public_url = str(service.get("public_url") or "").strip()
    if not public_url and domain:
        public_url = domain if domain.startswith(("http://", "https://")) else f"https://{domain}"
    return {
        "serviceKey": normalized,
        "serviceStatus": service_status,
        "featureFlags": {"affiliatePlacements": affiliate_enabled},
        "contentPlanState": _content_plan_state(db, normalized),
        "affiliatePlacements": _placements_for(normalized, enabled=affiliate_enabled),
        "brand": {
            "name": service.get("brand") or service.get("name") or normalized,
            "owner": get_brand_name(db),
            "hotline": service.get("hotline") or "",
        },
        "publicUrl": public_url.rstrip("/"),
        "adminUrl": str(service.get("admin_url") or "").strip().rstrip("/"),
        "updatedAt": service.get("updated_at"),
    }


def _satellite_item(item: dict, generated_at: str | None) -> dict:
    price = item.get("current_price")
    stock = item.get("stock")
    in_stock = stock is None or int(stock) > 0
    return {
        "productId": item["id"],
        "name": item["name"],
        "provider": item.get("shop_name") or "CMS",
        "status": "active",
        "clickUrl": item["click_url"],
        "price": price,
        "currency": "VND" if price is not None else None,
        "expiresAt": item.get("promo_expires_at") or None,
        "inStock": in_stock,
        "updatedAt": item.get("updated_at") or generated_at,
        "demo": False,
        "image": item.get("image") or "",
        "disclosure": item.get("affiliate_disclosure") or deal_vault.DISCLOSURE,
    }


def satellite_placement(
    db: Session, placement_code: str, *, service_key: str | None = None
) -> dict:
    incoming = str(placement_code or "").strip()
    if not incoming:
        raise_error(404, "Không tìm thấy vị trí hiển thị.")
    defined = SATELLITE_PLACEMENTS.get(incoming.split(":", 1)[0], {})
    canonical = defined.get(incoming, {}).get("canonical") or incoming
    mapping = deal_vault.placement_map()
    if canonical not in mapping:
        raise_error(404, "Không tìm thấy vị trí hiển thị.")
    placement = mapping[canonical]
    owner_key = placement["service_key"]
    requested_key = str(service_key or "").strip().lower()
    if requested_key and requested_key != owner_key:
        raise_error(404, "Không tìm thấy vị trí hiển thị.")
    service = get_service(db, owner_key)
    features = service.get("features") if service and isinstance(service.get("features"), dict) else {}
    available = bool(
        service
        and service.get("status") == "active"
        and features.get("affiliate_placements")
    )
    items: list[dict] = []
    cart_id = None
    generated_at = None
    if available:
        widget, _etag = deal_vault.build_widget(db, canonical)
        cart = widget.get("cart") if isinstance(widget.get("cart"), dict) else None
        cart_id = cart.get("id") if cart else None
        generated_at = widget.get("generated_at")
        items = [_satellite_item(row, generated_at) for row in widget.get("items") or []]
    return {
        "serviceKey": owner_key,
        "placementCode": incoming,
        "cartId": cart_id,
        "source": "CMS",
        "updatedAt": generated_at,
        "disclosure": deal_vault.DISCLOSURE,
        "dataState": "real" if items else "empty",
        "items": items,
    }
