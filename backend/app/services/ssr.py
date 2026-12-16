from __future__ import annotations

import html as html_lib
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, unquote

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..models import (
    Article,
    ArticleCategory,
    ArticleFaq,
    ArticleTag,
    ArticleTagLink,
    Property,
    PropertyImage,
    User,
)
from .auth_service import public_slug_for
from .common import slugify_agent_profile, slugify_value
from .pillars import (
    DEFAULT_SEO_KEYWORDS,
    ROAD_PREFIX,
    PILLAR_PAGES,
    collect_site_seo_keywords,
    derive_road_clusters,
    evaluate_pillar_indexability,
    get_pillar_page,
    get_road_cluster,
    is_pillar_listing_path,
    is_pillar_seo_path,
    normalize_path,
    road_cluster_to_def,
)
from .properties import RESERVED_SLUGS, is_public_property, sale_status_for
from .site_config import get_site_branding, hotline_tel, zalo_url

_BRANDING = get_site_branding()
_BRAND_NAME = _BRANDING["site_name"]
_HOTLINE = _BRANDING["hotline"]

SITE = {
    "name": _BRAND_NAME,
    "brand": _BRANDING["brand"],
    "url": _BRANDING["site_url"],
    "locale": "vi_VN",
    "defaultTitle": f"{_BRAND_NAME} | BĐS Đà Nẵng - Nhà Phố, Đất Nền Nam Hòa Xuân, Căn Hộ & Cho Thuê",
    "defaultDescription": (
        f"{_BRAND_NAME} — Vững tâm an cư, kiến tạo tương lai. Chuyên mua bán nhà phố, đất nền "
        "Nam Hòa Xuân, bán và cho thuê căn hộ tại Đà Nẵng. Thông tin minh bạch, pháp lý chuẩn "
        "và giỏ hàng cập nhật liên tục."
    ),
    "schemaName": f"{_BRAND_NAME} — Bất Động Sản Đà Nẵng",
    "ogImage": "/logo_hl.png",
    "logo": "/logo_hl.png",
    "priceRange": "$$$",
    "defaultKeywords": [
        "nhà phố đà nẵng",
        "đất nền nam hòa xuân",
        "bán nhà phố đà nẵng",
        "bán đất nam hòa xuân",
        "bán căn hộ đà nẵng",
        "cho thuê căn hộ đà nẵng",
        "căn hộ dịch vụ đà nẵng",
        "bđs đà nẵng uy tín",
        "bđs sun group đà nẵng",
    ],
    "areaServed": ["Đà Nẵng", "Ngũ Hành Sơn", "Cẩm Lệ", "Hải Châu", "Sơn Trà", "Hòa Vang"],
}

CONTACT = {
    "companyName": _BRAND_NAME,
    "phoneDisplay": _HOTLINE,
    "phoneTel": hotline_tel(_HOTLINE),
    "email": "linhnguyendn2305@gmail.com",
    "facebook": "https://www.facebook.com/estoria.dn",
    "zalo": zalo_url(),
}

CONTACT_PAGE = {
    "companyName": "Hằng Lê BĐS Đà Nẵng",
    "phoneDisplay": _HOTLINE,
    "phoneTel": hotline_tel(_HOTLINE),
    "email": "hanglethi0211@gmail.com",
    "facebook": "https://www.facebook.com/nhaphohoaxuan.chothuecanho",
    "zalo": zalo_url(),
}

AUTHOR = {
    "name": "Linh Nguyễn",
    "title": f"Tư vấn BĐS Đà Nẵng — {_BRAND_NAME}",
    "expertise": [
        "Nhà phố & Đất nền Nam Hòa Xuân",
        "Bán & Cho thuê Căn hộ Đà Nẵng",
        "Đất nền Nam Đà Nẵng",
        "Giỏ hàng tiềm năng Sun Group",
        "Thẩm định pháp lý & Định giá tài sản",
    ],
    "bio": (
        f"Tư vấn bất động sản {_BRAND_NAME} tại Đà Nẵng: chuyên sâu nhà phố, đất nền Nam Hòa Xuân, "
        "căn hộ cho thuê và giỏ hàng tiềm năng Sun Group."
    ),
    "url": f"{SITE['url']}/tac-gia/nguyen-phan-hoang-linh",
}

PRIMARY_CTA = "Nhận danh sách cơ hội đầu tư Đà Nẵng"

PRIMARY_NAV = [
    ("/bat-dong-san", "Nhà đất lẻ"),
    ("/nam-hoa-xuan", "Nam Hòa Xuân"),
    ("/du-an", "Dự án"),
    ("/tien-ich", "Tiện ích"),
    ("/tin-tuc", "Tin tức"),
    ("/lien-he", "Liên hệ"),
]

DEFAULT_ROBOTS = "index, follow, max-image-preview:large"
PRIVATE_NOINDEX_ROBOTS = "noindex, nofollow"

PRIVATE_APP_PREFIXES = ("/admin", "/my", "/dashboard", "/dang-nhap", "/dang-ky", "/login", "/register")
LOGIN_PATHS = {"/admin/login", "/dang-nhap", "/dang-ky", "/login", "/register"}

LISTING_FILTER_KEYS = {
    "q", "type", "ht", "transaction", "price", "gia", "area", "dt",
    "project", "district", "location", "zone", "kv", "page",
}
LISTING_HUB_PATHS = {
    "/can-ho-cao-cap-da-nang",
    "/dat-nen-nam-hoa-xuan-da-nang",
    "/shophouse-khoi-de-da-nang",
    "/bat-dong-san-dau-tu-da-nang",
    "/bat-dong-san-nam-da-nang",
    "/du-an",
}
PILLAR_ROOTS = {
    "nam-hoa-xuan", "hoa-xuan", "ngu-hanh-son", "fpt-city-va-lang-dai-hoc",
    "can-ho-hoa-xuan", "cho-thue", "khu-vuc", "kien-thuc", "tien-ich",
}
LISTING_FACET_SLUGS = {
    "can-ho", "dat-nen", "nha-pho", "shophouse", "nam-da-nang", "fpt-city",
    "mai-dang-chon", "sun-symphony", "sun-cosmo", "sun-ponte", "hoa-xuan",
    "cho-thue", "can-ho-sun-group-da-nang", "shophouse-sun-group-da-nang",
    "bds-dau-tu", "bds-gia-dau-tu", "bang-gia-sun-group",
}

_REGISTRY_PATH = Path(__file__).with_name("seo_registry.json")
_REGISTRY_LIST: list[dict] = json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
SEO_REGISTRY: dict[str, dict] = {
    normalize_path(item["slug"]): item for item in _REGISTRY_LIST
}

_FALLBACK_TEMPLATE = (
    '<!doctype html><html lang="vi"><head><meta charset="UTF-8" />'
    '<meta name="viewport" content="width=device-width, initial-scale=1.0" />'
    "</head><body><div id=\"root\"></div></body></html>"
)
_TEMPLATE_CACHE: str | None = None


def get_index_template() -> str:
    global _TEMPLATE_CACHE
    if _TEMPLATE_CACHE is not None:
        return _TEMPLATE_CACHE
    template_path = Path(__file__).resolve().parents[3] / "dist" / "index.html"
    if template_path.is_file():
        _TEMPLATE_CACHE = template_path.read_text(encoding="utf-8")
    else:
        _TEMPLATE_CACHE = _FALLBACK_TEMPLATE
    return _TEMPLATE_CACHE


def get_registry_entry(pathname: str) -> dict | None:
    return SEO_REGISTRY.get(normalize_path(pathname))


def get_registry_entries() -> list[dict]:
    return list(SEO_REGISTRY.values())


