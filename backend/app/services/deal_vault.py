"""Kho deal affiliate + placement cho vệ tinh.

Lưu trữ bằng JSON setting (core.settings) để không cần DDL khi deploy staging.
Không tự bịa sản phẩm/giá/hoa hồng: mọi nguồn thật (Shopee Affiliate API,
ACCESSTRADE, nhập thủ công) đều đi qua một chuẩn hoá duy nhất kèm provenance.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..models import AffiliateLink, utcnow
from ..responses import raise_error
from .affiliate_meta import save_link_meta
from .analytics import build_event_fields, record_event
from .common import new_id, saigon_iso
from .json_store import get_json_setting, set_json_setting
from .services_registry import SERVICE_KEYS, normalize_service_key

STORE_KEY = "deal_vault_v1"
MAX_AGE_HOURS = 168
CACHE_TTL_SECONDS = 60
EXPIRING_SOON_HOURS = 72
HISTORY_LIMIT = 80

SERVICE_PREFIX = {key: key for key in SERVICE_KEYS}
HOUSE_AND_LIFE_SERVICE_KEY = "houseandlife"
DEAL_SERVICE_KEYS = tuple(SERVICE_KEYS)

PLACEMENT_TEMPLATES = (
    ("trang-chinh", "Trang chính", "main"),
    ("trong-bai", "Trong bài viết", "in_article"),
    ("cuoi-bai", "Cuối bài viết", "end_article"),
    ("ket-qua-cong-cu", "Kết quả công cụ", "utility_result"),
    ("sidebar", "Sidebar", "sidebar"),
    ("sticky-mobile", "Thanh dính mobile", "mobile_sticky"),
)

SERVICE_CATEGORIES = {
    "bds": (
        "Đồ nhà ở",
        "Nội thất",
        "Thiết bị gia dụng",
        "Đồ chuyển nhà",
    ),
    "varena": (
        "Vợt cầu lông",
        "Giày cầu lông",
        "Cầu lông",
        "Túi cầu lông",
        "Phụ kiện cầu lông",
    ),
    "nongsan": (
        "Đồ bếp",
        "Bảo quản thực phẩm",
        "Cân nhà bếp",
        "Hộp đựng thực phẩm",
    ),
    "giaitri": (
        "Board game",
        "Đồ chơi gia đình",
        "Sách hoạt động",
        "Thiết bị giải trí",
    ),
    "iqkids": (
        "Sách",
        "Đồ chơi học tập",
        "Bàn ghế học tập",
        "Tai nghe cho trẻ",
        "Bàn phím cho trẻ",
    ),
    "houseandlife": (
        "Đồ nhà ở",
        "Nội thất",
        "Thiết bị gia dụng",
        "Đồ chuyển nhà",
    ),
}

SHOP_TYPES = ("mall", "preferred", "shop", "unknown")
DISCLOSURE = (
    "Tiết lộ: Một số liên kết là liên kết affiliate. Chúng tôi có thể nhận hoa hồng "
    "nếu bạn mua qua liên kết, không làm tăng giá bạn trả."
)

_WIDGET_CACHE: dict[str, dict] = {}


def _now() -> datetime:
    return utcnow()


def _now_iso() -> str:
    return saigon_iso(_now()) or ""


def _parse_dt(value) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            raise_error(400, "Thời gian phải là ISO-8601 hợp lệ.")
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _iso(dt: datetime | None) -> str | None:
    return saigon_iso(dt)


TEST_DEAL_PATTERN = re.compile(
    r"(\bsmoke\b|smoke[_-]|staging|\btest\b|^test[_-]|mau-staging|dev[-_]?seed|\bsample\b)",
    re.IGNORECASE,
)
TEST_DEAL_REASON = "Deal kiểm thử/smoke — không hiển thị thật"


def deal_is_test(deal: dict) -> bool:
    for key in (
        "name",
        "shop_name",
        "source_product_id",
        "shop_id",
        "affiliate_link",
        "category",
        "image",
    ):
        value = str(deal.get(key) or "").strip()
        if value and TEST_DEAL_PATTERN.search(value):
            return True
    return False


def _service(value: str | None) -> str:
    key = normalize_service_key(value)
    if key not in DEAL_SERVICE_KEYS:
        raise_error(400, "Dịch vụ không hợp lệ.")
    return key


def placements_for(service_key: str | None = None) -> list[dict]:
    keys = [(_service(service_key),)] if service_key else [(k,) for k in DEAL_SERVICE_KEYS]
    rows = []
    for (key,) in keys:
        prefix = SERVICE_PREFIX[key]
        templates = (
            PLACEMENT_TEMPLATES[:1]
            if key == HOUSE_AND_LIFE_SERVICE_KEY
            else PLACEMENT_TEMPLATES
        )
        for slug, label, page_type in templates:
            rows.append(
                {
                    "code": f"{prefix}:{slug}",
                    "service_key": key,
                    "slug": slug,
                    "label": ("Trang chính House & Life" if key == HOUSE_AND_LIFE_SERVICE_KEY else label),
                    "page_type": page_type,
                    "description": (
                        "Vị trí deal đồ nhà mới trên landing House & Life"
                        if key == HOUSE_AND_LIFE_SERVICE_KEY
                        else f"{label} — dịch vụ {key}"
                    ),
                }
            )
    return rows


def placement_map() -> dict[str, dict]:
    return {row["code"]: row for row in placements_for()}


def categories_for(service_key: str) -> dict:
    key = _service(service_key)
    return {
        "service_key": key,
        "categories": list(SERVICE_CATEGORIES[key]),
        "keywords": [item.lower() for item in SERVICE_CATEGORIES[key]],
        "placement_prefix": SERVICE_PREFIX[key],
        "placements": placements_for(key),
    }


def _load(db: Session) -> dict:
    data = get_json_setting(db, STORE_KEY, {})
    if not isinstance(data, dict):
        data = {}
    data.setdefault("deals", {})
    data.setdefault("history", {})
    data.setdefault("carts", {})
    data.setdefault("assignments", [])
    data.setdefault("meta", {"version": 1})
    return data


def _save(db: Session, data: dict) -> None:
    meta = data.setdefault("meta", {})
    meta["version"] = int(meta.get("version") or 0) + 1
    meta["updated_at"] = _now_iso()
    set_json_setting(db, STORE_KEY, data)
    _WIDGET_CACHE.clear()


# ---------------------------------------------------------------------------
# Provider: Shopee Affiliate Open API / ACCESSTRADE / nhập thủ công
# ---------------------------------------------------------------------------

SHOPEE_ENV = ("SHOPEE_AFFILIATE_APP_ID", "SHOPEE_AFFILIATE_SECRET")
SHOPEE_ENDPOINT = os.environ.get(
    "SHOPEE_AFFILIATE_ENDPOINT", "https://open-api.affiliate.shopee.vn/graphql"
)
ACCESSTRADE_ENV = (
    "ACCESSTRADE_API_KEY",
    "ACCESSTRADE_PUBLISHER_ID",
    "ACCESSTRADE_CAMPAIGN_APPROVED",
)


def _missing_env(names: tuple[str, ...]) -> list[str]:
    return [name for name in names if not str(os.environ.get(name) or "").strip()]


def _safe_error(text: str) -> str:
    message = str(text or "")[:240]
    for name in (*SHOPEE_ENV, *ACCESSTRADE_ENV):
        secret = str(os.environ.get(name) or "")
        if secret and secret in message:
            message = message.replace(secret, "***")
    return message


def _shopee_call(query: str, variables: dict | None = None) -> dict:
    app_id = os.environ.get("SHOPEE_AFFILIATE_APP_ID", "").strip()
    secret = os.environ.get("SHOPEE_AFFILIATE_SECRET", "").strip()
    if not app_id or not secret:
        raise_error(400, "Chưa cấu hình thông tin Shopee Affiliate Open API.")
    payload = json.dumps(
        {"query": query, "variables": variables or {}},
        separators=(",", ":"),
        ensure_ascii=False,
    )
    timestamp = str(int(time.time()))
    signature = hashlib.sha256(
        f"{app_id}{timestamp}{payload}{secret}".encode("utf-8")
    ).hexdigest()
    request = urllib.request.Request(
        SHOPEE_ENDPOINT,
        data=payload.encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": (
                f"SHA256 Credential={app_id}, Timestamp={timestamp}, Signature={signature}"
            ),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            status = response.status
            raw = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return {
            "ok": False,
            "http_status": exc.code,
            "message": _safe_error(exc.read().decode("utf-8", errors="replace")),
        }
    except Exception as exc:  # network/timeout: báo lỗi an toàn, không lộ secret
        return {"ok": False, "http_status": None, "message": _safe_error(str(exc))}
    try:
        body = json.loads(raw)
    except ValueError:
        return {"ok": False, "http_status": status, "message": "Phản hồi không phải JSON."}
    errors = body.get("errors") if isinstance(body, dict) else None
    if errors:
        return {
            "ok": False,
            "http_status": status,
            "message": _safe_error(json.dumps(errors, ensure_ascii=False))[:240],
        }
    return {"ok": True, "http_status": status, "body": body}


def shopee_probe() -> dict:
    missing = _missing_env(SHOPEE_ENV)
    if missing:
        return {
            "provider": "shopee",
            "status": "waiting_credentials",
            "permission_verified": False,
            "endpoint": SHOPEE_ENDPOINT,
            "missing_env": missing,
            "probed_at": _now_iso(),
            "note": "Chưa có credential Shopee Affiliate Open API trên server; không gọi ra ngoài.",
        }
    # Một lần gọi đọc an toàn, read-only để kiểm tra endpoint/quyền sản phẩm.
    result = _shopee_call(
        "query Probe($keyword: String!) { productOfferV2(keyword: $keyword, page: 1, limit: 1) "
        "{ nodes { productName } } }",
        {"keyword": "test"},
    )
    return {
        "provider": "shopee",
        "status": "permission_verified" if result.get("ok") else "permission_error",
        "permission_verified": bool(result.get("ok")),
        "endpoint": SHOPEE_ENDPOINT,
        "http_status": result.get("http_status"),
        "message": result.get("message") or ("OK" if result.get("ok") else "Không gọi được API."),
        "probed_at": _now_iso(),
    }


def accesstrade_status() -> dict:
    missing_key = _missing_env(("ACCESSTRADE_API_KEY", "ACCESSTRADE_PUBLISHER_ID"))
    approved = str(os.environ.get("ACCESSTRADE_CAMPAIGN_APPROVED") or "").strip() == "1"
    if missing_key:
        status = "waiting_credentials"
        missing = missing_key
    elif not approved:
        status = "waiting_campaign_approval"
        missing = ["ACCESSTRADE_CAMPAIGN_APPROVED"]
    else:
        status = "configured"
        missing = []
    return {
        "provider": "accesstrade",
        "status": status,
        "permission_verified": False,
        "missing_env": missing,
        "note": (
            "Chỉ dùng ACCESSTRADE khi chiến dịch Shopee đã được duyệt; "
            "chưa gọi API nếu chưa có xác nhận quyền."
            if status != "configured"
            else "Đã cấu hình; cần kiểm tra quyền chiến dịch trước khi đồng bộ."
        ),
        "checked_at": _now_iso(),
    }


def provider_status(probe: bool = False) -> dict:
    shopee = shopee_probe() if probe else {
        "provider": "shopee",
        "status": "waiting_credentials" if _missing_env(SHOPEE_ENV) else "credentials_present",
        "permission_verified": False,
        "endpoint": SHOPEE_ENDPOINT,
        "missing_env": _missing_env(SHOPEE_ENV),
        "note": "Bấm kiểm tra quyền để thực hiện 1 lời gọi đọc an toàn.",
        "checked_at": _now_iso(),
    }
    accesstrade = accesstrade_status()
    auto_sync_ready = bool(shopee.get("permission_verified") or accesstrade.get("status") == "configured")
    return {
        "providers": [shopee, accesstrade, {
            "provider": "manual",
            "status": "available",
            "note": "Nhập thủ công sản phẩm/link thật do quản trị viên cung cấp.",
        }],
        "auto_sync_ready": auto_sync_ready,
        "message": (
            "Chưa có quyền tự đồng bộ Shopee/ACCESSTRADE; kho deal đang chờ cấp quyền. "
            "Có thể nhập thủ công sản phẩm/link affiliate thật."
            if not auto_sync_ready
            else "Có nguồn tự đồng bộ đã cấu hình."
        ),
        "checked_at": _now_iso(),
    }


# ---------------------------------------------------------------------------
# Chuẩn hoá deal + dedupe + lịch sử + tự ẩn
# ---------------------------------------------------------------------------

def _num(value, field: str, *, minimum: float | None = 0, maximum: float | None = None) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise_error(400, f"{field} phải là số hợp lệ.")
    if math.isnan(number) or math.isinf(number):
        raise_error(400, f"{field} không hợp lệ.")
    if minimum is not None and number < minimum:
        raise_error(400, f"{field} không được nhỏ hơn {minimum}.")
    if maximum is not None and number > maximum:
        raise_error(400, f"{field} không được lớn hơn {maximum}.")
    return number


def _int(value, field: str, *, minimum: int = 0) -> int | None:
    if value in (None, ""):
        return None
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        raise_error(400, f"{field} phải là số nguyên hợp lệ.")
    if number < minimum:
        raise_error(400, f"{field} không được nhỏ hơn {minimum}.")
    return number


def _http_url(value, field: str) -> str:
    text = str(value or "").strip()
    parsed = urllib.parse.urlparse(text)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise_error(400, f"{field} phải là URL http(s) hợp lệ.")
    return text


def _deal_id(service_key: str, source: str, product_id: str, shop_id: str) -> str:
    raw = f"{service_key}:{source}:{product_id}:{shop_id}"
    return "deal-" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _normalize_item(item: dict, service_key: str, source: str) -> dict:
    if not isinstance(item, dict):
        raise_error(400, "Dữ liệu sản phẩm không hợp lệ.")
    product_id = str(
        item.get("product_id") or item.get("productId") or item.get("item_id") or ""
    ).strip()[:120]
    shop_id = str(item.get("shop_id") or item.get("shopId") or "").strip()[:120]
    name = str(item.get("name") or item.get("product_name") or item.get("productName") or "").strip()[:300]
    if not product_id:
        raise_error(400, "Thiếu product_id thật từ nguồn.")
    if not shop_id:
        raise_error(400, "Thiếu shop_id thật từ nguồn.")
    if not name:
        raise_error(400, "Thiếu tên sản phẩm.")
    affiliate_link = _http_url(
        item.get("affiliate_link") or item.get("affiliateLink") or item.get("target_url")
        or item.get("link"),
        "Link affiliate",
    )
    current_price = _num(
        item.get("current_price", item.get("price")), "Giá hiện tại", minimum=0
    )
    if current_price is None:
        raise_error(400, "Thiếu giá hiện tại thật từ nguồn.")
    original_price = _num(
        item.get("original_price", item.get("originalPrice")), "Giá gốc", minimum=0
    )
    if original_price is not None and original_price < current_price:
        raise_error(400, "Giá gốc phải lớn hơn hoặc bằng giá hiện tại.")
    discount = _num(item.get("discount_percent"), "Giảm giá %", minimum=0, maximum=100)
    if discount is None and original_price and original_price > 0 and original_price > current_price:
        discount = round((original_price - current_price) / original_price * 100, 1)
    commission = _num(
        item.get("commission_percent", item.get("commission_rate")),
        "Hoa hồng %",
        minimum=0,
        maximum=100,
    )
    sales = _int(item.get("sales"), "Lượt bán")
    stock = _int(item.get("stock"), "Tồn kho")
    rating = _num(item.get("rating"), "Đánh giá", minimum=0, maximum=5)
    shop_type = str(item.get("shop_type") or "unknown").strip().lower()
    if shop_type not in SHOP_TYPES:
        shop_type = "unknown"
    image = str(item.get("image") or item.get("image_url") or "").strip()
    if image:
        _http_url(image, "Ảnh sản phẩm")
    promo_expires_at = _parse_dt(
        item.get("promo_expires_at") or item.get("promoExpiry")
    )
    sync_time = _parse_dt(item.get("sync_time")) or _now()
    keywords_raw = item.get("keywords")
    if isinstance(keywords_raw, str):
        keywords = [part.strip() for part in keywords_raw.split(",") if part.strip()]
    elif isinstance(keywords_raw, list):
        keywords = [str(part).strip() for part in keywords_raw if str(part).strip()]
    else:
        keywords = []
    category = str(item.get("category") or "").strip()[:120]
    return {
        "service_key": service_key,
        "source": source,
        "source_product_id": product_id,
        "shop_id": shop_id,
        "shop_name": str(item.get("shop_name") or "").strip()[:200],
        "shop_type": shop_type,
        "name": name,
        "image": image,
        "current_price": round(current_price, 2),
        "original_price": round(original_price, 2) if original_price is not None else None,
        "discount_percent": discount,
        "commission_percent": commission,
        "sales": sales,
        "rating": rating,
        "stock": stock,
        "promo_expires_at": _iso(promo_expires_at),
        "affiliate_link": affiliate_link,
        "category": category,
        "keywords": keywords[:20],
        "sync_time": _iso(sync_time),
        "enabled": bool(item.get("enabled", True)),
    }


def _history_snapshot(deal: dict) -> dict:
    return {
        "at": _now_iso(),
        "current_price": deal.get("current_price"),
        "original_price": deal.get("original_price"),
        "stock": deal.get("stock"),
        "status": deal.get("status"),
        "hidden_reasons": list(deal.get("hidden_reasons") or []),
    }


def _change_signature(deal: dict) -> tuple:
    return (
        deal.get("current_price"),
        deal.get("original_price"),
        deal.get("stock"),
        deal.get("promo_expires_at"),
        deal.get("enabled"),
        deal.get("link_status"),
    )


def _append_history(history: list, deal: dict, *, force: bool = False) -> None:
    snapshot = _history_snapshot(deal)
    signature = _change_signature(deal)
    if not force and history:
        last = history[-1]
        if (
            last.get("current_price") == snapshot["current_price"]
            and last.get("original_price") == snapshot["original_price"]
            and last.get("stock") == snapshot["stock"]
            and last.get("hidden_reasons") == snapshot["hidden_reasons"]
        ):
            return
    history.append(snapshot)
    if len(history) > HISTORY_LIMIT:
        del history[: len(history) - HISTORY_LIMIT]


def evaluate_deal(deal: dict, now: datetime | None = None) -> dict:
    now = now or _now()
    reasons: list[str] = []
    is_test = deal_is_test(deal)
    if is_test:
        reasons.append(TEST_DEAL_REASON)
    if not deal.get("enabled", True):
        reasons.append("Tạm ẩn bởi quản trị")
    if str(deal.get("link_status") or "ok") == "broken":
        reasons.append("Link affiliate bị đánh dấu lỗi")
    try:
        parsed = urllib.parse.urlparse(str(deal.get("affiliate_link") or ""))
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            reasons.append("Link affiliate lỗi/thiếu")
    except ValueError:
        reasons.append("Link affiliate lỗi/thiếu")
    if deal.get("stock") is not None and int(deal.get("stock") or 0) <= 0:
        reasons.append("Hết hàng")
    promo_exp = _parse_dt(deal.get("promo_expires_at"))
    if promo_exp is not None and promo_exp <= now:
        reasons.append("Mã giảm giá đã hết hạn")
    sync_time = _parse_dt(deal.get("sync_time"))
    if sync_time is None or (now - sync_time) > timedelta(hours=MAX_AGE_HOURS):
        reasons.append(f"Dữ liệu đồng bộ quá {MAX_AGE_HOURS} giờ")
    result = dict(deal)
    result["hidden_reasons"] = reasons
    result["is_test"] = is_test
    result["is_visible"] = not reasons
    result["visibility_status"] = "visible" if not reasons else "hidden"
    return result


def score_deal(deal: dict, now: datetime | None = None) -> dict:
    now = now or _now()
    reasons: list[str] = []
    score = 0.0
    discount = deal.get("discount_percent")
    if discount is not None:
        points = min(float(discount), 50) / 50 * 30
        score += points
        if float(discount) > 0:
            reasons.append(f"Giảm {float(discount):.1f}% (điểm giảm giá {points:.1f})")
    commission = deal.get("commission_percent")
    estimated_commission = None
    commission_note = "Chưa có dữ liệu hoa hồng thật để ước tính"
    if commission is not None:
        points = min(float(commission), 20) / 20 * 20
        score += points
        reasons.append(f"Hoa hồng {float(commission):.1f}% (điểm hoa hồng {points:.1f})")
        estimated_commission = round(float(deal.get("current_price") or 0) * float(commission) / 100, 2)
        commission_note = "Ước tính từ giá hiện tại × % hoa hồng thật từ nguồn"
    shop_type = str(deal.get("shop_type") or "unknown")
    shop_points = {"mall": 10, "preferred": 8, "shop": 4}.get(shop_type, 0)
    if shop_points:
        score += shop_points
        reasons.append(f"Loại shop {shop_type} (điểm tin cậy {shop_points})")
    sales = deal.get("sales")
    if sales is not None and int(sales) > 0:
        points = min(15, math.log10(1 + int(sales)) / 5 * 15)
        score += points
        reasons.append(f"{int(sales)} lượt bán (điểm tin cậy {points:.1f})")
    rating = deal.get("rating")
    if rating is not None:
        points = float(rating) / 5 * 10
        score += points
        reasons.append(f"Đánh giá {float(rating):.1f}/5 (điểm {points:.1f})")
    stock = deal.get("stock")
    if stock is not None and int(stock) > 0:
        points = 5 if int(stock) > 10 else 3
        score += points
        reasons.append(f"Còn {int(stock)} sản phẩm (điểm tồn kho {points})")
    promo_exp = _parse_dt(deal.get("promo_expires_at"))
    if promo_exp is not None:
        remaining = (promo_exp - now).total_seconds() / 3600
        if remaining > 168:
            points = 10
        elif remaining > 48:
            points = 7
        elif remaining > 24:
            points = 4
        elif remaining > 0:
            points = 2
        else:
            points = 0
        score += points
        reasons.append(f"Còn {max(0, remaining):.1f} giờ khuyến mãi (điểm thời gian {points})")
    else:
        points = 5
        score += points
        reasons.append(f"Không có hạn khuyến mãi, tính trung tính {points} điểm")
    return {
        "score": round(min(100.0, score), 1),
        "score_reasons": reasons,
        "estimated_commission": estimated_commission,
        "estimated_commission_note": commission_note,
    }


def serialize_deal(deal: dict, now: datetime | None = None) -> dict:
    now = now or _now()
    evaluated = evaluate_deal(deal, now)
    scored = score_deal(deal, now)
    promo_exp = _parse_dt(deal.get("promo_expires_at"))
    expiring_soon = bool(
        promo_exp is not None and now < promo_exp <= now + timedelta(hours=EXPIRING_SOON_HOURS)
    )
    return {
        **evaluated,
        **scored,
        "expiring_soon": expiring_soon,
        "click_url": (
            f"/go/deal/{deal['id']}?placement="
            f"{urllib.parse.quote(str(deal.get('last_placement') or ''))}"
            if deal.get("last_placement")
            else f"/go/deal/{deal['id']}"
        ),
        "disclosure": DISCLOSURE,
    }


def _upsert_deal(data: dict, item: dict, service_key: str, source: str) -> dict:
    normalized = _normalize_item(item, service_key, source)
    deal_id = _deal_id(service_key, source, normalized["source_product_id"], normalized["shop_id"])
    now = _now()
    existing = data["deals"].get(deal_id)
    history = data["history"].setdefault(deal_id, [])
    if existing:
        updated = dict(existing)
        for key, value in normalized.items():
            if key in ("sync_time", "enabled"):
                continue
            if value is not None and value != "" and value != []:
                updated[key] = value
        updated["sync_time"] = normalized["sync_time"]
        if "enabled" in item:
            updated["enabled"] = bool(item.get("enabled"))
        updated["updated_at"] = _iso(now)
        updated["created_at"] = existing.get("created_at") or _iso(now)
        action = "updated"
    else:
        updated = {
            **normalized,
            "id": deal_id,
            "created_at": _iso(now),
            "updated_at": _iso(now),
            "link_status": "ok",
            "data_status": "real",
        }
        action = "created"
    evaluated = evaluate_deal(updated, now)
    updated["status"] = evaluated["visibility_status"]
    updated["hidden_reasons"] = evaluated["hidden_reasons"]
    data["deals"][deal_id] = updated
    _append_history(history, updated, force=not existing)
    return {"action": action, "deal": updated}


def _ensure_affiliate_link(db: Session, deal: dict) -> dict:
    digest = hashlib.sha1(
        f"{deal['service_key']}:{deal['source_product_id']}:{deal['shop_id']}".encode("utf-8")
    ).hexdigest()[:10]
    slug = f"deal-{deal['service_key']}-{digest}"
    link = db.query(AffiliateLink).filter(AffiliateLink.slug == slug).first()
    now = _now()
    if link is None:
        link = AffiliateLink(
            id=f"al-{digest}",
            product_id=None,
            slug=slug,
            target_url=deal["affiliate_link"],
            context_key="deal_vault",
            status="active",
            created_at=now,
        )
        db.add(link)
    else:
        link.target_url = deal["affiliate_link"]
        link.context_key = "deal_vault"
        link.status = "active"
    save_link_meta(
        db,
        link.id,
        {
            "service_key": deal["service_key"],
            "position": "deal_vault",
            "commission_note": (
                f"Hoa hồng {deal.get('commission_percent')}% từ nguồn {deal.get('source')}"
                if deal.get("commission_percent") is not None
                else ""
            ),
        },
    )
    db.flush()
    deal["affiliate_link_id"] = link.id
    deal["affiliate_link_slug"] = slug
    return deal


def import_deals(
    db: Session, service_key: str, items: list[dict], *, source: str = "manual"
) -> dict:
    key = _service(service_key)
    if source not in ("manual", "shopee", "accesstrade"):
        raise_error(400, "Nguồn deal không hợp lệ.")
    if not isinstance(items, list) or not items:
        raise_error(400, "Danh sách deal không hợp lệ.")
    if len(items) > 200:
        raise_error(400, "Tối đa 200 deal mỗi lần nhập.")
    data = _load(db)
    created = updated = 0
    results = []
    for raw in items:
        result = _upsert_deal(data, raw, key, source)
        deal = _ensure_affiliate_link(db, result["deal"])
        result["deal"] = deal
        if result["action"] == "created":
            created += 1
        else:
            updated += 1
        results.append(serialize_deal(deal))
    _save(db, data)
    return {
        "service_key": key,
        "source": source,
        "created": created,
        "updated": updated,
        "deals": results,
    }


def list_deals(db: Session, *, service_key: str | None = None, **filters) -> dict:
    data = _load(db)
    now = _now()
    rows = []
    changed = False
    for raw in data["deals"].values():
        if service_key and raw.get("service_key") != _service(service_key):
            continue
        evaluated = evaluate_deal(raw, now)
        if evaluated.get("status") != raw.get("status") or evaluated.get(
            "hidden_reasons"
        ) != raw.get("hidden_reasons"):
            raw["status"] = evaluated["status"]
            raw["hidden_reasons"] = evaluated["hidden_reasons"]
            changed = True
            history = data["history"].setdefault(raw["id"], [])
            _append_history(history, raw)
        rows.append(serialize_deal(raw, now))
    if changed:
        _save(db, data)
    warnings = [
        {
            "deal_id": row["id"],
            "name": row["name"],
            "service_key": row["service_key"],
            "reasons": row["hidden_reasons"],
        }
        for row in rows
        if row["hidden_reasons"]
    ]
    rows = apply_filters(rows, filters, now=now)
    return {"total": len(rows), "deals": rows, "warnings": warnings, "evaluated_at": _iso(now)}


def _truthy(value) -> bool:
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def apply_filters(rows: list[dict], filters: dict | None, *, now: datetime | None = None) -> list[dict]:
    params = filters or {}
    now = now or _now()
    result = list(rows)

    def number_param(name):
        value = params.get(name)
        if value in (None, ""):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            raise_error(400, f"Bộ lọc {name} phải là số.")
    category = str(params.get("category") or "").strip().lower()
    keyword = str(params.get("keyword") or "").strip().lower()
    if category:
        result = [
            row for row in result
            if str(row.get("category") or "").lower() == category
            or category in [str(k).lower() for k in (row.get("keywords") or [])]
        ]
    if keyword:
        def matches(row):
            haystack = " ".join(
                [
                    str(row.get("name") or ""),
                    str(row.get("category") or ""),
                    str(row.get("shop_name") or ""),
                    " ".join(str(k) for k in (row.get("keywords") or [])),
                ]
            ).lower()
            return keyword in haystack
        result = [row for row in result if matches(row)]
    min_discount = number_param("min_discount")
    min_commission = number_param("min_commission")
    min_price = number_param("min_price")
    max_price = number_param("max_price")
    min_sales = number_param("min_sales")
    min_rating = number_param("min_rating")
    shop_type = str(params.get("shop_type") or "").strip().lower()
    if min_discount is not None:
        result = [r for r in result if (r.get("discount_percent") or 0) >= min_discount]
    if min_commission is not None:
        result = [
            r for r in result
            if r.get("commission_percent") is not None and r["commission_percent"] >= min_commission
        ]
    if min_price is not None:
        result = [r for r in result if (r.get("current_price") or 0) >= min_price]
    if max_price is not None:
        result = [r for r in result if (r.get("current_price") or 0) <= max_price]
    if min_sales is not None:
        result = [r for r in result if (r.get("sales") or 0) >= min_sales]
    if min_rating is not None:
        result = [r for r in result if (r.get("rating") or 0) >= min_rating]
    if shop_type and shop_type != "all":
        result = [r for r in result if str(r.get("shop_type") or "unknown") == shop_type]
    if _truthy(params.get("in_stock")):
        result = [r for r in result if r.get("stock") is None or int(r.get("stock") or 0) > 0]
    if _truthy(params.get("expiring_soon")):
        result = [r for r in result if r.get("expiring_soon")]
    if _truthy(params.get("visible_only")):
        result = [r for r in result if r.get("is_visible")]
    sort = str(params.get("sort") or "score")
    if sort == "discount":
        result.sort(key=lambda r: (-(r.get("discount_percent") or 0), r.get("name") or ""))
    elif sort == "commission":
        result.sort(key=lambda r: (-(r.get("commission_percent") or 0), r.get("name") or ""))
    elif sort == "price_asc":
        result.sort(key=lambda r: (r.get("current_price") or 0, r.get("name") or ""))
    elif sort == "price_desc":
        result.sort(key=lambda r: (-(r.get("current_price") or 0), r.get("name") or ""))
    elif sort == "sales":
        result.sort(key=lambda r: (-(r.get("sales") or 0), r.get("name") or ""))
    elif sort == "rating":
        result.sort(key=lambda r: (-(r.get("rating") or 0), r.get("name") or ""))
    elif sort == "newest":
        result.sort(key=lambda r: r.get("updated_at") or "", reverse=True)
    else:
        result.sort(key=lambda r: (-(r.get("score") or 0), r.get("name") or ""))
    return result


def update_deal(db: Session, deal_id: str, updates: dict) -> dict:
    data = _load(db)
    deal = data["deals"].get(deal_id)
    if not deal:
        raise_error(404, "Không tìm thấy deal.")
    allowed = {
        "enabled",
        "link_status",
        "promo_expires_at",
        "stock",
        "current_price",
        "original_price",
        "affiliate_link",
        "category",
        "keywords",
        "name",
        "image",
        "commission_percent",
    }
    if "affiliate_link" in updates:
        updates["affiliate_link"] = _http_url(updates["affiliate_link"], "Link affiliate")
    if "current_price" in updates:
        updates["current_price"] = round(_num(updates["current_price"], "Giá hiện tại", minimum=0), 2)
    if "original_price" in updates:
        updates["original_price"] = round(_num(updates["original_price"], "Giá gốc", minimum=0), 2)
    if "stock" in updates:
        updates["stock"] = _int(updates["stock"], "Tồn kho")
    if "commission_percent" in updates:
        updates["commission_percent"] = _num(
            updates["commission_percent"], "Hoa hồng %", minimum=0, maximum=100
        )
    if "promo_expires_at" in updates:
        updates["promo_expires_at"] = _iso(_parse_dt(updates.get("promo_expires_at")))
    if updates.get("link_status") not in (None, "ok", "broken"):
        raise_error(400, "Trạng thái link chỉ nhận ok hoặc broken.")
    for key, value in updates.items():
        if key in allowed:
            deal[key] = value
    if deal.get("original_price") is not None and deal.get("current_price") is not None:
        if deal["original_price"] < deal["current_price"]:
            raise_error(400, "Giá gốc phải lớn hơn hoặc bằng giá hiện tại.")
        deal["discount_percent"] = (
            round((deal["original_price"] - deal["current_price"]) / deal["original_price"] * 100, 1)
            if deal["original_price"] > 0 and deal["original_price"] > deal["current_price"]
            else 0
        )
    now = _now()
    deal["updated_at"] = _iso(now)
    evaluated = evaluate_deal(deal, now)
    deal["status"] = evaluated["visibility_status"]
    deal["hidden_reasons"] = evaluated["hidden_reasons"]
    if "affiliate_link" in updates:
        deal = _ensure_affiliate_link(db, deal)
    _append_history(data["history"].setdefault(deal_id, []), deal)
    _save(db, data)
    return serialize_deal(deal, now)


def deal_history(db: Session, deal_id: str) -> dict:
    data = _load(db)
    if deal_id not in data["deals"]:
        raise_error(404, "Không tìm thấy deal.")
    return {
        "deal_id": deal_id,
        "history": data["history"].get(deal_id, []),
    }


def summary(db: Session) -> dict:
    data = _load(db)
    now = _now()
    by_service = {}
    hidden_reasons: dict[str, int] = {}
    test_deals = 0
    for raw in data["deals"].values():
        is_test = deal_is_test(raw)
        if is_test:
            test_deals += 1
        evaluated = evaluate_deal(raw, now)
        key = raw.get("service_key") or "bds"
        bucket = by_service.setdefault(
            key, {"total": 0, "visible": 0, "hidden": 0, "test": 0, "real": 0}
        )
        bucket["total"] += 1
        if is_test:
            bucket["test"] += 1
        else:
            bucket["real"] += 1
        if evaluated["is_visible"]:
            bucket["visible"] += 1
        else:
            bucket["hidden"] += 1
            for reason in evaluated["hidden_reasons"]:
                hidden_reasons[reason] = hidden_reasons.get(reason, 0) + 1
    return {
        "total_deals": len(data["deals"]),
        "real_deals": len(data["deals"]) - test_deals,
        "test_deals": test_deals,
        "total_carts": len(data["carts"]),
        "total_assignments": len(data["assignments"]),
        "by_service": by_service,
        "hidden_reasons": hidden_reasons,
        "max_age_hours": MAX_AGE_HOURS,
        "evaluated_at": _iso(now),
    }


# ---------------------------------------------------------------------------
# Giỏ / bộ sưu tập theo dịch vụ + placement một giỏ active mỗi vị trí
# ---------------------------------------------------------------------------

def _validate_deal_ids(data: dict, service_key: str, deal_ids) -> list[str]:
    if deal_ids is None:
        return []
    if not isinstance(deal_ids, list):
        raise_error(400, "Danh sách deal trong giỏ không hợp lệ.")
    result: list[str] = []
    for raw_id in deal_ids:
        deal_id = str(raw_id or "").strip()
        if not deal_id:
            continue
        if deal_id in result:
            continue
        deal = data["deals"].get(deal_id)
        if not deal:
            raise_error(400, "Deal trong giỏ không tồn tại.")
        if deal.get("service_key") != service_key:
            raise_error(400, "Deal không thuộc dịch vụ của giỏ.")
        if deal_is_test(deal):
            raise_error(400, "Deal kiểm thử/smoke không được đưa vào giỏ real.")
        result.append(deal_id)
    return result


def _serialize_cart(data: dict, cart: dict, now: datetime | None = None) -> dict:
    now = now or _now()
    deals = []
    total_commission = 0.0
    has_all_commission = True
    for deal_id in cart.get("deal_ids") or []:
        raw = data["deals"].get(deal_id)
        if not raw:
            continue
        row = serialize_deal(raw, now)
        deals.append(row)
        if row.get("estimated_commission") is None:
            has_all_commission = False
        else:
            total_commission += float(row["estimated_commission"])
    return {
        **cart,
        "deal_count": len(deals),
        "deals": deals,
        "estimated_commission_total": round(total_commission, 2) if deals and has_all_commission else None,
        "estimated_commission_note": (
            "Tổng ước tính từ giá hiện tại × % hoa hồng thật của từng deal"
            if deals and has_all_commission
            else "Thiếu dữ liệu hoa hồng thật của một số deal để ước tính"
        ),
    }


def list_carts(db: Session, service_key: str | None = None) -> dict:
    data = _load(db)
    now = _now()
    rows = [
        _serialize_cart(data, cart, now)
        for cart in data["carts"].values()
        if not service_key or cart.get("service_key") == _service(service_key)
    ]
    rows.sort(key=lambda row: str(row.get("updated_at") or ""), reverse=True)
    return {"total": len(rows), "carts": rows}


def create_cart(db: Session, payload: dict) -> dict:
    service_key = _service(payload.get("service_key"))
    name = str(payload.get("name") or "").strip()[:160]
    if not name:
        raise_error(400, "Thiếu tên giỏ deal.")
    data = _load(db)
    deal_ids = _validate_deal_ids(data, service_key, payload.get("deal_ids") or [])
    now = _now()
    cart = {
        "id": new_id("cart"),
        "service_key": service_key,
        "name": name,
        "note": str(payload.get("note") or "").strip()[:500],
        "deal_ids": deal_ids,
        "enabled": bool(payload.get("enabled", True)),
        "start_at": _iso(_parse_dt(payload.get("start_at"))),
        "end_at": _iso(_parse_dt(payload.get("end_at"))),
        "created_at": _iso(now),
        "updated_at": _iso(now),
    }
    _validate_cart_schedule(cart)
    data["carts"][cart["id"]] = cart
    _save(db, data)
    return _serialize_cart(data, cart, now)


def _validate_cart_schedule(cart: dict) -> None:
    start = _parse_dt(cart.get("start_at"))
    end = _parse_dt(cart.get("end_at"))
    if start and end and start >= end:
        raise_error(400, "Thời gian bắt đầu giỏ phải trước thời gian kết thúc.")


def update_cart(db: Session, cart_id: str, payload: dict) -> dict:
    data = _load(db)
    cart = data["carts"].get(cart_id)
    if not cart:
        raise_error(404, "Không tìm thấy giỏ deal.")
    if "name" in payload:
        name = str(payload.get("name") or "").strip()[:160]
        if not name:
            raise_error(400, "Thiếu tên giỏ deal.")
        cart["name"] = name
    if "note" in payload:
        cart["note"] = str(payload.get("note") or "").strip()[:500]
    if "deal_ids" in payload:
        cart["deal_ids"] = _validate_deal_ids(data, cart["service_key"], payload.get("deal_ids"))
    if "enabled" in payload:
        cart["enabled"] = bool(payload.get("enabled"))
    if "start_at" in payload:
        cart["start_at"] = _iso(_parse_dt(payload.get("start_at")))
    if "end_at" in payload:
        cart["end_at"] = _iso(_parse_dt(payload.get("end_at")))
    _validate_cart_schedule(cart)
    cart["updated_at"] = _iso(_now())
    _save(db, data)
    return _serialize_cart(data, cart)


def delete_cart(db: Session, cart_id: str) -> None:
    data = _load(db)
    if cart_id not in data["carts"]:
        raise_error(404, "Không tìm thấy giỏ deal.")
    if any(row.get("cart_id") == cart_id for row in data["assignments"]):
        raise_error(409, "Giỏ đang được gán vào vị trí hiển thị; gỡ vị trí trước khi xóa.")
    del data["carts"][cart_id]
    _save(db, data)


def _assignment_overlaps(a: dict, b: dict) -> bool:
    a_start, a_end = _parse_dt(a.get("starts_at")), _parse_dt(a.get("ends_at"))
    b_start, b_end = _parse_dt(b.get("starts_at")), _parse_dt(b.get("ends_at"))
    if a_end and b_start and a_end <= b_start:
        return False
    if b_end and a_start and b_end <= a_start:
        return False
    return True


def list_assignments(db: Session, service_key: str | None = None) -> dict:
    data = _load(db)
    rows = data["assignments"]
    if service_key:
        service = _service(service_key)
        rows = [row for row in rows if row.get("service_key") == service]
    return {"total": len(rows), "assignments": rows}


def create_assignment(db: Session, payload: dict) -> dict:
    code = str(payload.get("placement_code") or payload.get("placement") or "").strip()
    mapping = placement_map()
    if code not in mapping:
        raise_error(400, "Mã vị trí hiển thị không hợp lệ.")
    placement = mapping[code]
    data = _load(db)
    cart_id = str(payload.get("cart_id") or "").strip()
    cart = data["carts"].get(cart_id)
    if not cart:
        raise_error(404, "Không tìm thấy giỏ deal.")
    if cart.get("service_key") != placement["service_key"]:
        raise_error(400, "Giỏ không thuộc dịch vụ của vị trí hiển thị.")
    assignment = {
        "id": new_id("asg"),
        "placement_code": code,
        "service_key": placement["service_key"],
        "cart_id": cart_id,
        "enabled": bool(payload.get("enabled", True)),
        "starts_at": _iso(_parse_dt(payload.get("starts_at"))),
        "ends_at": _iso(_parse_dt(payload.get("ends_at"))),
        "created_at": _iso(_now()),
    }
    start = _parse_dt(assignment["starts_at"])
    end = _parse_dt(assignment["ends_at"])
    if start and end and start >= end:
        raise_error(400, "Thời gian bắt đầu lịch phải trước thời gian kết thúc.")
    if assignment["enabled"]:
        for existing in data["assignments"]:
            if existing.get("placement_code") != code or not existing.get("enabled", True):
                continue
            if _assignment_overlaps(existing, assignment):
                raise_error(409, "Vị trí này đã có giỏ hoạt động trong khung giờ trùng lặp.")
    data["assignments"].append(assignment)
    _save(db, data)
    return assignment


def delete_assignment(db: Session, assignment_id: str) -> None:
    data = _load(db)
    before = len(data["assignments"])
    data["assignments"] = [row for row in data["assignments"] if row.get("id") != assignment_id]
    if len(data["assignments"]) == before:
        raise_error(404, "Không tìm thấy lịch gán vị trí.")
    _save(db, data)


def _in_window(start, end, now: datetime) -> bool:
    start_dt = _parse_dt(start)
    end_dt = _parse_dt(end)
    if start_dt and now < start_dt:
        return False
    if end_dt and now >= end_dt:
        return False
    return True


def active_assignment(data: dict, placement_code: str, now: datetime | None = None) -> dict | None:
    now = now or _now()
    candidates = [
        row
        for row in data["assignments"]
        if row.get("placement_code") == placement_code
        and row.get("enabled", True)
        and _in_window(row.get("starts_at"), row.get("ends_at"), now)
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda row: row.get("starts_at") or "", reverse=True)
    return candidates[0]


# ---------------------------------------------------------------------------
# Widget công khai (cache nhẹ) + click đếm rồi redirect + nhúng 1 lần
# ---------------------------------------------------------------------------

def _empty_widget(placement: dict, reason: str, message: str) -> dict:
    return {
        "placement": {
            "code": placement["code"],
            "service_key": placement["service_key"],
            "label": placement["label"],
        },
        "service_key": placement["service_key"],
        "cart": None,
        "disclosure": DISCLOSURE,
        "items": [],
        "empty_state": {"code": reason, "message": message},
        "generated_at": _now_iso(),
        "cache_ttl_seconds": CACHE_TTL_SECONDS,
    }


def _widget_payload(db: Session, placement_code: str, now: datetime | None = None) -> tuple[dict, str]:
    now = now or _now()
    mapping = placement_map()
    if placement_code not in mapping:
        raise_error(404, "Không tìm thấy vị trí hiển thị.")
    placement = mapping[placement_code]
    data = _load(db)
    assignment = active_assignment(data, placement_code, now)
    if not assignment:
        payload = _empty_widget(
            placement,
            "no_active_cart",
            "Chưa có giỏ deal nào đang hoạt động cho vị trí này.",
        )
        return payload, f"v{data['meta'].get('version', 1)}-{placement_code}-empty"
    cart = data["carts"].get(assignment["cart_id"])
    if not cart or not cart.get("enabled", True) or not _in_window(
        cart.get("start_at"), cart.get("end_at"), now
    ):
        payload = _empty_widget(
            placement,
            "cart_inactive",
            "Giỏ deal đang tắt hoặc ngoài khung giờ hoạt động.",
        )
        return payload, f"v{data['meta'].get('version', 1)}-{placement_code}-inactive"
    items = []
    signatures = []
    for deal_id in cart.get("deal_ids") or []:
        raw = data["deals"].get(deal_id)
        if not raw or deal_is_test(raw):
            continue
        evaluated = evaluate_deal(raw, now)
        if not evaluated.get("is_visible"):
            continue
        claimed = score_deal(raw, now)
        signatures.append(f"{deal_id}:{raw.get('updated_at')}")
        items.append(
            {
                "id": raw["id"],
                "name": raw["name"],
                "image": raw.get("image") or "",
                "current_price": raw.get("current_price"),
                "original_price": raw.get("original_price"),
                "discount_percent": raw.get("discount_percent"),
                "commission_percent": raw.get("commission_percent"),
                "estimated_commission": claimed.get("estimated_commission"),
                "sales": raw.get("sales"),
                "rating": raw.get("rating"),
                "stock": raw.get("stock"),
                "shop_name": raw.get("shop_name") or "",
                "shop_type": raw.get("shop_type") or "unknown",
                "score": claimed.get("score"),
                "promo_expires_at": raw.get("promo_expires_at"),
                "sync_time": raw.get("sync_time"),
                "updated_at": raw.get("updated_at"),
                "click_url": (
                    f"/go/deal/{raw['id']}?placement={urllib.parse.quote(placement_code)}"
                    f"&cart={urllib.parse.quote(cart['id'])}"
                ),
                "target": "_blank",
                "rel": "sponsored nofollow noopener",
                "affiliate_disclosure": "Có thể nhận hoa hồng (affiliate)",
            }
        )
    if not items:
        payload = _empty_widget(
            placement,
            "no_visible_deals",
            "Các deal trong giỏ đang bị ẩn do hết hạn, hết hàng hoặc dữ liệu quá cũ.",
        )
        return payload, f"v{data['meta'].get('version', 1)}-{placement_code}-empty"
    payload = {
        "placement": {
            "code": placement["code"],
            "service_key": placement["service_key"],
            "label": placement["label"],
        },
        "service_key": placement["service_key"],
        "cart": {"id": cart["id"], "name": cart.get("name") or ""},
        "disclosure": DISCLOSURE,
        "items": items,
        "empty_state": None,
        "generated_at": _now_iso(),
        "cache_ttl_seconds": CACHE_TTL_SECONDS,
    }
    signature = f"v{data['meta'].get('version', 1)}-{placement_code}-{cart['id']}-" + "|".join(signatures)
    return payload, signature


def build_widget(db: Session, placement_code: str) -> tuple[dict, str]:
    payload, signature = _widget_payload(db, placement_code, _now())
    etag = '"' + hashlib.sha1(signature.encode("utf-8")).hexdigest()[:16] + '"'
    cached = _WIDGET_CACHE.get(placement_code)
    now_ts = time.time()
    if cached and cached["etag"] == etag and now_ts - cached["at"] < CACHE_TTL_SECONDS:
        return cached["payload"], etag
    _WIDGET_CACHE[placement_code] = {"etag": etag, "at": now_ts, "payload": payload}
    return payload, etag


def _embed_public_base(origin: str) -> tuple[str, str, bool]:
    """Trả (base, environment, production_ready).

    Ưu tiên CMS_PUBLIC_URL khi đã có tên miền HTTPS thật. Không tự bịa domain;
    nếu chỉ có origin HTTP/IP của staging thì ghi rõ chỉ dùng staging.
    """
    configured = str(os.environ.get("CMS_PUBLIC_URL") or "").strip().rstrip("/")
    candidate = configured or str(origin or "").strip().rstrip("/")
    parsed = urllib.parse.urlparse(candidate)
    host = parsed.hostname or ""
    is_https = parsed.scheme == "https"
    is_private_ip = bool(re.match(r"^(\d{1,3}\.){3}\d{1,3}$", host)) or host in ("localhost", "127.0.0.1")
    production_ready = bool(is_https and host and not is_private_ip)
    environment = "production" if production_ready else "staging"
    return candidate, environment, production_ready


def embed_code(placement_code: str, origin: str) -> dict:
    mapping = placement_map()
    if placement_code not in mapping:
        raise_error(404, "Không tìm thấy vị trí hiển thị.")
    base, environment, production_ready = _embed_public_base(origin)
    placement = mapping[placement_code]
    snippet = (
        f'<!-- Deal widget {placement_code} -->\n'
        f'<div data-deal-widget="{placement_code}"></div>\n'
        f'<script async src="{base}/widgets/deal-widget.js"></script>'
    )
    if production_ready:
        note = "Mã nhúng dùng tên miền HTTPS thật; có thể dán lên trang vệ tinh đã trỏ đúng tên miền."
    else:
        note = (
            "Chỉ dùng để thử trên staging (đang là HTTP/IP). Chưa có tên miền HTTPS thật "
            "trong cấu hình CMS nên chưa dùng mã này cho trang công khai."
        )
    return {
        "placement": placement,
        "embed_html": snippet,
        "api_url": f"{base}/api/public/deal-widget?placement={urllib.parse.quote(placement_code)}",
        "script_url": f"{base}/widgets/deal-widget.js",
        "disclosure": DISCLOSURE,
        "environment": environment,
        "is_production_ready": production_ready,
        "note": note,
    }


def click_deal(
    db: Session,
    deal_id: str,
    *,
    placement_code: str | None,
    cart_id: str | None,
    query_params: dict | None = None,
    user_agent: str | None = None,
    referrer: str | None = None,
    client_ip: str | None = None,
    host: str | None = None,
) -> dict:
    data = _load(db)
    raw = data["deals"].get(deal_id)
    if not raw:
        raise_error(404, "Không tìm thấy deal.")
    now = _now()
    evaluated = evaluate_deal(raw, now)
    if not evaluated.get("is_visible"):
        raise_error(410, "Deal không còn khả dụng.")
    metadata = {
        "service_key": raw["service_key"],
        "deal_id": raw["id"],
        "product_id": raw.get("source_product_id"),
        "shop_id": raw.get("shop_id"),
        "source": raw.get("source"),
        "slug": raw.get("affiliate_link_slug"),
        "cta_label": raw.get("name"),
        "cta_location": placement_code or "deal_widget",
        "placement": placement_code or "",
        "cart_id": cart_id or "",
        "destination": raw.get("source") or "affiliate",
        "landing_page": (
            (query_params or {}).get("landing_page") or (query_params or {}).get("page") or ""
        ),
    }
    body = {
        "event_type": "affiliate_click",
        "site_key": raw["service_key"],
        "metadata": metadata,
    }
    for key in ("utm_source", "utm_medium", "utm_campaign", "utm_content", "session_id", "page_path"):
        value = (query_params or {}).get(key)
        if value:
            body[key] = value
    if not body.get("page_path") and (query_params or {}).get("page"):
        body["page_path"] = query_params["page"]
    fields = build_event_fields(
        body,
        user_agent=user_agent,
        referrer_header=referrer,
        client_ip=client_ip,
        query_params=query_params or {},
        host=host,
    )
    fields["site_key"] = raw["service_key"]
    fields["entity_type"] = "deal"
    fields["entity_id"] = raw["id"]
    event = record_event(db, fields.pop("event_type"), **fields)
    db.commit()
    db.refresh(event)
    target = raw["affiliate_link"]
    parsed = urllib.parse.urlsplit(target)
    pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    tags = {
        "ec_service": raw["service_key"],
        "ec_placement": placement_code or "",
        "ec_cart": cart_id or "",
        "ec_deal": raw["id"],
        "ec_product": raw.get("source_product_id") or "",
        "ec_page": (query_params or {}).get("page_path") or "",
    }
    existing_keys = {key for key, _ in pairs}
    for key, value in tags.items():
        if value and key not in existing_keys:
            pairs.append((key, value))
    redirected = urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(pairs), parsed.fragment)
    )
    return {
        "redirect_url": redirected,
        "event_id": event.id,
        "deal_id": raw["id"],
        "service_key": raw["service_key"],
        "placement_code": placement_code or "",
        "cart_id": cart_id or "",
    }


# ---------------------------------------------------------------------------
# Đồng bộ provider (không bịa dữ liệu khi thiếu quyền)
# ---------------------------------------------------------------------------

SHOPEE_SEARCH_QUERY = (
    "query Search($keyword: String!, $page: Int!, $limit: Int!) { "
    "productOfferV2(keyword: $keyword, page: $page, limit: $limit) { "
    "nodes { productName productId shopId shopName imageUrl price priceMin priceMax "
    "priceDiscountRate commissionRate sales ratingStar stock productLink offerLink } } }"
)


def _parse_shopee_nodes(body: dict) -> list[dict]:
    try:
        nodes = body["data"]["productOfferV2"]["nodes"] or []
    except (KeyError, TypeError):
        return []
    items = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        price = node.get("price") or node.get("priceMin")
        link = node.get("offerLink") or node.get("productLink")
        items.append(
            {
                "product_id": node.get("productId"),
                "shop_id": node.get("shopId"),
                "shop_name": node.get("shopName"),
                "name": node.get("productName"),
                "image": node.get("imageUrl"),
                "current_price": price,
                "original_price": None,
                "discount_percent": node.get("priceDiscountRate"),
                "commission_percent": node.get("commissionRate"),
                "sales": node.get("sales"),
                "rating": node.get("ratingStar"),
                "stock": node.get("stock"),
                "shop_type": "unknown",
                "affiliate_link": link,
                "sync_time": _now_iso(),
            }
        )
    return items


def sync_provider(
    db: Session,
    *,
    service_key: str,
    provider: str = "shopee",
    keywords: list[str] | None = None,
    limit: int = 20,
) -> dict:
    key = _service(service_key)
    provider_key = str(provider or "shopee").strip().lower()
    if provider_key not in ("shopee", "accesstrade"):
        raise_error(400, "Nguồn đồng bộ không hợp lệ.")
    taxonomy = categories_for(key)
    search_terms = [str(item).strip() for item in (keywords or taxonomy["keywords"]) if str(item).strip()]
    if provider_key == "shopee":
        missing = _missing_env(SHOPEE_ENV)
        if missing:
            return {
                "service_key": key,
                "provider": "shopee",
                "status": "waiting_permission",
                "imported": 0,
                "updated": 0,
                "missing_env": missing,
                "keywords": search_terms,
                "message": (
                    "Đang chờ quyền Shopee Affiliate Open API trên server. "
                    "Chưa đồng bộ, chưa tạo deal nào; không tạo deal mẫu."
                ),
                "synced_at": _now_iso(),
            }
        all_items: list[dict] = []
        errors: list[str] = []
        for term in search_terms[:10]:
            result = _shopee_call(
                SHOPEE_SEARCH_QUERY,
                {"keyword": term, "page": 1, "limit": max(1, min(int(limit or 20), 50))},
            )
            if not result.get("ok"):
                errors.append(f"{term}: {result.get('message')}")
                continue
            all_items.extend(_parse_shopee_nodes(result.get("body") or {}))
        if not all_items:
            return {
                "service_key": key,
                "provider": "shopee",
                "status": "permission_error" if errors else "no_data",
                "imported": 0,
                "updated": 0,
                "errors": errors,
                "keywords": search_terms,
                "message": "Chưa lấy được sản phẩm thật từ Shopee; không tạo deal mẫu.",
                "synced_at": _now_iso(),
            }
        result = import_deals(db, key, all_items, source="shopee")
        return {
            "service_key": key,
            "provider": "shopee",
            "status": "synced",
            "imported": result["created"],
            "updated": result["updated"],
            "errors": errors,
            "keywords": search_terms,
            "message": f"Đã đồng bộ {result['created']} deal mới, {result['updated']} cập nhật.",
            "synced_at": _now_iso(),
        }
    accesstrade = accesstrade_status()
    if accesstrade["status"] != "configured":
        return {
            "service_key": key,
            "provider": "accesstrade",
            "status": "waiting_permission",
            "imported": 0,
            "updated": 0,
            "missing_env": accesstrade.get("missing_env") or [],
            "keywords": search_terms,
            "message": (
                "Chưa có xác nhận chiến dịch ACCESSTRADE được duyệt; chưa đồng bộ, chưa tạo deal nào."
            ),
            "synced_at": _now_iso(),
        }
    feed_url = str(os.environ.get("ACCESSTRADE_FEED_URL") or "").strip()
    if not feed_url:
        return {
            "service_key": key,
            "provider": "accesstrade",
            "status": "waiting_feed_url",
            "imported": 0,
            "updated": 0,
            "keywords": search_terms,
            "message": "Thiếu cấu hình đường dẫn Product Feed của ACCESSTRADE trên server.",
            "synced_at": _now_iso(),
        }
    request = urllib.request.Request(
        feed_url,
        headers={
            "Accept": "application/json",
            "X-API-KEY": os.environ.get("ACCESSTRADE_API_KEY", ""),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return {
            "service_key": key,
            "provider": "accesstrade",
            "status": "sync_error",
            "imported": 0,
            "updated": 0,
            "message": _safe_error(str(exc)),
            "synced_at": _now_iso(),
        }
    raw_items = payload.get("items") or payload.get("data") or [] if isinstance(payload, dict) else payload
    if not isinstance(raw_items, list) or not raw_items:
        return {
            "service_key": key,
            "provider": "accesstrade",
            "status": "no_data",
            "imported": 0,
            "updated": 0,
            "message": "Feed ACCESSTRADE không có sản phẩm; không tạo deal mẫu.",
            "synced_at": _now_iso(),
        }
    mapped = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        mapped.append(
            {
                "product_id": item.get("product_id") or item.get("id"),
                "shop_id": item.get("shop_id") or item.get("merchant_id") or "accesstrade",
                "shop_name": item.get("shop_name") or item.get("merchant_name"),
                "name": item.get("name") or item.get("product_name"),
                "image": item.get("image") or item.get("image_url"),
                "current_price": item.get("price") or item.get("sale_price"),
                "original_price": item.get("original_price") or item.get("list_price"),
                "commission_percent": item.get("commission_percent") or item.get("commission_rate"),
                "sales": item.get("sales"),
                "rating": item.get("rating"),
                "stock": item.get("stock"),
                "shop_type": item.get("shop_type") or "unknown",
                "affiliate_link": item.get("affiliate_link") or item.get("link"),
                "sync_time": _now_iso(),
            }
        )
    if not mapped:
        return {
            "service_key": key,
            "provider": "accesstrade",
            "status": "no_data",
            "imported": 0,
            "updated": 0,
            "message": "Feed không có bản ghi hợp lệ; không tạo deal mẫu.",
            "synced_at": _now_iso(),
        }
    result = import_deals(db, key, mapped, source="accesstrade")
    return {
        "service_key": key,
        "provider": "accesstrade",
        "status": "synced",
        "imported": result["created"],
        "updated": result["updated"],
        "keywords": search_terms,
        "message": f"Đã đồng bộ {result['created']} deal mới, {result['updated']} cập nhật.",
        "synced_at": _now_iso(),
    }


def _client_ip(request) -> str | None:
    from ..rate_limit import client_ip as resolve_client_ip

    ip = resolve_client_ip(request)
    if not ip or ip == "unknown":
        return None
    return ip


def request_client_ip(request) -> str | None:
    return _client_ip(request)
