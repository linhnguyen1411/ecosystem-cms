import re

from .common import slugify_value
from .properties import sale_status_for

ROAD_PREFIX = "/nam-hoa-xuan/duong/"
MENU_MIN_INVENTORY = 3

LISTING_AREAS = [
    ("nam-hoa-xuan", re.compile(r"nam\s*h[oò]?[aà]\s*xu[aâ]n", re.I)),
    ("hoa-xuan", re.compile(r"h[oò]?[aà]\s*xu[aâ]n", re.I)),
    ("fpt-city", re.compile(r"\bfpt\b|fpt\s*city", re.I)),
    ("hoa-khanh", re.compile(r"h[oò]?[aà]\s*kh[aá]nh", re.I)),
    ("lien-chieu", re.compile(r"li[eê]n\s*chi[eể]u", re.I)),
    ("thanh-khe", re.compile(r"thanh\s*kh[eê]", re.I)),
    ("hai-chau", re.compile(r"h[aả]i\s*ch[aâ]u", re.I)),
    ("son-tra", re.compile(r"s[oơ]n\s*tr[aà]", re.I)),
    (
        "ngu-hanh-son",
        re.compile(r"ng[uũ]\s*h[aà]nh\s*s[oơ]n|h[oò]?[aà]\s*qu[yý]|b[aá]\s*t[uù]ng", re.I),
    ),
    ("cam-le", re.compile(r"c[aẩ]m\s*l[eệ]", re.I)),
    ("dien-ban", re.compile(r"đi[eệ]n\s*b[aà]n|qu[aả]ng\s*nam|sentosa", re.I)),
]

PILLAR_PAGES = [
    {"path": "/nam-hoa-xuan", "kind": "pillar", "min_listings": 0, "unique_content": True,
     "criteria": {"areas": ["nam-hoa-xuan"], "transaction": "Bán"}},
    {"path": "/nam-hoa-xuan/dat-nen", "kind": "cluster", "min_listings": 3, "unique_content": True,
     "criteria": {"areas": ["nam-hoa-xuan"], "types": ["Đất nền"], "transaction": "Bán"}},
    {"path": "/nam-hoa-xuan/nha-pho", "kind": "cluster", "min_listings": 3, "unique_content": True,
     "criteria": {"areas": ["nam-hoa-xuan"], "types": ["Nhà Phố", "Biệt thự", "Villa", "Shophouse"], "transaction": "Bán"}},
    {"path": "/nam-hoa-xuan/gia-dat", "kind": "price", "min_listings": 0, "unique_content": True,
     "criteria": {"areas": ["nam-hoa-xuan"], "types": ["Đất nền"], "transaction": "Bán"}},
    {"path": "/hoa-xuan", "kind": "area", "min_listings": 3, "unique_content": True,
     "criteria": {"areas": ["hoa-xuan", "nam-hoa-xuan"], "transaction": "Bán"}},
    {"path": "/ngu-hanh-son", "kind": "area", "min_listings": 3, "unique_content": True,
     "criteria": {"areas": ["ngu-hanh-son"], "transaction": "Bán"}},
    {"path": "/fpt-city-va-lang-dai-hoc", "kind": "area", "min_listings": 3, "unique_content": True,
     "criteria": {"areas": ["fpt-city"], "transaction": "Bán"}},
    {"path": "/can-ho-hoa-xuan", "kind": "area", "min_listings": 3, "unique_content": True,
     "criteria": {"types": ["Căn Hộ"], "areas": ["nam-hoa-xuan", "hoa-xuan"], "transaction": "Bán"}},
    {"path": "/can-ho-hoa-xuan/spana", "kind": "project", "min_listings": 0, "unique_content": True,
     "criteria": {"types": ["Căn Hộ"], "project_any": ["Spana"], "transaction": "Bán"}},
    {"path": "/can-ho-hoa-xuan/s-light", "kind": "project", "min_listings": 0, "unique_content": True,
     "criteria": {"types": ["Căn Hộ"], "project_any": ["S Light", "S-Light"], "transaction": "Bán"}},
    {"path": "/can-ho-hoa-xuan/cora", "kind": "project", "min_listings": 0, "unique_content": True,
     "criteria": {"types": ["Căn Hộ"], "project_any": ["Cora"], "transaction": "Bán"}},
    {"path": "/can-ho-hoa-xuan/fours", "kind": "project", "min_listings": 0, "unique_content": True,
     "criteria": {"types": ["Căn Hộ"], "project_any": ["FourS", "Four Tower"], "transaction": "Bán"}},
    {"path": "/cho-thue", "kind": "rental", "min_listings": 3, "unique_content": True,
     "criteria": {"transaction": "Cho thuê"}},
    {"path": "/nha-dat-duoi-4-ty", "kind": "cluster", "min_listings": 3, "unique_content": True,
     "criteria": {"transaction": "Bán", "price_range": [0, 4]}},
    {"path": "/nha-o-ngay-duoi-6-ty", "kind": "cluster", "min_listings": 3, "unique_content": True,
     "criteria": {"transaction": "Bán", "types": ["Nhà Phố", "Biệt thự", "Villa"], "price_range": [0, 6]}},
    {"path": "/cho-thue/can-ho", "kind": "rental", "min_listings": 3, "unique_content": True,
     "criteria": {"transaction": "Cho thuê", "types": ["Căn Hộ"]}},
    {"path": "/cho-thue/nha-nguyen-can", "kind": "rental", "min_listings": 3, "unique_content": True,
     "criteria": {"transaction": "Cho thuê", "types": ["Nhà Phố", "Biệt thự", "Villa"]}},
    {"path": "/cho-thue/gan-fpt", "kind": "rental", "min_listings": 3, "unique_content": True,
     "criteria": {"transaction": "Cho thuê", "keyword_any": ["fpt", "làng đại học", "làng đại hoc", "hòa quý", "hoà quý"]}},
    {"path": "/khu-vuc/da-nang/hoa-xuan", "kind": "area", "min_listings": 3, "unique_content": True,
     "criteria": {"areas": ["hoa-xuan", "nam-hoa-xuan"], "transaction": "Bán"}},
    {"path": "/khu-vuc/da-nang/ngu-hanh-son", "kind": "area", "min_listings": 3, "unique_content": True,
     "criteria": {"areas": ["ngu-hanh-son"], "transaction": "Bán"}},
    {"path": "/khu-vuc/da-nang/son-tra", "kind": "area", "min_listings": 3, "unique_content": True,
     "criteria": {"areas": ["son-tra"], "transaction": "Bán"}},
    {"path": "/khu-vuc/da-nang/hai-chau", "kind": "area", "min_listings": 3, "unique_content": True,
     "criteria": {"areas": ["hai-chau"], "transaction": "Bán"}},
    {"path": "/khu-vuc/quang-nam/dien-ban", "kind": "area", "min_listings": 3, "unique_content": True,
     "criteria": {"areas": ["dien-ban"], "transaction": "Bán"}},
]