def escape_html(value) -> str:
    return (
        str(value if value is not None else "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


_TAG_RE = re.compile(r"<[^>]+>")


def strip_tags(value) -> str:
    return html_lib.unescape(_TAG_RE.sub(" ", str(value or ""))).strip()


def strip_markdown(value) -> str:
    text = str(value or "")
    text = re.sub(r"```[\s\S]*?```", " ", text)
    text = re.sub(r"^\s{0,3}#{1,6}\s+", "", text, flags=re.M)
    text = re.sub(r"\*\*|__", "", text)
    text = re.sub(r"^\s*[-*+]\s+", "", text, flags=re.M)
    text = text.replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def to_plain_text(value) -> str:
    return re.sub(r"\s+", " ", strip_tags(value)).strip()


def normalize_origin(origin: str) -> str:
    return str(origin or SITE["url"]).rstrip("/")


def absolute_url(path: str, origin: str) -> str:
    if not path:
        return normalize_origin(origin)
    if re.match(r"^https?://", path, re.I):
        return path
    base = normalize_origin(origin)
    return f"{base}{path}" if path.startswith("/") else f"{base}/{path}"


def canonical_path(path: str) -> str:
    clean = normalize_path(path)
    return "/" if clean == "/" else clean


def resolve_robots(noindex: bool = False, follow: bool = True) -> str:
    if noindex:
        return "noindex, follow" if follow else "noindex, nofollow"
    return DEFAULT_ROBOTS


def _num(value) -> str:
    if value is None:
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:.4f}".rstrip("0").rstrip(".")


def _display_title(title: str) -> str:
    raw = str(title or "").strip()
    if not raw:
        return ""
    cleaned = re.sub(
        r"(?:^|[\s\-–—|,])(?:giá\s*)?(?:chỉ\s*)?(?:từ\s*|nhỉnh\s*|còn\s*)?\d[\d.,x]*\s*tỷ(?:\s*!+)?",
        " ",
        raw,
        flags=re.I,
    )
    cleaned = re.sub(r"(?:\s*[-–—|]\s*)?:\s*\d+\s*(?=[-–—|,]|$)", " ", cleaned)
    cleaned = re.sub(r"\s*[-–—|,]\s*(?=[-–—|,]|$)", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–—|,:")
    return cleaned or raw


def _property_image_urls(db: Session, prop: Property) -> list[str]:
    rows = (
        db.query(PropertyImage)
        .filter(PropertyImage.property_id == prop.id)
        .order_by(PropertyImage.sort_order.asc(), PropertyImage.created_at.asc())
        .all()
    )
    urls = [row.url for row in rows if row.url]
    if not urls and prop.cover_image:
        urls = [prop.cover_image]
    return urls


def _property_image_url(db: Session, prop: Property, origin: str, index: int = 0) -> str:
    urls = _property_image_urls(db, prop)
    if not urls:
        return f"{origin}{SITE['ogImage']}"
    raw = urls[index] if index < len(urls) else urls[0]
    if raw.startswith("data:image/"):
        return f"{origin}/property-images/{quote(str(prop.id), safe='')}/{index}.jpg"
    if re.match(r"^https?://", raw, re.I):
        return raw
    if raw.startswith("/"):
        return f"{origin}{raw}"
    return raw


def _property_dedupe(prop: Property) -> dict:
    metadata = prop.meta if isinstance(prop.meta, dict) else {}
    dedupe = metadata.get("dedupe") if isinstance(metadata.get("dedupe"), dict) else {}
    return dedupe


def _property_keyword_list(prop: Property) -> list[str]:
    collected: list[str] = list(DEFAULT_SEO_KEYWORDS)
    content = "\n".join(
        str(part)
        for part in (
            prop.rich_description,
            prop.description,
            *(prop.selling_points if isinstance(prop.selling_points, list) else []),
        )
        if part
    )
    tags = re.findall(r"#([^\s#.,;:!?()[\]{}`]+)", content)
    if tags:
        for tag in tags:
            cleaned = tag.strip().replace("`", "")
            if cleaned and cleaned not in collected:
                collected.append(cleaned)
        return collected
    metadata = prop.meta if isinstance(prop.meta, dict) else {}
    ai_posts = metadata.get("ai_posts") if isinstance(metadata.get("ai_posts"), dict) else {}
    seo = ai_posts.get("seo") if isinstance(ai_posts.get("seo"), dict) else {}
    for tag in seo.get("hashtags") if isinstance(seo.get("hashtags"), list) else []:
        text = str(tag).lstrip("#").strip()
        if text and text not in collected:
            collected.append(text)
    for keyword in seo.get("keywords") if isinstance(seo.get("keywords"), list) else []:
        text = str(keyword).strip()
        if text and text not in collected:
            collected.append(text)
    return collected


def _property_seo_title(prop: Property) -> str:
    metadata = prop.meta if isinstance(prop.meta, dict) else {}
    ai_posts = metadata.get("ai_posts") if isinstance(metadata.get("ai_posts"), dict) else {}
    seo = ai_posts.get("seo") if isinstance(ai_posts.get("seo"), dict) else {}
    stored = str(seo.get("title") or prop.seo_title or "").strip()
    if stored:
        title = stored
    else:
        item_title = str(prop.title or "").strip()
        if len(item_title) < 28 or not re.search(r"đà\s*nẵng|da\s*nang", item_title, re.I):
            item_title = f"{item_title} Đà Nẵng".strip()
        type_label = str(prop.property_type or "").lower()
        if "căn" in type_label or "can" in type_label:
            title = f"{item_title} | Căn Hộ Đà Nẵng Giá 2026"
        elif "shophouse" in type_label:
            title = f"{item_title} | Shophouse Đà Nẵng Kinh Doanh"
        else:
            title = f"{item_title} | BĐS Sun Group Đà Nẵng"
    if len(title) > 60:
        title = f"{title[:57].strip()}..."
    return title


def _property_seo_description(prop: Property) -> str:
    metadata = prop.meta if isinstance(prop.meta, dict) else {}
    ai_posts = metadata.get("ai_posts") if isinstance(metadata.get("ai_posts"), dict) else {}
    seo = ai_posts.get("seo") if isinstance(ai_posts.get("seo"), dict) else {}
    stored = str(seo.get("meta_description") or prop.meta_description or "").strip()
    if stored:
        return re.sub(r"\s+", " ", stored).strip()
    points = [str(point).strip() for point in (prop.selling_points or []) if point][:4]
    parts = [
        f"{prop.title} tại {prop.location}" if prop.location else str(prop.title or ""),
        f"{_num(prop.area_m2)} m2" if prop.area_m2 else "",
        f"{_num(prop.price)} tỷ" if prop.price else "",
        str(prop.legal_status or ""),
        " • ".join(points),
        str(prop.rich_description or prop.description or ""),
    ]
    cleaned = re.sub(r"\s+", " ", ". ".join(part for part in parts if part)).strip()
    if len(cleaned) > 180:
        cleaned = f"{cleaned[:177].strip()}..."
    return cleaned


def _make_seo(
    *,
    route: str,
    page_type: str,
    origin: str,
    title: str,
    description: str,
    noindex: bool = False,
    follow: bool = True,
    keywords: list[str] | None = None,
    image: str | None = None,
    og_type: str = "website",
    breadcrumbs: list[dict] | None = None,
    schema: list[str] | None = None,
    canonical: str | None = None,
    faqs: list[dict] | None = None,
) -> dict:
    origin = normalize_origin(origin)
    url = canonical or absolute_url(canonical_path(route), origin)
    image_url = image or f"{origin}{SITE['ogImage']}"
    return {
        "title": str(title or "").strip(),
        "description": re.sub(r"\s+", " ", str(description or "")).strip(),
        "canonical": url,
        "robots": resolve_robots(noindex, follow),
        "pageType": page_type,
        "keywords": keywords or [],
        "faqs": faqs or [],
        "breadcrumbs": breadcrumbs or [],
        "schema": list(schema or []),
        "openGraph": {
            "title": str(title or "").strip(),
            "description": re.sub(r"\s+", " ", str(description or "")).strip(),
            "url": url,
            "type": og_type,
            "image": image_url,
            "locale": SITE["locale"],
            "siteName": SITE["name"],
        },
        "twitter": {
            "card": "summary_large_image",
            "title": str(title or "").strip(),
            "description": re.sub(r"\s+", " ", str(description or "")).strip(),
            "image": image_url,
        },
        "ogImage": image_url,
    }


def _derive_breadcrumbs(path: str, leaf_name: str | None = None) -> list[dict]:
    if path == "/":
        return [{"name": SITE["name"], "path": "/"}]
    crumbs = [{"name": "Trang chủ", "path": "/"}]
    segments = [segment for segment in path.split("/") if segment]
    acc = ""
    for index, segment in enumerate(segments):
        acc += f"/{segment}"
        is_last = index == len(segments) - 1
        if is_last and leaf_name:
            name = leaf_name
        else:
            decoded = unquote(segment).replace("-", " ")
            name = decoded.title()
        crumbs.append({"name": name, "path": acc})
    return crumbs


def _resolve_static_seo(
    origin: str,
    path: str,
    properties: list[Property],
    *,
    noindex: bool = False,
) -> dict | None:
    entry = get_registry_entry(path)
    if not entry:
        return None
    page_type = entry.get("pageType") or "CATALOG"
    if path == "/":
        keywords = [
            *SITE["defaultKeywords"],
            *[
                keyword
                for keyword in collect_site_seo_keywords(properties)
                if keyword not in SITE["defaultKeywords"]
            ],
        ]
    elif entry.get("keywords"):
        keywords = list(entry["keywords"])
    else:
        keywords = [
            *collect_site_seo_keywords(properties),
            *[keyword for keyword in DEFAULT_SEO_KEYWORDS if keyword not in collect_site_seo_keywords(properties)],
        ]
    breadcrumbs = entry.get("breadcrumbs") or _derive_breadcrumbs(canonical_path(path))
    return _make_seo(
        route=path,
        page_type=page_type,
        origin=origin,
        title=entry.get("defaultTitle") or SITE["defaultTitle"],
        description=entry.get("defaultDescription") or SITE["defaultDescription"],
        noindex=noindex,
        keywords=keywords,
        image=f"{normalize_origin(origin)}{SITE['ogImage']}",
        og_type=entry.get("ogType") or "website",
        breadcrumbs=breadcrumbs,
        schema=entry.get("schemaType") or ["defaultPage", "BreadcrumbList"],
        faqs=entry.get("faqs") or [],
    )


def _resolve_property_seo(
    db: Session,
    prop: Property,
    origin: str,
    *,
    noindex: bool = False,
    canonical: str | None = None,
) -> dict:
    slug = str(prop.slug or "").strip()
    path = f"/{quote(slug, safe='')}" if slug else f"/{quote(str(prop.id), safe='')}"
    origin = normalize_origin(origin)
    image = _property_image_url(db, prop, origin, 0)
    keywords = _property_keyword_list(prop)
    breadcrumbs = [
        {"name": "Trang chủ", "path": "/"},
        {"name": "Bất động sản", "path": "/bat-dong-san"},
        {"name": str(prop.title or ""), "path": path},
    ]
    schema = ["defaultPage", "BreadcrumbList", "property"]
    return _make_seo(
        route=path,
        page_type="PROPERTY",
        origin=origin,
        title=_property_seo_title(prop),
        description=_property_seo_description(prop),
        noindex=noindex,
        keywords=keywords,
        image=image,
        og_type="product",
        breadcrumbs=breadcrumbs,
        schema=schema,
        canonical=canonical,
    )


def _resolve_not_found_seo(origin: str, path: str) -> dict:
    seo = _make_seo(
        route=path,
        page_type="NOT_FOUND",
        origin=origin,
        title=f"Không tìm thấy trang | {_BRAND_NAME}",
        description=f"Trang bạn yêu cầu không tồn tại hoặc đã được gỡ khỏi {_BRANDING['site_domain'] or SITE['name']}.",
        noindex=True,
        follow=False,
        breadcrumbs=[{"name": SITE["name"], "path": "/"}],
        schema=[],
    )
    return seo


def _resolve_road_seo(origin: str, cluster: dict, *, noindex: bool) -> dict:
    definition = road_cluster_to_def(cluster)
    return _make_seo(
        route=definition["path"],
        page_type="CATALOG",
        origin=origin,
        title=definition["meta_title"],
        description=definition["meta_description"],
        noindex=noindex,
        keywords=[definition["primary_keyword"], *definition["highlights"]],
        image=f"{normalize_origin(origin)}{SITE['ogImage']}",
        og_type="website",
        breadcrumbs=definition["breadcrumbs"],
        schema=["defaultPage", "BreadcrumbList", "FAQPage"],
        faqs=definition["faqs"],
    )


def _resolve_article_seo(
    db: Session,
    article: Article,
    origin: str,
) -> tuple[dict, dict]:
    origin = normalize_origin(origin)
    path = f"/tin-tuc/{quote(str(article.slug), safe='')}"
    description = article.meta_description or article.excerpt or ""
    image = article.cover_image or ""
    if image and not re.match(r"^https?://", image, re.I):
        image = f"{origin}{image}" if image.startswith("/") else f"{origin}/{image}"
    if not image:
        html_content = article.content_html or article.content or ""
        match = re.search(r'<img[^>]+src=["\']([^"\']+)["\']', html_content, re.I)
        if match and not match.group(1).startswith("data:"):
            src = match.group(1)
            image = src if re.match(r"^https?://", src, re.I) else (
                f"{origin}{src}" if src.startswith("/") else f"{origin}/{src}"
            )
    if not image:
        image = f"{origin}{SITE['ogImage']}"
    tags = (
        db.query(ArticleTag.name)
        .join(ArticleTagLink, ArticleTagLink.tag_id == ArticleTag.id)
        .filter(ArticleTagLink.article_id == article.id)
        .all()
    )
    keywords = [row[0] for row in tags if row[0]]
    category = None
    if article.category_id:
        category = db.query(ArticleCategory).filter(ArticleCategory.id == article.category_id).first()
    breadcrumbs = [
        {"name": "Trang chủ", "path": "/"},
        {"name": "Tin tức", "path": "/tin-tuc"},
    ]
    if category and category.name:
        breadcrumbs.append(
            {"name": category.name, "path": category.hub_path or f"/tin-tuc/chuyen-muc/{category.slug}"}
        )
    breadcrumbs.append({"name": article.title, "path": path})
    faqs = [
        {"question": row.question, "answer": row.answer}
        for row in (
            db.query(ArticleFaq)
            .filter(ArticleFaq.article_id == article.id)
            .order_by(ArticleFaq.sort_order.asc(), ArticleFaq.id.asc())
            .all()
        )
    ]
    seo = _make_seo(
        route=path,
        page_type="ARTICLE",
        origin=origin,
        title=article.meta_title or article.title,
        description=description,
        keywords=keywords,
        image=image,
        og_type="article",
        breadcrumbs=breadcrumbs,
        schema=["defaultPage", "BreadcrumbList", "Article"],
        faqs=faqs,
    )
    article_ctx = {
        "title": article.title,
        "description": description,
        "path": path,
        "publishedAt": _iso(article.published_at),
        "updatedAt": _iso(article.updated_at),
        "image": image,
        "faqs": faqs,
    }
    return seo, article_ctx


def _iso(value) -> str:
    if not value:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _resolve_agent_profile(db: Session, slug: str) -> dict | None:
    normalized = slugify_agent_profile(unquote(str(slug or "")))
    if not normalized:
        return None
    matched = None
    for user in db.query(User).all():
        if public_slug_for(user).lower() == normalized:
            matched = user
            break
    if not matched:
        return None
    if matched.status != "active" or matched.show_public_profile is not True:
        return None
    if matched.role in ("company", "super_admin", "owner", "admin"):
        return None
    count = sum(
        1
        for prop in db.query(Property)
        .filter(or_(Property.created_by_user_id == matched.id, Property.owner_user_id == matched.id))
        .all()
        if is_public_property(prop)
    )
    if count <= 0:
        return None
    name_lower = str(matched.name or "").lower()
    email_lower = str(matched.email or "").lower()
    if any(token in name_lower or token in email_lower for token in ("test", "demo", "placeholder")):
        return None
    return {
        "id": matched.id,
        "name": matched.name,
        "bio": matched.bio,
        "avatar_url": matched.avatar_url,
        "public_slug": public_slug_for(matched),
        "property_count": count,
    }


def _resolve_agent_seo(origin: str, profile: dict) -> dict:
    origin = normalize_origin(origin)
    path = f"/moi-gioi/{profile['public_slug']}"
    title = f"{profile['name']} | Môi giới BĐS {_BRAND_NAME}"
    description = profile.get("bio") or f"Hồ sơ môi giới bất động sản {profile['name']} tại {_BRAND_NAME}."
    avatar = profile.get("avatar_url") or f"{origin}{SITE['ogImage']}"
    if avatar.startswith("/"):
        avatar = f"{origin}{avatar}"
    return _make_seo(
        route=path,
        page_type="CATALOG",
        origin=origin,
        title=title,
        description=description,
        keywords=["môi giới bất động sản", "đà nẵng", profile["name"]],
        image=avatar,
        og_type="profile",
        breadcrumbs=[
            {"name": "Trang chủ", "path": "/"},
            {"name": "Môi giới", "path": "/moi-gioi"},
            {"name": profile["name"], "path": path},
        ],
        schema=["defaultPage", "BreadcrumbList"],
    )


def should_noindex_filtered_listing(pathname: str, query_keys) -> bool:
    path = canonical_path(pathname)
    is_catalog = path in ("/", "/bat-dong-san") or path.startswith("/bat-dong-san/")
    if not is_catalog and path in LISTING_HUB_PATHS:
        is_catalog = True
    if not is_catalog and is_pillar_listing_path(path):
        is_catalog = True
    if not is_catalog:
        return False
    return any(key in LISTING_FILTER_KEYS for key in query_keys)


def is_private_app_path(pathname: str) -> bool:
    path = canonical_path(pathname)
    return any(path == base or path.startswith(f"{base}/") for base in PRIVATE_APP_PREFIXES)


def _contact_for_canonical(canonical: str) -> dict:
    try:
        from urllib.parse import urlparse

        path = urlparse(canonical).path or "/"
    except ValueError:
        path = canonical
    return CONTACT_PAGE if canonical_path(path) == "/lien-he" else CONTACT


# --- JSON-LD builders -------------------------------------------------------


def _build_breadcrumb_schema(items: list[dict], origin: str) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": index + 1,
                "name": item["name"],
                "item": absolute_url(item["path"], origin),
            }
            for index, item in enumerate(items)
        ],
    }


