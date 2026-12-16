import hashlib
import re
import secrets
import unicodedata
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Body, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import Article, Property, ShortLink, ShortLinkClick, utcnow
from ..responses import raise_error, success
from ..services.analytics import record_event
from ..services.audit import write_audit
from ..services.common import iso_or_none, new_id, parse_iso_datetime, slugify_value
from ..services.properties import sale_status_for
from ..services.site_config import allowed_redirect_domains, get_site_domain
from .seo import public_origin

router = APIRouter()

# Domains cấu hình qua SITE_DOMAIN/SITE_URL — không hard-code tên miền.

STOP_WORDS = {
    "tai", "can", "dat", "nha", "the", "and", "cho", "thue", "ban", "gia",
    "dep", "moi", "sun", "group", "da", "nang", "danang", "khu", "tai", "dinh",
    "cu", "gap", "tam", "huyet", "lien", "ke", "city",
}
ZONE_PATTERNS = [
    (re.compile(r"mai\s*dang\s*cho", re.I), "mdc"),
    (re.compile(r"ba\s*tung", re.I), "batung"),
    (re.compile(r"hoa\s*xuan", re.I), "hoaxuan"),
    (re.compile(r"hoa\s*quy", re.I), "hoaquy"),
    (re.compile(r"fpt\s*city", re.I), "fptcity"),
    (re.compile(r"non\s*nuoc", re.I), "nonnuoc"),
    (re.compile(r"ngu\s*hanh\s*son", re.I), "nguhanhson"),
    (re.compile(r"son\s*tra", re.I), "sontra"),
    (re.compile(r"lien\s*chieu", re.I), "lienchieu"),
    (re.compile(r"cam\s*le", re.I), "camle"),
    (re.compile(r"tho\s*quan", re.I), "thoquan"),
]
TYPE_CODES = {
    "Đất nền": "datnen",
    "Nhà Phố": "nhapho",
    "Căn Hộ": "canho",
    "Shophouse": "shophouse",
    "Biệt thự": "bietthu",
    "Villa": "villa",
}


def _strip_accents(value: str) -> str:
    text = unicodedata.normalize("NFD", str(value or "").lower())
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return text.replace("đ", "d")


def normalize_short_slug(value: str) -> str:
    text = _strip_accents(value)
    text = re.sub(r"[^a-z0-9-]+", "-", text)
    text = re.sub(r"-+", "-", text)
    return text.strip("-")[:32]


def _property_area_suffix(prop: Property) -> str:
    area = float(prop.area_m2 or 0)
    if area > 0:
        return str(round(area))
    tail = re.sub(r"[^a-z0-9]", "", str(prop.id or "").lower())
    return tail[-4:]


def _find_zone_code(*parts: str) -> str | None:
    haystack = _strip_accents(" ".join(part for part in parts if part))
    for pattern, code in ZONE_PATTERNS:
        if pattern.search(haystack):
            return code
    return None


def _initials_from_words(text: str, max_words: int = 3) -> str:
    words = [
        word
        for word in re.split(r"[^a-z0-9]+", _strip_accents(text))
        if len(word) > 2 and word not in STOP_WORDS
    ]
    if len(words) < 2:
        return ""
    return "".join(word[:2] for word in words[:max_words])[:8]


def suggest_property_short_slug(prop: Property) -> str:
    location = str(prop.location or "").strip()
    project = str(prop.project_name or "").strip()
    title = str(prop.title or "").strip()
    suffix = _property_area_suffix(prop)

    zone_code = _find_zone_code(location, project, title)
    if zone_code:
        return normalize_short_slug(f"{zone_code}{suffix}")

    type_code = TYPE_CODES.get(prop.property_type or "", "")
    if type_code:
        return normalize_short_slug(f"{type_code}{suffix}")

    location_initials = _initials_from_words(location)
    if location_initials:
        return normalize_short_slug(f"{location_initials}{suffix}")

    title_initials = _initials_from_words(project or title)
    if title_initials:
        return normalize_short_slug(f"{title_initials}{suffix}")

    compact = normalize_short_slug(title).replace("-", "")[:10]
    id_tail = re.sub(r"[^a-z0-9]", "", str(prop.id or "").lower())[-3:]
    return normalize_short_slug(f"{compact}{id_tail}")


