"""Quick property parser + auto SEO engine (port of server/modules/properties/quickPropertyParser.ts)."""

from __future__ import annotations

import math
import re
import unicodedata
from datetime import datetime, timezone

from .site_config import get_brand_name, get_hotline, get_site_url

KNOWN_PROJECTS: list[tuple[str, str]] = [
    ("nam hoa xuan", "Nam Hòa Xuân"),
    ("hoa xuan", "Hòa Xuân"),
    ("fpt city", "FPT City"),
    ("fpt", "FPT City"),
    ("hoa quy", "Hòa Quý"),
    ("sun cosmo", "Sun Cosmo Residence"),
    ("sun symphony", "Sun Symphony Residence"),
    ("kim long", "Kim Long City"),
    ("bau tram", "Bàu Tràm Lakeside"),
    ("lakeside", "Bàu Tràm Lakeside"),
    ("ngu hanh son", "Ngũ Hành Sơn"),
    ("cam le", "Cẩm Lệ"),
    ("son tra", "Sơn Trà"),
    ("hai chau", "Hải Châu"),
    ("lien chieu", "Liên Chiểu"),
]

KNOWN_STREETS = [
    "Tế Hanh", "Minh Mạng", "Nguyễn Phước Lan", "Võ Chí Công", "Bùi Tá Hán", "Lê Quảng Chí",
    "Mai Đăng Chơn", "Trần Hưng Đạo", "Bạch Đằng", "Phạm Văn Đồng", "Võ Nguyên Giáp",
    "Hoàng Sa", "Trường Sa", "Nguyễn Tất Thành", "Nguyễn Sinh Cung", "Lê Thanh Nghị",
    "Nguyễn Hữu Thọ", "Trần Nam Trung", "Nguyễn Văn Linh", "29 Tháng 3", "29/3",
]

SEO_BRAND = f" | {get_brand_name()} Đà Nẵng"


def remove_vietnamese_accents(value: str) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.replace("đ", "d").replace("Đ", "D")


def _parse_loose_number(value) -> float:
    if not value:
        return 0.0
    try:
        parsed = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return 0.0
    return parsed if math.isfinite(parsed) else 0.0


def _format_number(value: float) -> str:
    rounded = math.floor(float(value) * 100 + 0.5) / 100
    if rounded == int(rounded):
        return str(int(rounded))
    return f"{rounded:.2f}".rstrip("0").rstrip(".").replace(".", ",")


def _format_price_text(price: float) -> str:
    if price <= 0:
        return "Thỏa thuận"
    if price < 1:
        return f"{math.floor(price * 1000 + 0.5)} triệu"
    return f"{_format_number(price)} tỷ"


def _title_case_vietnamese(value: str) -> str:
    return " ".join(
        word[:1].upper() + word[1:]
        for word in value.lower().split()
        if word
    )


def _truncate_at_word(value: str, max_length: int) -> str:
    if len(value) <= max_length:
        return value
    sliced = value[:max_length]
    last_space = sliced.rfind(" ")
    cut = sliced[:last_space] if last_space > max_length * 0.6 else sliced
    return re.sub(r"[\s,;.\-–—]+$", "", cut)


def _slugify_ts(value: str) -> str:
    text = str(value or "").lower()
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("đ", "d")
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:120]


