import hashlib
import re
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AnalyticsEvent, utcnow
from ..responses import raise_error

EVENT_ALIASES = {
    "phone_click": "call_click",
    "call_click": "call_click",
    "zalo_click": "zalo_click",
    "messenger_click": "messenger_click",
    "generate_lead": "lead_submit",
    "lead_submit": "lead_submit",
    "tool_use": "utility_use",
    "utility_use": "utility_use",
    "property_view": "property_view",
    "article_view": "article_view",
    "utility_view": "utility_view",
    "page_view": "page_view",
    "viewing_book": "viewing_book",
    "booking_submit": "viewing_book",
    "affiliate_click": "affiliate_click",
    "shortlink_click": "shortlink_click",
    "share_click": "share_click",
    "search": "search",
    "cta_click": "cta_click",
    "click_cta": "cta_click",
    "button_click": "cta_click",
    "house_click": "house_click",
    "house_lead_submit": "house_lead_submit",
    "house_lead": "house_lead_submit",
    "life_registration": "life_registration",
    "life_register": "life_registration",
    "game_play": "game_play",
    "game_start": "game_play",
    "game_duration": "game_duration",
    "game_exit": "game_duration",
}

VIEW_EVENT_TYPES = {
    "page_view",
    "property_view",
    "article_view",
    "utility_view",
    "qr_view",
}

CONTACT_EVENT_TYPES = ("call_click", "zalo_click", "messenger_click", "lead_submit", "viewing_book")

PERSONAL_META_KEY_PARTS = (
    "email",
    "phone",
    "full_name",
    "customer_name",
    "contact_name",
    "address",
    "cccd",
    "cmnd",
    "password",
    "token",
    "secret",
)


def sanitize_event_metadata(metadata) -> dict | None:
    if not isinstance(metadata, dict):
        return None

    def _clean(value):
        if isinstance(value, dict):
            cleaned = {}
            for key, item in value.items():
                lowered = str(key or "").lower()
                if any(part in lowered for part in PERSONAL_META_KEY_PARTS):
                    continue
                cleaned_item = _clean(item)
                if cleaned_item is None and item is not None:
                    continue
                cleaned[key] = cleaned_item
            return cleaned
        if isinstance(value, list):
            return [_clean(item) for item in value]
        if isinstance(value, str):
            stripped = value.strip()
            if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", stripped):
                return None
            if re.fullmatch(r"(?:\+?84|0)(?:\d[ .-]?){8,10}", stripped):
                return None
        return value

    result = _clean(metadata)
    return result or None


def normalize_event_type(raw) -> str:
    text = str(raw or "").strip().lower()
    text = re.sub(r"[^a-z0-9_]+", "_", text).strip("_")
    if not text:
        return ""
    return EVENT_ALIASES.get(text, text)[:64]


def detect_device(user_agent: str | None) -> str:
    ua = str(user_agent or "").lower()
    if not ua:
        return "unknown"
    if "ipad" in ua or "tablet" in ua or ("android" in ua and "mobile" not in ua):
        return "tablet"
    if "mobile" in ua or "iphone" in ua or "android" in ua:
        return "mobile"
    return "desktop"


def hash_ip(ip_value: str | None, salt: str | None = None) -> str | None:
    text = str(ip_value or "").strip()
    if not text:
        return None
    effective_salt = salt if salt is not None else get_settings().ip_hash_salt
    return hashlib.sha256(f"{effective_salt}:{text}".encode("utf-8")).hexdigest()


def is_view_event(event_type: str | None) -> bool:
    text = str(event_type or "")
    return text in VIEW_EVENT_TYPES or text.endswith("_view")


SAMPLE_PATTERN = re.compile(r"(dev[-_]?seed|\bseed(?:ed)?\b|\bsample\b|mau-staging)", re.IGNORECASE)
SMOKE_PATTERN = re.compile(r"(\bsmoke\b|smoke[_-]|staging|\btest\b|^test[_-]|\bqa\b|mock)", re.IGNORECASE)
STAGING_HOSTS = ("112.213.87.124", ":3180", "localhost", "127.0.0.1")

UTILITY_KEY_ALIASES = {
    "loan": "tinh-lai-vay",
    "tinh_lai_vay": "tinh-lai-vay",
    "lai-vay": "tinh-lai-vay",
    "tinh-lai-vay": "tinh-lai-vay",
}


def normalize_utility_key(value) -> str | None:
    text = str(value or "").strip().lower()
    if not text:
        return None
    return UTILITY_KEY_ALIASES.get(text, text)


def _is_test_host(value: str) -> bool:
    lowered = str(value or "").strip().lower()
    if not lowered:
        return False
    return any(marker in lowered for marker in STAGING_HOSTS)