def _build_organization_schema(origin: str, contact: dict) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "RealEstateAgent",
        "@id": f"{origin}/#organization",
        "name": SITE["schemaName"],
        "alternateName": [SITE["name"], SITE["brand"]],
        "url": origin,
        "logo": absolute_url(SITE["logo"], origin),
        "image": absolute_url(SITE["logo"], origin),
        "description": SITE["defaultDescription"],
        "telephone": contact["phoneTel"],
        "email": contact["email"],
        "priceRange": SITE["priceRange"],
        "address": {
            "@type": "PostalAddress",
            "addressLocality": "Đà Nẵng",
            "addressRegion": "Đà Nẵng",
            "addressCountry": "VN",
        },
        "areaServed": [{"@type": "Place", "name": name} for name in SITE["areaServed"]],
        "sameAs": [contact["facebook"], contact["zalo"]],
        "openingHoursSpecification": {
            "@type": "OpeningHoursSpecification",
            "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
            "opens": "08:00",
            "closes": "21:00",
        },
        "founder": {"@type": "Person", "name": AUTHOR["name"], "url": AUTHOR["url"]},
    }


def _build_website_schema(origin: str) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "WebSite",
        "@id": f"{origin}/#website",
        "name": SITE["name"],
        "alternateName": SITE["brand"],
        "url": origin,
        "description": SITE["defaultDescription"],
        "publisher": {"@id": f"{origin}/#organization"},
        "inLanguage": "vi-VN",
        "potentialAction": {
            "@type": "SearchAction",
            "target": f"{origin}/bat-dong-san?q={{search_term_string}}",
            "query-input": "required name=search_term_string",
        },
    }


