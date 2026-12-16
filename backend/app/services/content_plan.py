"""Kế hoạch nội dung thử nghiệm 14 ngày cho CMS dịch vụ."""

from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta
from urllib.parse import parse_qs, urlencode, urlparse

from sqlalchemy.orm import Session

from ..models import utcnow
from ..responses import raise_error
from .json_store import get_json_setting, set_json_setting
from .services_registry import SERVICE_KEYS

PLAN_KEY = "service_content_plan_v1"
ALLOWED_SERVICES = set(SERVICE_KEYS) | {"all"}
ALLOWED_TYPES = {"article", "utility", "game", "product_page", "waitlist", "tool"}
ALLOWED_STATUSES = {"planned", "draft", "published", "paused"}
ALLOWED_APPROVAL_STATUSES = {"pending", "approved", "rejected"}
APPROVAL_NOTE = "Nháp/chờ duyệt chính xác từng chữ; chỉ đánh dấu đã đăng sau khi được duyệt."
ALLOWED_DECISIONS = {"pending", "keep", "fix", "stop"}
METRIC_FIELDS = ("views", "clicks", "affiliate_clicks", "leads", "orders")

DECISION_RULE = (
    "Sau 14 ngày: giữ nếu có click/lead/đơn thật; sửa nếu có traffic nhưng chưa chuyển đổi; "
    "dừng nếu không có traffic thật hoặc nội dung không còn liên quan tự nhiên."
)

DEFAULT_ITEMS = [
    {
        "id": "cp-01",
        "service_key": "bds",
        "day": 1,
        "title": "Danh sách nhà/đất Nam Hòa Xuân theo ngân sách dưới 3 tỷ",
        "content_type": "article",
        "channel": "seo",
        "distribution_source": "SEO + Facebook Page BĐS",
        "target_bds_url": "/nam-hoa-xuan",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
    {
        "id": "cp-02",
        "service_key": "varena",
        "day": 2,
        "title": "Công cụ chia tiền sân cầu lông theo số người và ca chơi",
        "content_type": "tool",
        "channel": "facebook",
        "distribution_source": "Facebook nhóm cầu lông Đà Nẵng",
        "target_bds_url": "/tien-ich/tinh-chi-phi-sang-ten",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
    {
        "id": "cp-03",
        "service_key": "iqkids",
        "day": 3,
        "title": "Game miễn phí rèn tính nhẩm cho bé 6-10 tuổi",
        "content_type": "game",
        "channel": "facebook",
        "distribution_source": "Facebook phụ huynh + Zalo nhóm lớp",
        "target_bds_url": "/nam-hoa-xuan",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
    {
        "id": "cp-04",
        "service_key": "bds",
        "day": 4,
        "title": "Chi phí sang tên nhà đất Đà Nẵng: tính nhanh theo giá trị căn nhà",
        "content_type": "utility",
        "channel": "seo",
        "distribution_source": "SEO + tiện ích trang BĐS",
        "target_bds_url": "/tien-ich/tinh-chi-phi-sang-ten",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
    {
        "id": "cp-05",
        "service_key": "farm",
        "day": 5,
        "title": "Trang sản phẩm theo mùa + danh sách chờ giao nhận",
        "content_type": "waitlist",
        "channel": "facebook",
        "distribution_source": "Facebook Page Nông Sản Xanh",
        "target_bds_url": "/tien-ich/tinh-chi-phi-sang-ten",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
    {
        "id": "cp-06",
        "service_key": "bds",
        "day": 6,
        "title": "Vay mua nhà 2 tỷ trong 20 năm: tính lãi và tiền trả hằng tháng",
        "content_type": "utility",
        "channel": "seo",
        "distribution_source": "SEO + công cụ tính lãi vay",
        "target_bds_url": "/tien-ich/tinh-lai-vay",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
    {
        "id": "cp-07",
        "service_key": "varena",
        "day": 7,
        "title": "Chọn vợt cầu lông cho người mới: so sánh theo ngân sách",
        "content_type": "article",
        "channel": "seo",
        "distribution_source": "SEO V-Arena + Facebook",
        "target_bds_url": "/nam-hoa-xuan",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
    {
        "id": "cp-08",
        "service_key": "iqkids",
        "day": 8,
        "title": "Chọn khu dân cư gần trường cho phụ huynh có con tiểu học",
        "content_type": "article",
        "channel": "seo",
        "distribution_source": "SEO IQ Kids + Zalo phụ huynh",
        "target_bds_url": "/nam-hoa-xuan",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
    {
        "id": "cp-09",
        "service_key": "bds",
        "day": 9,
        "title": "Đất nền Nam Đà Nẵng theo ngân sách 2-5 tỷ: so sánh khu vực",
        "content_type": "article",
        "channel": "facebook",
        "distribution_source": "Facebook Page BĐS + SEO",
        "target_bds_url": "/nam-hoa-xuan/dat-nen",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
    {
        "id": "cp-10",
        "service_key": "farm",
        "day": 10,
        "title": "Chi phí sinh hoạt và đi chợ cho gia đình mới chuyển nhà",
        "content_type": "article",
        "channel": "seo",
        "distribution_source": "SEO Nông Sản Xanh + Facebook",
        "target_bds_url": "/tien-ich/tinh-chi-phi-sang-ten",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
    {
        "id": "cp-11",
        "service_key": "bds",
        "day": 11,
        "title": "Nhà phố 3-5 tỷ Nam Đà Nẵng: chọn khu theo ngân sách gia đình",
        "content_type": "article",
        "channel": "facebook",
        "distribution_source": "Facebook Page BĐS + Zalo sale",
        "target_bds_url": "/nam-hoa-xuan/nha-pho",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
    {
        "id": "cp-12",
        "service_key": "varena",
        "day": 12,
        "title": "Sân cầu lông quanh Nam Hòa Xuân: cộng đồng nào phù hợp người mới?",
        "content_type": "article",
        "channel": "seo",
        "distribution_source": "SEO V-Arena + nhóm cộng đồng",
        "target_bds_url": "/nam-hoa-xuan",
        "status": "draft",
        "approval_status": "pending",
        "metrics": {"views": 0, "clicks": 0, "affiliate_clicks": 0, "leads": 0, "orders": 0},
        "metrics_source": "not_connected",
        "decision": "pending",
        "decision_note": "",
    },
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


def _default_item(item: dict) -> dict:
    copy = deepcopy(item)
    copy.setdefault("metrics", {field: 0 for field in METRIC_FIELDS})
    for field in METRIC_FIELDS:
        copy["metrics"].setdefault(field, 0)
    copy.setdefault("metrics_source", "not_connected")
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
        raise_error(400, "Dịch vụ trong kế hoạch nội dung không hợp lệ.")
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
        "metrics_source": str(raw.get("metrics_source") or "manual").strip()[:32],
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
    now_iso = utcnow().isoformat() + "Z"
    stored = {"start_date": start_date, "items": items, "updated_at": now_iso}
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
    now_iso = utcnow().isoformat() + "Z"
    stored_payload = {
        "start_date": _normalize_date(stored.get("start_date")),
        "items": items,
        "updated_at": now_iso,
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
        "published": sum(1 for item in items if item.get("status") == "published"),
        "pending_approval": sum(1 for item in items if item.get("approval_status", "pending") == "pending"),
        "approved": sum(1 for item in items if item.get("approval_status") == "approved"),
        "with_decision": sum(1 for item in items if item.get("decision") != "pending"),
    }