def suggest_blog_short_slug(post_slug: str) -> str:
    base = normalize_short_slug(post_slug)
    return base[:20] if len(base) > 20 else base


def _pick_unique_slug(db: Session, base: str, *, exclude_id: str | None = None) -> str:
    normalized = normalize_short_slug(base) or "link"

    def taken(candidate: str) -> bool:
        query = db.query(ShortLink).filter(ShortLink.slug == candidate)
        if exclude_id:
            query = query.filter(ShortLink.id != exclude_id)
        return query.first() is not None

    if not taken(normalized):
        return normalized
    for index in range(2, 100):
        candidate = f"{normalized}-{index}"[:32]
        if not taken(candidate):
            return candidate
    suffix = secrets.token_hex(2)
    return f"{normalized}-{suffix}"[:32]


def _validate_target_url(raw: str | None, origin: str) -> str:
    trimmed = str(raw or "").strip()
    if not trimmed:
        raise_error(400, "Target URL không được để trống.")
    if trimmed.startswith("/"):
        return trimmed
    try:
        parsed = urlsplit(trimmed)
        _ = parsed.port
    except ValueError:
        raise_error(400, "Target URL không đúng định dạng.")
    if not parsed.scheme or not parsed.netloc:
        raise_error(400, "Target URL không đúng định dạng.")
    if parsed.scheme not in ("http", "https"):
        raise_error(400, "Chỉ chấp nhận giao thức http hoặc https.")
    try:
        origin_host = (urlsplit(origin).hostname or "").lower()
    except ValueError:
        origin_host = ""
    host = (parsed.hostname or "").lower()
    site_domain = get_site_domain()
    allowed = allowed_redirect_domains()
    if (
        host == origin_host
        or host in allowed
        or (site_domain and host.endswith(f".{site_domain}"))
    ):
        return parsed.geturl()
    raise_error(
        400,
        f'Tên miền "{host}" không nằm trong danh sách được phép chuyển hướng (chống Open Redirect).',
    )


def _parse_shortlink_input(body: dict) -> dict:
    raw = body if isinstance(body, dict) else {}

    def pick(*keys):
        for key in keys:
            if key in raw:
                return raw[key]
        return None

    def text(value):
        cleaned = str(value).strip() if value is not None else ""
        return cleaned or None

    return {
        "slug": text(pick("slug")),
        "target_url": str(pick("target_url", "targetUrl") or "").strip(),
        "has_target_url": "target_url" in raw or "targetUrl" in raw,
        "title": text(pick("title")),
        "description": text(pick("description")),
        "entity_type": text(pick("entity_type", "entityType")),
        "entity_id": text(pick("entity_id", "entityId")),
        "campaign": text(pick("campaign")),
        "utm_source": text(pick("utm_source", "utmSource")),
        "utm_medium": text(pick("utm_medium", "utmMedium")),
        "utm_campaign": text(pick("utm_campaign", "utmCampaign")),
        "is_active": (
            bool(pick("is_active"))
            if "is_active" in raw
            else bool(pick("isActive"))
            if "isActive" in raw
            else None
        ),
        "expires_at": pick("expires_at", "expiresAt"),
        "has_expires_at": "expires_at" in raw or "expiresAt" in raw,
        "fields_present": set(raw.keys()),
    }


def _link_resource(link: ShortLink) -> dict:
    return {
        "id": link.id,
        "owner_user_id": link.created_by,
        "created_by_user_id": link.created_by,
    }


