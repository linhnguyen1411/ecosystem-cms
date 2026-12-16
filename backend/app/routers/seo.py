import mimetypes
import re
from pathlib import Path
from urllib.parse import quote, unquote

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import Article, Property, Redirect
from ..responses import raise_error, success
from ..services.blog_content import media_root_dir
from ..services.pillars import (
    derive_road_clusters,
    evaluate_pillar_indexability,
    is_pillar_seo_path,
    normalize_path,
)
from ..services.properties import is_public_property, sale_status_for
from ..services.settings import get_app_settings
from ..services.site_config import get_brand_name, get_hotline, get_site_url
from ..services.ssr import (
    SITE,
    _property_image_url,
    _property_image_urls,
    escape_html,
    find_public_property_by_slug,
    get_registry_entries,
    is_private_app_path,
    resolve_public_page,
    render_private_shell,
)

router = APIRouter()

CACHE_HEADERS = {"Cache-Control": "public, max-age=86400, s-maxage=86400"}

PILLAR_REDIRECTS = {
    "/dat-nen-nam-hoa-xuan-da-nang": "/nam-hoa-xuan/dat-nen",
    "/dat-nen": "/nam-hoa-xuan/dat-nen",
    "/bat-dong-san/dat-nen": "/nam-hoa-xuan/dat-nen",
    "/nha-pho": "/nam-hoa-xuan/nha-pho",
    "/bat-dong-san/nha-pho": "/nam-hoa-xuan/nha-pho",
    "/bat-dong-san/hoa-xuan": "/hoa-xuan",
    "/dat-nen-nam-da-nang": "/nam-hoa-xuan/dat-nen",
    "/bat-dong-san/fpt-city": "/fpt-city-va-lang-dai-hoc",
    "/can-ho-da-nang-cho-thue": "/cho-thue",
    "/bat-dong-san/mai-dang-chon": "/ngu-hanh-son",
}

HARDCODED_REDIRECTS = {
    "/bds-da-nang": "/bat-dong-san",
    "/can-ho": "/can-ho-cao-cap-da-nang",
    "/nam-da-nang": "/bat-dong-san-nam-da-nang",
    "/shophouse": "/shophouse-khoi-de-da-nang",
    "/bds-dau-tu": "/bat-dong-san-dau-tu-da-nang",
    "/bds-gia-dau-tu": "/bat-dong-san-dau-tu-da-nang",
    "/bat-dong-san/can-ho": "/can-ho-cao-cap-da-nang",
    "/bat-dong-san/nam-da-nang": "/bat-dong-san-nam-da-nang",
}

ALL_REDIRECTS = {**HARDCODED_REDIRECTS, **PILLAR_REDIRECTS}

STATIC_PAGE_PATHS = [
    "/bat-dong-san",
    "/can-ho-cao-cap-da-nang",
    "/dat-nen-nam-hoa-xuan-da-nang",
    "/shophouse-khoi-de-da-nang",
    "/bat-dong-san/nha-pho",
    "/bat-dong-san-nam-da-nang",
    "/bat-dong-san-dau-tu-da-nang",
    "/bat-dong-san/mai-dang-chon",
    "/bat-dong-san/fpt-city",
    "/bat-dong-san/sun-symphony",
    "/bat-dong-san/sun-cosmo",
    "/bat-dong-san/sun-ponte",
    "/bat-dong-san/hoa-xuan",
    "/du-an",
    "/kien-thuc-dau-tu",
    "/tin-thi-truong",
    "/phan-tich",
    "/review-khu-vuc",
    "/tin-tuc",
    "/moi-gioi",
    "/nha-dau-tu",
    "/gioi-thieu",
    "/tai-lieu-dau-tu",
    "/lien-he",
    "/chinh-sach-bao-mat",
    "/dieu-khoan-su-dung",
    "/chinh-sach-cookie",
    "/chinh-sach-dang-tin",
    "/mien-tru-trach-nhiem",
    "/tac-gia/nguyen-phan-hoang-linh",
    "/gia-shophouse-sun-da-nang",
    "/shophouse-khoi-de-sun-symphony",
    "/dau-tu-shophouse-sun-da-nang",
    "/dong-tien-shophouse-sun",
    "/cho-thue-shophouse-sun",
    "/phap-ly-shophouse-sun",
    "/chinh-sach-thanh-toan-shophouse-sun",
    "/bang-gia-can-ho-sun-da-nang",
    "/can-ho-sun-group-da-nang",
    "/so-sanh-shophouse-va-can-ho-sun",
]

