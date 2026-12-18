"""Kế hoạch nội dung 14 ngày cho CMS dịch vụ."""

from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta
from urllib.parse import parse_qs, urlencode, urlparse

from sqlalchemy.orm import Session

from ..models import utcnow
from ..responses import raise_error
from .common import saigon_now_iso
from .json_store import get_json_setting, set_json_setting
from .services_registry import SERVICE_KEYS

PLAN_KEY = "service_content_plan_v2"
ALLOWED_SERVICES = set(SERVICE_KEYS) | {"all"}
ALLOWED_TYPES = {"article", "utility", "game", "product_page", "waitlist", "tool"}
ALLOWED_STATUSES = {"planned", "draft", "published", "paused"}
ALLOWED_APPROVAL_STATUSES = {"pending", "approved", "rejected"}
APPROVAL_NOTE = "Nháp/chờ duyệt chính xác từng chữ; chỉ đánh dấu đã đăng sau khi được duyệt."
ALLOWED_DECISIONS = {"pending", "keep", "fix", "stop"}
METRIC_FIELDS = ("views", "clicks", "utility_uses", "affiliate_clicks")
ALLOWED_METRICS_SOURCES = {"not_connected", "manual", "connected"}

DECISION_RULE = (
    "Sau 14 ngày: giữ nếu có lượt xem/click/công cụ dùng thật; sửa nếu có traffic thật nhưng chưa có "
    "click hoặc hành động hữu ích; dừng nếu không có traffic thật hoặc nội dung không còn liên quan tự nhiên. "
    "Tiêu chí theo dõi: views, clicks, utility use, affiliate click và chất lượng kênh truy cập của từng dịch vụ. "
    "Dịch vụ chưa nối dữ liệu hiển thị “Chưa nối dữ liệu”, không coi 0 là đã đo."
)


def _empty_metrics() -> dict:
    return {field: 0 for field in METRIC_FIELDS}


def _item(
    item_id: str,
    service_key: str,
    day: int,
    title: str,
    content_type: str,
    channel: str,
    distribution_source: str,
    target_bds_url: str = "",
) -> dict:
    return {
        "id": item_id,
        "service_key": service_key,
        "day": day,
        "title": title,
        "content_type": content_type,
        "channel": channel,
        "distribution_source": distribution_source,
        "target_bds_url": target_bds_url,
        "status": "draft",
        "approval_status": "pending",
        "metrics": _empty_metrics(),
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    }