def _rewrite_local_target(target_url: str, origin: str) -> str:
    if not target_url or target_url.startswith("/"):
        return target_url
    try:
        parsed = urlsplit(target_url)
    except ValueError:
        return target_url
    if (parsed.hostname or "").lower() not in ("localhost", "127.0.0.1"):
        return target_url
    try:
        base = urlsplit(origin)
    except ValueError:
        return target_url
    if not base.scheme or not base.netloc:
        return target_url
    return urlunsplit((base.scheme, base.netloc, parsed.path, parsed.query, parsed.fragment))


def _serialize_link(
    link: ShortLink, *, click_count: int | None = None, origin: str | None = None
) -> dict:
    effective_target = _rewrite_local_target(link.target_url, origin) if origin else link.target_url
    dto = {
        "id": link.id,
        "slug": link.slug,
        "target_url": effective_target,
        "title": link.title,
        "description": link.description,
        "entity_type": link.entity_type,
        "entity_id": link.entity_id,
        "campaign": link.campaign,
        "utm_source": link.utm_source,
        "utm_medium": link.utm_medium,
        "utm_campaign": link.utm_campaign,
        "is_active": bool(link.is_active),
        "expires_at": iso_or_none(link.expires_at),
        "created_by": link.created_by,
        "created_at": iso_or_none(link.created_at),
        "updated_at": iso_or_none(link.updated_at),
    }
    if origin:
        dto["short_url"] = f"{origin}/s/{link.slug}"
    if click_count is not None:
        dto["click_count"] = click_count
    return dto


def _serialize_click(row: ShortLinkClick) -> dict:
    return {
        "id": row.id,
        "short_link_id": row.short_link_id,
        "device": row.device,
        "browser": row.browser,
        "os": row.os,
        "referer": row.referer,
        "utm_source": row.utm_source,
        "utm_medium": row.utm_medium,
        "utm_campaign": row.utm_campaign,
        "clicked_at": iso_or_none(row.clicked_at),
    }


def _detect_client(user_agent: str) -> tuple[str, str, str]:
    ua = (user_agent or "").lower()
    if any(token in ua for token in ("ipad", "tablet")):
        device = "tablet"
    elif any(token in ua for token in ("mobile", "android", "iphone")):
        device = "mobile"
    else:
        device = "desktop"
    if "zalo" in ua:
        browser = "Zalo"
    elif "fbav" in ua or "fb_iab" in ua:
        browser = "Facebook"
    elif "edg/" in ua:
        browser = "Edge"
    elif "chrome/" in ua and "chromium" not in ua:
        browser = "Chrome"
    elif "firefox/" in ua:
        browser = "Firefox"
    elif "safari/" in ua:
        browser = "Safari"
    else:
        browser = "Other"
    if "android" in ua:
        os_name = "Android"
    elif "iphone" in ua or "ipad" in ua or "ios" in ua:
        os_name = "iOS"
    elif "windows" in ua:
        os_name = "Windows"
    elif "mac os" in ua or "macintosh" in ua:
        os_name = "macOS"
    elif "linux" in ua:
        os_name = "Linux"
    else:
        os_name = "Other"
    return device, browser, os_name


def _hash_ip(ip: str | None) -> str | None:
    if not ip:
        return None
    salt = get_settings().ip_hash_salt
    return hashlib.sha256(f"{salt}:{ip}".encode("utf-8")).hexdigest()