def _build_local_business_schema(origin: str, contact: dict) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "LocalBusiness",
        "@id": f"{origin}/#localbusiness",
        "name": contact.get("companyName") or CONTACT["companyName"],
        "image": absolute_url(SITE["logo"], origin),
        "url": origin,
        "telephone": contact["phoneTel"],
        "email": contact["email"],
        "address": {
            "@type": "PostalAddress",
            "addressLocality": "Đà Nẵng",
            "addressRegion": "Đà Nẵng",
            "addressCountry": "VN",
        },
        "areaServed": [{"@type": "Place", "name": name} for name in SITE["areaServed"]],
        "sameAs": [contact["facebook"], contact["zalo"]],
        "openingHoursSpecification": {
            "@type": "OpeningHoursSpecification",
            "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
            "opens": "08:00",
            "closes": "21:00",
        },
        "priceRange": SITE["priceRange"],
    }


def _build_person_schema(origin: str) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "Person",
        "@id": AUTHOR["url"],
        "name": AUTHOR["name"],
        "jobTitle": AUTHOR["title"],
        "url": AUTHOR["url"],
        "worksFor": {"@id": f"{origin}/#organization"},
        "knowsAbout": AUTHOR["expertise"],
        "description": AUTHOR["bio"],
    }


def _build_faq_schema(faqs: list[dict]) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": faq.get("question", ""),
                "acceptedAnswer": {"@type": "Answer", "text": faq.get("answer", "")},
            }
            for faq in faqs
        ],
    }


def _build_web_application_schema(name: str, description: str, path: str, origin: str) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": name,
        "description": description,
        "url": absolute_url(path, origin),
        "applicationCategory": "FinanceApplication",
        "operatingSystem": "Web",
        "browserRequirements": "Requires JavaScript",
        "isAccessibleForFree": True,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "VND"},
        "inLanguage": "vi-VN",
    }


def _build_article_schema(title: str, description: str, path: str, origin: str, **extra) -> dict:
    url = absolute_url(path, origin)
    image = extra.get("image")
    return {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": title,
        "description": description,
        "image": absolute_url(image, origin) if image else absolute_url(SITE["ogImage"], origin),
        "datePublished": extra.get("publishedAt") or "2026-01-01",
        "dateModified": extra.get("updatedAt") or extra.get("publishedAt") or "2026-01-01",
        "author": {"@type": "Person", "name": AUTHOR["name"], "url": AUTHOR["url"]},
        "publisher": {
            "@type": "Organization",
            "name": SITE["name"],
            "logo": {"@type": "ImageObject", "url": absolute_url(SITE["logo"], origin)},
        },
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "inLanguage": "vi-VN",
    }


