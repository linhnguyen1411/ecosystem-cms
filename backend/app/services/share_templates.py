"""Mẫu nội dung Fanpage/Group tạo từ tin đăng — chỉ tạo nháp, bắt buộc người duyệt trước khi đăng.

Không có chức năng tự động đăng lên nền tảng ngoài. Trạng thái `approved` chỉ xác nhận
người có quyền đã duyệt nội dung để sale/admin tự sao chép và đăng thủ công.
"""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import quote

from sqlalchemy.orm import Session

from ..models import Property, utcnow
from ..responses import raise_error
from .audit import write_audit
from .common import iso_or_none, new_id
from .site_config import get_site_branding, get_site_url, zalo_url

TEMPLATE_CHANNELS = ("fanpage", "group")
TEMPLATE_STATUSES = ("pending_approval", "approved", "rejected")
TEMPLATE_META_KEY = "share_templates"


def _fmt_number(value) -> str:
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return str(value or "")
    if number.is_integer():
        return str(int(number))
    return f"{number:.3f}".rstrip("0").rstrip(".")


def _price_text(prop: Property) -> str:
    price = float(prop.price or 0)
    if price <= 0:
        return "Thương lượng"
    if str(prop.transaction_type or "").lower() == "cho thuê":
        return f"{_fmt_number(round(price * 1000, 2))} triệu/tháng"
    return f"{_fmt_number(price)} tỷ"


