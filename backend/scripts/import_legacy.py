"""Import dữ liệu legacy (schema public, Prisma/Node) sang schema mới core/bds/analytics.

Chạy thử (rollback toàn bộ, không ghi dữ liệu):
    python -m scripts.import_legacy --dry-run

Chạy thật (cùng DATABASE_URL, legacy nằm ở schema public):
    python -m scripts.import_legacy --report import-report.json

Quy tắc:
- Không in URL kết nối / mật khẩu / token.
- Giữ nguyên ID, slug, ảnh, giá, trạng thái, lượt xem, thời gian.
- Idempotent: chạy lại cập nhật theo khóa chính; bảng con của tin đăng/bài viết được làm mới.
- Chỉ ghi vào schema core/bds/analytics, không sửa schema public.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql as pgsql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.services.common import normalize_phone, slugify_value  # noqa: E402
from app.services.site_config import get_brand_name, get_site_url  # noqa: E402
from app.services.properties import NEW_STATUSES, RESERVED_SLUGS, normalize_status  # noqa: E402

PROPERTY_MAPPED_KEYS = {
    "id",
    "title",
    "slug",
    "slug_history",
    "type",
    "property_type",
    "transaction_type",
    "area",
    "area_m2",
    "dimensions",
    "location",
    "area_name",
    "areaName",
    "district",
    "ward",
    "street",
    "project_name",
    "projectName",
    "market_zone",
    "marketZone",
    "block",
    "lot",
    "direction",
    "road_width",
    "road_width_m",
    "floors",
    "bedrooms",
    "bathrooms",
    "legal_status",
    "price",
    "price_unit",
    "price_per_m2",
    "description",
    "rich_description",
    "weak_points",
    "internal_notes",
    "selling_points",
    "images",
    "cover_image",
    "gallery_images",
    "contact_phone",
    "sale_status",
    "status",
    "listing_source",
    "owner_user_id",
    "created_by_user_id",
    "assigned_sale_id",
    "company_id",
    "team_id",
    "assigned_member_ids",
    "view_count",
    "public_view_count",
    "contact_count",
    "is_featured",
    "seo_title",
    "meta_description",
    "published_at",
    "approved_at",
    "approved_by",
    "expires_at",
    "last_updated_by",
    "legacy_id",
    "version",
    "created_at",
    "createdAt",
    "updated_at",
    "updatedAt",
    "price_history",
    "status_history",
}

PROPERTY_META_KEYS = {
    "floor_area",
    "garage",
    "pool",
    "map_latitude",
    "map_longitude",
    "schema_json_ld",
    "dedupe",
    "first_sale_user_id",
    "last_public_view_at",
    "supply_note",
    "distinctness_reason",
    "distinctness_confirmed_by",
    "distinctness_confirmed_at",
    "ai_posts",
}

CUSTOMER_KNOWN_KEYS = {
    "id",
    "name",
    "phone",
    "email",
    "demand_type",
    "demandType",
    "status",
    "source",
    "budget",
    "budget_min",
    "budget_max",
    "preferred_areas",
    "interested_area",
    "property_type",
    "property_types",
    "notes",
    "ai_summary",
    "lead_score",
    "assigned_sale_id",
    "owner_user_id",
    "company_id",
    "team_id",
    "created_by_user_id",
    "assigned_member_ids",
    "legacy_id",
    "version",
    "created_at",
    "updated_at",
}

LEGACY_LEAD_EXTRA_COLUMNS = (
    "facebook_contact_id",
    "facebook_conversation_id",
    "facebook_page_id",
    "source_channel",
    "source_type",
    "source_post_id",
    "source_comment_id",
    "finding_id",
    "scanned_content_id",
    "priority",
    "need_summary",
    "facebook_profile_url",
    "secondary_phones",
    "preferred_locations",
    "property_types",
)

GROUP_ORDER = [
    "companies",
    "users",
    "teams",
    "rbac",
    "entitlements",
    "settings",
    "properties",
    "customers",
    "leads",
    "viewings",
    "blog",
    "shortlinks",
]

REQUIRED_TARGET_TABLES = (
    ("core", "site_products"),
    ("core", "companies"),
    ("core", "users"),
    ("core", "teams"),
    ("core", "team_members"),
    ("core", "team_permission_overrides"),
    ("core", "role_permissions"),
    ("core", "entitlements"),
    ("core", "settings"),
    ("core", "short_links"),
    ("core", "short_link_clicks"),
    ("bds", "properties"),
    ("bds", "property_images"),
    ("bds", "property_price_history"),
    ("bds", "property_status_history"),
    ("bds", "crm_customers"),
    ("bds", "leads"),
    ("bds", "lead_events"),
    ("bds", "lead_tags"),
    ("bds", "viewings"),
    ("bds", "articles"),
    ("bds", "article_categories"),
    ("bds", "article_tags"),
    ("bds", "article_tag_links"),
    ("bds", "article_faqs"),
    ("bds", "article_internal_links"),
    ("bds", "article_revisions"),
    ("bds", "article_seo_audits"),
    ("bds", "redirects"),
)

MAPPED_SOURCE_TABLES = {
    "companies",
    "users",
    "teams",
    "team_members",
    "team_permission_overrides",
    "role_permissions",
    "entitlements",
    "settings",
    "cms_records",
    "leads",
    "lead_events",
    "lead_tags",
    "viewing_appointments",
    "authors",
    "categories",
    "tags",
    "blog_posts",
    "blog_post_tags",
    "blog_post_faqs",
    "blog_post_internal_links",
    "blog_post_revisions",
    "blog_post_seo_audits",
    "short_links",
    "short_link_clicks",
}


def normalize_database_url(value: str | None) -> str:
    text = re.sub(r"^postgresql\+[a-z0-9_]+://", "postgresql://", str(value or "").strip())
    if text.startswith(("postgresql://", "postgres://")):
        from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

        parts = urlsplit(text)
        if parts.query:
            query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() != "schema"]
            text = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
    return text


def now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_naive_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def parse_dt(value: Any, fallback: datetime | None = None) -> datetime | None:
    if isinstance(value, datetime):
        return to_naive_utc(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            ts = float(value)
            if ts > 1e11:
                ts = ts / 1000.0
            return datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)
        except (OverflowError, OSError, ValueError):
            return fallback
    if isinstance(value, str) and value.strip():
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            return to_naive_utc(datetime.fromisoformat(text))
        except ValueError:
            return fallback
    return fallback


def parse_json(value: Any, default: Any = None) -> Any:
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return default
        try:
            return json.loads(text)
        except (ValueError, TypeError):
            return default
    return value


def parse_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    text = str(value).strip().replace(" ", "")
    if not text:
        return None
    candidate = text.replace(",", ".")
    try:
        return Decimal(candidate)
    except InvalidOperation:
        match = re.search(r"-?\d+(?:[.,]\d+)?", text)
        if not match:
            return None
        try:
            return Decimal(match.group(0).replace(",", "."))
        except InvalidOperation:
            return None


def parse_int(value: Any, default: int | None = None) -> int | None:
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    number = parse_decimal(value)
    return int(number) if number is not None else default


def parse_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "y", "on", "active"}:
        return True
    if text in {"0", "false", "no", "n", "off", "inactive", ""}:
        return False
    return default


def parse_str_list(value: Any) -> list[str]:
    parsed = parse_json(value, value)
    if isinstance(parsed, list):
        result = []
        for item in parsed:
            if isinstance(item, (str, int, float)):
                text = str(item).strip()
                if text and text not in result:
                    result.append(text)
        return result
    if isinstance(parsed, str) and parsed.strip():
        return [parsed.strip()]
    return []


def split_text_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return parse_str_list(value)
    text = str(value).strip()
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def text_or_none(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def deterministic_id(prefix: str, *parts: Any) -> str:
    raw = "|".join(str(part) for part in parts)
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}-{digest}"


def _extract_image_url(item: Any) -> str:
    if isinstance(item, str):
        return item.strip()
    if isinstance(item, dict):
        for key in ("url", "src", "path", "image"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


def extract_property_images(data: dict) -> tuple[str | None, list[str]]:
    raw_gallery = parse_json(data.get("gallery_images"), data.get("gallery_images"))
    urls: list[str] = []
    if isinstance(raw_gallery, list):
        for item in raw_gallery:
            url = _extract_image_url(item)
            if url and url not in urls:
                urls.append(url)
    elif isinstance(raw_gallery, str):
        url = _extract_image_url(raw_gallery)
        if url:
            urls.append(url)

    primary_raw = data.get("cover_image") or data.get("images")
    primary = None
    if isinstance(primary_raw, (list, tuple)):
        for item in primary_raw:
            url = _extract_image_url(item)
            if url:
                primary = url
                break
    else:
        primary = _extract_image_url(primary_raw) or None
    if primary and primary in urls:
        urls.remove(primary)
    if primary:
        urls.insert(0, primary)
    return primary or (urls[0] if urls else None), urls


def _legacy_status(data: dict, row: dict) -> str:
    for candidate in (
        data.get("sale_status"),
        data.get("status"),
        row.get("sale_status"),
        row.get("status"),
    ):
        if candidate is None:
            continue
        value = str(candidate).strip().lower()
        if value in NEW_STATUSES:
            return value
    return "available"


def _transaction_type(value: Any) -> str:
    text = str(value or "").strip().lower()
    return "Cho thuê" if ("thuê" in text or "thue" in text or "rent" in text) else "Bán"


def _nested_seo(data: dict, field: str) -> str | None:
    ai_posts = parse_json(data.get("ai_posts"), None)
    if isinstance(ai_posts, dict):
        seo = ai_posts.get("seo")
        if isinstance(seo, dict):
            value = seo.get(field)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return None


def map_property_row(row: dict, slug: str) -> dict:
    data = parse_json(row.get("data"), {}) or {}
    if not isinstance(data, dict):
        data = {}
    prop_id = str(row.get("id") or data.get("id") or "").strip()
    created_at = parse_dt(data.get("created_at") or data.get("createdAt") or row.get("created_at")) or now_naive()
    updated_at = parse_dt(data.get("updated_at") or data.get("updatedAt") or row.get("updated_at")) or created_at
    status = _legacy_status(data, row)
    title = str(data.get("title") or "").strip() or "BĐS Chưa đặt tên"
    cover_image, urls = extract_property_images(data)
    owner_user_id = text_or_none(data.get("owner_user_id") or row.get("owner_user_id"))
    creator_id = text_or_none(data.get("created_by_user_id")) or owner_user_id
    meta: dict[str, Any] = {}
    for key in PROPERTY_META_KEYS:
        if key in data and data[key] is not None:
            meta[key] = data[key]
    for key, value in data.items():
        if key in PROPERTY_MAPPED_KEYS or key in PROPERTY_META_KEYS:
            continue
        if value is not None:
            meta[key] = value
    if not meta.get("first_sale_user_id") and creator_id:
        meta["first_sale_user_id"] = creator_id
    selling_points = parse_json(data.get("selling_points"), [])
    if not isinstance(selling_points, list):
        selling_points = []
    slug_history = parse_json(data.get("slug_history"), [])
    if not isinstance(slug_history, list):
        slug_history = [str(slug_history)] if slug_history else []
    slug_history = [str(item).strip() for item in slug_history if str(item or "").strip()]
    published_at = parse_dt(data.get("published_at"))
    if published_at is None and status in ("available", "deposited", "sold", "expired"):
        published_at = created_at
    seo_title = text_or_none(data.get("seo_title")) or _nested_seo(data, "title")
    meta_description = text_or_none(data.get("meta_description")) or _nested_seo(data, "meta_description")
    return {
        "id": prop_id,
        "site_key": "bds",
        "title": title,
        "slug": slug,
        "slug_history": slug_history,
        "property_type": str(data.get("property_type") or data.get("type") or "Khác"),
        "transaction_type": _transaction_type(data.get("transaction_type")),
        "area_name": text_or_none(data.get("area_name") or data.get("areaName")),
        "district": text_or_none(data.get("district")),
        "ward": text_or_none(data.get("ward")),
        "street": text_or_none(data.get("street")),
        "location": str(data.get("location") or ""),
        "project_name": text_or_none(data.get("project_name") or data.get("projectName")),
        "market_zone": text_or_none(data.get("market_zone") or data.get("marketZone")),
        "block": text_or_none(data.get("block")),
        "lot": text_or_none(data.get("lot")),
        "area_m2": parse_decimal(data.get("area", data.get("area_m2"))) or Decimal("0"),
        "dimensions": text_or_none(data.get("dimensions")),
        "direction": text_or_none(data.get("direction")),
        "road_width_m": parse_decimal(data.get("road_width", data.get("road_width_m"))),
        "floors": parse_int(data.get("floors")),
        "bedrooms": parse_int(data.get("bedrooms")),
        "bathrooms": parse_int(data.get("bathrooms")),
        "legal_status": text_or_none(data.get("legal_status")),
        "price": parse_decimal(data.get("price")) or Decimal("0"),
        "price_unit": str(data.get("price_unit") or "tỷ"),
        "price_per_m2": parse_decimal(data.get("price_per_m2")),
        "status": status,
        "listing_source": text_or_none(data.get("listing_source") or row.get("listing_source")) or "broker",
        "owner_user_id": owner_user_id,
        "created_by_user_id": creator_id,
        "assigned_sale_id": text_or_none(data.get("assigned_sale_id")),
        "company_id": text_or_none(data.get("company_id") or row.get("company_id")),
        "team_id": text_or_none(data.get("team_id") or row.get("team_id")),
        "assigned_member_ids": parse_str_list(data.get("assigned_member_ids")) if data.get("assigned_member_ids") is not None else [],
        "description": data.get("description"),
        "rich_description": data.get("rich_description"),
        "weak_points": data.get("weak_points"),
        "internal_notes": data.get("internal_notes"),
        "selling_points": selling_points,
        "contact_phone": text_or_none(data.get("contact_phone")),
        "cover_image": cover_image,
        "images_count": len(urls),
        "view_count": parse_int(data.get("view_count", data.get("public_view_count")), 0) or 0,
        "contact_count": parse_int(data.get("contact_count"), 0) or 0,
        "is_featured": parse_bool(data.get("is_featured"), False),
        "seo_title": seo_title,
        "meta_description": meta_description,
        "published_at": published_at,
        "approved_at": parse_dt(data.get("approved_at")),
        "approved_by": text_or_none(data.get("approved_by")),
        "expires_at": parse_dt(data.get("expires_at")),
        "last_updated_by": text_or_none(data.get("last_updated_by")),
        "legacy_id": text_or_none(data.get("legacy_id")) or prop_id,
        "metadata": meta,
        "version": parse_int(row.get("version") if row.get("version") is not None else data.get("version"), 0) or 0,
        "created_at": created_at,
        "updated_at": updated_at,
    }


def build_property_slug_plan(
    rows: list[dict], taken_slugs: set[str] | None = None
) -> dict[str, Any]:
    used = set(RESERVED_SLUGS)
    for slug in taken_slugs or set():
        text = str(slug or "").strip().lower()
        if text:
            used.add(text)

    items: list[dict[str, Any]] = []
    for row in rows:
        data = parse_json(row.get("data"), {}) or {}
        if not isinstance(data, dict):
            data = {}
        prop_id = str(row.get("id") or data.get("id") or "").strip()
        if not prop_id:
            continue
        title = str(data.get("title") or "").strip()
        raw_slug = str(data.get("slug") or "").strip()
        explicit = slugify_value(raw_slug) if raw_slug else ""
        created = parse_dt(data.get("created_at") or data.get("createdAt") or row.get("created_at")) or datetime.min
        items.append(
            {
                "id": prop_id,
                "title": title,
                "raw_slug": raw_slug,
                "explicit": explicit,
                "created_at": created,
            }
        )

    slugs: dict[str, str] = {}
    redirects: list[dict[str, str]] = []
    duplicates: list[dict[str, str]] = []

    def allocate(root_slug: str) -> str:
        root = root_slug or "bds"
        if root not in used:
            return root
        index = 2
        while f"{root}-{index}" in used:
            index += 1
        return f"{root}-{index}"

    explicit_items = sorted(
        [item for item in items if item["explicit"]],
        key=lambda item: (item["created_at"], item["id"]),
    )
    derived_items = sorted(
        [item for item in items if not item["explicit"]],
        key=lambda item: (item["created_at"], item["id"]),
    )

    for item in explicit_items:
        base = item["explicit"]
        old_public_slug = base
        slug = base
        if slug in used:
            duplicates.append({"id": item["id"], "slug": base})
            slug = allocate(base)
        used.add(slug)
        slugs[item["id"]] = slug
        if slug != old_public_slug and old_public_slug not in used:
            redirects.append(
                {
                    "from_path": f"/{old_public_slug}",
                    "to_path": f"/{slug}",
                    "reason": "legacy-slug-conflict",
                }
            )

    for item in derived_items:
        old_public_slug = slugify_value(item["title"]) or "bds"
        slug = allocate(old_public_slug)
        used.add(slug)
        slugs[item["id"]] = slug
        if slug != old_public_slug and old_public_slug not in used:
            redirects.append(
                {
                    "from_path": f"/{old_public_slug}",
                    "to_path": f"/{slug}",
                    "reason": "legacy-slug-conflict",
                }
            )

    return {"slugs": slugs, "redirects": redirects, "duplicates": duplicates}


def property_image_rows(prop: dict, urls: list[str]) -> list[dict]:
    created_at = prop["created_at"] or now_naive()
    rows: list[dict] = []
    for index, url in enumerate(urls):
        rows.append(
            {
                "id": deterministic_id("pimg", prop["id"], index, url),
                "property_id": prop["id"],
                "url": url,
                "sort_order": index,
                "is_cover": index == 0,
                "width": None,
                "height": None,
                "created_at": created_at,
            }
        )
    return rows


def map_property_histories(row: dict, prop: dict) -> tuple[list[dict], list[dict]]:
    data = parse_json(row.get("data"), {}) or {}
    if not isinstance(data, dict):
        data = {}
    prop_id = prop["id"]
    created_at = prop["created_at"] or now_naive()
    price_rows: list[dict] = []
    status_rows: list[dict] = []

    raw_prices = parse_json(data.get("price_history"), [])
    if isinstance(raw_prices, list):
        for index, item in enumerate(raw_prices):
            if not isinstance(item, dict):
                continue
            price = parse_decimal(item.get("price"))
            if price is None:
                continue
            changed_at = (
                parse_dt(
                    item.get("changed_at")
                    or item.get("changedAt")
                    or item.get("date")
                    or item.get("time")
                )
                or created_at
            )
            changed_by = text_or_none(
                item.get("changed_by") or item.get("changedBy") or item.get("user_id")
            )
            note = item.get("note") or item.get("reason")
            price_rows.append(
                {
                    "id": deterministic_id("pph", prop_id, index, price, changed_at.isoformat()),
                    "property_id": prop_id,
                    "price": price,
                    "changed_by": changed_by,
                    "changed_at": changed_at,
                    "note": str(note) if note is not None else None,
                }
            )

    raw_statuses = parse_json(data.get("status_history"), [])
    if isinstance(raw_statuses, list):
        for index, item in enumerate(raw_statuses):
            if not isinstance(item, dict):
                continue
            to_status = (
                item.get("to_status")
                or item.get("toStatus")
                or item.get("to")
                or item.get("status")
            )
            if not to_status:
                continue
            from_status = (
                item.get("from_status")
                or item.get("fromStatus")
                or item.get("from")
            )
            changed_at = (
                parse_dt(
                    item.get("changed_at")
                    or item.get("changedAt")
                    or item.get("date")
                    or item.get("time")
                )
                or created_at
            )
            changed_by = text_or_none(
                item.get("changed_by") or item.get("changedBy") or item.get("user_id")
            )
            reason = item.get("reason") or item.get("note")
            status_rows.append(
                {
                    "id": deterministic_id(
                        "psh", prop_id, index, str(to_status), changed_at.isoformat()
                    ),
                    "property_id": prop_id,
                    "from_status": str(from_status) if from_status is not None else None,
                    "to_status": normalize_status(str(to_status), default="available"),
                    "reason": str(reason) if reason is not None else None,
                    "changed_by": changed_by,
                    "changed_at": changed_at,
                }
            )
    return price_rows, status_rows


def map_customer_row(row: dict) -> dict:
    data = parse_json(row.get("data"), {}) or {}
    if not isinstance(data, dict):
        data = {}
    customer_id = str(row.get("id") or data.get("id") or "").strip()
    phone_raw = text_or_none(data.get("phone"))
    phone_norm = normalize_phone(phone_raw)
    status = str(data.get("status") or "").strip() or (
        "pending_supplement" if not phone_norm else "new"
    )
    budget_max = parse_decimal(data.get("budget_max"))
    if budget_max is None:
        budget_max = parse_decimal(data.get("budget"))
    budget_min = parse_decimal(data.get("budget_min"))
    if data.get("preferred_areas") not in (None, ""):
        areas = parse_str_list(data.get("preferred_areas"))
    else:
        areas = split_text_list(data.get("interested_area"))
    if data.get("property_types") not in (None, ""):
        types = parse_str_list(data.get("property_types"))
    else:
        prop_type = text_or_none(data.get("property_type"))
        types = [prop_type] if prop_type else []
    owner_user_id = text_or_none(data.get("owner_user_id") or row.get("owner_user_id"))
    created_at = parse_dt(data.get("created_at") or row.get("created_at")) or now_naive()
    updated_at = parse_dt(data.get("updated_at") or row.get("updated_at")) or created_at
    return {
        "id": customer_id,
        "site_key": "bds",
        "name": str(data.get("name") or "").strip() or "Khách hàng mới",
        "phone": phone_raw,
        "phone_normalized": phone_norm,
        "email": text_or_none(data.get("email")),
        "demand_type": text_or_none(data.get("demand_type") or data.get("demandType")) or "buy",
        "status": status,
        "source": text_or_none(data.get("source")) or "website",
        "budget_min": budget_min,
        "budget_max": budget_max,
        "preferred_areas": areas,
        "property_types": types,
        "notes": data.get("notes") if data.get("notes") is not None else "",
        "ai_summary": data.get("ai_summary") if data.get("ai_summary") is not None else "",
        "lead_score": parse_int(data.get("lead_score"), 50) if data.get("lead_score") is not None else 50,
        "assigned_sale_id": text_or_none(data.get("assigned_sale_id")),
        "owner_user_id": owner_user_id,
        "company_id": text_or_none(data.get("company_id") or row.get("company_id")),
        "team_id": text_or_none(data.get("team_id") or row.get("team_id")),
        "created_by_user_id": text_or_none(data.get("created_by_user_id")) or owner_user_id,
        "assigned_member_ids": parse_str_list(data.get("assigned_member_ids")) if data.get("assigned_member_ids") is not None else [],
        "legacy_id": text_or_none(data.get("legacy_id")) or customer_id,
        "version": parse_int(row.get("version") if row.get("version") is not None else data.get("version"), 0) or 0,
        "created_at": created_at,
        "updated_at": updated_at,
    }


def map_lead_row(row: dict) -> dict:
    raw_metadata = parse_json(row.get("metadata"), row.get("metadata"))
    meta: dict[str, Any] = {}
    if isinstance(raw_metadata, dict):
        meta.update(raw_metadata)
    elif raw_metadata is not None:
        meta["legacy_metadata"] = raw_metadata
    extras: dict[str, Any] = {}
    for column in LEGACY_LEAD_EXTRA_COLUMNS:
        value = row.get(column)
        if value is not None:
            extras[column] = value
    if extras:
        meta["legacy_extra"] = extras
    assigned_members = row.get("assigned_member_ids")
    if isinstance(assigned_members, str):
        assigned_members = parse_json(assigned_members, [])
    if not isinstance(assigned_members, list):
        assigned_members = []
    created_at = parse_dt(row.get("created_at")) or now_naive()
    updated_at = parse_dt(row.get("updated_at")) or created_at
    phone = text_or_none(row.get("phone"))
    return {
        "id": str(row.get("id") or "").strip(),
        "site_key": "bds",
        "name": str(row.get("name") or "").strip() or "Khách hàng",
        "phone": phone,
        "email": text_or_none(row.get("email")),
        "city": text_or_none(row.get("city")),
        "interest_type": text_or_none(row.get("interest_type")),
        "budget_range": text_or_none(row.get("budget_range")),
        "budget_min": parse_int(row.get("budget_min")),
        "budget_max": parse_int(row.get("budget_max")),
        "source": text_or_none(row.get("source")),
        "channel": text_or_none(row.get("channel")),
        "utm_source": text_or_none(row.get("utm_source")),
        "utm_medium": text_or_none(row.get("utm_medium")),
        "utm_campaign": text_or_none(row.get("utm_campaign")),
        "page_path": text_or_none(row.get("page_path")),
        "property_id": text_or_none(row.get("property_id")),
        "article_id": text_or_none(row.get("article_id")),
        "utility_key": text_or_none(row.get("utility_key")),
        "affiliate_link_id": text_or_none(row.get("affiliate_link_id")),
        "magnet_slug": text_or_none(row.get("magnet_slug")),
        "short_link_slug": text_or_none(row.get("short_link_slug")),
        "investor_score": parse_int(row.get("investor_score"), 0) or 0,
        "status": text_or_none(row.get("status")) or "new",
        "access_token": text_or_none(row.get("access_token")),
        "assigned_sale_id": text_or_none(row.get("assigned_sale_id")),
        "assigned_member_ids": assigned_members,
        "emails_sent": parse_int(row.get("emails_sent"), 0) or 0,
        "first_message": row.get("first_message"),
        "note": row.get("need_summary") if row.get("need_summary") is not None else row.get("note"),
        "metadata": meta if meta else None,
        "call_count": parse_int(row.get("call_count"), 0) or 0,
        "last_called_at": parse_dt(row.get("last_called_at")),
        "last_called_by": text_or_none(row.get("last_called_by")),
        "callback_at": parse_dt(row.get("callback_at")),
        "call_note": row.get("call_note"),
        "converted_customer_id": text_or_none(row.get("converted_customer_id")),
        "converted_at": parse_dt(row.get("converted_at")),
        "converted_by": text_or_none(row.get("converted_by")),
        "first_seen_at": parse_dt(row.get("first_seen_at")),
        "last_seen_at": parse_dt(row.get("last_seen_at")),
        "legacy_id": str(row.get("id") or "").strip(),
        "created_at": created_at,
        "updated_at": updated_at,
    }


def map_lead_event_row(row: dict, lead_ids: set[str]) -> tuple[dict | None, bool]:
    event_id = str(row.get("id") or "").strip()
    event_type = text_or_none(row.get("event_type"))
    if not event_id or not event_type:
        return None, False
    lead_id = text_or_none(row.get("lead_id"))
    orphan = bool(lead_id and lead_id not in lead_ids)
    event_data = parse_json(row.get("event_data"), row.get("event_data"))
    return (
        {
            "id": event_id,
            "lead_id": None if orphan else lead_id,
            "session_id": text_or_none(row.get("session_id")),
            "event_type": event_type,
            "event_data": event_data,
            "page_path": text_or_none(row.get("page_path")),
            "created_at": parse_dt(row.get("created_at")) or now_naive(),
        },
        orphan,
    )


def map_lead_tag_row(row: dict) -> dict | None:
    lead_id = text_or_none(row.get("lead_id"))
    tag = text_or_none(row.get("tag"))
    if not lead_id or not tag:
        return None
    tag_id = text_or_none(row.get("id")) or deterministic_id("ltag", lead_id, tag)
    return {
        "id": tag_id,
        "lead_id": lead_id,
        "tag": tag,
        "created_at": parse_dt(row.get("created_at")) or now_naive(),
    }


def map_user_row(row: dict) -> dict:
    data = parse_json(row.get("data"), {}) or {}
    if not isinstance(data, dict):
        data = {}
    data = dict(data)
    password_hash = (
        text_or_none(data.get("password_hash"))
        or text_or_none(row.get("password_hash"))
        or text_or_none(row.get("passwordHash"))
        or text_or_none(data.get("passwordHash"))
    )
    if password_hash:
        data.pop("password", None)
        data.pop("password_hash", None)
        data.pop("passwordHash", None)
    token_version = parse_int(
        row.get("token_version")
        if row.get("token_version") is not None
        else data.get("token_version"),
        1,
    ) or 1
    referral_code = (
        text_or_none(row.get("referral_code"))
        or text_or_none(data.get("referral_code"))
        or text_or_none(data.get("referralCode"))
    )
    created_at = parse_dt(row.get("created_at") or data.get("created_at")) or now_naive()
    updated_at = parse_dt(row.get("updated_at") or data.get("updated_at")) or created_at
    return {
        "id": str(row.get("id") or data.get("id") or "").strip(),
        "email": str(row.get("email") or data.get("email") or "").strip(),
        "role": text_or_none(row.get("role") or data.get("role")) or "member",
        "company_id": text_or_none(
            row.get("company_id")
            if row.get("company_id") is not None
            else data.get("company_id")
        ),
        "version": parse_int(
            row.get("version") if row.get("version") is not None else data.get("version"),
            0,
        ) or 0,
        "data": data,
        "password_hash": password_hash,
        "token_version": token_version,
        "referral_code": referral_code,
        "status": text_or_none(row.get("status") or data.get("status")) or "active",
        "name": str(data.get("name") or data.get("full_name") or "").strip(),
        "phone": text_or_none(data.get("phone")),
        "phone_verified_at": parse_dt(data.get("phone_verified_at")),
        "avatar_url": text_or_none(data.get("avatar_url")),
        "bio": data.get("bio") if data.get("bio") is not None else None,
        "public_slug": text_or_none(data.get("public_slug")),
        "show_public_profile": parse_bool(data.get("show_public_profile"), True),
        "must_change_password": parse_bool(
            data.get("must_change_password")
            if data.get("must_change_password") is not None
            else data.get("mustChangePassword"),
            False,
        ),
        "referred_by": text_or_none(data.get("referred_by")),
        "agent_tier": text_or_none(data.get("agent_tier")),
        "created_at": created_at,
        "updated_at": updated_at,
    }


def map_article_row(row: dict, author_name: str | None = None) -> dict | None:
    article_id = str(row.get("id") or "").strip()
    title = str(row.get("title") or "").strip()
    slug = str(row.get("slug") or "").strip()
    if not article_id or not title or not slug:
        return None
    created_at = parse_dt(row.get("created_at")) or now_naive()
    updated_at = parse_dt(row.get("updated_at")) or created_at
    return {
        "id": article_id,
        "site_key": "bds",
        "kind": "blog",
        "title": title,
        "slug": slug,
        "excerpt": row.get("excerpt") or "",
        "content": row.get("content") or "",
        "content_markdown": row.get("content_markdown"),
        "content_html": row.get("content_html"),
        "meta_title": row.get("meta_title") or "",
        "meta_description": row.get("meta_description") or "",
        "canonical_url": text_or_none(row.get("canonical_url")),
        "cover_image": text_or_none(row.get("cover_image")),
        "status": text_or_none(row.get("status")) or "draft",
        "category_id": text_or_none(row.get("category_id")),
        "author_id": text_or_none(row.get("author_id")),
        "author_name": author_name,
        "published_at": parse_dt(row.get("published_at")),
        "reading_time": parse_int(row.get("reading_time")),
        "word_count": parse_int(row.get("word_count")),
        "seo_score": parse_int(row.get("seo_score")),
        "content_quality_score": parse_int(row.get("content_quality_score")),
        "source_type": text_or_none(row.get("source_type")) or "manual",
        "primary_keyword": text_or_none(row.get("primary_keyword")),
        "secondary_keywords": parse_json(row.get("secondary_keywords"), row.get("secondary_keywords")),
        "target_intent": text_or_none(row.get("target_intent")),
        "cluster": text_or_none(row.get("cluster")),
        "article_type": text_or_none(row.get("article_type")),
        "is_pillar": parse_bool(row.get("is_pillar"), False),
        "is_indexable": parse_bool(row.get("is_indexable"), True),
        "landing_area": text_or_none(row.get("landing_area")),
        "landing_budget_max": parse_decimal(row.get("landing_budget_max")),
        "landing_property_type": text_or_none(row.get("landing_property_type")),
        "related_suggestions": parse_json(row.get("related_suggestions"), row.get("related_suggestions")),
        "related_post_ids": parse_json(row.get("related_post_ids"), row.get("related_post_ids")),
        "legacy_id": article_id,
        "created_at": created_at,
        "updated_at": updated_at,
    }


def _adapt_value(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return Jsonb(value)
    return value


def upsert_rows(
    cur,
    schema: str,
    table: str,
    rows: list[dict] | dict,
    conflict_cols: list[str],
    update_cols: list[str] | None = None,
) -> int:
    if isinstance(rows, dict):
        rows = [rows]
    if not rows:
        return 0
    columns = list(rows[0].keys())
    expected = set(columns)
    for row in rows[1:]:
        if set(row.keys()) != expected:
            raise ValueError(f"Hàng không đồng nhất cột cho {schema}.{table}")
    statement = pgsql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT ({}) ").format(
        pgsql.Identifier(schema, table),
        pgsql.SQL(", ").join(pgsql.Identifier(col) for col in columns),
        pgsql.SQL(", ").join(pgsql.Placeholder() for _ in columns),
        pgsql.SQL(", ").join(pgsql.Identifier(col) for col in conflict_cols),
    )
    if update_cols is None:
        update = [col for col in columns if col not in conflict_cols]
    else:
        update = [col for col in update_cols if col in columns and col not in conflict_cols]
    if update:
        statement += pgsql.SQL("DO UPDATE SET ") + pgsql.SQL(", ").join(
            pgsql.SQL("{} = EXCLUDED.{}").format(pgsql.Identifier(col), pgsql.Identifier(col))
            for col in update
        )
    else:
        statement += pgsql.SQL("DO NOTHING")
    params = [tuple(_adapt_value(row[col]) for col in columns) for row in rows]
    cur.executemany(statement, params)
    return len(rows)


def delete_by_values(cur, schema: str, table: str, column: str, values: list[str]) -> None:
    if not values:
        return
    cur.execute(
        pgsql.SQL("DELETE FROM {} WHERE {} = ANY(%s)").format(
            pgsql.Identifier(schema, table), pgsql.Identifier(column)
        ),
        (list(values),),
    )


def count_target(cur) -> dict[str, int]:
    counts: dict[str, int] = {}
    for schema, table in REQUIRED_TARGET_TABLES:
        row = cur.execute(
            pgsql.SQL("SELECT count(*) AS cnt FROM {}").format(pgsql.Identifier(schema, table))
        ).fetchone()
        counts[f"{schema}.{table}"] = int(row["cnt"]) if row else 0
    return counts


def validate_target(cur) -> None:
    missing: list[str] = []
    for schema, table in REQUIRED_TARGET_TABLES:
        row = cur.execute("SELECT to_regclass(%s) AS reg", (f"{schema}.{table}",)).fetchone()
        if not row or not row["reg"]:
            missing.append(f"{schema}.{table}")
    if missing:
        raise RuntimeError(
            "Thiếu bảng đích (" + ", ".join(missing) + "). Hãy chạy backend/migrations/0001_init.sql trước."
        )


def load_source_tables(conn, schema: str) -> set[str]:
    rows = conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = %s",
        (schema,),
    ).fetchall()
    return {str(row["table_name"]) for row in rows}


def fetch_rows(
    conn,
    schema: str,
    table: str,
    *,
    where: str | None = None,
    params: tuple = (),
    order_by: str | None = None,
) -> list[dict]:
    query = pgsql.SQL("SELECT * FROM {}").format(pgsql.Identifier(schema, table))
    if where:
        query += pgsql.SQL(" WHERE ") + pgsql.SQL(where)
    if order_by:
        query += pgsql.SQL(" ORDER BY ") + pgsql.SQL(order_by)
    return list(conn.execute(query, params).fetchall())


def write_report(path: str | None, report: dict) -> None:
    if not path:
        return
    Path(path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def run_import(
    source_url: str,
    target_url: str,
    *,
    legacy_schema: str = "public",
    dry_run: bool = False,
    only: set[str] | None = None,
) -> dict:
    source_dsn = normalize_database_url(source_url)
    target_dsn = normalize_database_url(target_url)
    if not source_dsn or not target_dsn:
        raise RuntimeError("Thiếu URL kết nối nguồn hoặc đích (--source-url / --target-url / DATABASE_URL).")
    if only:
        unknown = sorted(only - set(GROUP_ORDER))
        if unknown:
            raise RuntimeError("Nhóm --only không hợp lệ: " + ", ".join(unknown))

    def selected(group: str) -> bool:
        return not only or group in only

    same_database = source_dsn == target_dsn
    source_conn = psycopg.connect(source_dsn, row_factory=dict_row)
    target_conn = source_conn if same_database else psycopg.connect(target_dsn, row_factory=dict_row)
    report: dict[str, Any] = {
        "dry_run": bool(dry_run),
        "legacy_schema": legacy_schema,
        "imported": {},
        "warnings": [],
        "duplicates": {},
        "redirects": [],
        "skipped_legacy_tables": [],
        "cms_record_collections": {},
        "unmapped_legacy_fields": {
            "customers": {},
            "properties": {},
        },
    }
    warnings: list[str] = report["warnings"]
    cur = target_conn.cursor()
    try:
        validate_target(cur)
        source_tables = load_source_tables(source_conn, legacy_schema)
        report["legacy_tables_present"] = sorted(source_tables)
        report["target_counts_before"] = count_target(cur)

        if "cms_records" in source_tables:
            rows = source_conn.execute(
                pgsql.SQL("SELECT collection, count(*) AS cnt FROM {} GROUP BY collection").format(
                    pgsql.Identifier(legacy_schema, "cms_records")
                )
            ).fetchall()
            report["cms_record_collections"] = {
                str(row["collection"]): int(row["cnt"]) for row in rows
            }

        cur.execute(
            """
            INSERT INTO core.site_products (id, key, name, domain, kind, status, config, created_at, updated_at)
            VALUES ('site-bds', 'bds', %s, %s, 'flagship', 'active', '{}'::jsonb, NOW(), NOW())
            ON CONFLICT (key) DO NOTHING
            """,
            (get_brand_name(), get_site_url()),
        )

        # ------------------------------------------------------------------
        # companies
        # ------------------------------------------------------------------
        if selected("companies") and "companies" in source_tables:
            source_rows = fetch_rows(source_conn, legacy_schema, "companies", order_by="created_at")
            mapped = []
            for row in source_rows:
                company_id = str(row.get("id") or "").strip()
                if not company_id:
                    warnings.append("companies: bỏ qua bản ghi thiếu id")
                    continue
                data = parse_json(row.get("data"), {})
                if not isinstance(data, dict):
                    data = {}
                created_at = parse_dt(row.get("created_at")) or now_naive()
                mapped.append(
                    {
                        "id": company_id,
                        "data": data,
                        "created_at": created_at,
                        "updated_at": parse_dt(row.get("updated_at")) or created_at,
                    }
                )
            upsert_rows(cur, "core", "companies", mapped, ["id"])
            report["imported"]["core.companies"] = len(mapped)

        # ------------------------------------------------------------------
        # users
        # ------------------------------------------------------------------
        if selected("users") and "users" in source_tables:
            source_rows = fetch_rows(source_conn, legacy_schema, "users", order_by="created_at")
            mapped = []
            plaintext_only = 0
            used_referral_codes: set[str] = set()
            for row in source_rows:
                mapped_row = map_user_row(row)
                if not mapped_row["id"]:
                    warnings.append("users: bỏ qua bản ghi thiếu id")
                    continue
                if not mapped_row["email"]:
                    warnings.append(f"users: bỏ qua user {mapped_row['id']} thiếu email")
                    continue
                if not mapped_row["password_hash"] and isinstance(mapped_row["data"], dict) and mapped_row["data"].get("password"):
                    plaintext_only += 1
                referral = mapped_row["referral_code"]
                if referral:
                    key = referral.upper()
                    if key in used_referral_codes:
                        new_code = "REF-" + hashlib.sha1(mapped_row["id"].encode("utf-8")).hexdigest()[:6].upper()
                        mapped_row["referral_code"] = new_code
                        report["duplicates"].setdefault("user_referral_codes", []).append(
                            {"id": mapped_row["id"], "code": referral, "new_code": new_code}
                        )
                        referral = new_code
                        key = new_code.upper()
                    used_referral_codes.add(key)
                mapped.append(mapped_row)
            upsert_rows(cur, "core", "users", mapped, ["id"])
            report["imported"]["core.users"] = len(mapped)
            report["users_plaintext_password_only"] = plaintext_only

        # ------------------------------------------------------------------
        # teams + members
        # ------------------------------------------------------------------
        if selected("teams") and "teams" in source_tables:
            source_rows = fetch_rows(source_conn, legacy_schema, "teams", order_by="created_at")
            mapped = []
            used_codes: set[str] = set()
            for row in source_rows:
                team_id = str(row.get("id") or "").strip()
                if not team_id:
                    warnings.append("teams: bỏ qua bản ghi thiếu id")
                    continue
                lead_user_id = str(row.get("lead_user_id") or row.get("leadUserId") or "").strip()
                if not lead_user_id:
                    warnings.append(f"teams: bỏ qua team {team_id} thiếu lead_user_id")
                    continue
                referral = text_or_none(row.get("referral_code") or row.get("referralCode"))
                if not referral:
                    referral = "REF-" + hashlib.sha1(team_id.encode("utf-8")).hexdigest()[:6].upper()
                if referral.upper() in used_codes:
                    referral = "REF-" + hashlib.sha1(f"team:{team_id}".encode("utf-8")).hexdigest()[:6].upper()
                used_codes.add(referral.upper())
                created_at = parse_dt(row.get("created_at")) or now_naive()
                mapped.append(
                    {
                        "id": team_id,
                        "lead_user_id": lead_user_id,
                        "referral_code": referral,
                        "is_platform_root": parse_bool(
                            row.get("is_platform_root")
                            if row.get("is_platform_root") is not None
                            else row.get("isPlatformRoot"),
                            False,
                        ),
                        "name": text_or_none(row.get("name")),
                        "company_id": text_or_none(row.get("company_id")),
                        "created_at": created_at,
                    }
                )
            upsert_rows(cur, "core", "teams", mapped, ["id"])
            report["imported"]["core.teams"] = len(mapped)

        if selected("teams") and "team_members" in source_tables:
            source_rows = fetch_rows(source_conn, legacy_schema, "team_members")
            mapped = []
            for row in source_rows:
                team_id = text_or_none(row.get("team_id"))
                user_id = text_or_none(row.get("user_id"))
                if not team_id or not user_id:
                    continue
                mapped.append(
                    {
                        "team_id": team_id,
                        "user_id": user_id,
                        "status": text_or_none(row.get("status")) or "pending",
                        "approved_by": text_or_none(row.get("approved_by")),
                        "joined_at": parse_dt(row.get("joined_at")) or now_naive(),
                    }
                )
            upsert_rows(cur, "core", "team_members", mapped, ["team_id", "user_id"])
            report["imported"]["core.team_members"] = len(mapped)

        # ------------------------------------------------------------------
        # rbac + entitlements
        # ------------------------------------------------------------------
        if selected("rbac") and "role_permissions" in source_tables:
            source_rows = fetch_rows(source_conn, legacy_schema, "role_permissions")
            mapped = []
            for row in source_rows:
                role_key = text_or_none(row.get("role_key"))
                permission_key = text_or_none(row.get("permission_key"))
                if not role_key or not permission_key:
                    continue
                mapped.append(
                    {
                        "role_key": role_key,
                        "permission_key": permission_key,
                        "scope": text_or_none(row.get("scope")) or "none",
                        "premium_only": parse_bool(
                            row.get("premium_only")
                            if row.get("premium_only") is not None
                            else row.get("premiumOnly"),
                            False,
                        ),
                    }
                )
            upsert_rows(cur, "core", "role_permissions", mapped, ["role_key", "permission_key"])
            report["imported"]["core.role_permissions"] = len(mapped)

        if selected("rbac") and "team_permission_overrides" in source_tables:
            source_rows = fetch_rows(source_conn, legacy_schema, "team_permission_overrides")
            mapped = []
            for row in source_rows:
                team_id = text_or_none(row.get("team_id"))
                permission_key = text_or_none(row.get("permission_key"))
                if not team_id or not permission_key:
                    continue
                mapped.append(
                    {
                        "team_id": team_id,
                        "permission_key": permission_key,
                        "scope": text_or_none(row.get("scope")) or "none",
                    }
                )
            upsert_rows(
                cur,
                "core",
                "team_permission_overrides",
                mapped,
                ["team_id", "permission_key"],
            )
            report["imported"]["core.team_permission_overrides"] = len(mapped)

        if selected("entitlements") and "entitlements" in source_tables:
            source_rows = fetch_rows(source_conn, legacy_schema, "entitlements", order_by="starts_at")
            mapped = []
            for row in source_rows:
                entitlement_id = text_or_none(row.get("id"))
                subject_type = text_or_none(row.get("subject_type"))
                subject_id = text_or_none(row.get("subject_id"))
                if not entitlement_id or not subject_type or not subject_id:
                    warnings.append("entitlements: bỏ qua bản ghi thiếu id/subject")
                    continue
                starts_at = parse_dt(row.get("starts_at")) or now_naive()
                expires_at = parse_dt(row.get("expires_at")) or starts_at
                features = parse_json(row.get("features"), [])
                if not isinstance(features, list):
                    features = [str(features)] if features else []
                mapped.append(
                    {
                        "id": entitlement_id,
                        "subject_type": subject_type,
                        "subject_id": subject_id,
                        "plan": text_or_none(row.get("plan")) or "custom",
                        "features": features,
                        "starts_at": starts_at,
                        "expires_at": expires_at,
                        "source": text_or_none(row.get("source")) or "super_admin",
                        "granted_by": text_or_none(row.get("granted_by")),
                    }
                )
            upsert_rows(cur, "core", "entitlements", mapped, ["id"])
            report["imported"]["core.entitlements"] = len(mapped)

        # ------------------------------------------------------------------
        # settings (không in giá trị, giữ nguyên biến mật đã mã hóa)
        # ------------------------------------------------------------------
        if selected("settings") and "settings" in source_tables:
            source_rows = fetch_rows(source_conn, legacy_schema, "settings")
            mapped = []
            for row in source_rows:
                key = text_or_none(row.get("key"))
                if not key:
                    continue
                data = parse_json(row.get("data"), {})
                if not isinstance(data, dict):
                    data = {}
                mapped.append(
                    {
                        "key": key,
                        "data": data,
                        "updated_at": parse_dt(row.get("updated_at")) or now_naive(),
                    }
                )
            upsert_rows(cur, "core", "settings", mapped, ["key"])
            report["imported"]["core.settings"] = len(mapped)

        # ------------------------------------------------------------------
        # properties
        # ------------------------------------------------------------------
        imported_property_ids: set[str] = set()
        if selected("properties") and "cms_records" in source_tables:
            source_rows = fetch_rows(
                source_conn,
                legacy_schema,
                "cms_records",
                where="collection = %s",
                params=("properties",),
                order_by="created_at, id",
            )
            source_ids = {
                str(row.get("id") or (parse_json(row.get("data"), {}) or {}).get("id") or "").strip()
                for row in source_rows
            }
            source_ids.discard("")
            taken_slugs: set[str] = set()
            for existing in cur.execute("SELECT id, slug FROM bds.properties").fetchall():
                if str(existing["id"]) not in source_ids and existing["slug"]:
                    taken_slugs.add(str(existing["slug"]).strip().lower())
            plan = build_property_slug_plan(source_rows, taken_slugs)
            report["duplicates"]["property_slugs"] = plan["duplicates"]
            report["redirects"] = plan["redirects"]

            mapped_props: list[dict] = []
            image_rows: list[dict] = []
            price_rows: list[dict] = []
            status_rows: list[dict] = []
            for row in source_rows:
                data = parse_json(row.get("data"), {}) or {}
                if not isinstance(data, dict):
                    data = {}
                prop_id = str(row.get("id") or data.get("id") or "").strip()
                if not prop_id:
                    warnings.append("properties: bỏ qua bản ghi thiếu id")
                    continue
                slug = plan["slugs"].get(prop_id)
                if not slug:
                    warnings.append(f"properties: bỏ qua {prop_id} không tạo được slug")
                    continue
                prop = map_property_row(row, slug)
                mapped_props.append(prop)
                imported_property_ids.add(prop_id)
                _, urls = extract_property_images(data)
                image_rows.extend(property_image_rows(prop, urls))
                prices, statuses = map_property_histories(row, prop)
                price_rows.extend(prices)
                status_rows.extend(statuses)
                unknown_counts = report["unmapped_legacy_fields"]["properties"]
                for key in data.keys():
                    if key not in PROPERTY_MAPPED_KEYS and key not in PROPERTY_META_KEYS:
                        unknown_counts[key] = unknown_counts.get(key, 0) + 1

            upsert_rows(cur, "bds", "properties", mapped_props, ["id"])
            prop_ids = list(imported_property_ids)
            delete_by_values(cur, "bds", "property_images", "property_id", prop_ids)
            delete_by_values(cur, "bds", "property_price_history", "property_id", prop_ids)
            delete_by_values(cur, "bds", "property_status_history", "property_id", prop_ids)
            upsert_rows(cur, "bds", "property_images", image_rows, ["id"])
            upsert_rows(cur, "bds", "property_price_history", price_rows, ["id"])
            upsert_rows(cur, "bds", "property_status_history", status_rows, ["id"])

            redirects_by_path: dict[str, dict] = {}
            for index, item in enumerate(plan["redirects"]):
                from_path = item["from_path"]
                redirects_by_path[from_path] = {
                    "id": deterministic_id("redir", from_path),
                    "from_path": from_path,
                    "to_path": item["to_path"],
                    "status_code": 301,
                    "reason": item["reason"],
                    "created_at": now_naive(),
                }
            upsert_rows(
                cur,
                "bds",
                "redirects",
                list(redirects_by_path.values()),
                ["from_path"],
                update_cols=["to_path", "status_code", "reason"],
            )
            report["imported"]["bds.properties"] = len(mapped_props)
            report["imported"]["bds.property_images"] = len(image_rows)
            report["imported"]["bds.property_price_history"] = len(price_rows)
            report["imported"]["bds.property_status_history"] = len(status_rows)
            report["imported"]["bds.redirects"] = len(redirects_by_path)

        # ------------------------------------------------------------------
        # customers
        # ------------------------------------------------------------------
        imported_customer_ids: set[str] = set()
        if selected("customers") and "cms_records" in source_tables:
            source_rows = fetch_rows(
                source_conn,
                legacy_schema,
                "cms_records",
                where="collection = %s",
                params=("customers",),
                order_by="created_at, id",
            )
            mapped = []
            phone_groups: dict[str, list[str]] = {}
            for row in source_rows:
                data = parse_json(row.get("data"), {}) or {}
                if not isinstance(data, dict):
                    data = {}
                mapped_row = map_customer_row(row)
                if not mapped_row["id"]:
                    warnings.append("customers: bỏ qua bản ghi thiếu id")
                    continue
                mapped.append(mapped_row)
                imported_customer_ids.add(mapped_row["id"])
                if mapped_row["phone_normalized"]:
                    phone_groups.setdefault(mapped_row["phone_normalized"], []).append(mapped_row["id"])
                unknown_counts = report["unmapped_legacy_fields"]["customers"]
                for key in data.keys():
                    if key not in CUSTOMER_KNOWN_KEYS:
                        unknown_counts[key] = unknown_counts.get(key, 0) + 1
            upsert_rows(cur, "bds", "crm_customers", mapped, ["id"])
            report["duplicates"]["customer_phones"] = {
                f"***{phone[-4:]}": ids
                for phone, ids in phone_groups.items()
                if len(ids) > 1
            }
            report["imported"]["bds.crm_customers"] = len(mapped)
            report["customers_pending_supplement"] = sum(
                1 for row in mapped if row["status"] == "pending_supplement"
            )

        # ------------------------------------------------------------------
        # leads
        # ------------------------------------------------------------------
        imported_lead_ids: set[str] = set()
        if selected("leads") and "leads" in source_tables:
            source_rows = fetch_rows(source_conn, legacy_schema, "leads", order_by="created_at")
            mapped = []
            for row in source_rows:
                mapped_row = map_lead_row(row)
                if not mapped_row["id"]:
                    warnings.append("leads: bỏ qua bản ghi thiếu id")
                    continue
                mapped.append(mapped_row)
                imported_lead_ids.add(mapped_row["id"])
            upsert_rows(cur, "bds", "leads", mapped, ["id"])
            report["imported"]["bds.leads"] = len(mapped)

            target_lead_ids = {
                str(row["id"])
                for row in cur.execute("SELECT id FROM bds.leads").fetchall()
            }
            if "lead_events" in source_tables:
                event_rows = fetch_rows(source_conn, legacy_schema, "lead_events", order_by="created_at")
                mapped_events = []
                orphan_events = 0
                for row in event_rows:
                    mapped_event, orphan = map_lead_event_row(row, target_lead_ids)
                    if not mapped_event:
                        continue
                    if orphan:
                        orphan_events += 1
                    mapped_events.append(mapped_event)
                upsert_rows(cur, "bds", "lead_events", mapped_events, ["id"])
                report["imported"]["bds.lead_events"] = len(mapped_events)
                if orphan_events:
                    warnings.append(
                        f"lead_events: {orphan_events} sự kiện trỏ tới lead không tồn tại, đã giữ với lead_id NULL"
                    )
            if "lead_tags" in source_tables:
                tag_rows = fetch_rows(source_conn, legacy_schema, "lead_tags", order_by="created_at")
                mapped_tags = []
                skipped_tags = 0
                for row in tag_rows:
                    mapped_tag = map_lead_tag_row(row)
                    if not mapped_tag or mapped_tag["lead_id"] not in target_lead_ids:
                        skipped_tags += 1
                        continue
                    mapped_tags.append(mapped_tag)
                upsert_rows(
                    cur,
                    "bds",
                    "lead_tags",
                    mapped_tags,
                    ["lead_id", "tag"],
                    update_cols=[],
                )
                report["imported"]["bds.lead_tags"] = len(mapped_tags)
                if skipped_tags:
                    warnings.append(f"lead_tags: bỏ qua {skipped_tags} tag mồ côi/không hợp lệ")

        # ------------------------------------------------------------------
        # viewings
        # ------------------------------------------------------------------
        if selected("viewings") and "viewing_appointments" in source_tables:
            customer_by_phone: dict[str, str] = {}
            for row in cur.execute(
                "SELECT id, phone_normalized FROM bds.crm_customers WHERE phone_normalized IS NOT NULL"
            ).fetchall():
                customer_by_phone.setdefault(str(row["phone_normalized"]), str(row["id"]))
            lead_by_phone: dict[str, str] = {}
            for row in cur.execute("SELECT id, phone FROM bds.leads WHERE phone IS NOT NULL").fetchall():
                norm = normalize_phone(row["phone"])
                if norm:
                    lead_by_phone.setdefault(norm, str(row["id"]))
            source_rows = fetch_rows(source_conn, legacy_schema, "viewing_appointments")
            status_map = {
                "pending": "scheduled",
                "confirmed": "scheduled",
                "scheduled": "scheduled",
                "completed": "done",
                "done": "done",
                "cancelled": "cancelled",
                "canceled": "cancelled",
                "no_show": "no_show",
            }
            mapped = []
            unmatched_viewings = 0
            for row in source_rows:
                viewing_id = str(row.get("id") or "").strip()
                scheduled_at = parse_dt(row.get("appointment_time"))
                if not viewing_id or not scheduled_at:
                    warnings.append("viewings: bỏ qua lịch xem thiếu id/giờ hẹn")
                    continue
                phone_norm = normalize_phone(row.get("customer_phone"))
                customer_id = customer_by_phone.get(phone_norm) if phone_norm else None
                lead_id = lead_by_phone.get(phone_norm) if phone_norm else None
                result_note = row.get("notes") or ""
                if not customer_id:
                    unmatched_viewings += 1
                    label = " | ".join(
                        part
                        for part in [
                            text_or_none(row.get("customer_name")),
                            text_or_none(row.get("customer_phone")),
                        ]
                        if part
                    )
                    if label:
                        result_note = f"[Khách: {label}]\n{result_note}".strip()
                created_at = parse_dt(row.get("created_at")) or now_naive()
                raw_status = str(row.get("status") or "").strip().lower()
                mapped.append(
                    {
                        "id": viewing_id,
                        "customer_id": customer_id,
                        "lead_id": lead_id,
                        "property_id": text_or_none(row.get("property_id")),
                        "sale_id": text_or_none(row.get("assigned_staff_id")),
                        "scheduled_at": scheduled_at,
                        "status": status_map.get(raw_status, "scheduled"),
                        "result_note": result_note or None,
                        "created_by": text_or_none(row.get("assigned_staff_id")),
                        "created_at": created_at,
                        "updated_at": parse_dt(row.get("updated_at")) or created_at,
                    }
                )
            upsert_rows(cur, "bds", "viewings", mapped, ["id"])
            report["imported"]["bds.viewings"] = len(mapped)
            if unmatched_viewings:
                warnings.append(
                    f"viewings: {unmatched_viewings} lịch xem chưa khớp khách CRM (giữ tên/SĐT trong ghi chú)"
                )

        # ------------------------------------------------------------------
        # blog / SEO articles
        # ------------------------------------------------------------------
        if selected("blog") and "blog_posts" in source_tables:
            author_names: dict[str, str] = {}
            if "authors" in source_tables:
                for row in fetch_rows(source_conn, legacy_schema, "authors"):
                    if row.get("id"):
                        author_names[str(row["id"])] = str(row.get("name") or "")

            if "categories" in source_tables:
                source_rows = fetch_rows(source_conn, legacy_schema, "categories", order_by="sort_order")
                mapped = []
                for row in source_rows:
                    category_id = text_or_none(row.get("id"))
                    name = text_or_none(row.get("name"))
                    slug = text_or_none(row.get("slug"))
                    if not category_id or not name or not slug:
                        continue
                    created_at = parse_dt(row.get("created_at")) or now_naive()
                    mapped.append(
                        {
                            "id": category_id,
                            "site_key": "bds",
                            "name": name,
                            "slug": slug,
                            "description": row.get("description"),
                            "hub_path": row.get("hub_path") or "",
                            "legacy_hub_path": text_or_none(row.get("legacy_hub_path")),
                            "sort_order": parse_int(row.get("sort_order"), 0) or 0,
                            "is_active": parse_bool(row.get("is_active"), True),
                            "created_at": created_at,
                            "updated_at": parse_dt(row.get("updated_at")) or created_at,
                        }
                    )
                upsert_rows(cur, "bds", "article_categories", mapped, ["id"])
                report["imported"]["bds.article_categories"] = len(mapped)

            if "tags" in source_tables:
                source_rows = fetch_rows(source_conn, legacy_schema, "tags")
                mapped = []
                for row in source_rows:
                    tag_id = text_or_none(row.get("id"))
                    name = text_or_none(row.get("name"))
                    slug = text_or_none(row.get("slug"))
                    if not tag_id or not name or not slug:
                        continue
                    mapped.append(
                        {
                            "id": tag_id,
                            "name": name,
                            "slug": slug,
                            "created_at": parse_dt(row.get("created_at")) or now_naive(),
                        }
                    )
                upsert_rows(cur, "bds", "article_tags", mapped, ["id"])
                report["imported"]["bds.article_tags"] = len(mapped)

            source_rows = fetch_rows(source_conn, legacy_schema, "blog_posts", order_by="created_at")
            mapped_articles = []
            article_ids: set[str] = set()
            for row in source_rows:
                author_id = text_or_none(row.get("author_id"))
                article = map_article_row(row, author_names.get(author_id) if author_id else None)
                if not article:
                    warnings.append("blog_posts: bỏ qua bài viết thiếu id/title/slug")
                    continue
                if article["author_name"] is None and author_id:
                    article["author_name"] = author_id
                mapped_articles.append(article)
                article_ids.add(article["id"])
            upsert_rows(cur, "bds", "articles", mapped_articles, ["id"])
            report["imported"]["bds.articles"] = len(mapped_articles)

            article_id_list = list(article_ids)
            if "blog_post_tags" in source_tables:
                source_rows = fetch_rows(source_conn, legacy_schema, "blog_post_tags")
                mapped = []
                skipped = 0
                for row in source_rows:
                    post_id = text_or_none(row.get("post_id"))
                    tag_id = text_or_none(row.get("tag_id"))
                    if not post_id or not tag_id or post_id not in article_ids:
                        skipped += 1
                        continue
                    mapped.append({"article_id": post_id, "tag_id": tag_id})
                delete_by_values(cur, "bds", "article_tag_links", "article_id", article_id_list)
                upsert_rows(
                    cur,
                    "bds",
                    "article_tag_links",
                    mapped,
                    ["article_id", "tag_id"],
                    update_cols=[],
                )
                report["imported"]["bds.article_tag_links"] = len(mapped)
                if skipped:
                    warnings.append(f"article_tag_links: bỏ qua {skipped} liên kết mồ côi")

            def import_article_children(
                source_table: str,
                target_table: str,
                mapper,
            ) -> None:
                if source_table not in source_tables:
                    return
                source_children = fetch_rows(source_conn, legacy_schema, source_table)
                mapped_children = []
                skipped = 0
                for row in source_children:
                    parent_id = text_or_none(row.get("post_id") or row.get("article_id"))
                    if not parent_id or parent_id not in article_ids:
                        skipped += 1
                        continue
                    child = mapper(row, parent_id)
                    if child:
                        mapped_children.append(child)
                delete_by_values(cur, "bds", target_table, "article_id", article_id_list)
                upsert_rows(cur, "bds", target_table, mapped_children, ["id"])
                report["imported"][f"bds.{target_table}"] = len(mapped_children)
                if skipped:
                    warnings.append(f"{target_table}: bỏ qua {skipped} bản ghi mồ côi/không hợp lệ")

            import_article_children(
                "blog_post_faqs",
                "article_faqs",
                lambda row, parent_id: {
                    "id": text_or_none(row.get("id")) or deterministic_id("afaq", parent_id, row.get("sort_order"), row.get("question")),
                    "article_id": parent_id,
                    "question": str(row.get("question") or ""),
                    "answer": str(row.get("answer") or ""),
                    "sort_order": parse_int(row.get("sort_order"), 0) or 0,
                }
                if row.get("question") is not None
                else None,
            )
            import_article_children(
                "blog_post_internal_links",
                "article_internal_links",
                lambda row, parent_id: {
                    "id": text_or_none(row.get("id")) or deterministic_id("alink", parent_id, row.get("href"), row.get("sort_order")),
                    "article_id": parent_id,
                    "label": str(row.get("label") or ""),
                    "href": str(row.get("href") or ""),
                    "sort_order": parse_int(row.get("sort_order"), 0) or 0,
                    "is_auto": parse_bool(row.get("is_auto"), False),
                }
                if row.get("href") is not None
                else None,
            )
            import_article_children(
                "blog_post_revisions",
                "article_revisions",
                lambda row, parent_id: {
                    "id": text_or_none(row.get("id")) or deterministic_id("arev", parent_id, row.get("created_at")),
                    "article_id": parent_id,
                    "snapshot": parse_json(row.get("snapshot"), {}) or {},
                    "note": row.get("note"),
                    "created_by": text_or_none(row.get("created_by")),
                    "created_at": parse_dt(row.get("created_at")) or now_naive(),
                },
            )
            import_article_children(
                "blog_post_seo_audits",
                "article_seo_audits",
                lambda row, parent_id: {
                    "id": text_or_none(row.get("id")) or deterministic_id("aseo", parent_id, row.get("created_at")),
                    "article_id": parent_id,
                    "passed": parse_bool(row.get("passed"), False),
                    "score": parse_int(row.get("score"), 0) or 0,
                    "results": parse_json(row.get("results"), []) if parse_json(row.get("results"), []) is not None else [],
                    "warnings": parse_json(row.get("warnings"), row.get("warnings")),
                    "errors": parse_json(row.get("errors"), row.get("errors")),
                    "created_at": parse_dt(row.get("created_at")) or now_naive(),
                },
            )

        # ------------------------------------------------------------------
        # shortlinks
        # ------------------------------------------------------------------
        if selected("shortlinks") and "short_links" in source_tables:
            source_rows = fetch_rows(source_conn, legacy_schema, "short_links", order_by="created_at")
            mapped = []
            link_ids: set[str] = set()
            for row in source_rows:
                link_id = text_or_none(row.get("id"))
                slug = text_or_none(row.get("slug"))
                target_url = text_or_none(row.get("target_url"))
                if not link_id or not slug or not target_url:
                    warnings.append("short_links: bỏ qua bản ghi thiếu id/slug/target")
                    continue
                created_at = parse_dt(row.get("created_at")) or now_naive()
                mapped.append(
                    {
                        "id": link_id,
                        "slug": slug,
                        "target_url": target_url,
                        "title": row.get("title"),
                        "description": row.get("description"),
                        "entity_type": text_or_none(row.get("entity_type")),
                        "entity_id": text_or_none(row.get("entity_id")),
                        "campaign": text_or_none(row.get("campaign")),
                        "utm_source": text_or_none(row.get("utm_source")),
                        "utm_medium": text_or_none(row.get("utm_medium")),
                        "utm_campaign": text_or_none(row.get("utm_campaign")),
                        "is_active": parse_bool(row.get("is_active"), True),
                        "expires_at": parse_dt(row.get("expires_at")),
                        "created_by": text_or_none(row.get("created_by")),
                        "created_at": created_at,
                        "updated_at": parse_dt(row.get("updated_at")) or created_at,
                    }
                )
                link_ids.add(link_id)
            upsert_rows(cur, "core", "short_links", mapped, ["id"])
            report["imported"]["core.short_links"] = len(mapped)

            if "short_link_clicks" in source_tables:
                target_link_ids = {
                    str(row["id"])
                    for row in cur.execute("SELECT id FROM core.short_links").fetchall()
                }
                source_clicks = fetch_rows(source_conn, legacy_schema, "short_link_clicks", order_by="clicked_at")
                mapped_clicks = []
                skipped_clicks = 0
                for row in source_clicks:
                    click_id = text_or_none(row.get("id"))
                    short_link_id = text_or_none(row.get("short_link_id"))
                    if not click_id or not short_link_id or short_link_id not in target_link_ids:
                        skipped_clicks += 1
                        continue
                    mapped_clicks.append(
                        {
                            "id": click_id,
                            "short_link_id": short_link_id,
                            "ip_hash": text_or_none(row.get("ip_hash")),
                            "user_agent": row.get("user_agent"),
                            "device": text_or_none(row.get("device")),
                            "browser": text_or_none(row.get("browser")),
                            "os": text_or_none(row.get("os")),
                            "referer": row.get("referer"),
                            "utm_source": text_or_none(row.get("utm_source")),
                            "utm_medium": text_or_none(row.get("utm_medium")),
                            "utm_campaign": text_or_none(row.get("utm_campaign")),
                            "clicked_at": parse_dt(row.get("clicked_at")) or now_naive(),
                        }
                    )
                upsert_rows(cur, "core", "short_link_clicks", mapped_clicks, ["id"])
                report["imported"]["core.short_link_clicks"] = len(mapped_clicks)
                if skipped_clicks:
                    warnings.append(f"short_link_clicks: bỏ qua {skipped_clicks} click mồ côi")

        report["skipped_legacy_tables"] = sorted(
            table for table in source_tables if table not in MAPPED_SOURCE_TABLES
        )
        report["target_counts_staged"] = count_target(cur)

        if dry_run:
            target_conn.rollback()
            report["rolled_back"] = True
            report["target_counts_after"] = count_target(target_conn.cursor())
        else:
            target_conn.commit()
            report["rolled_back"] = False
            report["target_counts_after"] = report["target_counts_staged"]
        return report
    except Exception:
        try:
            target_conn.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            cur.close()
        except Exception:
            pass
        if not same_database:
            try:
                source_conn.close()
            except Exception:
                pass
        try:
            target_conn.close()
        except Exception:
            pass


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import dữ liệu legacy public.* sang schema mới core/bds."
    )
    default_target = os.environ.get("DATABASE_URL") or ""
    default_source = os.environ.get("LEGACY_DATABASE_URL") or default_target
    parser.add_argument("--source-url", default=default_source, help="URL PostgreSQL chứa dữ liệu legacy")
    parser.add_argument("--target-url", default=default_target, help="URL PostgreSQL đích (schema mới)")
    parser.add_argument("--legacy-schema", default="public", help="Schema legacy (mặc định public)")
    parser.add_argument("--dry-run", action="store_true", help="Chạy thử rồi rollback toàn bộ")
    parser.add_argument(
        "--only",
        default="",
        help="Chỉ import một số nhóm: " + ", ".join(GROUP_ORDER),
    )
    parser.add_argument("--report", default="", help="Ghi báo cáo JSON ra file")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    target_url = args.target_url
    source_url = args.source_url
    if not target_url or not source_url:
        try:
            from app.config import get_settings

            settings = get_settings()
            target_url = target_url or settings.database_url
            source_url = source_url or target_url
        except Exception:
            pass
    only = {part.strip() for part in str(args.only or "").split(",") if part.strip()}
    try:
        report = run_import(
            source_url,
            target_url,
            legacy_schema=args.legacy_schema,
            dry_run=args.dry_run,
            only=only or None,
        )
        write_report(args.report or None, report)
    except Exception as exc:  # noqa: BLE001
        message = re.sub(r"postgresql://\S+", "postgresql://***", str(exc))
        print(json.dumps({"status": "error", "message": message}, ensure_ascii=False))
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