def _property_type_schema(prop: Property) -> str:
    prop_type = str(prop.property_type or "").lower()
    if "căn" in prop_type or "can" in prop_type:
        return "Apartment"
    if "đất" in prop_type or "dat" in prop_type:
        return "LandmarksOrHistoricalBuildings"
    return "Residence"


def _build_property_schemas(db: Session, prop: Property, origin: str) -> list[dict]:
    slug = str(prop.slug or "")
    url = absolute_url(f"/{quote(slug, safe='')}", origin)
    image_url = _property_image_url(db, prop, origin, 0)
    description = to_plain_text(prop.rich_description or prop.description or "")
    address = {
        "@type": "PostalAddress",
        "addressLocality": prop.location or "",
        "addressRegion": "Đà Nẵng",
        "addressCountry": "VN",
    }
    place = {
        "@context": "https://schema.org",
        "@type": "Place",
        "name": prop.location or "",
        "address": address,
    }
    residence = {
        "@context": "https://schema.org",
        "@type": _property_type_schema(prop),
        "name": prop.title or "",
        "description": description,
        "url": url,
        "image": [image_url] if image_url else None,
        "address": address,
        "floorSize": {"@type": "QuantitativeValue", "value": float(prop.area_m2 or 0), "unitCode": "MTK"},
        "numberOfRooms": prop.bedrooms,
    }
    price_vnd = int(round(float(prop.price or 0) * 1_000_000_000))
    product = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": prop.title or "",
        "description": description,
        "image": image_url,
        "url": url,
        "category": prop.property_type,
        "offers": {
            "@type": "Offer",
            "price": price_vnd,
            "priceCurrency": "VND",
            "availability": "https://schema.org/InStock",
            "url": url,
        },
        "additionalProperty": [
            {"@type": "PropertyValue", "name": "Vị trí", "value": prop.location or ""},
            {"@type": "PropertyValue", "name": "Diện tích", "value": f"{_num(prop.area_m2)} m²"},
            {"@type": "PropertyValue", "name": "Pháp lý", "value": prop.legal_status or ""},
        ],
    }
    items = [place, residence, product]
    if not prop.bedrooms:
        residence.pop("numberOfRooms", None)
    return items


def _build_default_page_schemas(breadcrumbs: list[dict], origin: str, contact: dict) -> list[dict]:
    schemas: list[dict] = [
        _build_organization_schema(origin, contact),
        _build_website_schema(origin),
        _build_local_business_schema(origin, contact),
    ]
    if breadcrumbs:
        schemas.append(_build_breadcrumb_schema(breadcrumbs, origin))
    return schemas


def materialize_json_ld(
    seo: dict,
    origin: str,
    *,
    db: Session | None = None,
    prop: Property | None = None,
    article_ctx: dict | None = None,
) -> list[dict]:
    origin = normalize_origin(origin)
    breadcrumbs = seo.get("breadcrumbs") or []
    contact = _contact_for_canonical(seo.get("canonical") or "/")
    out: list[dict] = []
    seen: set[str] = set()

    def push(item):
        for entry in item if isinstance(item, list) else [item]:
            key = json.dumps(entry, sort_keys=True, ensure_ascii=False)
            if key in seen:
                continue
            seen.add(key)
            out.append(entry)

    for label in seo.get("schema") or []:
        if label == "defaultPage":
            push(_build_default_page_schemas(breadcrumbs, origin, contact))
        elif label == "BreadcrumbList":
            push(_build_breadcrumb_schema(breadcrumbs, origin))
        elif label in ("RealEstateAgent", "WebSite", "LocalBusiness"):
            if "defaultPage" not in (seo.get("schema") or []):
                if label == "LocalBusiness":
                    push(_build_local_business_schema(origin, contact))
                else:
                    push(_build_default_page_schemas([], origin, contact))
        elif label == "Person":
            push(_build_person_schema(origin))
        elif label == "Article":
            if article_ctx:
                push(
                    _build_article_schema(
                        article_ctx["title"],
                        article_ctx["description"],
                        article_ctx["path"],
                        origin,
                        image=article_ctx.get("image"),
                        publishedAt=article_ctx.get("publishedAt"),
                        updatedAt=article_ctx.get("updatedAt"),
                    )
                )
            else:
                push(
                    _build_article_schema(
                        seo["title"],
                        seo["description"],
                        canonical_path(seo.get("canonical") or "/"),
                        origin,
                    )
                )
        elif label == "FAQPage":
            continue
        elif label == "WebApplication":
            push(
                _build_web_application_schema(
                    seo["title"],
                    seo["description"],
                    canonical_path(seo.get("canonical") or "/"),
                    origin,
                )
            )
        elif label in ("property", "Place", "Apartment", "Residence", "Product"):
            if prop is not None and db is not None:
                push(_build_property_schemas(db, prop, origin))
        elif label == "CollectionPage":
            continue

    page_faqs = (article_ctx or {}).get("faqs") or seo.get("faqs") or []
    if page_faqs:
        push(_build_faq_schema(page_faqs))
    return out


# --- Body builders ----------------------------------------------------------


def _featured_property_links(db: Session | None, limit: int = 6) -> list[dict]:
    if db is None:
        return []
    rows = (
        db.query(Property)
        .filter(Property.status == "available")
        .order_by(Property.is_featured.desc(), Property.updated_at.desc())
        .limit(30)
        .all()
    )
    items = []
    for prop in rows:
        if not is_public_property(prop) or not prop.slug:
            continue
        items.append(
            {
                "href": f"/{quote(str(prop.slug), safe='')}",
                "title": _display_title(prop.title),
                "price": _num(prop.price) if prop.price else "",
                "area": _num(prop.area_m2) if prop.area_m2 else "",
                "location": prop.location or "",
            }
        )
        if len(items) >= limit:
            break
    return items


def _render_featured_properties(items: list[dict]) -> str:
    if not items:
        return ""
    links = []
    for item in items:
        meta = " · ".join(part for part in (f"{item['price']} tỷ" if item["price"] else "", f"{item['area']} m²" if item["area"] else "", item["location"]) if part)
        suffix = f" — {escape_html(meta)}" if meta else ""
        links.append(
            f'<li><a href="{escape_html(item["href"])}">{escape_html(item["title"])}</a>{suffix}</li>'
        )
    return (
        '<section><h2>Bất động sản nổi bật tại Đà Nẵng</h2>'
        f'<ul>{"".join(links)}</ul></section>'
    )


def _render_internal_links(links: list[tuple[str, str]]) -> str:
    if not links:
        return ""
    items = "".join(
        f'<li><a href="{escape_html(href)}">{escape_html(label)}</a></li>'
        for href, label in links
    )
    return f"<section><h2>{escape_html(SITE['name'])}</h2><ul>{items}</ul></section>"


def _render_cta(label: str, canonical: str) -> str:
    contact = _contact_for_canonical(canonical)
    return (
        f"<section><h2>{escape_html(PRIMARY_CTA)}</h2>"
        f'<p><a href="/lien-he">{escape_html(label)}</a></p>'
        f'<p>Hotline: <a href="tel:{escape_html(contact["phoneTel"])}">{escape_html(contact["phoneDisplay"])}</a></p>'
        "</section>"
    )


def _wrap_body(inner: str) -> str:
    return f'<div id="ssr-seo" data-ssr="1">{inner}</div>'


def build_ssr_body(
    seo: dict,
    *,
    db: Session | None = None,
    prop: Property | None = None,
    featured: list[dict] | None = None,
    article_body: dict | None = None,
) -> str:
    page_type = seo.get("pageType") or "CATALOG"
    if page_type == "PROPERTY" and prop is not None:
        return _render_property_body(seo, prop, db)
    if page_type == "NOT_FOUND":
        return _render_not_found_body(seo)
    if page_type == "HOME":
        return _render_home_body(seo, featured or [])
    if page_type == "ARTICLE" and article_body:
        return _render_article_body(seo, article_body)
    return _render_generic_body(seo, featured or [])