DEFAULT_ITEMS = [
    _item(
        "cp-01",
        "bds",
        1,
        "Danh sách nhà/đất Nam Hòa Xuân theo ngân sách dưới 3 tỷ",
        "article",
        "seo",
        "SEO + Facebook Page BĐS",
        "/nam-hoa-xuan",
    ),
    _item(
        "cp-02",
        "varena",
        2,
        "Công cụ chia tiền sân cầu lông theo số người và ca chơi",
        "tool",
        "facebook",
        "Facebook nhóm cầu lông Đà Nẵng",
    ),
    _item(
        "cp-03",
        "iqkids",
        3,
        "Game miễn phí rèn tính nhẩm cho bé 6-10 tuổi",
        "game",
        "facebook",
        "Facebook phụ huynh + Zalo nhóm lớp",
    ),
    _item(
        "cp-04",
        "bds",
        4,
        "Chi phí sang tên nhà đất Đà Nẵng: tính nhanh theo giá trị căn nhà",
        "utility",
        "seo",
        "SEO + tiện ích trang BĐS",
        "/tien-ich/tinh-chi-phi-sang-ten",
    ),
    _item(
        "cp-05",
        "nongsan",
        5,
        "Trang sản phẩm theo mùa + danh sách chờ giao nhận",
        "waitlist",
        "facebook",
        "Facebook Page Nông Sản Xanh",
    ),
    _item(
        "cp-06",
        "bds",
        6,
        "Vay mua nhà 2 tỷ trong 20 năm: tính lãi và tiền trả hằng tháng",
        "utility",
        "seo",
        "SEO + công cụ tính lãi vay",
        "/tien-ich/tinh-lai-vay",
    ),
    _item(
        "cp-07",
        "varena",
        7,
        "Chọn vợt cầu lông cho người mới: so sánh theo ngân sách",
        "article",
        "seo",
        "SEO V-Arena + Facebook",
    ),
    _item(
        "cp-08",
        "iqkids",
        8,
        "Chọn khu dân cư gần trường cho phụ huynh có con tiểu học",
        "article",
        "seo",
        "SEO IQ Kids + Zalo phụ huynh",
        "/nam-hoa-xuan",
    ),
    _item(
        "cp-09",
        "bds",
        9,
        "Đất nền Nam Đà Nẵng theo ngân sách 2-5 tỷ: so sánh khu vực",
        "article",
        "facebook",
        "Facebook Page BĐS + SEO",
        "/nam-hoa-xuan/dat-nen",
    ),
    _item(
        "cp-10",
        "nongsan",
        10,
        "Chi phí sinh hoạt và đi chợ cho gia đình mới chuyển nhà",
        "article",
        "seo",
        "SEO Nông Sản Xanh + Facebook",
    ),
    _item(
        "cp-11",
        "bds",
        11,
        "Nhà phố 3-5 tỷ Nam Đà Nẵng: chọn khu theo ngân sách gia đình",
        "article",
        "facebook",
        "Facebook Page BĐS + SEO",
        "/nam-hoa-xuan/nha-pho",
    ),
    _item(
        "cp-12",
        "varena",
        12,
        "Sân cầu lông quanh Nam Hòa Xuân: cộng đồng nào phù hợp người mới?",
        "article",
        "seo",
        "SEO V-Arena + nhóm cộng đồng",
        "/nam-hoa-xuan",
    ),
    _item(
        "cp-13",
        "bds",
        13,
        "Khu dân cư gần trường và chợ quanh Nam Hòa Xuân: gợi ý cho gia đình trẻ",
        "article",
        "seo",
        "SEO BĐS + Facebook",
        "/nam-hoa-xuan",
    ),
    _item(
        "cp-14",
        "iqkids",
        14,
        "Bảng tính nhẩm vui cho bé: mẹo luyện mỗi ngày 10 phút",
        "game",
        "facebook",
        "Facebook phụ huynh + Zalo nhóm lớp",
    ),
]


def _tag_target_url(url: str, *, service_key: str, item_id: str) -> str:
    if not url:
        return ""
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    if query.get("utm_source"):
        return url
    params = {
        "utm_source": service_key or "cms",
        "utm_medium": "content_plan",
        "utm_campaign": "content_14d",
        "utm_content": item_id,
    }
    extra = urlencode(params)
    separator = "&" if parsed.query else "?"
    return f"{url}{separator}{extra}"


def _clean_metrics(raw_metrics) -> dict:
    source = raw_metrics if isinstance(raw_metrics, dict) else {}
    result = {}
    for field in METRIC_FIELDS:
        try:
            number = int(float(source.get(field) or 0))
        except (TypeError, ValueError):
            number = 0
        result[field] = max(0, number)
    return result


def _default_item(item: dict) -> dict:
    copy = deepcopy(item)
    copy["metrics"] = _clean_metrics(copy.get("metrics"))
    metrics_source = str(copy.get("metrics_source") or "not_connected").strip().lower()
    if metrics_source not in ALLOWED_METRICS_SOURCES:
        metrics_source = "not_connected"
    copy["metrics_source"] = metrics_source
    copy.setdefault("decision", "pending")
    copy.setdefault("decision_note", "")
    copy.setdefault("approval_status", "pending")
    copy.setdefault("approval_note", APPROVAL_NOTE)
    copy["target_bds_url"] = _tag_target_url(
        str(copy.get("target_bds_url") or ""),
        service_key=str(copy.get("service_key") or ""),
        item_id=str(copy.get("id") or "cp-00"),
    )
    return copy


def _normalize_date(value) -> str:
    raw = str(value or "").strip()
    if not raw:
        return utcnow().date().isoformat()
    try:
        parsed = date.fromisoformat(raw[:10])
    except ValueError:
        raise_error(400, "Ngày bắt đầu kế hoạch phải theo định dạng YYYY-MM-DD.")
    return parsed.isoformat()


