"""Helpers for public Lily chat, ported from server/modules/public-site/publicChatHelpers.ts."""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any
from urllib.parse import quote

from ..models import Property

_SALE_STATUSES = {"available", "sold", "hidden", "deposited", "expired"}


def normalize_text(value: Any) -> str:
    text = str(value or "").lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return text.replace("đ", "d")


def extract_query_tokens(message: str) -> list[str]:
    normalized = normalize_text(message)
    expanded = normalized
    for pattern, replacement in (
        (r"\bmt\b", "mat tien"),
        (r"\bdt\b", "dien tich"),
        (r"\bnhk\b", "nam hoa xuan"),
        (r"\bhx\b", "hoa xuan"),
        (r"\bsh\b", "shophouse"),
    ):
        expanded = re.sub(pattern, replacement, expanded)

    stop_words = {
        "toi", "can", "tim", "cho", "hoi", "ve", "co", "khong", "duoc",
        "anh", "chi", "em", "muon", "chao", "alo", "ban", "nhe", "a",
    }
    raw_tokens = [
        token
        for token in re.split(r"[^a-z0-9]+", expanded, flags=re.IGNORECASE)
        if len(token) >= 2 and token not in stop_words
    ]

    ngrams: list[str] = []
    words = [word for word in re.split(r"\s+", expanded) if word]
    for i in range(len(words) - 1):
        ngrams.append(f"{words[i]} {words[i + 1]}")
    for i in range(len(words) - 2):
        ngrams.append(f"{words[i]} {words[i + 1]} {words[i + 2]}")

    return list(dict.fromkeys([*ngrams, *raw_tokens]))[:35]


def extract_budget(message: str) -> float | None:
    normalized = normalize_text(message)
    mixed = re.search(r"(\d+)\s*(?:ty|ti)\s*(\d+)", normalized)
    if mixed:
        try:
            return float(f"{mixed.group(1)}.{mixed.group(2)}")
        except ValueError:
            return None
    values: list[float] = []
    for match in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(?:ty|ti|billion)?", normalized):
        try:
            value = float(match.group(1).replace(",", "."))
        except ValueError:
            continue
        if value > 0:
            values.append(value)
    return max(values) if values else None


def text_score(record: Any, tokens: list[str]) -> int:
    if not tokens:
        return 0
    haystack = normalize_text(json.dumps(record, ensure_ascii=False, separators=(",", ":")))
    score = 0
    for token in tokens:
        if " " in token and token in haystack:
            score += 4
        elif token in haystack:
            score += 1
    return score


def detect_query_intent(message: str) -> str:
    normalized = normalize_text(message)
    if re.search(
        r"(dang tin|tao tin|lam sao|huong dan|cach|quy dinh|chinh sach|tai tool|desktop tool|"
        r"phan quyen|vai tro|referral|ma gioi thieu|duyet|thanh vien|pending|dang ky|cai dat|"
        r"license|key|ho tro|website|web nay|san nay|bdsdanang)",
        normalized,
    ):
        return "knowledge"
    if re.search(r"(khach|lead|crm|so dien thoai|phone)", normalized):
        return "customers"
    if re.search(r"(bai dang|post|content|facebook|zalo|tiktok)", normalized):
        return "posts"
    if re.search(r"(inbox|tin nhan|phan hoi)", normalized):
        return "inbox"
    if re.search(r"(automation|tu dong|kich ban)", normalized):
        return "automations"
    return "properties"


def is_greeting_only_message(message: str) -> bool:
    normalized = re.sub(r"\s+", " ", normalize_text(message)).strip()
    if not normalized:
        return False
    has_search_intent = re.search(
        r"(gia|bao nhieu|ty|trieu|m2|dien tich|phap ly|so hong|so do|vi tri|o dau|dia chi|"
        r"nha|dat|can ho|shophouse|shop house|du an|dau tu|mua bds|ban nha|ban dat|thue|"
        r"xem|tu van|hoa xuan|sonata|song han|bien)",
        normalized,
    )
    if has_search_intent:
        return False
    asks_identity = re.search(r"(^|\s)(ban|em)?\s*(ten gi|la ai|la ai vay|ten la gi)(\s|$)", normalized)
    starts_with_greeting = re.match(r"^(xin chao|chao|hello|hi|alo|aloo)\b", normalized)
    if starts_with_greeting and (asks_identity or len(normalized.split()) <= 8):
        return True
    return bool(
        re.match(
            r"^(test|ok|cam on|thanks|thank you)(\s+(em|anh|chi|ban|shop|ad|admin|nhe|a|nha))*[.!?]*$",
            normalized,
        )
    )