def _render_home_body(seo: dict, featured: list[dict]) -> str:
    faqs = seo.get("faqs") or []
    faq_html = ""
    if faqs:
        faq_html = (
            "<section><h2>Câu hỏi thường gặp</h2><dl>"
            + "".join(
                f"<dt>{escape_html(faq.get('question', ''))}</dt><dd>{escape_html(faq.get('answer', ''))}</dd>"
                for faq in faqs
            )
            + "</dl></section>"
        )
    return _wrap_body(
        '<section><picture>'
        '<source type="image/avif" srcset="/hero-da-nang-900.avif 900w, /hero-da-nang-1600.avif 1600w" sizes="100vw" />'
        '<source type="image/webp" srcset="/hero-da-nang-900.webp 900w, /hero-da-nang-1600.webp 1600w" sizes="100vw" />'
        '<img src="/hero-da-nang.jpg" alt="Cảnh quan Đà Nẵng — Nam Đà Nẵng và ven biển" width="1600" height="1000" '
        'fetchpriority="high" style="width:100%;height:auto;max-height:420px;object-fit:cover" />'
        "</picture></section>"
        f"<header><p>{escape_html(SITE['name'])} · {escape_html(SITE['brand'])}</p>"
        f"<h1>{escape_html(seo['title'])}</h1><p>{escape_html(seo['description'])}</p></header>"
        f"<section><h2>{escape_html(SITE['name'])}</h2><p>{escape_html(SITE['defaultDescription'])}</p></section>"
        f"{_render_featured_properties(featured)}"
        f"{_render_internal_links(PRIMARY_NAV)}"
        f"{faq_html}"
        f"{_render_cta(PRIMARY_CTA, seo['canonical'])}"
    )


def _render_property_body(seo: dict, prop: Property, db: Session | None) -> str:
    summary_source = prop.rich_description or prop.description or seo.get("description") or ""
    summary = strip_markdown(strip_tags(summary_source))[:500]
    points = [
        strip_markdown(point)
        for point in (prop.selling_points if isinstance(prop.selling_points, list) else [])
        if point
    ][:5]
    display_title = _display_title(prop.title) or str(prop.title or "")
    if str(prop.transaction_type or "").lower() == "cho thuê":
        try:
            price_text = f"{round(float(prop.price or 0) * 1000 * 100) / 100} triệu/tháng"
            price_text = price_text.replace(".0 ", " ")
        except (TypeError, ValueError):
            price_text = f"{_num(prop.price)} triệu/tháng"
    else:
        price_text = f"{_num(prop.price)} tỷ"
    price_text = price_text.replace(".0 ", " ")

    related_links: list[tuple[str, str]] = []
    if db is not None:
        try:
            related = _related_property_links(db, prop)
            related_links = [(item["href"], item["label"]) for item in related]
        except Exception:
            related_links = []
    related_html = ""
    if related_links:
        items = "".join(
            f'<li><a href="{escape_html(href)}">{escape_html(label)}</a></li>'
            for href, label in related_links
        )
        related_html = f"<section><h2>Bất động sản liên quan</h2><ul>{items}</ul></section>"
    points_html = (
        f"<ul>{''.join(f'<li>{escape_html(point)}</li>' for point in points)}</ul>" if points else ""
    )
    return _wrap_body(
        f"<header><h1>{escape_html(display_title)}</h1>"
        f"<p><strong>Giá:</strong> {escape_html(price_text)}</p>"
        f"<p><strong>Vị trí:</strong> {escape_html(prop.location or '')}</p>"
        f"<p><strong>Diện tích:</strong> {escape_html(_num(prop.area_m2))} m² · "
        f"<strong>Pháp lý:</strong> {escape_html(prop.legal_status or '')}</p></header>"
        f"<section><h2>{escape_html(seo['title'])}</h2><p>{escape_html(summary)}</p>{points_html}</section>"
        f"{related_html}"
        f"{_render_cta(f'{PRIMARY_CTA}: {display_title}', seo['canonical'])}"
        f"{_render_internal_links([('/bat-dong-san', SITE['defaultTitle']), ('/lien-he', CONTACT['companyName']), ('/', SITE['name'])])}"
    )


def _related_property_links(db: Session, prop: Property, limit: int = 5) -> list[dict]:
    rows = db.query(Property).filter(Property.status == "available").all()
    candidates = []
    for other in rows:
        if other.id == prop.id or not is_public_property(other):
            continue
        score = 0
        if prop.block and other.block and str(prop.block).lower() == str(other.block).lower():
            score += 1
        if prop.project_name and other.project_name and str(prop.project_name).lower() == str(other.project_name).lower():
            score += 1
        if prop.price and other.price:
            try:
                if abs(float(other.price) - float(prop.price)) <= float(prop.price) * 0.35:
                    score += 1
            except (TypeError, ValueError):
                pass
        if prop.property_type and other.property_type == prop.property_type:
            score += 1
        if score:
            candidates.append((score, other))
    candidates.sort(key=lambda item: (-item[0], str(item[1].title or "")))
    return [
        {
            "href": f"/{quote(str(other.slug), safe='')}",
            "label": _display_title(other.title),
        }
        for _, other in candidates[:limit]
        if other.slug
    ]


def _render_article_body(seo: dict, article_body: dict) -> str:
    title = article_body.get("title") or seo["title"]
    intro = article_body.get("intro") or seo["description"]
    summary = article_body.get("summary") or seo["description"]
    toc = article_body.get("toc") or []
    if not toc:
        toc = [
            {"id": f"muc-{index + 1}", "label": label}
            for index, label in enumerate((seo.get("keywords") or [])[:3])
        ]
    toc_html = ""
    if toc:
        items = "".join(
            f'<li><a href="#{escape_html(item["id"])}">{escape_html(item["label"])}</a></li>'
            for item in toc
        )
        toc_html = (
            f'<nav aria-label="{escape_html(seo["title"])}"><h2>{escape_html(seo["title"])}</h2>'
            f"<ol>{items}</ol></nav>"
        )
    first_id = toc[0]["id"] if toc else "summary"
    heading = summary[:40] or seo["title"]
    return _wrap_body(
        f"<header><h1>{escape_html(title)}</h1><p>{escape_html(intro)}</p></header>"
        f"{toc_html}"
        f'<section id="{escape_html(first_id)}"><h2>{escape_html(heading)}</h2><p>{escape_html(summary)}</p></section>'
        f"{_render_internal_links(PRIMARY_NAV)}"
        f"{_render_cta(PRIMARY_CTA, seo['canonical'])}"
    )


def _render_not_found_body(seo: dict) -> str:
    return _wrap_body(
        f"<header><h1>{escape_html(seo['title'])}</h1><p>{escape_html(seo['description'])}</p></header>"
        f"<section><h2>{escape_html(seo['title'])}</h2><p>{escape_html(seo['description'])}</p></section>"
        f"{_render_internal_links([('/', SITE['name']), ('/bat-dong-san', SITE['defaultTitle']), ('/lien-he', CONTACT['companyName'])])}"
    )


def _render_generic_body(seo: dict, featured: list[dict]) -> str:
    return _wrap_body(
        f"<header><h1>{escape_html(seo['title'])}</h1><p>{escape_html(seo['description'])}</p></header>"
        f"<section><h2>{escape_html(seo['title'])}</h2><p>{escape_html(seo['description'])}</p></section>"
        f"{_render_featured_properties(featured)}"
        f"{_render_internal_links(PRIMARY_NAV)}"
        f"{_render_cta(PRIMARY_CTA, seo['canonical'])}"
    )