def _validate_url(value) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if raw.startswith("/") and not raw.startswith("//"):
        return raw[:300]
    if raw.startswith(("http://", "https://")):
        return raw[:500]
    raise_error(400, "Trang đích BĐS phải là đường dẫn nội bộ hoặc URL http(s).")


def _validate_metrics(raw) -> dict:
    metrics = raw if isinstance(raw, dict) else {}
    result = {}
    for field in METRIC_FIELDS:
        value = metrics.get(field, 0)
        try:
            number = int(float(value or 0))
        except (TypeError, ValueError):
            raise_error(400, f"Chỉ số {field} phải là số nguyên không âm.")
        if number < 0:
            raise_error(400, f"Chỉ số {field} không được âm.")
        result[field] = number
    return result


def _normalize_item(raw: dict, index: int) -> dict:
    if not isinstance(raw, dict):
        raise_error(400, "Mục kế hoạch nội dung không hợp lệ.")
    service_key = str(raw.get("service_key") or "").strip().lower()
    if service_key not in SERVICE_KEYS:
        raise_error(400, f"Dịch vụ trong kế hoạch nội dung không hợp lệ (dịch vụ {service_key}).")
    title = str(raw.get("title") or "").strip()
    if not title:
        raise_error(400, "Tiêu đề nội dung không được để trống.")
    try:
        day = int(raw.get("day") or 0)
    except (TypeError, ValueError):
        raise_error(400, "Ngày trong kế hoạch phải là số 1-14.")
    if day < 1 or day > 14:
        raise_error(400, "Ngày trong kế hoạch phải từ 1 đến 14.")
    content_type = str(raw.get("content_type") or "article").strip().lower()
    if content_type not in ALLOWED_TYPES:
        raise_error(400, "Loại nội dung không hợp lệ.")
    status = str(raw.get("status") or "draft").strip().lower()
    if status not in ALLOWED_STATUSES:
        raise_error(400, "Trạng thái đăng không hợp lệ.")
    approval_status = str(raw.get("approval_status") or "pending").strip().lower()
    if approval_status not in ALLOWED_APPROVAL_STATUSES:
        raise_error(400, "Trạng thái duyệt nội dung không hợp lệ.")
    if status == "published" and approval_status != "approved":
        raise_error(400, "Chỉ được đánh dấu đã đăng sau khi duyệt chính xác từng chữ (approval_status=approved).")
    decision = str(raw.get("decision") or "pending").strip().lower()
    if decision not in ALLOWED_DECISIONS:
        raise_error(400, "Quyết định giữ/sửa/dừng không hợp lệ.")
    metrics_source = str(raw.get("metrics_source") or "not_connected").strip().lower()
    if metrics_source not in ALLOWED_METRICS_SOURCES:
        metrics_source = "not_connected"
    item_id = str(raw.get("id") or f"cp-{index + 1:02d}").strip()[:64] or f"cp-{index + 1:02d}"
    return {
        "id": item_id,
        "service_key": service_key,
        "day": day,
        "title": title[:240],
        "content_type": content_type,
        "channel": str(raw.get("channel") or "").strip()[:64],
        "distribution_source": str(raw.get("distribution_source") or "").strip()[:200],
        "target_bds_url": _validate_url(raw.get("target_bds_url")),
        "status": status,
        "approval_status": approval_status,
        "approval_note": str(raw.get("approval_note") or "").strip()[:300],
        "metrics": _validate_metrics(raw.get("metrics")),
        "metrics_source": metrics_source,
        "decision": decision,
        "decision_note": str(raw.get("decision_note") or "").strip()[:500],
    }


def _decorate(plan: dict, *, source: str) -> dict:
    start = date.fromisoformat(plan["start_date"])
    items = []
    for item in plan.get("items", []):
        row = _default_item(item)
        scheduled = start + timedelta(days=max(int(row.get("day") or 1) - 1, 0))
        row["scheduled_date"] = scheduled.isoformat()
        items.append(row)
    items.sort(key=lambda row: (row.get("day") or 0, row.get("service_key") or "", row.get("id") or ""))
    return {
        "start_date": start.isoformat(),
        "review_day": 14,
        "review_date": (start + timedelta(days=14)).isoformat(),
        "total_days": 14,
        "metric_fields": list(METRIC_FIELDS),
        "decision_rule": DECISION_RULE,
        "source": source,
        "updated_at": plan.get("updated_at"),
        "items": items,
    }