PILLAR_PAGE_BY_PATH = {page["path"]: page for page in PILLAR_PAGES}

MENU_ROAD_GROUPS = [
    {"key": "kieu-phung", "match": "kieu-phung"},
    {"key": "co-man", "match": "co-man"},
    {"key": "nhan-hoa", "match": "nhan-hoa"},
    {"key": "ba-tung", "match": "ba-tung"},
]

DEFAULT_SEO_KEYWORDS = [
    "bất động sản sun group đà nẵng",
    "căn hộ cao cấp đà nẵng",
    "bất động sản nam đà nẵng",
    "shophouse kinh doanh đà nẵng",
    "giá đất đà nẵng 2026",
]

HIDDEN_STATUSES = {"sold", "hidden", "deposited", "expired"}


def normalize_path(pathname: str) -> str:
    clean = str(pathname or "/").split("?")[0].split("#")[0]
    if clean in ("/", ""):
        return "/"
    return "/" + clean.strip("/")


def _dedupe_status(prop) -> str | None:
    metadata = prop.meta if isinstance(prop.meta, dict) else {}
    dedupe = metadata.get("dedupe") if isinstance(metadata.get("dedupe"), dict) else {}
    return dedupe.get("status")


def classify_listing_area(prop) -> str:
    primary = f"{prop.location or ''} {prop.project_name or ''}"
    for value, pattern in LISTING_AREAS:
        if pattern.search(primary):
            return value
    title = str(prop.title or "")
    for value, pattern in LISTING_AREAS:
        if pattern.search(title):
            return value
    return "khac"


def is_pillar_visible(prop) -> bool:
    if sale_status_for(prop.status) in HIDDEN_STATUSES:
        return False
    return _dedupe_status(prop) != "duplicate"


def _property_haystack(prop) -> str:
    return " ".join(
        str(value)
        for value in (
            prop.title,
            prop.location,
            prop.project_name,
            prop.property_type,
            prop.street,
        )
        if value
    ).lower()