# --- Document renderer ------------------------------------------------------


def _strip_head_seo(html: str) -> str:
    patterns = [
        r"<title[^>]*>[\s\S]*?</title>",
        r'<meta name="description"[^>]*>',
        r'<meta name="keywords"[^>]*>',
        r'<meta name="robots"[^>]*>',
        r'<meta name="googlebot"[^>]*>',
        r'<meta property="og:[^"]+"[^>]*>',
        r'<meta name="twitter:[^"]+"[^>]*>',
        r'<meta property="article:published_time"[^>]*>',
        r'<link rel="canonical"[^>]*>',
        r'<script type="application/ld\+json">[\s\S]*?</script>',
    ]
    result = html
    for index, pattern in enumerate(patterns):
        result = re.sub(pattern, "", result, count=1 if index == 0 else 0, flags=re.I)
    return result


def render_document(
    seo: dict,
    schemas: list[dict],
    *,
    body_html: str | None = None,
    discovered_image: dict | None = None,
    published_time: str | None = None,
    index_html: str | None = None,
) -> str:
    template = index_html if index_html is not None else get_index_template()
    og = seo.get("openGraph") or {}
    tw = seo.get("twitter") or {}
    keywords = ", ".join(seo.get("keywords") or [])
    image = og.get("image") or seo.get("ogImage") or ""
    image_meta = discovered_image or {}
    attr = 'data-seo-ssr="1"'
    tags = [
        f"<title {attr}>{escape_html(seo['title'])}</title>",
        f'<meta {attr} name="description" content="{escape_html(seo["description"])}" />',
        f'<meta {attr} name="keywords" content="{escape_html(keywords)}" />' if keywords else "",
        f'<meta {attr} name="robots" content="{escape_html(seo["robots"])}" />',
        f'<meta {attr} name="googlebot" content="{escape_html(seo["robots"])}" />',
        f'<meta {attr} property="og:locale" content="{escape_html(og.get("locale") or "vi_VN")}" />',
        f'<meta {attr} property="og:type" content="{escape_html(og.get("type") or "website")}" />',
        f'<meta {attr} property="og:site_name" content="{escape_html(og.get("siteName") or SITE["name"])}" />',
        f'<meta {attr} property="og:url" content="{escape_html(og.get("url") or seo["canonical"])}" />',
        f'<meta {attr} property="og:title" content="{escape_html(og.get("title") or seo["title"])}" />',
        f'<meta {attr} property="og:description" content="{escape_html(og.get("description") or seo["description"])}" />',
        f'<meta {attr} property="og:image" content="{escape_html(image)}" />' if image else "",
        f'<meta {attr} property="og:image:secure_url" content="{escape_html(image)}" />' if image else "",
        f'<meta {attr} property="og:image:type" content="{escape_html(image_meta["type"])}" />'
        if image and image_meta.get("type")
        else "",
        f'<meta {attr} property="og:image:width" content="{image_meta["width"]}" />'
        if image and image_meta.get("width")
        else "",
        f'<meta {attr} property="og:image:height" content="{image_meta["height"]}" />'
        if image and image_meta.get("height")
        else "",
        f'<meta {attr} property="og:image:alt" content="{escape_html(seo["title"])}" />' if image else "",
        f'<meta {attr} property="article:published_time" content="{escape_html(published_time)}" />'
        if published_time
        else "",
        f'<meta {attr} name="twitter:card" content="{escape_html(tw.get("card") or "summary_large_image")}" />',
        f'<meta {attr} name="twitter:title" content="{escape_html(tw.get("title") or seo["title"])}" />',
        f'<meta {attr} name="twitter:description" content="{escape_html(tw.get("description") or seo["description"])}" />',
        f'<meta {attr} name="twitter:image" content="{escape_html(image)}" />' if image else "",
        f'<link {attr} rel="canonical" href="{escape_html(seo["canonical"])}" />',
    ]
    for schema in schemas:
        payload = json.dumps(schema, ensure_ascii=False).replace("<", "\\u003c")
        tags.append(f'<script {attr} type="application/ld+json">{payload}</script>')
    if seo.get("pageType") == "HOME":
        tags.extend(
            [
                f'<link {attr} rel="preload" as="image" href="/hero-da-nang-1600.avif" type="image/avif" media="(min-width: 900px)" fetchpriority="high" />',
                f'<link {attr} rel="preload" as="image" href="/hero-da-nang-900.avif" type="image/avif" media="(max-width: 899px)" fetchpriority="high" />',
            ]
        )
    tag_block = "\n    ".join(tag for tag in tags if tag)
    html = _strip_head_seo(template)
    html = html.replace("</head>", f"    {tag_block}\n  </head>", 1)
    if body_html:
        html = re.sub(
            r'<div id="root"[^>]*>[\s\S]*?</div>',
            lambda _match: f'<div id="root">{body_html}</div>',
            html,
            count=1,
            flags=re.I,
        )
    return html


def render_private_shell(path: str, index_html: str | None = None) -> str:
    template = index_html if index_html is not None else get_index_template()
    is_login = canonical_path(path) in LOGIN_PATHS
    title = f"Đăng nhập | {SITE['name']}" if is_login else f"Quản trị | {SITE['name']}"
    html = _strip_head_seo(template)
    tags = (
        f"<title>{escape_html(title)}</title>\n"
        f'    <meta name="robots" content="{PRIVATE_NOINDEX_ROBOTS}" />'
    )
    return html.replace("</head>", f"    {tags}\n  </head>", 1)


def inject_spa_fallback_meta(path: str, origin: str, index_html: str | None = None) -> str:
    template = index_html if index_html is not None else get_index_template()
    origin = normalize_origin(origin)
    url = absolute_url(canonical_path(path), origin)
    html = re.sub(r'<link\s+rel=["\']canonical["\'][^>]*>', "", template, flags=re.I)
    html = re.sub(r'<meta\s+property=["\']og:url["\'][^>]*>', "", html, flags=re.I)
    return html.replace(
        "</head>",
        f'    <link rel="canonical" href="{escape_html(url)}" />\n'
        f'    <meta property="og:url" content="{escape_html(url)}" />\n  </head>',
        1,
    )


# --- Property lookup / route resolution -------------------------------------


def _slug_candidates(slug: str) -> list[str]:
    value = str(slug or "").strip().lower()
    if not value:
        return []
    try:
        decoded = unquote(value).lower()
    except Exception:
        decoded = value
    return list(dict.fromkeys([value, decoded]))


def _matches_property_slug(prop: Property, slug: str) -> bool:
    candidates = _slug_candidates(slug)
    if not candidates:
        return False
    own_slug = str(prop.slug or "").strip().lower()
    title_slug = slugify_value(prop.title or "")
    history = [str(item or "").strip().lower() for item in (prop.slug_history or [])]
    return any(c == own_slug or c == title_slug or c in history for c in candidates)


def find_public_property_by_slug(db: Session, slug: str) -> Property | None:
    for prop in db.query(Property).all():
        if sale_status_for(prop.status) == "hidden":
            continue
        if _matches_property_slug(prop, slug):
            return prop
    return None


def is_property_slug_candidate(path: str) -> bool:
    clean = str(path or "").strip().strip("/").lower()
    if not clean or "/" in clean:
        return False
    return clean not in RESERVED_SLUGS and clean not in {
        "property-images", "sitemap.xml", "robots.txt", "sitemap-index.xml",
    }


def _extract_toc_from_html(html_content: str) -> list[dict]:
    matches = re.findall(r"<h2[^>]*>(.*?)</h2>", str(html_content or ""), flags=re.I | re.S)[:8]
    toc = []
    for index, raw in enumerate(matches):
        label = strip_tags(raw)[:80] or f"Mục {index + 1}"
        toc.append({"id": f"muc-{index + 1}", "label": label})
    return toc