def _append_utm(target_url: str, link: ShortLink) -> str:
    params = {
        "utm_source": link.utm_source or link.campaign,
        "utm_medium": link.utm_medium,
        "utm_campaign": link.utm_campaign,
    }
    params = {key: value for key, value in params.items() if value}
    if not params:
        return target_url
    parts = urlsplit(target_url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    for key, value in params.items():
        query.setdefault(key, value)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def _allocate_slug(db: Session, requested: str | None, title: str | None) -> str:
    raw = str(requested or "").strip().lower()
    if raw:
        slug = slugify_value(raw, max_length=48)
        if not slug:
            raise_error(400, "Mã shortlink không hợp lệ.")
        exists = db.query(ShortLink).filter(ShortLink.slug == slug).first()
        if exists:
            raise_error(409, "Mã shortlink đã tồn tại.")
        return slug
    base = slugify_value(title or "", max_length=40) or "link"
    for _ in range(10):
        candidate = f"{base}-{secrets.token_hex(3)}" if title else secrets.token_urlsafe(6)
        candidate = slugify_value(candidate, max_length=48) or secrets.token_hex(4)
        if not db.query(ShortLink).filter(ShortLink.slug == candidate).first():
            return candidate
    return f"l-{secrets.token_hex(5)}"


@router.get("/api/shortlinks")
def list_shortlinks(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("shortlink.manage")
    params = request.query_params
    rows = db.query(ShortLink).order_by(ShortLink.created_at.desc(), ShortLink.id.desc()).all()
    items = [
        row
        for row in rows
        if ctx.can_access(_link_resource(row), "shortlink.manage")
    ]
    search = str(params.get("search") or "").strip().lower()
    if search:
        items = [
            row
            for row in items
            if search
            in " ".join(
                str(value or "")
                for value in (row.slug, row.title, row.target_url, row.campaign)
            ).lower()
        ]
    active = str(params.get("active") or "").strip().lower()
    if active in ("1", "true", "yes"):
        items = [row for row in items if row.is_active]
    elif active in ("0", "false", "no"):
        items = [row for row in items if not row.is_active]
    mapped = []
    for row in items:
        count = db.query(ShortLinkClick).filter(ShortLinkClick.short_link_id == row.id).count()
        mapped.append(_serialize_link(row, click_count=count))
    return success(mapped)


@router.post("/api/shortlinks")
def create_shortlink(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("shortlink.manage")
    target_url = str(body.get("target_url") or body.get("targetUrl") or "").strip()
    if not target_url or not target_url.startswith(("http://", "https://", "/")):
        raise_error(400, "URL đích không hợp lệ.")
    slug = _allocate_slug(db, body.get("slug"), body.get("title"))
    expires_raw = body.get("expires_at", body.get("expiresAt"))
    expires_at = parse_iso_datetime(expires_raw) if expires_raw else None
    if expires_raw and expires_at is None:
        raise_error(400, "Thời gian hết hạn không hợp lệ.")
    now = utcnow()
    link = ShortLink(
        id=new_id("sl"),
        slug=slug,
        target_url=target_url,
        title=str(body.get("title") or "").strip() or None,
        description=str(body.get("description") or "").strip() or None,
        entity_type=body.get("entity_type"),
        entity_id=body.get("entity_id"),
        campaign=body.get("campaign"),
        utm_source=body.get("utm_source"),
        utm_medium=body.get("utm_medium"),
        utm_campaign=body.get("utm_campaign"),
        is_active=bool(body.get("is_active", True)),
        expires_at=expires_at,
        created_by=ctx.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(link)
    write_audit(
        db,
        ctx.user.id,
        "create",
        "shortlink",
        link.id,
        after={"slug": link.slug, "target_url": link.target_url},
    )
    db.commit()
    db.refresh(link)
    return success(_serialize_link(link, click_count=0))


@router.put("/api/shortlinks/{link_id}")
def update_shortlink(
    link_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("shortlink.manage")
    link = db.query(ShortLink).filter(ShortLink.id == link_id).first()
    if not link:
        raise_error(404, "Không tìm thấy shortlink.")
    if not ctx.can_manage(_link_resource(link), "shortlink.manage"):
        raise_error(403, "Bạn không có quyền cập nhật shortlink này.")
    before = {"slug": link.slug, "is_active": link.is_active, "target_url": link.target_url}
    if "slug" in body and body.get("slug"):
        slug = slugify_value(str(body["slug"]), max_length=48)
        if not slug:
            raise_error(400, "Mã shortlink không hợp lệ.")
        clash = (
            db.query(ShortLink)
            .filter(ShortLink.slug == slug, ShortLink.id != link.id)
            .first()
        )
        if clash:
            raise_error(409, "Mã shortlink đã tồn tại.")
        link.slug = slug
    if "target_url" in body or "targetUrl" in body:
        target_url = str(body.get("target_url", body.get("targetUrl")) or "").strip()
        if not target_url or not target_url.startswith(("http://", "https://", "/")):
            raise_error(400, "URL đích không hợp lệ.")
        link.target_url = target_url
    for field in (
        "title",
        "description",
        "entity_type",
        "entity_id",
        "campaign",
        "utm_source",
        "utm_medium",
        "utm_campaign",
    ):
        if field in body:
            value = body[field]
            link_field = (
                None
                if field in ("title", "description") and not str(value or "").strip()
                else (str(value).strip() if isinstance(value, str) else value)
            )
            setattr(link, field, link_field)
    if "is_active" in body:
        link.is_active = bool(body["is_active"])
    if "expires_at" in body or "expiresAt" in body:
        raw = body.get("expires_at", body.get("expiresAt"))
        if raw in (None, ""):
            link.expires_at = None
        else:
            parsed = parse_iso_datetime(raw)
            if parsed is None:
                raise_error(400, "Thời gian hết hạn không hợp lệ.")
            link.expires_at = parsed
    link.updated_at = utcnow()
    write_audit(
        db,
        ctx.user.id,
        "update",
        "shortlink",
        link.id,
        before=before,
        after={"slug": link.slug, "is_active": link.is_active, "target_url": link.target_url},
    )
    db.commit()
    db.refresh(link)
    count = db.query(ShortLinkClick).filter(ShortLinkClick.short_link_id == link.id).count()
    return success(_serialize_link(link, click_count=count))


@router.delete("/api/shortlinks/{link_id}")
def deactivate_shortlink(
    link_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("shortlink.manage")
    link = db.query(ShortLink).filter(ShortLink.id == link_id).first()
    if not link:
        raise_error(404, "Không tìm thấy shortlink.")
    if not ctx.can_manage(_link_resource(link), "shortlink.manage"):
        raise_error(403, "Bạn không có quyền xóa shortlink này.")
    link.is_active = False
    link.updated_at = utcnow()
    write_audit(db, ctx.user.id, "deactivate", "shortlink", link.id)
    db.commit()
    return success(message="Đã ngừng shortlink.")


@router.get("/api/shortlinks/{link_id}/clicks")
def shortlink_clicks(
    link_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("shortlink.manage")
    link = db.query(ShortLink).filter(ShortLink.id == link_id).first()
    if not link:
        raise_error(404, "Không tìm thấy shortlink.")
    if not ctx.can_access(_link_resource(link), "shortlink.manage"):
        raise_error(403, "Bạn không có quyền xem shortlink này.")
    rows = (
        db.query(ShortLinkClick)
        .filter(ShortLinkClick.short_link_id == link.id)
        .order_by(ShortLinkClick.clicked_at.desc(), ShortLinkClick.id.desc())
        .all()
    )
    return success({"total": len(rows), "items": [_serialize_click(row) for row in rows[:200]]})


def _is_super_shortlink_owner(ctx: AuthContext) -> bool:
    return ctx.scope_for("shortlink.manage") == "all" or ctx.resolved.role_key == "super_admin"


def _owned_admin_link(db: Session, ctx: AuthContext, link_id: str) -> ShortLink:
    link = db.query(ShortLink).filter(ShortLink.id == link_id).first()
    if not link:
        raise_error(404, "Không tìm thấy short link.")
    if not _is_super_shortlink_owner(ctx) and link.created_by != ctx.user.id:
        raise_error(403, "Bạn không có quyền thay đổi short link này.")
    return link


def _click_count(db: Session, link_id: str) -> int:
    return db.query(ShortLinkClick).filter(ShortLinkClick.short_link_id == link_id).count()


@router.get("/api/admin/short-links")
def admin_list_short_links(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("shortlink.manage")
    origin = public_origin(request, db)
    rows = db.query(ShortLink).order_by(ShortLink.updated_at.desc(), ShortLink.id.desc()).all()
    if not _is_super_shortlink_owner(ctx):
        rows = [row for row in rows if row.created_by == ctx.user.id]
    items = [
        _serialize_link(row, click_count=_click_count(db, row.id), origin=origin)
        for row in rows
    ]
    return success(items)


@router.post("/api/admin/short-links")
def admin_create_short_link(
    request: Request,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("shortlink.manage")
    origin = public_origin(request, db)
    parsed = _parse_shortlink_input(body)
    if not parsed["target_url"]:
        raise_error(400, "Thiếu target_url.")
    target_url = _validate_target_url(parsed["target_url"], origin)
    slug = _pick_unique_slug(db, parsed["slug"] or "link")
    expires_at = None
    if parsed["has_expires_at"] and str(parsed["expires_at"] or "").strip():
        expires_at = parse_iso_datetime(parsed["expires_at"])
        if expires_at is None:
            raise_error(400, "Thời gian hết hạn không hợp lệ.")
    now = utcnow()
    link = ShortLink(
        id=new_id("sl"),
        slug=slug,
        target_url=target_url,
        title=parsed["title"],
        description=parsed["description"],
        entity_type=parsed["entity_type"],
        entity_id=parsed["entity_id"],
        campaign=parsed["campaign"],
        utm_source=parsed["utm_source"],
        utm_medium=parsed["utm_medium"] or "short_link",
        utm_campaign=parsed["utm_campaign"] or slug,
        is_active=True if parsed["is_active"] is None else parsed["is_active"],
        expires_at=expires_at,
        created_by=ctx.user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(link)
    write_audit(
        db,
        ctx.user.id,
        "create",
        "shortlink",
        link.id,
        after={"slug": link.slug, "target_url": link.target_url},
    )
    db.commit()
    db.refresh(link)
    return success(_serialize_link(link, click_count=0, origin=origin))


@router.patch("/api/admin/short-links/{link_id}")
def admin_update_short_link(
    link_id: str,
    request: Request,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("shortlink.manage")
    origin = public_origin(request, db)
    raw = body if isinstance(body, dict) else {}
    link = _owned_admin_link(db, ctx, link_id)
    before = {"slug": link.slug, "is_active": link.is_active, "target_url": link.target_url}

    if "slug" in raw:
        incoming = str(raw.get("slug") or "").strip()
        normalized = normalize_short_slug(incoming)
        if normalized and normalized != link.slug:
            link.slug = _pick_unique_slug(db, normalized, exclude_id=link.id)
    if "target_url" in raw or "targetUrl" in raw:
        incoming_url = str(raw.get("target_url", raw.get("targetUrl")) or "").strip()
        if incoming_url:
            link.target_url = _validate_target_url(incoming_url, origin)

    field_aliases = {
        "title": ("title",),
        "description": ("description",),
        "entity_type": ("entity_type", "entityType"),
        "entity_id": ("entity_id", "entityId"),
        "campaign": ("campaign",),
        "utm_source": ("utm_source", "utmSource"),
        "utm_medium": ("utm_medium", "utmMedium"),
        "utm_campaign": ("utm_campaign", "utmCampaign"),
    }
    for field, aliases in field_aliases.items():
        present = next((alias for alias in aliases if alias in raw), None)
        if present is None:
            continue
        value = raw.get(present)
        cleaned = str(value).strip() if value is not None else ""
        setattr(link, field, cleaned or None)

    if "is_active" in raw:
        link.is_active = bool(raw["is_active"])
    elif "isActive" in raw:
        link.is_active = bool(raw["isActive"])

    if "expires_at" in raw or "expiresAt" in raw:
        expires_raw = raw.get("expires_at", raw.get("expiresAt"))
        if expires_raw in (None, ""):
            link.expires_at = None
        else:
            parsed = parse_iso_datetime(expires_raw)
            if parsed is None:
                raise_error(400, "Thời gian hết hạn không hợp lệ.")
            link.expires_at = parsed

    link.updated_at = utcnow()
    write_audit(
        db,
        ctx.user.id,
        "update",
        "shortlink",
        link.id,
        before=before,
        after={"slug": link.slug, "is_active": link.is_active, "target_url": link.target_url},
    )
    db.commit()
    db.refresh(link)
    return success(_serialize_link(link, click_count=_click_count(db, link.id), origin=origin))


@router.delete("/api/admin/short-links/{link_id}")
def admin_delete_short_link(
    link_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("shortlink.manage")
    link = _owned_admin_link(db, ctx, link_id)
    db.query(ShortLinkClick).filter(ShortLinkClick.short_link_id == link.id).delete()
    db.delete(link)
    write_audit(db, ctx.user.id, "delete", "shortlink", link_id)
    db.commit()
    return success()


@router.get("/api/admin/short-links/{link_id}/analytics")
def admin_short_link_analytics(
    link_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("shortlink.manage")
    link = _owned_admin_link(db, ctx, link_id)
    total_clicks = _click_count(db, link.id)
    clicks = (
        db.query(ShortLinkClick)
        .filter(ShortLinkClick.short_link_id == link.id)
        .order_by(ShortLinkClick.clicked_at.desc(), ShortLinkClick.id.desc())
        .limit(100)
        .all()
    )
    by_device: dict[str, int] = {}
    by_browser: dict[str, int] = {}
    by_referer: dict[str, int] = {}
    device_set: set[str] = set()
    for click in clicks:
        device = click.device or "unknown"
        browser = click.browser or "unknown"
        referer = click.referer or ""
        if not referer:
            referer_key = "direct"
        elif "://" not in referer:
            referer_key = referer[:80]
        else:
            try:
                hostname = urlsplit(referer).hostname or ""
            except ValueError:
                hostname = ""
            referer_key = hostname or "direct"
        by_referer[referer_key] = by_referer.get(referer_key, 0) + 1
        by_device[device] = by_device.get(device, 0) + 1
        by_browser[browser] = by_browser.get(browser, 0) + 1
        if click.ip_hash:
            device_set.add(f"{click.ip_hash}:{device}")
    return success(
        {
            "total_clicks": total_clicks,
            "unique_devices": len(device_set),
            "by_device": by_device,
            "by_browser": by_browser,
            "by_referer": by_referer,
            "recent_clicks": [_serialize_click(row) for row in clicks],
        }
    )


def _ensure_entity_shortlink(
    db: Session,
    *,
    entity_type: str,
    entity_id: str,
    target_url: str,
    title: str | None,
    description: str | None,
    suggested_slug: str,
    origin: str,
) -> dict:
    existing = (
        db.query(ShortLink)
        .filter(
            ShortLink.entity_type == entity_type,
            ShortLink.entity_id == entity_id,
            ShortLink.is_active.is_(True),
        )
        .order_by(ShortLink.created_at.asc(), ShortLink.id.asc())
        .first()
    )
    if existing:
        return _serialize_link(existing, click_count=_click_count(db, existing.id), origin=origin)
    now = utcnow()
    slug = _pick_unique_slug(db, suggested_slug or "link")
    link = ShortLink(
        id=new_id("sl"),
        slug=slug,
        target_url=target_url,
        title=title,
        description=description,
        entity_type=entity_type,
        entity_id=entity_id,
        utm_source="share",
        utm_medium="short_link",
        utm_campaign=suggested_slug,
        is_active=True,
        created_by=None,
        created_at=now,
        updated_at=now,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return _serialize_link(link, click_count=0, origin=origin)


@router.get("/api/public/short-links/resolve")
def public_resolve_shortlink(request: Request, db: Session = Depends(get_db)):
    params = request.query_params
    entity_type = str(params.get("entityType") or params.get("entity_type") or "").strip()
    entity_id = str(params.get("entityId") or params.get("entity_id") or "").strip()
    origin = public_origin(request, db)
    if not entity_type or not entity_id:
        raise_error(400, "Thiếu entityType hoặc entityId.")
    if entity_type == "property":
        prop = db.query(Property).filter(Property.id == entity_id).first()
        if not prop or sale_status_for(prop.status) in ("sold", "hidden"):
            raise_error(404, "Không tìm thấy bất động sản.")
        public_slug = str(prop.slug or "").strip().lower() or slugify_value(prop.title or "")
        target_url = f"{origin}/{quote(public_slug, safe='')}"
        title = prop.title
        description = prop.rich_description or prop.description or prop.title
        suggested_slug = suggest_property_short_slug(prop)
    elif entity_type == "blog_post":
        article = (
            db.query(Article)
            .filter(
                Article.slug == entity_id,
                Article.status == "published",
                Article.is_indexable.is_(True),
            )
            .first()
        )
        if not article:
            raise_error(404, "Không tìm thấy bài viết.")
        target_url = f"{origin}/tin-tuc/{article.slug}"
        title = article.title
        description = article.meta_description or article.excerpt
        suggested_slug = suggest_blog_short_slug(article.slug)
    else:
        raise_error(400, "entityType không hỗ trợ.")
    try:
        data = _ensure_entity_shortlink(
            db,
            entity_type=entity_type,
            entity_id=entity_id,
            target_url=target_url,
            title=title,
            description=description,
            suggested_slug=suggested_slug,
            origin=origin,
        )
    except Exception:
        raise_error(500, "Không tạo được short link.")
    return success(data)


@router.get("/s/{slug}")
def redirect_shortlink(slug: str, request: Request, db: Session = Depends(get_db)):
    raw = str(slug or "").strip().lower()
    link = db.query(ShortLink).filter(ShortLink.slug == raw).first()
    now = utcnow()
    if not link or not link.is_active or (link.expires_at and link.expires_at < now):
        raise_error(404, "Liên kết không tồn tại hoặc đã hết hạn.")
    user_agent = request.headers.get("user-agent") or ""
    device, browser, os_name = _detect_client(user_agent)
    client_ip = request.client.host if request.client else None
    click = ShortLinkClick(
        id=new_id("slc"),
        short_link_id=link.id,
        ip_hash=_hash_ip(client_ip),
        user_agent=user_agent or None,
        device=device,
        browser=browser,
        os=os_name,
        referer=request.headers.get("referer"),
        utm_source=link.utm_source or link.campaign,
        utm_medium=link.utm_medium,
        utm_campaign=link.utm_campaign,
        clicked_at=now,
    )
    db.add(click)
    record_event(
        db,
        "shortlink_click",
        entity_type=link.entity_type or "short_link",
        entity_id=link.entity_id or link.id,
        page_path=f"/s/{link.slug}",
        referrer=request.headers.get("referer"),
        utm_source=link.utm_source or link.campaign,
        utm_medium=link.utm_medium,
        utm_campaign=link.utm_campaign,
        device=device,
        metadata={"short_link_id": link.id, "slug": link.slug, "browser": browser, "os": os_name},
        ip_hash=click.ip_hash,
    )
    db.commit()
    origin = public_origin(request, db)
    return RedirectResponse(url=_append_utm(_rewrite_local_target(link.target_url, origin), link), status_code=302)