def generate_unique_property_description(data: dict) -> str:
    prop_type = data.get("type") or ""
    transaction_type = data.get("transaction_type") or ""
    project_name = data.get("project_name") or ""
    block = data.get("block") or ""
    lot = data.get("lot") or ""
    street = data.get("street") or ""
    road_width = data.get("road_width") or 0
    sidewalk_width = data.get("sidewalk_width") or 0
    area = data.get("area") or 0
    floor_area = data.get("floor_area")
    floors = data.get("floors")
    bedrooms = data.get("bedrooms")
    bathrooms = data.get("bathrooms")
    garage = data.get("garage")
    pool = data.get("pool")
    has_full_interior = data.get("has_full_interior")
    direction = data.get("direction") or ""
    price = data.get("price") or 0
    legal_status = data.get("legal_status") or ""
    contact_phone = data.get("contact_phone") or ""

    place = ", ".join(part for part in (street, project_name, "Đà Nẵng") if part)
    price_text = _format_price_text(price) if price > 0 else "thỏa thuận trực tiếp"
    structure = ", ".join(
        part
        for part in (
            f"{floors} tầng" if floors else "",
            f"{bedrooms} phòng ngủ" if bedrooms else "",
            f"{bathrooms} WC" if bathrooms else "",
        )
        if part
    )

    info_lines: list[str] = [
        f"- Loại hình: {prop_type} ({transaction_type.lower()})",
        f"- Vị trí: {place}",
    ]
    if area > 0:
        info_lines.append(f"- Diện tích đất: {_format_number(area)} m²")
    if floor_area and floor_area > 0:
        info_lines.append(f"- Diện tích sàn: {_format_number(floor_area)} m²")
    if structure:
        info_lines.append(
            f"- Kết cấu: {structure}{', có chỗ đỗ ô tô' if garage else ''}{', có hồ bơi' if pool else ''}"
        )
    if has_full_interior:
        info_lines.append("- Nội thất: đầy đủ")
    if direction:
        info_lines.append(f"- Hướng: {direction}")
    road_parts = [
        f"đường {_format_number(road_width)}m" if road_width else "",
        street,
        f"vỉa hè {_format_number(sidewalk_width)}m" if sidewalk_width else "",
    ]
    road_parts = [part for part in road_parts if part]
    if road_parts:
        info_lines.append(f"- Giao thông: {', '.join(road_parts)}")
    if legal_status:
        info_lines.append(f"- Pháp lý: {legal_status}")
    info_lines.append(f"- Giá: {_format_price_text(price) if price > 0 else 'thỏa thuận'}")

    block_suffix = f", thuộc {block}{f' lô {lot}' if lot else ''}" if block else ""
    intro = f"{prop_type} {transaction_type.lower()} tại {place}{block_suffix}."
    structure_sentence = (
        f"Công trình gồm {structure}"
        f"{', nội thất đầy đủ' if has_full_interior else ''}"
        f"{', có chỗ đỗ xe ô tô' if garage else ''}"
        f"{', có hồ bơi' if pool else ''}."
        if structure
        else ""
    )
    area_sentence = (
        f"Diện tích đất {_format_number(area)} m²"
        f"{f', diện tích sàn {_format_number(floor_area)} m²' if floor_area and floor_area > 0 else ''}."
        if area > 0
        else ""
    )
    access_sentence = f"Kết nối giao thông qua {', '.join(road_parts)}." if road_parts else ""
    legal_sentence = (
        f"Pháp lý hiện trạng: {legal_status}, hồ sơ sẵn sàng giao dịch."
        if legal_status
        else "Quý khách vui lòng liên hệ để được cung cấp thông tin pháp lý chi tiết."
    )
    phone_text = f" {contact_phone}" if contact_phone else f" {get_hotline()}"
    direction_text = f", hướng {direction}" if direction else ""

    text = (
        f"{intro} {area_sentence} {structure_sentence} {access_sentence}\n\n"
        "Thông tin chi tiết:\n"
        f"{chr(10).join(info_lines)}\n\n"
        "Vị trí thuận tiện kết nối giao thông, phù hợp nhu cầu an cư hoặc đầu tư dài hạn. "
        f"{legal_sentence} Mức giá chào bán {price_text}{direction_text}.\n\n"
        "Quý khách hàng quan tâm xem thực tế và thương lượng trực tiếp, vui lòng liên hệ "
        f"{get_brand_name()} qua Hotline/Zalo{phone_text} để được hỗ trợ thủ tục pháp lý và tư vấn chi tiết."
    )
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def generate_property_json_ld(data: dict) -> dict:
    prop_type = data.get("type") or ""
    schema_type = (
        "SingleFamilyResidence"
        if prop_type in ("Nhà Phố", "Biệt thự", "Villa")
        else "RealEstateListing"
    )
    price = data.get("price") or 0
    area = data.get("area") or 0
    floor_area = data.get("floor_area")
    floors = data.get("floors")
    bedrooms = data.get("bedrooms")
    bathrooms = data.get("bathrooms")
    location = data.get("location") or ""
    title = data.get("title") or ""

    price_vnd = math.floor(price * 1_000_000_000 + 0.5) if price > 0 else None
    floor_size = floor_area or area or 0

    description = (
        f"{title} tại {location}"
        f"{f'. Diện tích {_format_number(area)}m2' if area > 0 else ''}"
        f"{f', diện tích sàn {_format_number(floor_area)}m2' if floor_area else ''}."
    )
    schema: dict = {
        "@context": "https://schema.org",
        "@type": schema_type,
        "name": title,
        "description": description,
        "url": f"{get_site_url()}/p/{data.get('slug') or ''}",
    }
    if price_vnd:
        schema["offers"] = {
            "@type": "Offer",
            "price": price_vnd,
            "priceCurrency": "VND",
            "availability": "https://schema.org/InStock",
            "validFrom": datetime.now(timezone.utc).date().isoformat(),
        }
    if floor_size > 0:
        schema["floorSize"] = {
            "@type": "QuantitativeValue",
            "value": floor_size,
            "unitCode": "MTK",
        }
    if floors:
        schema["numberOfFloors"] = floors
    if bedrooms:
        schema["numberOfBedrooms"] = bedrooms
    if bathrooms:
        schema["numberOfBathroomsTotal"] = bathrooms
    schema["address"] = {
        "@type": "PostalAddress",
        "addressLocality": "Đà Nẵng",
        "addressRegion": "Đà Nẵng",
        "addressCountry": "VN",
        "streetAddress": location,
    }
    return schema