def event_provenance(event: AnalyticsEvent) -> str:
    """Phân loại real / sample / smoke / staging — chỉ 'real' được tính vào KPI."""
    metadata = event.meta if isinstance(event.meta, dict) else {}
    if metadata.get("seeded") is True or metadata.get("sample") is True:
        return "sample"
    path = str(event.page_path or metadata.get("landing_page") or "").strip().lower()
    if path.startswith("/mau-staging"):
        return "sample"
    environment = str(getattr(event, "environment", None) or "").strip().lower()
    if environment and environment != "production":
        return "staging"
    if getattr(event, "is_smoke", None) is True:
        return "smoke"
    if getattr(event, "is_internal", None) is True:
        return "staging"
    values = [
        event.session_id,
        event.visitor_id,
        event.utm_source,
        event.utm_medium,
        event.utm_campaign,
    ]
    for key in (
        "slug",
        "deal_id",
        "affiliate_link_slug",
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_content",
        "session_id",
        "smoke",
        "test",
        "host",
    ):
        value = metadata.get(key)
        if value is not None and not isinstance(value, (dict, list)):
            values.append(value)
    joined = " ".join(str(item or "") for item in values).strip()
    if joined and SAMPLE_PATTERN.search(joined):
        return "sample"
    if joined and SMOKE_PATTERN.search(joined):
        return "smoke"
    hosts = [metadata.get("host"), event.referrer]
    if any(_is_test_host(str(host or "")) for host in hosts):
        return "smoke"
    return "real"


CHANNEL_MAP = (
    ("facebook", ("facebook", "fb.", "fb.com", "meta", "messenger")),
    ("zalo", ("zalo",)),
    ("google", ("google", "adwords", "gdn", "seo", "organic")),
    ("tiktok", ("tiktok",)),
    ("youtube", ("youtube", "yt.be")),
)


def _normalize_channel_token(value) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    if _is_test_host(text) or "://" in text or "/" in text:
        return ""
    if SMOKE_PATTERN.search(text) or SAMPLE_PATTERN.search(text):
        return ""
    for channel, markers in CHANNEL_MAP:
        if any(marker in text for marker in markers):
            return channel
    if text in ("direct", "none", "(direct)", "direct traffic"):
        return "direct"
    if text in ("referral", "refer", "referrer"):
        return "referral"
    if text in ("email", "newsletter", "mail"):
        return "email"
    if text in ("cpc", "paid", "paid_search", "paid_social", "social"):
        return text
    return ""


def source_from_event(event: AnalyticsEvent) -> str:
    metadata = event.meta if isinstance(event.meta, dict) else {}
    for candidate in (event.utm_source, metadata.get("source"), metadata.get("utm_source")):
        text = str(candidate or "").strip().lower()
        if not text or _is_test_host(text) or SMOKE_PATTERN.search(text) or SAMPLE_PATTERN.search(text):
            continue
        for channel, markers in CHANNEL_MAP:
            if any(marker in text for marker in markers):
                return channel
        if "://" in text or ":" in text:
            parsed = urlparse(text if "://" in text else f"//{text}")
            host = parsed.netloc.lower() or parsed.hostname or ""
            if host and not _is_test_host(host):
                return host
            continue
        return text[:64]
    referrer = str(event.referrer or "").strip()
    if referrer and not _is_test_host(referrer):
        host = urlparse(referrer).netloc.lower() or referrer.lower()
        if "facebook" in host or host.startswith("fb.") or "fb.com" in host:
            return "facebook"
        if "zalo" in host:
            return "zalo"
        if "google" in host:
            return "google"
        if "tiktok" in host:
            return "tiktok"
        if "youtube" in host:
            return "youtube"
        if host:
            return host[:64]
    return "direct"


def channel_from_event(event: AnalyticsEvent) -> str:
    metadata = event.meta if isinstance(event.meta, dict) else {}
    source = source_from_event(event)
    if source in ("facebook", "zalo", "google", "tiktok", "youtube"):
        return source
    for candidate in (
        metadata.get("channel"),
        metadata.get("utm_medium"),
        event.utm_medium,
    ):
        normalized = _normalize_channel_token(candidate)
        if normalized:
            return normalized
    referrer = str(event.referrer or "").strip()
    if referrer and not _is_test_host(referrer) and source != "direct":
        return "referral"
    return "direct"


def _truncate(value, limit: int = 255) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text[:limit]


def _first(*values):
    for value in values:
        if value not in (None, ""):
            return value
    return None