def _excerpt(prop: Property, limit: int = 220) -> str:
    raw = prop.description or prop.rich_description or ""
    text = re.sub(r"<[^>]+>", " ", str(raw))
    text = re.sub(r"[#*_`>\[\]()]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def public_property_url(db: Session, prop: Property) -> str:
    origin = get_site_url(db).rstrip("/")
    slug = str(prop.slug or prop.id or "").strip()
    return f"{origin}/{quote(slug, safe='')}"


def _facts(prop: Property) -> list[str]:
    facts: list[str] = []
    if prop.location:
        facts.append(str(prop.location))
    if prop.project_name:
        facts.append(str(prop.project_name))
    area = float(prop.area_m2 or 0)
    if area > 0:
        facts.append(f"{_fmt_number(area)} m²")
    if prop.dimensions:
        facts.append(str(prop.dimensions))
    if prop.direction:
        facts.append(f"Hướng {prop.direction}")
    if prop.legal_status:
        facts.append(f"Pháp lý: {prop.legal_status}")
    if prop.road_width_m:
        facts.append(f"Đường {_fmt_number(prop.road_width_m)} m")
    room_bits = []
    if prop.bedrooms:
        room_bits.append(f"{prop.bedrooms} PN")
    if prop.bathrooms:
        room_bits.append(f"{prop.bathrooms} WC")
    if room_bits:
        facts.append(" · ".join(room_bits))
    return facts


def _hashtags(prop: Property) -> str:
    tokens = [
        str(prop.property_type or "bất động sản"),
        str(prop.area_name or prop.location or "Đà Nẵng"),
        "batdongsandanang",
    ]
    tags: list[str] = []
    for token in tokens:
        ascii_text = (
            unicodedata.normalize("NFD", str(token).lower())
            .replace("đ", "d")
            .encode("ascii", "ignore")
            .decode("ascii")
        )
        slug = re.sub(r"[^a-z0-9]+", "", ascii_text)
        if slug and slug not in tags:
            tags.append(slug)
    return " ".join(f"#{tag}" for tag in tags[:5])


def _render_template(
    db: Session, prop: Property, channel: str, branding: dict, url: str
) -> str:
    title = str(prop.title or "").strip()
    price = _price_text(prop)
    area = float(prop.area_m2 or 0)
    location = str(prop.location or "").strip()
    legal = str(prop.legal_status or "").strip()
    hotline = branding.get("hotline") or ""
    zalo = zalo_url(db)
    points = [str(point).strip() for point in (prop.selling_points or []) if str(point or "").strip()][:3]
    excerpt = _excerpt(prop)
    transaction = str(prop.transaction_type or "Bán")
    type_label = str(prop.property_type or "Bất động sản")

    if channel == "fanpage":
        lines = [
            f"🏠 {transaction.upper()} {type_label.upper()} — {title}",
            f"💰 Giá: {price}" + (f" · 📐 {_fmt_number(area)} m²" if area > 0 else ""),
            f"📍 Vị trí: {location}" if location else "",
            f"📜 Pháp lý: {legal}" if legal else "",
        ]
        if points:
            lines.append("✨ Điểm nổi bật:")
            lines.extend(f"• {point}" for point in points)
        if excerpt:
            lines.append(excerpt)
        lines.extend(
            [
                f"🔗 Chi tiết: {url}",
                f"☎️ Hotline: {hotline} | Zalo: {zalo}",
                "— " + branding.get("site_name", ""),
            ]
        )
        return "\n".join(line for line in lines if line)

    facts = _facts(prop)
    lines = [
        f"📣 {title}",
        f"GIÁ: {price}" + (f" | DT: {_fmt_number(area)} m²" if area > 0 else ""),
        (" | ".join(facts)) if facts else "",
    ]
    if points:
        lines.append("Điểm nổi bật: " + "; ".join(points))
    if excerpt:
        lines.append(excerpt)
    lines.extend(
        [
            f"Ai quan tâm inbox hoặc liên hệ {hotline} / Zalo {zalo} để xem thực tế.",
            f"Chi tiết tin: {url}",
            _hashtags(prop),
        ]
    )
    return "\n".join(line for line in lines if line)


def _templates_list(prop: Property) -> list[dict]:
    meta = prop.meta if isinstance(prop.meta, dict) else {}
    raw = meta.get(TEMPLATE_META_KEY)
    return [item for item in raw if isinstance(item, dict)] if isinstance(raw, list) else []


def _save(prop: Property, templates: list[dict]) -> None:
    meta = dict(prop.meta or {})
    meta[TEMPLATE_META_KEY] = templates
    prop.meta = meta


def list_share_templates(prop: Property) -> dict:
    return {
        "property_id": prop.id,
        "templates": _templates_list(prop),
        "requires_human_approval": True,
        "auto_publish": False,
    }


def generate_share_templates(db: Session, ctx, prop: Property) -> dict:
    now = utcnow()
    branding = get_site_branding(db)
    url = public_property_url(db, prop)
    templates = []
    for channel in TEMPLATE_CHANNELS:
        templates.append(
            {
                "id": new_id("tpl"),
                "channel": channel,
                "label": "Fanpage" if channel == "fanpage" else "Group",
                "content": _render_template(db, prop, channel, branding, url),
                "status": "pending_approval",
                "requires_human_approval": True,
                "auto_publish": False,
                "generated_at": iso_or_none(now),
                "generated_by": ctx.user.id,
                "reviewed_at": None,
                "reviewed_by": None,
                "rejection_reason": None,
                "history": [
                    {
                        "action": "generated",
                        "actor_id": ctx.user.id,
                        "at": iso_or_none(now),
                    }
                ],
            }
        )
    _save(prop, templates)
    write_audit(
        db,
        ctx.user.id,
        "generate",
        "property_share_template",
        prop.id,
        after={"channels": list(TEMPLATE_CHANNELS), "count": len(templates)},
    )
    db.commit()
    db.refresh(prop)
    return list_share_templates(prop)


def review_share_template(
    db: Session,
    ctx,
    prop: Property,
    template_id: str,
    action: str,
    reason: str | None = None,
) -> dict:
    normalized = str(action or "").strip().lower()
    if normalized not in ("approve", "reject"):
        raise_error(400, "Hành động duyệt không hợp lệ.")
    cleaned_reason = str(reason or "").strip()
    if normalized == "reject" and not cleaned_reason:
        raise_error(400, "Vui lòng nhập lý do từ chối mẫu nội dung.")
    templates = _templates_list(prop)
    target_index = next(
        (index for index, item in enumerate(templates) if item.get("id") == template_id), None
    )
    if target_index is None:
        raise_error(404, "Không tìm thấy mẫu nội dung")
    target = dict(templates[target_index])
    previous_status = target.get("status")
    now = utcnow()
    new_status = "approved" if normalized == "approve" else "rejected"
    target["status"] = new_status
    target["reviewed_at"] = iso_or_none(now)
    target["reviewed_by"] = ctx.user.id
    target["rejection_reason"] = cleaned_reason if normalized == "reject" else None
    target["auto_publish"] = False
    target["requires_human_approval"] = True
    history = list(target.get("history") or [])
    history.append(
        {
            "action": normalized,
            "actor_id": ctx.user.id,
            "at": iso_or_none(now),
            "reason": cleaned_reason or None,
        }
    )
    target["history"] = history
    templates[target_index] = target
    _save(prop, templates)
    write_audit(
        db,
        ctx.user.id,
        normalized,
        "property_share_template",
        f"{prop.id}:{template_id}",
        before={"status": previous_status},
        after={"status": new_status, "reason": cleaned_reason or None},
    )
    db.commit()
    db.refresh(prop)
    return {
        "property_id": prop.id,
        "template": target,
        "templates": templates,
        "requires_human_approval": True,
        "auto_publish": False,
        "posted": False,
    }