def _extract_highlights(lower: str, flat: str, direction: str, legal_status: str) -> list[str]:
    highlights: list[str] = []

    def add(label: str) -> None:
        if label and label not in highlights:
            highlights.append(label)

    if re.search(r"chinh\s*chu", flat):
        add("Chính chủ")
    if re.search(r"ban\s*gap|can\s*ban\s*gap|gap\s*ban|can\s*ban\s*nhanh", flat):
        add("bán gấp")
    elif re.search(r"ban\s*nhanh", flat):
        add("bán nhanh")
    if re.search(r"mat\s*tien", flat):
        add("mặt tiền")
    if direction:
        add(f"hướng {direction}")
    if legal_status:
        add(legal_status)
    if re.search(r"view\s*(?:song|bien|ho|thanh\s*pho|dep)", flat):
        view_match = re.search(r"view\s*(song|bien|ho|thanh\s*pho|dep)", lower)
        if view_match:
            raw_view = re.sub(r"\s+", " ", view_match.group(0)).strip()
            add(re.sub(r"\s+", " ", raw_view))
    if re.search(r"full\s*noi\s*that|day\s*du\s*noi\s*that", flat):
        add("full nội thất")
    if re.search(r"co\s*thuong\s*luong|thuong\s*luong|bot\s*loc", flat):
        add("thương lượng")
    if re.search(r"\bho\s*boi\b", flat):
        add("hồ bơi")
    return highlights