def _response_html(html: str, status_code: int = 200) -> dict:
    return {
        "type": "html",
        "status": status_code,
        "content": html,
        "headers": {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-cache"},
    }


def _response_redirect(location: str, status: int = 301) -> dict:
    return {"type": "redirect", "status": status, "location": location}


def resolve_public_page(
    db: Session,
    origin: str,
    path: str,
    query_keys=None,
    *,
    index_html: str | None = None,
) -> dict:
    """SSR/SPA dispatch for non-API GET paths (redirects handled before this)."""
    origin = normalize_origin(origin)
    request_path = canonical_path(path)
    query_keys = list(query_keys or [])
    noindex_filtered = should_noindex_filtered_listing(request_path, query_keys)
    public_properties = db.query(Property).all()

    if request_path == "/":
        seo = _resolve_static_seo(origin, "/", public_properties, noindex=noindex_filtered)
        schemas = materialize_json_ld(seo, origin, db=db)
        featured = _featured_property_links(db)
        body = build_ssr_body(seo, db=db, featured=featured)
        return _response_html(
            render_document(seo, schemas, body_html=body, index_html=index_html)
        )

    registry_entry = get_registry_entry(request_path)
    if registry_entry:
        pillar_noindex = False
        if is_pillar_seo_path(request_path):
            pillar_noindex = not evaluate_pillar_indexability(request_path, public_properties)["indexable"]
        seo = _resolve_static_seo(
            origin,
            request_path,
            public_properties,
            noindex=noindex_filtered or pillar_noindex,
        )
        schemas = materialize_json_ld(seo, origin, db=db)
        featured = _featured_property_links(db)
        article_body = None
        if seo["pageType"] in ("ARTICLE", "PROJECT"):
            article_body = {
                "title": seo["title"],
                "intro": seo["description"],
                "summary": seo["description"],
            }
        body = build_ssr_body(seo, db=db, featured=featured, article_body=article_body)
        return _response_html(
            render_document(seo, schemas, body_html=body, index_html=index_html)
        )

    # Dynamic road clusters: /nam-hoa-xuan/duong/:slug
    if request_path.startswith(ROAD_PREFIX):
        cluster = get_road_cluster(request_path, public_properties)
        if not cluster:
            return _not_found_response(origin, request_path, index_html)
        gate = evaluate_pillar_indexability(request_path, public_properties)
        seo = _resolve_road_seo(origin, cluster, noindex=(not gate["indexable"]) or noindex_filtered)
        schemas = materialize_json_ld(seo, origin, db=db)
        feature_links = [
            {
                "href": f"/{quote(str(item.slug), safe='')}",
                "title": _display_title(item.title),
                "price": _num(item.price) if item.price else "",
                "area": _num(item.area_m2) if item.area_m2 else "",
                "location": item.location or "",
            }
            for item in cluster["listings"][:6]
            if item.slug
        ]
        body = build_ssr_body(seo, db=db, featured=feature_links)
        return _response_html(
            render_document(seo, schemas, body_html=body, index_html=index_html)
        )

    # Blog article SSR: /tin-tuc/:slug
    if request_path.startswith("/tin-tuc/"):
        rest = request_path[len("/tin-tuc/"):]
        if rest.startswith("chuyen-muc/"):
            return _response_html(inject_spa_fallback_meta(request_path, origin, index_html))
        if rest and "/" not in rest:
            article = (
                db.query(Article)
                .filter(
                    Article.slug == unquote(rest),
                    Article.status == "published",
                    Article.is_indexable.is_(True),
                )
                .first()
            )
            if article:
                seo, article_ctx = _resolve_article_seo(db, article, origin)
                schemas = materialize_json_ld(seo, origin, db=db, article_ctx=article_ctx)
                html_content = article.content_html or article.content or ""
                toc = _extract_toc_from_html(html_content)
                body = build_ssr_body(
                    seo,
                    db=db,
                    article_body={
                        "title": article.title,
                        "intro": article_ctx["description"],
                        "summary": strip_tags(article.excerpt or article_ctx["description"])[:400],
                        "toc": toc,
                    },
                )
                return _response_html(
                    render_document(
                        seo,
                        schemas,
                        body_html=body,
                        published_time=article_ctx.get("publishedAt") or None,
                        index_html=index_html,
                    )
                )
        return _not_found_response(origin, request_path, index_html)

    segments = [segment for segment in request_path.split("/") if segment]
    first = segments[0] if segments else ""

    # /moi-gioi/:slug — public agent profile
    if first == "moi-gioi" and len(segments) == 2:
        profile = _resolve_agent_profile(db, segments[1])
        if profile:
            seo = _resolve_agent_seo(origin, profile)
            schemas = materialize_json_ld(seo, origin, db=db)
            body = build_ssr_body(seo, db=db, featured=_featured_property_links(db))
            return _response_html(
                render_document(seo, schemas, body_html=body, index_html=index_html)
            )

    # Pillar family unknown paths and facet families → 404 HTML
    if first in PILLAR_ROOTS:
        return _not_found_response(origin, request_path, index_html)
    if first == "du-an" and len(segments) != 1:
        return _not_found_response(origin, request_path, index_html)
    if first == "bat-dong-san" and len(segments) > 1:
        if not (len(segments) == 2 and segments[1].lower() in LISTING_FACET_SLUGS):
            return _not_found_response(origin, request_path, index_html)
    if first == "moi-gioi" and len(segments) == 2:
        return _not_found_response(origin, request_path, index_html)

    path_slug = request_path.lstrip("/")
    prop = find_public_property_by_slug(db, path_slug) if path_slug else None
    if prop:
        canonical_slug = str(prop.slug or "")
        target_path = f"/{quote(canonical_slug, safe='')}"
        if path_slug.lower() != canonical_slug.lower():
            return _response_redirect(target_path, 301)
        dedupe = _property_dedupe(prop)
        canonical_property = None
        if dedupe.get("status") == "duplicate" and dedupe.get("canonical_property_id"):
            canonical_property = (
                db.query(Property).filter(Property.id == dedupe["canonical_property_id"]).first()
            )
            if canonical_property and dedupe.get("redirect_approved"):
                return _response_redirect(
                    f"/{quote(str(canonical_property.slug or ''), safe='')}", 301
                )
        sale_status = sale_status_for(prop.status)
        is_inactive = sale_status in ("sold", "deposited", "expired")
        is_duplicate = dedupe.get("status") == "duplicate"
        canonical_url = (
            absolute_url(f"/{quote(str(canonical_property.slug or ''), safe='')}", origin)
            if canonical_property
            else None
        )
        seo = _resolve_property_seo(
            db,
            prop,
            origin,
            noindex=is_duplicate or is_inactive or noindex_filtered,
            canonical=canonical_url,
        )
        schemas = materialize_json_ld(seo, origin, db=db, prop=prop)
        body = build_ssr_body(seo, db=db, prop=prop)
        return _response_html(
            render_document(seo, schemas, body_html=body, index_html=index_html)
        )

    if is_property_slug_candidate(path_slug):
        return _not_found_response(origin, request_path, index_html)

    # Unknown nested SPA route: 200 with self-canonical fallback head.
    return _response_html(inject_spa_fallback_meta(request_path, origin, index_html))


def _not_found_response(origin: str, path: str, index_html: str | None) -> dict:
    seo = _resolve_not_found_seo(origin, path)
    schemas = materialize_json_ld(seo, origin)
    body = build_ssr_body(seo)
    return _response_html(
        render_document(seo, schemas, body_html=body, index_html=index_html),
        status_code=404,
    )