def build_event_fields(
    body: dict,
    *,
    user_agent: str | None = None,
    referrer_header: str | None = None,
    client_ip: str | None = None,
    query_params=None,
    base: dict | None = None,
    host: str | None = None,
) -> dict:
    payload = dict(base or {})
    if isinstance(body, dict):
        payload.update(body)
    event_type = normalize_event_type(
        _first(payload.get("event_type"), payload.get("eventType"), payload.get("type"))
    )
    if not event_type:
        raise_error(400, "Thiếu loại sự kiện.")

    raw_metadata = _first(
        payload.get("metadata"), payload.get("meta"), payload.get("data"), payload.get("event_data")
    )
    metadata = dict(raw_metadata) if isinstance(raw_metadata, dict) else {}
    for key in (
        "area",
        "area_name",
        "budget",
        "budget_range",
        "property_type",
        "source",
        "channel",
        "property_id",
        "propertyId",
        "article_id",
        "articleId",
        "utility_key",
        "tool_key",
        "tool_id",
        "tool_action",
        "short_link_slug",
        "link_source",
        "form_type",
        "campaign",
        "magnet_slug",
        "landing_page",
        "landingPage",
        "destination",
        "cta_label",
        "cta_location",
        "position",
        "service_key",
        "utm_content",
        "content_id",
        "content_slug",
        "source_article",
        "source_service",
    ):
        if key in payload and payload.get(key) not in (None, "") and key not in metadata:
            metadata[key] = payload[key]

    property_id = _first(
        payload.get("property_id"),
        payload.get("propertyId"),
        metadata.get("property_id"),
        metadata.get("propertyId"),
    )
    article_id = _first(
        payload.get("article_id"),
        payload.get("articleId"),
        metadata.get("article_id"),
        metadata.get("articleId"),
    )
    utility_key = _first(
        payload.get("utility_key"),
        payload.get("utilityKey"),
        payload.get("tool_key"),
        metadata.get("tool_key"),
        metadata.get("tool_id"),
        metadata.get("utility_key"),
    )
    entity_type = _truncate(
        _first(payload.get("entity_type"), payload.get("entityType"), metadata.get("entity_type")),
        64,
    )
    entity_id = _truncate(
        _first(payload.get("entity_id"), payload.get("entityId"), metadata.get("entity_id")),
        128,
    )
    if not entity_id:
        if property_id not in (None, ""):
            entity_type, entity_id = "property", _truncate(property_id, 128)
        elif article_id not in (None, ""):
            entity_type, entity_id = "article", _truncate(article_id, 128)
        elif utility_key not in (None, ""):
            entity_type, entity_id = "utility", _truncate(utility_key, 128)

    if host and _is_test_host(host) and not metadata.get("host"):
        metadata["host"] = str(host).strip().lower()[:128]

    query = query_params or {}
    utm_source = _first(
        payload.get("utm_source"),
        payload.get("utmSource"),
        metadata.get("utm_source"),
        query.get("utm_source"),
    )
    utm_medium = _first(
        payload.get("utm_medium"),
        payload.get("utmMedium"),
        metadata.get("utm_medium"),
        query.get("utm_medium"),
    )
    utm_campaign = _first(
        payload.get("utm_campaign"),
        payload.get("utmCampaign"),
        metadata.get("utm_campaign"),
        query.get("utm_campaign"),
    )
    page_path = _first(
        payload.get("page_path"),
        payload.get("pagePath"),
        metadata.get("page_path"),
        metadata.get("pagePath"),
    )
    session_id = _first(
        payload.get("session_id"),
        payload.get("sessionId"),
        metadata.get("session_id"),
        query.get("session_id"),
    )
    visitor_id = _first(
        payload.get("visitor_id"),
        payload.get("visitorId"),
        metadata.get("visitor_id"),
        query.get("visitor_id"),
    )
    device_raw = _first(payload.get("device"), metadata.get("device"))
    device = (
        _truncate(device_raw, 32).lower()
        if device_raw
        else detect_device(user_agent)
    )
    site_key = _truncate(
        _first(payload.get("site_key"), payload.get("siteKey")), 32
    ) or "bds"

    return {
        "event_type": event_type,
        "site_key": site_key,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "page_path": _truncate(page_path, 1024),
        "referrer": _truncate(
            _first(payload.get("referrer"), metadata.get("referrer"), referrer_header), 2048
        ),
        "utm_source": _truncate(utm_source, 128),
        "utm_medium": _truncate(utm_medium, 128),
        "utm_campaign": _truncate(utm_campaign, 128),
        "device": device,
        "metadata": sanitize_event_metadata(metadata or None),
        "ip_hash": hash_ip(client_ip),
        "session_id": _truncate(session_id, 128),
        "visitor_id": _truncate(visitor_id, 128),
        "user_id": None,
    }


def record_event(
    db: Session,
    event_type: str,
    *,
    site_key: str = "bds",
    entity_type: str | None = None,
    entity_id: str | None = None,
    page_path: str | None = None,
    referrer: str | None = None,
    utm_source: str | None = None,
    utm_medium: str | None = None,
    utm_campaign: str | None = None,
    device: str | None = None,
    metadata: dict | None = None,
    ip_hash: str | None = None,
    session_id: str | None = None,
    visitor_id: str | None = None,
    user_id: str | None = None,
) -> AnalyticsEvent:
    event = AnalyticsEvent(
        occurred_at=utcnow(),
        site_key=site_key,
        session_id=session_id,
        visitor_id=visitor_id,
        user_id=user_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        page_path=page_path,
        referrer=referrer,
        utm_source=utm_source,
        utm_medium=utm_medium,
        utm_campaign=utm_campaign,
        device=device,
        meta=sanitize_event_metadata(metadata),
        ip_hash=ip_hash,
    )
    db.add(event)
    return event