def property_matches_criteria(prop, criteria: dict) -> bool:
    if criteria.get("transaction"):
        if str(prop.transaction_type or "Bán") != criteria["transaction"]:
            return False
    areas = criteria.get("areas") or []
    if areas and classify_listing_area(prop) not in areas:
        return False
    types = criteria.get("types") or []
    if types and prop.property_type not in types:
        return False
    type_includes = criteria.get("type_includes")
    if type_includes and type_includes.lower() not in str(prop.property_type or "").lower():
        return False
    project_any = criteria.get("project_any") or []
    if project_any:
        label = str(prop.project_name or "").lower()
        if not any(item.lower() in label for item in project_any):
            return False
    keyword_any = criteria.get("keyword_any") or []
    if keyword_any:
        haystack = _property_haystack(prop)
        if not any(item.lower() in haystack for item in keyword_any):
            return False
    price_range = criteria.get("price_range")
    if price_range:
        low, high = price_range
        price = float(prop.price or 0)
        if price < low or price > high:
            return False
    return True


def filter_pillar_properties(properties, criteria: dict | None = None):
    visible = [prop for prop in properties if is_pillar_visible(prop)]
    if not criteria:
        return visible
    return [prop for prop in visible if property_matches_criteria(prop, criteria)]


def _median(values: list[float]) -> float:
    if not values:
        return 0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 0:
        return (ordered[mid - 1] + ordered[mid]) / 2
    return ordered[mid]


def _content_date(prop) -> str:
    raw = prop.updated_at or prop.created_at
    if not raw:
        return ""
    return raw.isoformat()[:10]


def derive_road_clusters(properties) -> list[dict]:
    groups: dict[str, list] = {}
    nam_hoa_xuan = filter_pillar_properties(
        properties, {"areas": ["nam-hoa-xuan"], "transaction": "Bán"}
    )
    for prop in nam_hoa_xuan:
        street = str(prop.street or "").strip()
        if not street:
            continue
        key = slugify_value(street)
        if not key:
            continue
        groups.setdefault(key, []).append(prop)

    clusters = []
    for slug, listings in groups.items():
        if len(listings) < 3:
            continue
        street = str(listings[0].street or "").strip()
        prices = [float(item.price or 0) for item in listings if float(item.price or 0)]
        areas = [float(item.area_m2 or 0) for item in listings if float(item.area_m2 or 0)]
        total_price = sum(prices)
        total_area = sum(areas)
        latest = sorted(filter(None, (_content_date(item) for item in listings)))[-1] if listings else ""
        clusters.append(
            {
                "path": f"{ROAD_PREFIX}{slug}",
                "street": street,
                "slug": slug,
                "listings": listings,
                "median_price": _median(prices),
                "median_area": _median(areas),
                "price_per_m2": (total_price * 1_000_000_000) / total_area / 1_000_000 if total_area > 0 else 0,
                "latest_update": latest,
            }
        )
    clusters.sort(key=lambda item: len(item["listings"]), reverse=True)
    return clusters


def menu_counts(properties) -> dict:
    counts: dict[str, int] = {}
    for page in PILLAR_PAGES:
        criteria = page.get("criteria")
        if not criteria:
            continue
        counts[page["path"]] = len(filter_pillar_properties(properties, criteria))

    clusters = derive_road_clusters(properties)
    roads: dict[str, dict] = {}
    for group in MENU_ROAD_GROUPS:
        matches = [cluster for cluster in clusters if group["match"] in cluster["slug"]]
        if not matches:
            continue
        best = sorted(matches, key=lambda item: len(item["listings"]), reverse=True)[0]
        roads[group["key"]] = {
            "path": best["path"],
            "street": best["street"],
            "count": len(best["listings"]),
        }
    return {"counts": counts, "roads": roads}


def is_pillar_seo_path(pathname: str) -> bool:
    path = normalize_path(pathname)
    if path in PILLAR_PAGE_BY_PATH:
        return True
    if path.startswith("/khu-vuc/"):
        return True
    if path.startswith(ROAD_PREFIX) and len(path) > len(ROAD_PREFIX):
        return True
    return False


def is_pillar_listing_path(pathname: str) -> bool:
    path = normalize_path(pathname)
    if path in PILLAR_PAGE_BY_PATH:
        return bool(PILLAR_PAGE_BY_PATH[path].get("criteria"))
    return path.startswith("/khu-vuc/") or path.startswith(ROAD_PREFIX)


def get_pillar_page(pathname: str) -> dict | None:
    return PILLAR_PAGE_BY_PATH.get(normalize_path(pathname))


def get_road_cluster(pathname: str, properties) -> dict | None:
    path = normalize_path(pathname)
    if not path.startswith(ROAD_PREFIX):
        return None
    slug = path[len(ROAD_PREFIX):]
    return next((item for item in derive_road_clusters(properties) if item["slug"] == slug), None)