def is_weather_question(message: str) -> bool:
    normalized = re.sub(r"\s+", " ", normalize_text(message)).strip()
    return bool(
        re.search(
            r"(thoi tiet|du bao|weather|troi hom nay|hom nay troi|troi.*(mua|nang|lanh|nong)|ti.t)",
            normalized,
        )
    )


def has_public_real_estate_intent(message: str) -> bool:
    normalized = re.sub(r"\s+", " ", normalize_text(message)).strip()
    if not normalized:
        return False
    phrase_intent = re.search(
        r"(bds|bat dong san|can ho|chung cu|shophouse|shop house|du an|mat tien|mat bang|"
        r"kho bai|o dau|vi tri|dia chi|khu vuc|hoa xuan|hoa quy|son tra|lien chieu|ngu hanh son|"
        r"sonata|song han|phao hoa|bao nhieu|ngan sach|dien tich|phap ly|so hong|so do|hoan cong|"
        r"ban nha|ban dat|cho thue|dau tu|kinh doanh|homestay|xem nha|xem dat|lich xem|tu van)",
        normalized,
    )
    word_intent = re.search(r"\b(nha|dat|lo|nen|xay|bien|gia|ty|ti|trieu|m2|mua|thue|spa)\b", normalized)
    return bool(phrase_intent or word_intent)


def is_negotiation_question(message: str) -> bool:
    normalized = normalize_text(message)
    return bool(
        any(
            re.search(pattern, normalized)
            for pattern in (
                r"ban\s+khong",
                r"chot\s+(gia|duoc|khong)",
                r"bot\s+(duoc|khong|bao nhieu)",
                r"giam\s+(duoc|khong|bao nhieu)",
                r"thuong\s*luong",
                r"gia\s+.+\s+duoc\s+khong",
                r"\d+([.,]\d+)?\s*(ty|trieu).*(ban|chot|duoc)\s*(khong)?",
            )
        )
    )


def js_number_str(value: Any) -> str:
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return str(value or "")
    if number.is_integer():
        return str(int(number))
    text = f"{number:.4f}".rstrip("0").rstrip(".")
    return text or "0"


def property_view(prop: Property) -> dict:
    selling_points = prop.selling_points if isinstance(prop.selling_points, list) else []
    status = str(prop.status or "hidden")
    return {
        "id": prop.id,
        "title": prop.title or "",
        "slug": prop.slug or "",
        "type": prop.property_type or "",
        "location": prop.location or "",
        "area": float(prop.area_m2 or 0),
        "price": float(prop.price or 0),
        "legal_status": prop.legal_status or "",
        "direction": prop.direction or "",
        "road_width": float(prop.road_width_m or 0),
        "project_name": prop.project_name or "",
        "sale_status": status if status in _SALE_STATUSES else "hidden",
        "description": prop.description or "",
        "rich_description": prop.rich_description or "",
        "selling_points": [str(item) for item in selling_points],
    }


def _as_view(prop: Any) -> dict:
    if isinstance(prop, Property):
        return property_view(prop)
    if isinstance(prop, dict):
        return prop
    return property_view(prop)


def slugify_property(value: Any) -> str:
    full = normalize_text(value)
    full = re.sub(r"[^a-z0-9]+", "-", full).strip("-")
    if len(full) <= 120:
        return full
    truncated = full[:120]
    last_dash = truncated.rfind("-")
    result = truncated[:last_dash] if last_dash > 40 else truncated
    return re.sub(r"-+$", "", result)


def get_public_property_slug(prop: Any) -> str:
    view = _as_view(prop) if not isinstance(prop, Property) else property_view(prop)
    explicit = slugify_property(view.get("slug") or "")
    if explicit:
        return explicit
    return slugify_property(view.get("title") or "")


def get_property_path(prop: Any) -> str:
    slug = get_public_property_slug(prop)
    return f"/{quote(slug, safe='')}"


def compact_property(prop: Any) -> dict:
    view = _as_view(prop)
    description = str(view.get("rich_description") or view.get("description") or "")
    selling_points = view.get("selling_points") or []
    return {
        "id": view.get("id"),
        "title": view.get("title"),
        "type": view.get("type"),
        "location": view.get("location"),
        "area": view.get("area"),
        "price": view.get("price"),
        "legal_status": view.get("legal_status"),
        "direction": view.get("direction"),
        "road_width": view.get("road_width"),
        "project_name": view.get("project_name") or "",
        "sale_status": view.get("sale_status") or "available",
        "path": get_property_path(view),
        "description": description[:700],
        "selling_points": list(selling_points)[:6],
    }