def _stored_plan(db: Session) -> dict | None:
    data = get_json_setting(db, PLAN_KEY, {})
    if isinstance(data, dict) and isinstance(data.get("items"), list) and data.get("items"):
        start_date = data.get("start_date") or utcnow().date().isoformat()
        return {
            "start_date": _normalize_date(start_date),
            "items": data.get("items") or [],
            "updated_at": data.get("updated_at"),
        }
    return None


def get_content_plan(db: Session, start_date: str | None = None) -> dict:
    stored = _stored_plan(db)
    if stored:
        plan = _decorate(stored, source="stored")
        if start_date:
            normalized = _normalize_date(start_date)
            if normalized != plan["start_date"]:
                base = {"start_date": normalized, "items": stored["items"], "updated_at": stored.get("updated_at")}
                plan = _decorate(base, source="stored")
        return plan
    plan = _decorate(
        {
            "start_date": _normalize_date(start_date),
            "items": [_default_item(item) for item in DEFAULT_ITEMS],
        },
        source="default",
    )
    return plan


def save_content_plan(db: Session, payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise_error(400, "Kế hoạch nội dung không hợp lệ.")
    items_raw = payload.get("items")
    if not isinstance(items_raw, list) or not items_raw:
        raise_error(400, "Kế hoạch nội dung cần danh sách mục.")
    if len(items_raw) > 100:
        raise_error(400, "Kế hoạch nội dung quá lớn (tối đa 100 mục).")
    items = [_normalize_item(item, index) for index, item in enumerate(items_raw)]
    seen: set[str] = set()
    for item in items:
        if item["id"] in seen:
            raise_error(400, "Mã mục kế hoạch bị trùng.")
        seen.add(item["id"])
    start_date = _normalize_date(payload.get("start_date"))
    stored = {"start_date": start_date, "items": items, "updated_at": saigon_now_iso()}
    set_json_setting(db, PLAN_KEY, stored)
    return _decorate(stored, source="stored")


def update_content_plan_item(db: Session, item_id: str, updates: dict) -> dict:
    stored = _stored_plan(db)
    if not stored:
        stored = {
            "start_date": utcnow().date().isoformat(),
            "items": [_default_item(item) for item in DEFAULT_ITEMS],
        }
    items = [deepcopy(item) for item in stored["items"]]
    target = next((item for item in items if item.get("id") == item_id), None)
    if target is None:
        raise_error(404, "Không tìm thấy mục kế hoạch nội dung.")
    merged = dict(target)
    for field in (
        "title",
        "content_type",
        "channel",
        "distribution_source",
        "target_bds_url",
        "status",
        "approval_status",
        "approval_note",
        "metrics",
        "metrics_source",
        "decision",
        "decision_note",
        "day",
    ):
        if field in updates:
            merged[field] = updates[field]
    merged["id"] = item_id
    normalized = _normalize_item(merged, items.index(target))
    items[items.index(target)] = normalized
    stored_payload = {
        "start_date": _normalize_date(stored.get("start_date")),
        "items": items,
        "updated_at": saigon_now_iso(),
    }
    set_json_setting(db, PLAN_KEY, stored_payload)
    return _decorate(stored_payload, source="stored")


def plan_summary(plan: dict, service_key: str | None = None) -> dict:
    items = plan.get("items", [])
    if service_key and service_key != "all":
        items = [item for item in items if item.get("service_key") == service_key]
    return {
        "start_date": plan.get("start_date"),
        "review_date": plan.get("review_date"),
        "source": plan.get("source"),
        "total": len(items),
        "total_days": 14,
        "published": sum(1 for item in items if item.get("status") == "published"),
        "pending_approval": sum(1 for item in items if item.get("approval_status", "pending") == "pending"),
        "approved": sum(1 for item in items if item.get("approval_status") == "approved"),
        "with_decision": sum(1 for item in items if item.get("decision") != "pending"),
        "metrics_not_connected": sum(
            1 for item in items if item.get("metrics_source", "not_connected") == "not_connected"
        ),
    }