def road_cluster_to_def(cluster: dict) -> dict:
    price_text = f"{cluster['median_price']:.1f}".replace(".", ",") + " tỷ" if cluster["median_price"] else "Đang cập nhật"
    count = len(cluster["listings"])
    return {
        "path": cluster["path"],
        "street": cluster["street"],
        "kind": "road",
        "title": f"Nhà đất mặt tiền đường {cluster['street']}",
        "meta_title": f"Nhà đất đường {cluster['street']}, Nam Hòa Xuân",
        "meta_description": (
            f"Nhà đất đang bán trên đường {cluster['street']}, Nam Hòa Xuân: {count} tin còn hàng, "
            f"giá trung vị {price_text}. Dữ liệu cập nhật từ tin đăng thật."
        ),
        "primary_keyword": f"nhà đất đường {cluster['street']}",
        "highlights": [f"{count} tin còn hàng", f"Giá trung vị {price_text}", "Dữ liệu tự động từ tin đăng"],
        "faqs": [
            {
                "question": f"Giá nhà đất đường {cluster['street']} hiện nay?",
                "answer": (
                    f"Giá trung vị từ {count} tin đang bán là {price_text}. "
                    "Giá thực tế phụ thuộc diện tích, chiều ngang và hướng."
                ),
            },
            {
                "question": "Vì sao chỉ một số đường có trang riêng?",
                "answer": (
                    "Trang cluster đường chỉ được tạo khi có ít nhất 3 tin còn hàng và dữ liệu độc nhất, "
                    "nhằm tránh doorway page."
                ),
            },
        ],
        "breadcrumbs": [
            {"name": "Trang chủ", "path": "/"},
            {"name": "Nam Hòa Xuân", "path": "/nam-hoa-xuan"},
            {"name": f"Nhà đất đường {cluster['street']}", "path": cluster["path"]},
        ],
    }


def evaluate_pillar_indexability(pathname: str, properties) -> dict:
    path = normalize_path(pathname)
    page = PILLAR_PAGE_BY_PATH.get(path)
    if not page:
        if path.startswith(ROAD_PREFIX):
            slug = path[len(ROAD_PREFIX):]
            cluster = next((item for item in derive_road_clusters(properties) if item["slug"] == slug), None)
            count = len(cluster["listings"]) if cluster else 0
            minimum = MENU_MIN_INVENTORY
            return {
                "indexable": count >= minimum,
                "availableCount": count,
                "minListings": minimum,
                "reason": "ok" if count >= minimum else "inventory",
            }
        return {"indexable": False, "availableCount": 0, "minListings": MENU_MIN_INVENTORY, "reason": "unknown"}

    available = filter_pillar_properties(properties, page.get("criteria"))
    minimum = int(page.get("min_listings") or 0)
    if not page.get("unique_content", True):
        return {
            "indexable": False,
            "availableCount": len(available),
            "minListings": minimum,
            "reason": "unique-content",
        }
    indexable = len(available) >= minimum
    return {
        "indexable": indexable,
        "availableCount": len(available),
        "minListings": minimum,
        "reason": "ok" if indexable else "inventory",
    }


_HASHTAG_PATTERN = re.compile(r"#([^\s#.,;:!?()[\]{}`]+)")


def _extract_hashtags(text: str) -> list[str]:
    matches = _HASHTAG_PATTERN.findall(str(text or ""))
    result = []
    for tag in matches:
        cleaned = tag.strip().replace("`", "")
        if cleaned and cleaned not in result:
            result.append(cleaned)
    return result


def _merge_keywords(*groups) -> list[str]:
    seen: list[str] = []
    for group in groups:
        for item in group:
            text = str(item or "").strip()
            if text and text not in seen:
                seen.append(text)
    return seen


def _property_keywords(prop, base: list[str]) -> list[str]:
    content = "\n".join(
        str(part)
        for part in (
            prop.rich_description,
            prop.description,
            *(prop.selling_points if isinstance(prop.selling_points, list) else []),
        )
        if part
    )
    parsed = _extract_hashtags(content)
    if parsed:
        return _merge_keywords(base, parsed)
    metadata = prop.meta if isinstance(prop.meta, dict) else {}
    ai_posts = metadata.get("ai_posts") if isinstance(metadata.get("ai_posts"), dict) else {}
    seo = ai_posts.get("seo") if isinstance(ai_posts.get("seo"), dict) else {}
    hashtags = seo.get("hashtags") if isinstance(seo.get("hashtags"), list) else []
    keywords = seo.get("keywords") if isinstance(seo.get("keywords"), list) else []
    return _merge_keywords(base, [str(tag).lstrip("#") for tag in hashtags], keywords)


def collect_site_seo_keywords(properties) -> list[str]:
    collected = list(DEFAULT_SEO_KEYWORDS)
    for prop in properties:
        if sale_status_for(prop.status) in ("sold", "hidden"):
            continue
        collected = _merge_keywords(collected, _property_keywords(prop, []))
    return collected