def parse_quick_property_text(raw_text: str) -> dict:
    text = str(raw_text or "").replace("\u00a0", " ").strip()
    lower = text.lower()
    flat = remove_vietnamese_accents(lower)

    # 1. Transaction type
    transaction_type = "Bán"
    if re.search(r"cho\s*thuê|cần\s*cho\s*thuê|cho\s*mướn|tìm\s*người\s*thuê", lower, re.I):
        transaction_type = "Cho thuê"

    # 2. Property type
    prop_type = "Khác"
    if re.search(r"can\s*ho|chung\s*cu|condo|studio", flat):
        prop_type = "Căn Hộ"
    elif re.search(r"shophouse|nha\s*pho\s*thuong\s*mai", flat):
        prop_type = "Shophouse"
    elif re.search(r"biet\s*thu|villa", flat):
        prop_type = "Biệt thự"
    elif re.search(r"khach\s*san|hotel|homestay", flat):
        prop_type = "Khách sạn"
    elif re.search(r"kho\s*xuong|kho\s*bai|nha\s*xuong", flat):
        prop_type = "Kho xưởng"
    elif re.search(r"nha\s*hang|quan\s*an|quan\s*cafe|quan\s*nhau", flat):
        prop_type = "Nhà hàng"
    elif re.search(r"nha\s*pho|nha\s*mat\s*tien|nha\s*kiet|nha\s*moi|nha\s*\d+\s*tang|\bnha\b", flat):
        prop_type = "Nhà Phố"
    elif re.search(r"\bdat\b|lo\s*dat|quy\s*dat|\bnen\b", flat):
        prop_type = "Đất nền"

    # 3. Project name
    project_name = ""
    for match_text, name in KNOWN_PROJECTS:
        if re.search(rf"\b{re.escape(match_text)}\b", flat):
            project_name = name
            break
    if not project_name:
        project_match = re.search(
            r"(?:kđt|kdt|khu\s*đô\s*thị|khu\s*do\s*thi|dự\s*án|du\s*an)\s+([^\n,;()\-–—]{3,40})",
            text,
            re.I,
        )
        if project_match:
            candidate = _title_case_vietnamese(project_match.group(1).strip())
            if candidate and not re.search(
                r"vỉa|hướng|giá|diện|sổ|pháp|liên|hotline|block|lô|full|tầng|phòng",
                candidate,
                re.I,
            ):
                project_name = candidate

    # 4. Block
    block = ""
    block_match = re.search(r"\b(?:block|khu)\s*([A-Z]?[1-4][._-]\d{1,3})\b", text, re.I) or re.search(
        r"\b(B[1-4][._-]\d{1,3})\b", text, re.I
    )
    if block_match:
        block = re.sub(r"[._]", "-", block_match.group(1).upper())
        if not block.startswith("B"):
            block = f"B{block}"

    # 5. Lot
    lot = ""
    lot_match = re.search(r"\b(?:lô|lo)\s*(?:số|so)?\s*(\d{1,3}[a-z]?)\b", text, re.I)
    if lot_match:
        lot = lot_match.group(1)

    # 6. Road width
    road_width = 0.0
    road_match = re.search(
        r"(?:duong|dg|long\s*duong|mat\s*tien\s*duong)\s*(?:rong\s*)?(\d{1,2}(?:[.,]\d+)?)\s*m\s*(\d)?\b",
        flat,
    )
    if road_match:
        main = _parse_loose_number(road_match.group(1))
        suffix = _parse_loose_number(f"0.{road_match.group(2)}") if road_match.group(2) else 0.0
        road_width = main + suffix
    else:
        shorthand = re.search(r"\b(\d{1,2})m([013-9])\b", flat)
        if shorthand:
            road_width = _parse_loose_number(shorthand.group(1)) + _parse_loose_number(
                f"0.{shorthand.group(2)}"
            )

    # 7. Street
    street = ""
    for street_name in KNOWN_STREETS:
        flattened = remove_vietnamese_accents(street_name).lower()
        if re.search(rf"\b{re.escape(flattened)}\b", flat):
            street = street_name
            break
    if not street:
        street_match = re.search(
            r"(?:đường|duong|đg)\s*(?:rộng\s*)?(?:\d{1,2}(?:[.,]\d+)?\s*m\s*\d?\b[\s,]*)?([^\n,;()\-–—]+)",
            text,
            re.I,
        )
        if street_match:
            raw_candidate = re.sub(r"^[\s:;,.\-–—/]+", "", street_match.group(1)).strip()
            candidate = _title_case_vietnamese(raw_candidate)
            letter_count = sum(1 for ch in raw_candidate if ch.isalpha())
            if (
                letter_count >= 3
                and len(candidate) >= 3
                and len(candidate.split(" ")) <= 6
                and not re.search(
                    r"vỉa|hướng|giá|diện|sổ|pháp|liên|hotline|block|lô|full|tầng|phòng|xe|ô tô|nhà|khu",
                    candidate,
                    re.I,
                )
            ):
                street = candidate

    # 8. Areas: land area vs floor area
    area = 0.0
    floor_area = 0.0
    unclassified_areas: list[float] = []
    area_regex = re.compile(
        r"(\d+(?:[.,]\d+)?)\s*(?:m²|m2|m\^2|mét\s*vuông|met\s*vuong)", re.I
    )
    for area_match in area_regex.finditer(text):
        value = _parse_loose_number(area_match.group(1))
        if not value:
            continue
        before = remove_vietnamese_accents(
            text[max(0, area_match.start() - 30) : area_match.start()].lower()
        )
        after = remove_vietnamese_accents(
            text[area_match.end() : area_match.end() + 14].lower()
        )
        is_floor_area = bool(re.search(r"\bsan\s*[:.]?\s*$", before)) or bool(
            re.match(r"^\s*(?:san|xay\s*dung)", after)
        )
        if is_floor_area:
            if not floor_area:
                floor_area = value
            continue
        if re.search(r"(?:dat|khuan\s*vien|lo|nen)\s*[:.]?\s*$", before):
            if not area:
                area = value
            continue
        unclassified_areas.append(value)
    if not area and unclassified_areas:
        area = unclassified_areas[0]
    if not area and not floor_area:
        dim_match = re.search(r"(\d+(?:[.,]\d+)?)\s*[x×*]\s*(\d+(?:[.,]\d+)?)", text, re.I)
        if dim_match:
            width = _parse_loose_number(dim_match.group(1))
            length = _parse_loose_number(dim_match.group(2))
            if 2 <= width <= 50 and 3 <= length <= 100:
                area = math.floor(width * length * 10 + 0.5) / 10
    display_area = area or floor_area or 0

    # 9. Structure
    floors = None
    floors_match = re.search(r"(\d{1,2})\s*tang\b", flat)
    if floors_match:
        value = int(floors_match.group(1))
        if 0 < value <= 50:
            floors = value

    bedrooms = None
    bedrooms_match = re.search(r"(\d{1,2})\s*(?:phong\s*ngu|\bpn\b|p\.?\s*ngu)\b", flat)
    if bedrooms_match:
        value = int(bedrooms_match.group(1))
        if 0 < value <= 20:
            bedrooms = value

    bathrooms = None
    bathrooms_match = re.search(
        r"(\d{1,2})\s*(?:wc|phong\s*tam|ve\s*sinh|toilet|\bpt\b)\b", flat
    )
    if bathrooms_match:
        value = int(bathrooms_match.group(1))
        if 0 < value <= 20:
            bathrooms = value

    garage = bool(
        re.search(
            r"san\s*(?:(?:de\s*)?xe\s*)?(?:o\s*to|oto)|garage|cho\s*dau\s*(?:xe\s*)?(?:o\s*to)?|de\s*xe\s*o\s*to",
            flat,
        )
    )
    pool = bool(re.search(r"ho\s*boi|be\s*boi|\bpool\b", flat))
    has_full_interior = bool(
        re.search(
            r"full\s*noi\s*that|noi\s*that\s*(?:day\s*du|cao\s*cap)|day\s*du\s*noi\s*that", flat
        )
    )
    sidewalk_match = re.search(r"via\s*he\s*(?:rong\s*)?(\d{1,2}(?:[.,]\d+)?)\s*m\b", flat)
    sidewalk_width = _parse_loose_number(sidewalk_match.group(1)) if sidewalk_match else 0.0

    # 10. Direction
    direction = ""
    if re.search(r"\bdong\s*nam\b", flat):
        direction = "Đông Nam"
    elif re.search(r"\btay\s*nam\b", flat):
        direction = "Tây Nam"
    elif re.search(r"\bdong\s*bac\b", flat):
        direction = "Đông Bắc"
    elif re.search(r"\btay\s*bac\b", flat):
        direction = "Tây Bắc"
    elif re.search(r"\bhuong\s*dong\b|\bchinh\s*dong\b|h\.\s*dong\b", flat):
        direction = "Đông"
    elif re.search(r"\bhuong\s*tay\b|\bchinh\s*tay\b|h\.\s*tay\b", flat):
        direction = "Tây"
    elif re.search(r"\bhuong\s*nam\b|\bchinh\s*nam\b|h\.\s*nam\b", flat):
        direction = "Nam"
    elif re.search(r"\bhuong\s*bac\b|\bchinh\s*bac\b|h\.\s*bac\b", flat):
        direction = "Bắc"

    # 11. Price (quy chuẩn về tỷ VND)
    price = 0.0
    ty_match = re.search(r"(\d{1,4})(?:[.,](x|\d{1,2}))?\s*(?:ty|ti)\b", flat)
    if ty_match:
        main = int(ty_match.group(1))
        decimal = 0.0
        if ty_match.group(2) and ty_match.group(2) != "x":
            decimal = int(ty_match.group(2).ljust(2, "0")) / 100
        price = main + decimal
        rest = flat[ty_match.end() :]
        remainder_match = re.match(
            r"^\s*[,.]?\s*(\d{1,3})\b(?!\s*(?:trieu|tr|m|tang|phong|pn|wc|lo|khu|dat))",
            rest,
        )
        if remainder_match:
            remainder = int(remainder_match.group(1))
            if remainder >= 100:
                price += remainder / 1000
            elif remainder >= 10:
                price += remainder / 100
            else:
                price += remainder / 10
    else:
        compact_match = re.search(r"(\d{1,3})t(\d{1,2})(?!\d)", flat)
        millions_match = re.search(r"(\d{1,4})(?:[.,](\d{1,2}))?\s*(?:trieu|tr)\b", flat)
        if compact_match:
            price = int(compact_match.group(1)) + int(compact_match.group(2).ljust(2, "0")) / 100
        elif millions_match:
            millions = int(millions_match.group(1)) + (
                int(millions_match.group(2)) / 10 if millions_match.group(2) else 0
            )
            price = millions / 1000
    price = math.floor(price * 1000 + 0.5) / 1000

    # 12. Legal status
    legal_status = ""
    if re.search(r"hop\s*dong\s*mua\s*ban|\bhdmb\b", flat):
        legal_status = "Hợp đồng mua bán"
    elif re.search(r"cho\s*so\b|dang\s*(?:ra|cho)\s*so\b|chua\s*co\s*so\b", flat):
        legal_status = "Đang chờ sổ"
    elif re.search(r"so\s*do\b", flat):
        legal_status = "Sổ đỏ + hoàn công" if re.search(r"hoan\s*cong", flat) else "Sổ đỏ"
    elif re.search(r"so\s*hong\b", flat):
        if re.search(r"hoan\s*cong", flat):
            legal_status = "Sổ hồng hoàn công"
        elif re.search(r"rieng", flat):
            legal_status = "Sổ hồng riêng"
        else:
            legal_status = "Sổ hồng"
    elif re.search(r"so\s*huu\s*lau\s*dai", flat):
        legal_status = "Sở hữu lâu dài"
    elif re.search(r"so\s*huu\s*50\s*nam|50\s*nam\b", flat):
        legal_status = "Sở hữu 50 năm"

    # 13. Contact phone
    contact_phone = ""
    phone_match = re.search(
        r"(?:\+?84|0)(?:3[2-9]|5[2689]|7[06-9]|8[1-9]|9[0-9])[\d\s.\-]{5,8}\d", text
    )
    if phone_match:
        digits = re.sub(r"\D", "", phone_match.group(0))
        contact_phone = (f"0{digits[2:]}" if digits.startswith("84") else digits)[:11]

    # 14. Location summary
    location_parts: list[str] = []
    for part in (street, project_name, "Đà Nẵng"):
        if part and part not in location_parts:
            location_parts.append(part)
    location = ", ".join(location_parts)

    # 15. Auto-SEO title (keep input highlights)
    block_part = f"{block} Lô {lot}" if block and lot else block
    project_part = " ".join(part for part in (block_part, project_name) if part)
    street_part = f" - {street}" if street else ""
    area_part = f" - {_format_number(display_area)}m²" if display_area else ""
    price_text = _format_price_text(price)
    price_part = f" - Giá {price_text}"
    core_title = re.sub(
        r"\s+",
        " ",
        f"{prop_type}{f' {project_part}' if project_part else ''}{street_part}{area_part}{price_part}",
    ).strip()
    highlights = _extract_highlights(lower, flat, direction, legal_status)
    if highlights:
        title = f"{', '.join(highlights[:2])} - {core_title}".strip()
        for extra in highlights[2:]:
            candidate = f"{title} - {extra}"
            if len(candidate) <= 140:
                title = candidate
    else:
        title = core_title
    title = re.sub(r"\s+", " ", title).strip()
    seo_title = (
        f"{title}{SEO_BRAND}"
        if len(title) + len(SEO_BRAND) <= 70
        else _truncate_at_word(title, 70)
    )

    # 16. SEO slug
    slug = _slugify_ts(
        f"{prop_type} {block_part} {project_name} {street} "
        f"{f'{_format_number(display_area)}m2' if display_area else ''} "
        f"{f'{price} ty' if price > 0 else ''}"
    )

    # 17. Meta description
    facts: list[str] = []
    if display_area:
        facts.append(f"diện tích {_format_number(display_area)}m²")
    if floor_area and floor_area != display_area:
        facts.append(f"sàn {_format_number(floor_area)}m²")
    if floors:
        facts.append(f"{floors} tầng")
    if bedrooms:
        facts.append(f"{bedrooms} phòng ngủ")
    if bathrooms:
        facts.append(f"{bathrooms} WC")
    if direction:
        facts.append(f"hướng {direction}")
    if legal_status:
        facts.append(legal_status)
    facts_text = f", {', '.join(facts)}" if facts else ""
    meta_description = _truncate_at_word(
        f"{prop_type} {transaction_type.lower()} tại {location}{facts_text}. "
        f"Giá {price_text}. Liên hệ {get_brand_name()} Đà Nẵng để xem thực tế.",
        160,
    )

    # 18. Rich description
    rich_description = generate_unique_property_description(
        {
            "type": prop_type,
            "transaction_type": transaction_type,
            "project_name": project_name,
            "block": block,
            "lot": lot,
            "street": street,
            "road_width": road_width,
            "sidewalk_width": sidewalk_width,
            "area": area,
            "floor_area": floor_area,
            "floors": floors,
            "bedrooms": bedrooms,
            "bathrooms": bathrooms,
            "garage": garage,
            "pool": pool,
            "has_full_interior": has_full_interior,
            "direction": direction,
            "price": price,
            "legal_status": legal_status,
            "contact_phone": contact_phone,
        }
    )

    # 19. Selling points
    selling_points: list[str] = []
    structure_parts = [
        part
        for part in (
            f"{floors} tầng" if floors else "",
            f"{bedrooms} phòng ngủ" if bedrooms else "",
            f"{bathrooms} WC" if bathrooms else "",
            "full nội thất" if has_full_interior else "",
        )
        if part
    ]
    if structure_parts:
        selling_points.append(f"Công năng: {', '.join(structure_parts)}")
    if display_area:
        extra_floor = (
            f", diện tích sàn {_format_number(floor_area)}m²"
            if floor_area and floor_area != display_area
            else ""
        )
        selling_points.append(f"Diện tích {_format_number(display_area)}m²{extra_floor}")
    if block:
        selling_points.append(f"Vị trí {block_part}{f' thuộc {project_name}' if project_name else ''}")
    elif project_name:
        selling_points.append(f"Khu vực {project_name}, Đà Nẵng")
    if road_width or street:
        road_parts = [
            part
            for part in (
                f"đường {_format_number(road_width)}m" if road_width else "",
                street,
                f"vỉa hè {_format_number(sidewalk_width)}m" if sidewalk_width else "",
            )
            if part
        ]
        selling_points.append(f"Giao thông: {', '.join(road_parts)}")
    if garage:
        selling_points.append("Có chỗ đỗ xe ô tô trong khuôn viên")
    if pool:
        selling_points.append("Có hồ bơi")
    if legal_status:
        selling_points.append(f"Pháp lý: {legal_status}")
    if price > 0:
        selling_points.append(f"Giá bán {price_text}")
    if not selling_points:
        selling_points.append(f"{prop_type} tại {location}")

    # 20. JSON-LD schema
    schema_json_ld = generate_property_json_ld(
        {
            "title": title,
            "type": prop_type,
            "area": area,
            "floor_area": floor_area,
            "floors": floors,
            "bedrooms": bedrooms,
            "bathrooms": bathrooms,
            "price": price,
            "location": location,
            "slug": slug,
        }
    )

    result: dict = {
        "type": prop_type,
        "transaction_type": transaction_type,
        "project_name": project_name,
        "location": location,
        "block": block,
        "lot": lot,
        "street": street,
        "road_width": road_width,
        "area": area,
        "garage": garage,
        "pool": pool,
        "price": price,
        "direction": direction,
        "legal_status": legal_status,
        "contact_phone": contact_phone,
        "listing_source": "owner" if re.search(r"chinh\s*chu", flat) else "broker",
        "highlights": highlights,
        "title": title,
        "slug": slug,
        "seo_title": seo_title,
        "meta_description": meta_description,
        "rich_description": rich_description,
        "selling_points": selling_points,
        "schema_json_ld": schema_json_ld,
    }
    if floor_area:
        result["floor_area"] = floor_area
    if floors is not None:
        result["floors"] = floors
    if bedrooms is not None:
        result["bedrooms"] = bedrooms
    if bathrooms is not None:
        result["bathrooms"] = bathrooms
    return result
