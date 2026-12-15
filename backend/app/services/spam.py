import re
from statistics import median

from sqlalchemy.orm import Session

from ..models import Property, utcnow
from .common import iso_or_none, slugify_value

URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)
PHONE_RE = re.compile(r"(?:\+?84|0)(?:\s*\d){8,10}")

NON_COMPARABLE_STATUSES = ("hidden", "rejected", "sold")


def _norm_text(value) -> str:
    return slugify_value(str(value or ""), max_length=400)


def _is_duplicate_marked(prop: Property) -> bool:
    meta = prop.meta if isinstance(prop.meta, dict) else {}
    dedupe = meta.get("dedupe")
    return isinstance(dedupe, dict) and dedupe.get("status") == "duplicate"


def _comparable_median_unit_price(db: Session, prop: Property) -> tuple[float | None, int]:
    rows = (
        db.query(Property)
        .filter(Property.id != prop.id, Property.status == "available")
        .all()
    )
    units: list[float] = []
    prop_project = _norm_text(prop.project_name)
    prop_area = _norm_text(prop.area_name)
    for row in rows:
        if _is_duplicate_marked(row):
            continue
        if (row.transaction_type or "Bán") != (prop.transaction_type or "Bán"):
            continue
        if (row.property_type or "") != (prop.property_type or ""):
            continue
        same_project = bool(prop_project) and prop_project == _norm_text(row.project_name)
        same_area = bool(prop_area) and prop_area == _norm_text(row.area_name)
        if not (same_project or same_area):
            continue
        unit = float(row.price_per_m2 or 0)
        if unit <= 0 and row.price and row.area_m2:
            unit = float(row.price) / float(row.area_m2)
        if unit > 0:
            units.append(unit)
    if len(units) < 3:
        return None, len(units)
    return median(units), len(units)


def _bait_price_flag(db: Session, prop: Property) -> dict | None:
    unit = float(prop.price_per_m2 or 0)
    if unit <= 0 and prop.price and prop.area_m2:
        unit = float(prop.price) / float(prop.area_m2)
    if unit <= 0:
        return None
    median_unit, count = _comparable_median_unit_price(db, prop)
    if not median_unit or count < 3:
        return None
    if unit >= median_unit * 0.55:
        return None
    discount = int(round((1 - unit / median_unit) * 100))
    return {
        "code": "bait_price",
        "severity": "high",
        "message": (
            f"Giá/m² thấp hơn khoảng {discount}% so với mặt bằng {count} tin tương tự "
            "cùng khu vực/dự án — kiểm tra xem có phải tin mồi giá không."
        ),
        "price_per_m2": round(unit, 6),
        "median_price_per_m2": round(float(median_unit), 6),
        "comparable_count": count,
    }


def _owner_account(prop: Property) -> str | None:
    meta = prop.meta if isinstance(prop.meta, dict) else {}
    for value in (meta.get("first_sale_user_id"), prop.created_by_user_id, prop.owner_user_id):
        if value:
            return str(value).strip() or None
    return None


def _duplicate_content_flag(db: Session, prop: Property) -> dict | None:
    title_norm = _norm_text(prop.title)
    desc_norm = _norm_text(prop.description)
    price = float(prop.price or 0)
    area = float(prop.area_m2 or 0)
    owner = _owner_account(prop)
    if not owner:
        return None
    rows = (
        db.query(Property)
        .filter(Property.id != prop.id, Property.status.notin_(NON_COMPARABLE_STATUSES))
        .all()
    )
    for row in rows:
        if _owner_account(row) != owner:
            continue
        if _is_duplicate_marked(row):
            continue
        other_title = _norm_text(row.title)
        other_desc = _norm_text(row.description)
        same_price = abs(float(row.price or 0) - price) < 1e-9
        same_area = abs(float(row.area_m2 or 0) - area) < 1e-9
        matched = False
        if title_norm and other_title == title_norm and same_price and same_area:
            matched = True
        elif (
            desc_norm
            and len(desc_norm) >= 60
            and other_desc == desc_norm
            and same_price
            and same_area
        ):
            matched = True
        elif (
            title_norm
            and desc_norm
            and len(desc_norm) >= 30
            and other_title == title_norm
            and other_desc == desc_norm
        ):
            matched = True
        if matched:
            return {
                "code": "duplicate_content",
                "severity": "medium",
                "message": f"Nội dung/tiêu đề trùng với tin \"{row.title}\" (cùng giá và diện tích).",
                "duplicate_property_id": row.id,
            }
    return None


def _spam_content_flag(prop: Property) -> dict | None:
    title = str(prop.title or "")
    description = str(prop.description or "")
    combined = f"{title}\n{description}"
    phones = {match.group(0).strip() for match in PHONE_RE.finditer(combined)}
    urls = URL_RE.findall(description)
    reasons: list[str] = []
    if len(phones) >= 2:
        reasons.append("nhiều số điện thoại trong nội dung")
    if len(urls) >= 2:
        reasons.append("nhiều đường dẫn liên kết ngoài")
    if not reasons:
        return None
    return {
        "code": "spam_content",
        "severity": "medium",
        "message": "Nội dung có dấu hiệu spam: " + ", ".join(reasons) + ".",
    }


def detect_spam_flags(db: Session, prop: Property) -> list[dict]:
    flags: list[dict] = []
    for detector in (
        lambda: _bait_price_flag(db, prop),
        lambda: _duplicate_content_flag(db, prop),
        lambda: _spam_content_flag(prop),
    ):
        flag = detector()
        if flag:
            flags.append(flag)
    return flags


def apply_spam_flags(db: Session, prop: Property) -> list[dict]:
    flags = detect_spam_flags(db, prop)
    metadata = dict(prop.meta or {})
    if flags:
        metadata["spam_flags"] = flags
    else:
        metadata.pop("spam_flags", None)
    metadata["spam_checked_at"] = iso_or_none(utcnow())
    prop.meta = metadata
    return flags