LANDING_PATHS = [
    "/dau-tu-da-nang",
    "/dau-tu-nam-da-nang",
    "/dau-tu-fpt-city",
    "/can-ho-da-nang-cho-thue",
    "/can-ho-dau-tu-da-nang",
    "/nha-dau-tu-ha-noi-mua-bat-dong-san-da-nang",
    "/dat-nen-nam-da-nang",
]

PROJECT_SLUGS = [
    "sun-symphony",
    "sun-cosmo",
    "sun-ponte",
    "du-an-sun-group-da-nang",
    "nam-da-nang",
    "bds-noi-bat",
]


def public_origin(request: Request, db: Session | None = None) -> str:
    site_url = get_site_url(db)
    if re.match(r"^https?://", site_url, re.I):
        return site_url
    configured = str(get_settings().app_url or "").strip().rstrip("/")
    if re.match(r"^https?://", configured, re.I):
        return configured
    return str(request.base_url).rstrip("/")


def escape_xml(value: str) -> str:
    return (
        str(value or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def entries_to_xml(entries: list[dict]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for entry in entries:
        lines.append("  <url>")
        lines.append(f"    <loc>{escape_xml(entry['loc'])}</loc>")
        if entry.get("lastmod"):
            lines.append(f"    <lastmod>{entry['lastmod']}</lastmod>")
        lines.append(f"    <changefreq>{entry['changefreq']}</changefreq>")
        lines.append(f"    <priority>{float(entry['priority']):.1f}</priority>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines)


def sitemap_index_xml(origin: str) -> str:
    base = origin.rstrip("/")
    maps = ["sitemap-pages.xml", "sitemap-properties.xml", "sitemap-projects.xml", "sitemap-posts.xml"]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for name in maps:
        lines.append("  <sitemap>")
        lines.append(f"    <loc>{escape_xml(f'{base}/{name}')}</loc>")
        lines.append("  </sitemap>")
    lines.append("</sitemapindex>")
    return "\n".join(lines)


def _date_str(value) -> str:
    if not value:
        return ""
    try:
        return value.date().isoformat()
    except AttributeError:
        return ""


def _property_content_date(prop: Property) -> str:
    return _date_str(prop.updated_at or prop.created_at)


def _indexable_properties(db: Session) -> list[Property]:
    rows = db.query(Property).all()
    return [prop for prop in rows if is_public_property(prop)]


def build_sitemap_entries(origin: str, properties: list[Property]) -> dict:
    base = origin.rstrip("/")
    indexable = [prop for prop in properties if is_public_property(prop)]
    property_dates = [date for date in (_property_content_date(prop) for prop in indexable) if date]
    latest_property_date = sorted(property_dates)[-1] if property_dates else ""

    pages: list[dict] = [
        {
            "loc": base,
            "changefreq": "daily",
            "priority": 1.0,
            **({"lastmod": latest_property_date} if latest_property_date else {}),
        }
    ]
    known = {base}
    redirect_keys = set(ALL_REDIRECTS)
    projects: list[dict] = []

    def add_page(path: str, *, priority: float = 0.5, changefreq: str = "weekly", lastmod: str = ""):
        if path in redirect_keys or path == "/":
            return
        if is_pillar_seo_path(path) and not evaluate_pillar_indexability(path, indexable)["indexable"]:
            return
        loc = f"{base}{path}"
        if loc in known:
            return
        known.add(loc)
        pages.append(
            {
                "loc": loc,
                "changefreq": changefreq,
                "priority": priority,
                **({"lastmod": lastmod} if lastmod else {}),
            }
        )

    for path in STATIC_PAGE_PATHS + LANDING_PATHS:
        add_page(path)

    for entry in sorted(
        get_registry_entries(), key=lambda item: (-float(item.get("priority") or 0.5), item["slug"])
    ):
        slug = normalize_path(entry.get("slug") or "/")
        if slug == "/" or slug in redirect_keys:
            continue
        if slug.startswith("/du-an/"):
            loc = f"{base}{slug}"
            if loc not in known:
                known.add(loc)
                projects.append(
                    {
                        "loc": loc,
                        "changefreq": "weekly",
                        "priority": float(entry.get("priority") or 0.85),
                    }
                )
            continue
        add_page(slug, priority=float(entry.get("priority") or 0.5))

    for cluster in derive_road_clusters(indexable):
        add_page(
            cluster["path"],
            priority=0.6,
            lastmod=str(cluster.get("latest_update") or ""),
        )

    for slug in PROJECT_SLUGS:
        loc = f"{base}/du-an/{quote(slug, safe='')}"
        if loc in known:
            continue
        known.add(loc)
        projects.append({"loc": loc, "changefreq": "weekly", "priority": 0.85})

    property_entries = []
    for prop in indexable:
        lastmod = _property_content_date(prop)
        property_entries.append(
            {
                "loc": f"{base}/{quote(str(prop.slug or ''), safe='')}",
                "changefreq": "weekly",
                "priority": 0.8,
                **({"lastmod": lastmod} if lastmod else {}),
            }
        )
    return {"pages": pages, "properties": property_entries, "projects": projects, "landings": []}


def _xml_response(content: str) -> Response:
    return Response(content=content, media_type="text/xml; charset=utf-8", headers=CACHE_HEADERS)


@router.get("/robots.txt", include_in_schema=False)
def robots_txt(request: Request):
    origin = public_origin(request)
    text = "\n".join(
        [
            "User-agent: *",
            "Allow: /",
            "Disallow: /api/",
            "Disallow: /admin/",
            "",
            f"Sitemap: {origin}/sitemap.xml",
            "",
        ]
    )
    return Response(content=text, media_type="text/plain; charset=utf-8")


@router.get("/sitemap.xml", include_in_schema=False)
@router.get("/sitemap-index.xml", include_in_schema=False)
def sitemap_index(request: Request):
    return _xml_response(sitemap_index_xml(public_origin(request)))


@router.get("/sitemap-pages.xml", include_in_schema=False)
def sitemap_pages(request: Request, db: Session = Depends(get_db)):
    entries = build_sitemap_entries(public_origin(request), _indexable_properties(db))
    return _xml_response(entries_to_xml(entries["pages"] + entries["landings"]))


@router.get("/sitemap-properties.xml", include_in_schema=False)
def sitemap_properties(request: Request, db: Session = Depends(get_db)):
    entries = build_sitemap_entries(public_origin(request), _indexable_properties(db))
    return _xml_response(entries_to_xml(entries["properties"]))


@router.get("/sitemap-projects.xml", include_in_schema=False)
def sitemap_projects(request: Request, db: Session = Depends(get_db)):
    entries = build_sitemap_entries(public_origin(request), _indexable_properties(db))
    return _xml_response(entries_to_xml(entries["projects"]))


@router.get("/sitemap-posts.xml", include_in_schema=False)
def sitemap_posts(request: Request, db: Session = Depends(get_db)):
    base = public_origin(request).rstrip("/")
    posts = (
        db.query(Article)
        .filter(Article.status == "published", Article.is_indexable.is_(True))
        .all()
    )
    post_dates = [_date_str(post.updated_at or post.published_at) for post in posts]
    post_dates = [date for date in post_dates if date]
    latest_post_date = sorted(post_dates)[-1] if post_dates else ""
    entries = [
        {
            "loc": f"{base}/tin-tuc",
            "changefreq": "daily",
            "priority": 0.85,
            **({"lastmod": latest_post_date} if latest_post_date else {}),
        }
    ]
    for post in sorted(posts, key=lambda item: (item.published_at or item.updated_at or item.created_at), reverse=True):
        lastmod = _date_str(post.updated_at or post.published_at)
        entries.append(
            {
                "loc": f"{base}/tin-tuc/{quote(str(post.slug or ''), safe='')}",
                "changefreq": "weekly",
                "priority": 0.75,
                **({"lastmod": lastmod} if lastmod else {}),
            }
        )
    return _xml_response(entries_to_xml(entries))


@router.get("/bds-da-nang/{property_slug}")
def legacy_property_redirect(property_slug: str):
    return RedirectResponse(f"/{quote(property_slug, safe='')}", status_code=301)


@router.get("/listings")
def legacy_listings_redirect(db: Session = Depends(get_db), property: str | None = None):
    if property:
        prop = db.query(Property).filter(Property.id == property).first()
        if prop:
            return RedirectResponse(f"/{quote(str(prop.slug or ''), safe='')}", status_code=301)
    return RedirectResponse("/bat-dong-san", status_code=301)


def _make_static_redirect(target: str):
    def handler():
        return RedirectResponse(target, status_code=301)

    return handler


for _source, _target in ALL_REDIRECTS.items():
    router.add_api_route(_source, _make_static_redirect(_target), methods=["GET"], include_in_schema=False)


@router.get("/api/public/pillar-content")
def public_pillar_content(db: Session = Depends(get_db)):
    settings = get_app_settings(db)
    overrides = settings.get("pillar_content_overrides") or {}
    data = {}
    if isinstance(overrides, dict):
        for path, override in overrides.items():
            if not isinstance(override, dict):
                continue
            data[path] = {
                "metaTitle": override.get("metaTitle"),
                "metaDescription": override.get("metaDescription"),
                "h1": override.get("h1"),
                "intro": override.get("intro"),
                "priceNote": override.get("priceNote"),
                "ctaLabel": override.get("ctaLabel"),
                "faqs": override.get("faqs"),
                "updatedAt": override.get("updatedAt"),
            }
    return JSONResponse(
        content=success(data),
        headers={"Cache-Control": "public, max-age=60, s-maxage=60"},
    )


@router.get("/api/public/properties/{property_slug}/share-card")
def public_property_share_card(property_slug: str, request: Request, db: Session = Depends(get_db)):
    prop = find_public_property_by_slug(db, property_slug)
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    origin = public_origin(request)
    settings = get_app_settings(db)
    share_slug = str(prop.slug or property_slug)
    share_url = f"{origin}/p/{quote(share_slug, safe='')}"
    hotline = str(
        settings.get("hotline") or settings.get("phone") or get_hotline(db)
    ).strip()
    zalo_phone = str(settings.get("zalo_phone") or hotline)
    zalo_digits = re.sub(r"\D", "", zalo_phone)
    images = _property_image_urls(db, prop)
    hero_image = images[0] if images else f"{origin}{SITE['ogImage']}"
    if hero_image.startswith("data:"):
        hero_image = _property_image_url(db, prop, origin, 0)
    price = prop.price
    if price and float(price) > 0:
        price_display = (
            f"{_format_num(round(float(price) * 1000, 2))} triệu/tháng"
            if str(prop.transaction_type or "").lower() == "cho thuê"
            else f"{_format_num(price)} tỷ"
        )
    else:
        price_display = "Thương lượng"
    area_display = f"{_format_num(prop.area_m2)} m²" if prop.area_m2 else None
    return JSONResponse(
        content=success(
            {
                "id": prop.id,
                "title": prop.title,
                "priceDisplay": price_display,
                "areaDisplay": area_display,
                "location": prop.location or "Đà Nẵng",
                "type": prop.property_type,
                "heroImage": hero_image,
                "shareUrl": share_url,
                "hotline": hotline,
                "zaloUrl": f"https://zalo.me/{zalo_digits}",
            }
        )
    )


def _format_num(value) -> str:
    try:
        number = float(value or 0)
    except (TypeError, ValueError):
        return str(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:.4f}".rstrip("0").rstrip(".")


@router.get("/property-images/{property_id}/{file_name}", include_in_schema=False)
def property_image_public(
    property_id: str, file_name: str, request: Request, db: Session = Depends(get_db)
):
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop or sale_status_for(prop.status) in ("sold", "hidden"):
        return Response(content="Image not found", status_code=404, media_type="text/plain")
    match = re.match(r"^(\d+)\.jpg$", file_name)
    index = int(match.group(1)) if match else 0
    images = _property_image_urls(db, prop)
    if index >= len(images):
        return Response(content="Image not found", status_code=404, media_type="text/plain")
    raw = images[index]
    data_match = re.match(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", raw or "")
    if not data_match:
        return RedirectResponse(_property_image_url(db, prop, public_origin(request), index), status_code=302)
    import base64

    try:
        payload = base64.b64decode(data_match.group(2))
    except Exception:
        return Response(content="Image not found", status_code=404, media_type="text/plain")
    return Response(
        content=payload,
        media_type=data_match.group(1),
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


@router.get("/p/{property_slug}", include_in_schema=False)
def mini_landing_page(property_slug: str, request: Request, db: Session = Depends(get_db)):
    prop = find_public_property_by_slug(db, property_slug)
    if not prop:
        return RedirectResponse("/", status_code=302)
    dedupe = prop.meta.get("dedupe") if isinstance(prop.meta, dict) else {}
    if isinstance(dedupe, dict) and dedupe.get("status") == "duplicate" and dedupe.get("canonical_property_id"):
        canonical_prop = (
            db.query(Property).filter(Property.id == dedupe["canonical_property_id"]).first()
        )
        if canonical_prop:
            return RedirectResponse(f"/{quote(str(canonical_prop.slug or ''), safe='')}", status_code=302)
    origin = public_origin(request)
    settings = get_app_settings(db)
    hotline = str(settings.get("hotline") or settings.get("phone") or get_hotline(db)).strip()
    share_slug = str(prop.slug or property_slug)
    share_url = f"{origin}/p/{quote(share_slug, safe='')}"
    canonical_url = f"{origin}/{quote(share_slug, safe='')}"
    title = str(prop.title or "")
    if prop.price and float(prop.price) > 0:
        price_text = (
            f"{_format_num(round(float(prop.price) * 1000, 2))} triệu/tháng"
            if str(prop.transaction_type or "").lower() == "cho thuê"
            else f"{_format_num(prop.price)} tỷ"
        )
    else:
        price_text = "Thương lượng"
    area_text = f"{_format_num(prop.area_m2)} m²" if prop.area_m2 else ""
    hero = _property_image_url(db, prop, origin, 0)
    html = (
        '<!doctype html><html lang="vi"><head><meta charset="UTF-8" />'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0" />'
        f"<title>{escape_html(title)} | {escape_html(get_brand_name(db))}</title>"
        f'<link rel="canonical" href="{escape_html(canonical_url)}" />'
        '<meta name="robots" content="noindex, follow" />'
        f'<meta property="og:title" content="{escape_html(title)}" />'
        f'<meta property="og:description" content="{escape_html(price_text)} · {escape_html(area_text)} · {escape_html(prop.location or "")}" />'
        f'<meta property="og:image" content="{escape_html(hero)}" />'
        f'<meta property="og:url" content="{escape_html(share_url)}" />'
        "</head><body>"
        f'<main id="mini-landing"><img src="{escape_html(hero)}" alt="{escape_html(title)}" style="width:100%;height:auto" />'
        f"<h1>{escape_html(title)}</h1>"
        f"<p><strong>Giá:</strong> {escape_html(price_text)}</p>"
        f"<p><strong>Diện tích:</strong> {escape_html(area_text)}</p>"
        f"<p><strong>Vị trí:</strong> {escape_html(prop.location or 'Đà Nẵng')}</p>"
        f'<p><a href="{escape_html(canonical_url)}">Xem chi tiết</a></p>'
        f'<p>Hotline: <a href="tel:{escape_html(re.sub(r"[^+0-9]", "", hotline))}">{escape_html(hotline)}</a></p>'
        "</main></body></html>"
    )
    return Response(
        content=html,
        media_type="text/html; charset=utf-8",
        headers={"Cache-Control": "no-cache"},
    )


MEDIA_FOLDERS = ("blog-covers", "content-images", "agent-avatars")
MEDIA_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif"}
MEDIA_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _serve_media_file(url_path: str) -> FileResponse | None:
    rel = unquote(url_path).lstrip("/")
    parts = rel.split("/")
    if len(parts) != 2 or parts[0] not in MEDIA_FOLDERS:
        return None
    folder, name = parts
    if not MEDIA_NAME_RE.match(name) or ".." in name:
        return None
    suffix = Path(name).suffix.lower()
    if suffix not in MEDIA_EXTENSIONS:
        return None
    root = media_root_dir().resolve()
    candidate = (root / folder / name).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    return FileResponse(
        candidate,
        media_type=mimetypes.guess_type(candidate.name)[0],
        headers={"Cache-Control": "public, max-age=86400"},
    )


def _serve_dist_file(url_path: str) -> FileResponse | None:
    rel = unquote(url_path).lstrip("/")
    if not rel or rel.endswith(".html") or ".." in Path(rel).parts:
        return None
    if rel.startswith("assets/") and Path(rel).name.startswith("server."):
        return None
    dist_dir = (Path(__file__).resolve().parents[3] / "dist").resolve()
    candidate = (dist_dir / rel).resolve()
    try:
        candidate.relative_to(dist_dir)
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    suffix = candidate.suffix.lower()
    if suffix in {".cjs", ".map"}:
        return None
    cache = (
        "public, max-age=31536000, immutable"
        if rel.startswith("assets/")
        else "public, max-age=86400"
    )
    return FileResponse(
        candidate,
        media_type=mimetypes.guess_type(candidate.name)[0],
        headers={"Cache-Control": cache},
    )


@router.get("/{full_path:path}", include_in_schema=False)
def legacy_redirect_fallback(full_path: str, request: Request, db: Session = Depends(get_db)):
    if full_path.startswith("api/") or full_path == "api":
        return JSONResponse(status_code=404, content={"status": "error", "message": "Not found"})
    path = "/" + full_path.strip("/")
    redirect = db.query(Redirect).filter(Redirect.from_path == path).first()
    if redirect:
        return RedirectResponse(redirect.to_path, status_code=redirect.status_code or 301)
    slug = full_path.strip("/").lower()
    if slug and "/" not in slug:
        props = db.query(Property).all()
        for prop in props:
            if str(prop.slug or "").lower() == slug:
                continue
            history = [str(item or "").strip().lower() for item in (prop.slug_history or [])]
            if slug in history:
                return RedirectResponse(f"/{quote(str(prop.slug or ''), safe='')}", status_code=301)

    origin = public_origin(request)
    request_path = normalize_path(path)

    if request_path == "/":
        property_id = str(request.query_params.get("property") or "").strip()
        if property_id:
            target = db.query(Property).filter(Property.id == property_id).first()
            if target and is_public_property(target):
                return RedirectResponse(
                    f"/{quote(str(target.slug or ''), safe='')}", status_code=301
                )

    if is_private_app_path(request_path):
        html = render_private_shell(request_path)
        return Response(
            content=html,
            media_type="text/html; charset=utf-8",
            headers={"Cache-Control": "no-cache"},
        )

    media_response = _serve_media_file(full_path)
    if media_response is not None:
        return media_response

    static_response = _serve_dist_file(full_path)
    if static_response is not None:
        return static_response

    stripped = full_path.strip("/")
    if stripped.startswith(("@", "src/", "node_modules/", ".vite/")) or re.search(
        r"\.[a-z0-9]+$", request_path, re.I
    ):
        raise_error(404, "Not found")

    result = resolve_public_page(
        db,
        origin,
        request_path,
        list(request.query_params.keys()),
    )
    if result["type"] == "redirect":
        return RedirectResponse(result["location"], status_code=result["status"])
    return Response(
        content=result["content"],
        status_code=result["status"],
        media_type="text/html; charset=utf-8",
        headers=result.get("headers") or {},
    )