def rank_properties(properties: list[Any], message: str, limit: int = 5) -> list[Any]:
    tokens = extract_query_tokens(message)
    budget = extract_budget(message)
    normalized_msg = normalize_text(message)
    is_general_listing_query = bool(
        re.search(r"(gio hang|danh sach|tat ca|co nhung|bds|san pham|can nao|lo nao|cho toi xem)", normalized_msg)
    )

    scored: list[tuple[float, Any, dict]] = []
    for raw_property in properties:
        view = _as_view(raw_property)
        token_score = text_score(compact_property(view), tokens)
        try:
            prop_price = float(view.get("price") or 0)
        except (TypeError, ValueError):
            prop_price = 0.0
        budget_score = 0.0
        if budget and prop_price > 0:
            diff_ratio = abs(prop_price - budget) / budget
            if diff_ratio <= 0.15:
                budget_score = 25
            elif diff_ratio <= 0.35:
                budget_score = 12
            elif prop_price <= budget:
                budget_score = 8
            else:
                budget_score = -min(diff_ratio * 15, 25)

        type_score = 0
        prop_type = normalize_text(view.get("type") or "")
        if (
            ("dat" in normalized_msg and ("dat" in prop_type or "nen" in prop_type))
            or ("nha" in normalized_msg and ("nha" in prop_type or "pho" in prop_type))
            or ("can ho" in normalized_msg and "can ho" in prop_type)
            or ("chung cu" in normalized_msg and "can ho" in prop_type)
            or ("shophouse" in normalized_msg and "shophouse" in prop_type)
        ):
            type_score = 15

        loc_score = 0
        prop_loc = normalize_text(f"{view.get('location') or ''} {view.get('project_name') or ''}")
        if prop_loc:
            for loc_word in [w for w in re.split(r"\s+", prop_loc) if len(w) >= 3]:
                if loc_word in normalized_msg:
                    loc_score += 12

        haystack = normalize_text(
            f"{view.get('title') or ''} {view.get('location') or ''} {view.get('project_name') or ''} "
            f"{view.get('rich_description') or view.get('description') or ''}"
        )
        phrase_score = 0
        msg_words = [w for w in re.split(r"[^a-z0-9]+", normalized_msg, flags=re.IGNORECASE) if len(w) >= 2]
        for length in range(min(len(msg_words), 4), 1, -1):
            for i in range(0, len(msg_words) - length + 1):
                phrase = " ".join(msg_words[i : i + length])
                if phrase in haystack:
                    phrase_score += length * 20

        available_bonus = -50 if view.get("sale_status") == "sold" else 5
        total_score = token_score * 10 + phrase_score + budget_score + type_score + loc_score + available_bonus
        score_info = {
            "tokenScore": token_score,
            "phraseScore": phrase_score,
            "locScore": loc_score,
            "typeScore": type_score,
        }
        if phrase_score > 0 or token_score > 0 or loc_score > 0 or is_general_listing_query:
            scored.append((total_score, raw_property, score_info))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored[:limit]]


def format_public_property_suggestions(properties: list[Any]) -> str:
    if not properties:
        return "Hiện danh sách BĐS chưa có sản phẩm công khai phù hợp để em gửi anh/chị."

    def clean_snippet(value: Any, max_length: int) -> str:
        cleaned = re.sub(r"\s+", " ", str(value or "")).strip()
        if len(cleaned) > max_length:
            return f"{cleaned[:max_length].strip()}..."
        return cleaned

    blocks: list[str] = []
    for index, raw_property in enumerate(properties):
        view = _as_view(raw_property)
        selling_points = [clean_snippet(point, 90) for point in (view.get("selling_points") or [])]
        selling_points = [point for point in selling_points if point][:3]
        description = clean_snippet(view.get("description"), 220)
        lines = [
            f"### {index + 1}. {view.get('title') or ''}",
            f"- 📍 **Vị trí:** {view.get('location') or ''}",
            f"- 💰 **Giá:** {js_number_str(view.get('price'))} tỷ",
            f"- 📐 **Diện tích:** {js_number_str(view.get('area'))}m²",
            f"- 📄 **Pháp lý:** {view.get('legal_status') or ''}",
            f"- ✨ **Điểm đáng chú ý:** {' • '.join(selling_points)}" if selling_points else "",
            f"- 📝 **Mô tả nhanh:** {description}" if description else "",
            f"- 🔗 [**Xem chi tiết sản phẩm**]({get_property_path(view)})",
        ]
        blocks.append("\n".join(line for line in lines if line))
    return "\n\n".join(blocks)


def mask_phone(phone: Any) -> str:
    clean = str(phone or "").strip()
    if len(clean) < 6:
        return "***"
    return clean[:3] + "****" + clean[-3:]


def sanitize_session_id(value: Any) -> str:
    text = str(value or "").strip()
    return re.sub(r"[^a-zA-Z0-9_-]", "", text)[:100]
