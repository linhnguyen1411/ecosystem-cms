"""Landing thương hiệu mẹ House & Life — nội dung SSR, form tách House/Life, sàn game, đo lường."""

from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from ..models import AnalyticsEvent, HouseAndLifeRegistration, utcnow
from ..responses import raise_error
from . import deal_vault
from .analytics import (
    build_event_fields,
    detect_device,
    event_provenance,
    normalize_event_type,
    record_event,
    source_from_event,
)
from .common import saigon_iso
from .site_config import (
    get_brand_name,
    get_house_crm_webhook_url,
    get_house_site_url,
    get_hotline,
    get_landing_service_urls,
    get_landing_url,
    hotline_is_configured,
    hotline_tel,
    zalo_url,
)
from .utilities import list_utility_rows, serialize_utility

ROOT_DIR = Path(__file__).resolve().parents[3]
STATIC_DIR = Path(__file__).resolve().parents[1] / "static" / "house_and_life"
TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "templates" / "house_and_life.html"
GAMES_FILE = ROOT_DIR / "content" / "house-and-life" / "games.json"

LANDING_PATH = "/house-and-life"
LANDING_SITE_KEY = "houseandlife"
DEAL_PLACEMENT = "houseandlife:trang-chinh"
MAIN_SLOGAN = "More than living."
POSITIONING = "Kiến tạo giá trị sống, từ ngôi nhà đến cuộc sống mỗi ngày."
HERO_DESCRIPTION = (
    "Kiến tạo giá trị sống, từ ngôi nhà đến cuộc sống mỗi ngày. "
    "House giúp gia đình bạn chọn nhà đất Nam Đà Nẵng với thông tin rõ ràng; "
    "Life đồng hành sau ngày về nhà mới — học tập, thể thao, bữa ăn và những phút thư giãn."
)
SEO_TITLE_SUFFIX = "Nhà đất Nam Đà Nẵng & tiện ích gia đình"
SEO_DESCRIPTION = (
    "House & Life giúp gia đình chọn nhà đất Nam Đà Nẵng (trọng tâm Nam Hòa Xuân) "
    "với giá và pháp lý kiểm chứng, cùng tiện ích gia đình cho học tập, thể thao, "
    "bữa ăn và thư giãn."
)
HOUSE_SLOGAN = "Vững tâm an cư, kiến tạo tương lai"
PRICE_ARTICLE_PATH = "/tin-tuc/gia-dat-nam-hoa-xuan-ngan-sach-3-5-4-ty"
DEFAULT_HOTLINE = "0947 92 43 43"
DEFAULT_HOTLINE_TEL = "+84947924343"
DEFAULT_ZALO_URL = "https://zalo.me/0947924343"

UTILITY_KEYS = ("loan", "transfer-tax", "price-per-m2")
UTILITY_TITLES = {
    "loan": "Tính tiền trả hằng tháng",
    "transfer-tax": "Tính thuế phí sang tên",
    "price-per-m2": "Tính giá mỗi m²",
}
UTILITY_DESCRIPTIONS = {
    "loan": "Ước tính khoản trả hằng tháng khi vay mua nhà theo dư nợ giảm dần.",
    "transfer-tax": "Ước tính lệ phí trước bạ và thuế thu nhập cá nhân khi mua nhà đất.",
    "price-per-m2": "Ước tính giá mỗi m² từ giá bán và diện tích.",
}
UTILITY_NOTES = {
    "loan": "Kết quả tham khảo, lãi suất thực tế tùy ngân hàng.",
    "transfer-tax": "Ước tính theo quy định hiện hành, chi phí thật tùy hồ sơ.",
    "price-per-m2": "Kết quả tham khảo theo giá và diện tích bạn nhập.",
}

JOURNEY_STAGES = (
    {
        "key": "chuan-bi",
        "title": "Tính tiền trước khi mua",
        "summary": "Vay bao nhiêu, mỗi tháng trả bao nhiêu, thuế phí sang tên hết bao nhiêu.",
    },
    {
        "key": "chon-khu-vuc",
        "title": "Chọn khu để ở",
        "summary": "Nam Hòa Xuân có gì: trường học, chợ, sân thể thao, đường đi làm.",
    },
    {
        "key": "chuyen-vao-nha-moi",
        "title": "Dọn vào nhà mới",
        "summary": "Đồ cần mua trước, ngày chuyển nhà, việc cần làm tuần đầu.",
    },
    {
        "key": "song-cung-gia-dinh",
        "title": "Sống cùng gia đình",
        "summary": "Con học, bố mẹ vận động, bữa cơm ngon, cuối tuần thư giãn.",
    },
)

LIFE_SERVICES = (
    {
        "key": "varena",
        "name": "V-Arena",
        "default_status": "Sắp ra mắt",
        "description": "Quản lý câu lạc bộ cầu lông, chia tiền sân, ghi trận đấu.",
        "icon": "arena",
    },
    {
        "key": "iqkids",
        "name": "IQ Kids",
        "default_status": "Sắp ra mắt",
        "description": "Bài học và trò chơi giúp trẻ vừa học vừa chơi.",
        "icon": "kids",
    },
    {
        "key": "nongsan",
        "name": "Nông Sản Xanh",
        "default_status": "Sắp ra mắt",
        "description": "Rau củ theo mùa từ nông trại đến bữa cơm nhà.",
        "icon": "farm",
    },
    {
        "key": "giaitri",
        "name": "Giải trí",
        "default_status": "Sắp ra mắt",
        "description": "Game nhẹ chơi ngay trên điện thoại, không cần cài đặt.",
        "icon": "game",
    },
)

ALLOWED_LIFE_SERVICE_KEYS = tuple(item["key"] for item in LIFE_SERVICES)
HOUSE_AREAS = ("Nam Hòa Xuân", "Hòa Xuân", "Nam Đà Nẵng", "Khu vực khác")
HOUSE_BUDGETS = ("Dưới 1 tỷ", "1 - 2 tỷ", "2 - 3 tỷ", "3 - 5 tỷ", "Trên 5 tỷ")
HOUSE_PROPERTY_TYPES = ("Nhà phố", "Đất nền", "Căn hộ", "Khác")
CONTACT_CHANNELS = ("phone", "zalo", "email")
CHANNEL_LABELS = {"phone": "Điện thoại", "zalo": "Zalo", "email": "Email"}

PHONE_RE = re.compile(r"^(?:\+?84|0)(?:\d[ .-]?){8,10}$")
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
ASSET_SAFE_RE = re.compile(r"^[A-Za-z0-9._/-]+$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,63}$")
PREVIEW_HOST_MARKERS = (
    "112.213.87.124",
    ":3180",
    "localhost",
    "127.0.0.1",
    "staging",
    "test",
    ".local",
)

ASSUMPTION_LABELS = {
    "interest_method": "Cách tính lãi",
    "default_annual_interest_rate": "Lãi suất mặc định",
    "default_term_months": "Thời hạn vay mặc định",
    "transfer_registration_fee_rate": "Lệ phí trước bạ",
    "personal_income_tax_rate": "Thuế thu nhập cá nhân",
    "notary_fee_rate": "Phí công chứng",
    "land_registration_fee_vnd": "Lệ phí đăng ký đất đai",
    "declared_value_basis": "Cơ sở tính thuế phí",
    "price_unit": "Đơn vị giá",
    "area_unit": "Đơn vị diện tích",
    "note": "Ghi chú",
}


def is_preview_host(host: str | None) -> bool:
    lowered = str(host or "").strip().lower()
    if not lowered:
        return False
    if any(marker in lowered for marker in PREVIEW_HOST_MARKERS):
        return True
    host_only = lowered.split(":")[0]
    return host_only in ("::1",) or host_only.startswith(("10.", "192.168.", "172.16.", "172.17.", "172.18."))


def landing_base_url(request_origin: str = "", configured: str = "") -> str:
    origin = (request_origin or "").strip().rstrip("/")
    if configured:
        return configured.rstrip("/")
    return f"{origin}{LANDING_PATH}" if origin else LANDING_PATH


def with_utm(
    url: str,
    *,
    content: str,
    campaign: str = "house_and_life",
    source: str = LANDING_SITE_KEY,
    medium: str = "landing",
) -> str:
    parts = urllib.parse.urlsplit(str(url or "").strip())
    query = dict(urllib.parse.parse_qsl(parts.query, keep_blank_values=True))
    query.update(
        {
            "utm_source": source,
            "utm_medium": medium,
            "utm_campaign": campaign,
            "utm_content": content,
        }
    )
    return urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urllib.parse.urlencode(query), parts.fragment)
    )


def _vn_date(value) -> str:
    if not value:
        return "—"
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return "—"
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    local = parsed.astimezone(timezone(timedelta(hours=7)))
    return local.strftime("%d/%m/%Y")


def _format_assumption_value(key: str, value) -> str:
    if key == "default_annual_interest_rate":
        return f"{value}%/năm"
    if key == "default_term_months":
        return f"{value} tháng"
    if key in ("transfer_registration_fee_rate", "personal_income_tax_rate", "notary_fee_rate"):
        try:
            return f"{float(value) * 100:g}%"
        except (TypeError, ValueError):
            return str(value)
    if key == "land_registration_fee_vnd":
        try:
            return f"{int(float(value)):,.0f} đ".replace(",", ".")
        except (TypeError, ValueError):
            return str(value)
    return str(value)


def _utility_record(row: dict, title: str) -> dict:
    assumptions_raw = row.get("assumptions") if isinstance(row.get("assumptions"), dict) else {}
    assumptions = []
    for key, value in assumptions_raw.items():
        if key == "note":
            continue
        if isinstance(value, (dict, list)):
            continue
        assumptions.append(
            {
                "label": ASSUMPTION_LABELS.get(key, key),
                "value": _format_assumption_value(key, value),
            }
        )
    key = row["key"]
    return {
        "key": key,
        "title": title,
        "name": row.get("name") or title,
        "description": UTILITY_DESCRIPTIONS.get(key) or row.get("description") or "",
        "formula_version": row.get("formula_version") or "",
        "updated_label": _vn_date(row.get("updated_at")),
        "assumptions": assumptions,
        "note": UTILITY_NOTES.get(key) or str(
            assumptions_raw.get("note")
            or "Kết quả chỉ để tham khảo, không phải cam kết lãi suất hay chi phí thực tế."
        ),
        "defaults": {
            "annual_interest_rate": assumptions_raw.get("default_annual_interest_rate", 8.5),
            "term_months": assumptions_raw.get("default_term_months", 240),
        },
    }


def utilities_config(db: Session) -> list[dict]:
    rows = {row.key: serialize_utility(row) for row in list_utility_rows(db)}
    output = []
    for key in UTILITY_KEYS:
        row = rows.get(key)
        if not row:
            continue
        output.append(_utility_record(row, UTILITY_TITLES.get(key, row.get("name") or key)))
    return output


def _validated_games() -> list[dict]:
    if not GAMES_FILE.is_file():
        return []
    try:
        raw = json.loads(GAMES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    entries = raw.get("games") if isinstance(raw, dict) else []
    games: list[dict] = []
    for item in entries if isinstance(entries, list) else []:
        if not isinstance(item, dict):
            continue
        slug = str(item.get("slug") or "").strip().lower()
        name = str(item.get("name") or "").strip()
        if not SLUG_RE.match(slug) or not name:
            continue
        checks = item.get("checks") if isinstance(item.get("checks"), dict) else {}
        required_checks = (
            "rights_checked",
            "audio_image_rights_checked",
            "mobile_checked",
            "age_checked",
            "ads_checked",
            "data_checked",
        )
        if not all(checks.get(key) is True for key in required_checks):
            continue
        entry = str(item.get("entry") or "").strip()
        if not entry or ".." in entry or not ASSET_SAFE_RE.match(entry):
            continue
        entry_file = (STATIC_DIR / "assets" / "games" / entry).resolve()
        try:
            entry_file.relative_to((STATIC_DIR / "assets" / "games").resolve())
        except ValueError:
            continue
        if not entry_file.is_file():
            continue
        try:
            age_min = max(3, int(item.get("age_min") or 13))
        except (TypeError, ValueError):
            age_min = 13
        games.append(
            {
                "slug": slug,
                "name": name,
                "description": str(item.get("description") or "")[:240],
                "age_label": f"Từ {age_min} tuổi",
                "frame_url": f"{LANDING_PATH}/game/{slug}",
                "copyright_note": str(item.get("copyright_note") or "")[:240],
                "entry_file": entry_file,
            }
        )
    return games


def load_games_catalog() -> dict:
    games = [
        {
            "slug": game["slug"],
            "name": game["name"],
            "description": game["description"],
            "age_label": game["age_label"],
            "frame_url": game["frame_url"],
            "copyright_note": game["copyright_note"],
        }
        for game in _validated_games()
    ]
    return {"status": "ready" if games else "pending_prompt_file", "games": games}


def resolve_game_entry(slug: str) -> Path | None:
    target = str(slug or "").strip().lower()
    for game in _validated_games():
        if game["slug"] == target:
            return game["entry_file"]
    return None


def _services_config() -> list[dict]:
    urls = get_landing_service_urls()
    games = load_games_catalog()
    result = []
    for spec in LIFE_SERVICES:
        key = spec["key"]
        url = str(urls.get(key) or "").strip()
        if key == "giaitri":
            has_games = games["status"] == "ready" and bool(games["games"])
            is_open = bool(url) or has_games
            status_label = "Chơi ngay" if is_open else spec["default_status"]
            href = url or (f"{LANDING_PATH}#game-floor" if has_games else "")
            cta = "Chơi ngay" if is_open else ""
        else:
            is_open = bool(url)
            status_label = "Đang hoạt động" if is_open else spec["default_status"]
            href = url
            cta = "Khám phá" if is_open else ""
        result.append(
            {
                "key": key,
                "name": spec["name"],
                "description": spec["description"],
                "topics": [],
                "icon": spec["icon"],
                "status_label": status_label,
                "href": href,
                "external": bool(href.startswith(("http://", "https://"))),
                "cta": cta,
                "is_open": is_open,
                "games": games["games"] if key == "giaitri" else [],
            }
        )
    return result


def _stage_for_article(article: dict) -> str:
    service_key = str(article.get("service_key") or "")
    slug = str(article.get("slug") or "")
    if "chuyen-nha" in slug or "chuyen-vao" in slug or service_key == "nongsan":
        return "chuyen-vao-nha-moi"
    if service_key in ("iqkids", "varena"):
        return "song-cung-gia-dinh"
    return "chon-khu-vuc"


def articles_config() -> list[dict]:
    from .satellite_content import validated_articles

    try:
        articles = validated_articles()["articles"]
    except Exception:  # noqa: BLE001
        articles = []
    service_names = {item["key"]: item["name"] for item in LIFE_SERVICES}
    items = []
    for article in articles:
        status = str(article.get("approval_status") or "pending").strip().lower()
        if status != "approved":
            continue
        service_key = str(article.get("service_key") or "")
        stage_key = _stage_for_article(article)
        items.append(
            {
                "title": str(article.get("title") or ""),
                "excerpt": str(article.get("excerpt") or ""),
                "service_key": service_key,
                "service_name": service_names.get(service_key, "House & Life"),
                "stage_key": stage_key,
                "stage_title": next(
                    (row["title"] for row in JOURNEY_STAGES if row["key"] == stage_key),
                    "Sống cùng gia đình",
                ),
                "published_at": str(article.get("updated_at") or article.get("published_at") or ""),
            }
        )
    return items


def public_config(db: Session, *, origin: str = "", path: str = LANDING_PATH) -> dict:
    host = urllib.parse.urlsplit(origin).hostname or ""
    preview = is_preview_host(host)
    brand = get_brand_name(db)
    hotline = get_hotline(db) if hotline_is_configured(db) else ""
    house_url = get_house_site_url(db)
    configured_landing = get_landing_url(db)
    canonical = landing_base_url(origin, configured_landing)
    deals_payload, _etag = deal_vault.build_widget(db, DEAL_PLACEMENT)
    games = load_games_catalog()
    services = _services_config()
    utilities = utilities_config(db)
    articles = articles_config()
    base_origin = urllib.parse.urlsplit(canonical)
    site_origin = f"{base_origin.scheme}://{base_origin.netloc}" if base_origin.scheme else origin
    og_image = f"{site_origin}{LANDING_PATH}/assets/hero-home.webp" if site_origin else f"{LANDING_PATH}/assets/hero-home.webp"
    return {
        "brand": brand,
        "main_slogan": MAIN_SLOGAN,
        "positioning": POSITIONING,
        "house_slogan": HOUSE_SLOGAN,
        "hero_description": HERO_DESCRIPTION,
        "path": path,
        "origin": origin,
        "canonical": canonical,
        "is_preview": preview,
        "hotline": hotline,
        "hotline_tel": hotline_tel(hotline) if hotline else "",
        "zalo_url": zalo_url(db) if hotline else "",
        "house": {
            "site_url": house_url,
            "links": {
                "header": with_utm(house_url, content="header_tim_nha_dat"),
                "hero": with_utm(house_url, content="hero_xem_nha_dat"),
                "door": with_utm(house_url, content="cua_house"),
                "footer": with_utm(house_url, content="footer_nha_dat"),
                "utility": with_utm(house_url, content="ket_qua_tien_ich"),
                "price_data": with_utm(
                    f"{house_url.rstrip('/')}/nam-hoa-xuan/gia-dat",
                    content="gia_dat_nam_hoa_xuan",
                ),
            },
            "slogan": HOUSE_SLOGAN,
        },
        "utilities": utilities,
        "services": services,
        "games": games,
        "articles": articles,
        "deals": {
            "placement": DEAL_PLACEMENT,
            "payload": deals_payload,
            "empty": not bool(deals_payload.get("items")),
            "show_block": bool(deals_payload.get("items")) or preview,
            "disclosure": deals_payload.get("disclosure") or deal_vault.DISCLOSURE,
        },
        "forms": {
            "house_crm_connected": bool(get_house_crm_webhook_url()),
            "house_test_mode": bool(get_house_crm_webhook_url()) is False,
            "preview": preview,
        },
        "seo": {
            "title": f"{brand} — {MAIN_SLOGAN} | {SEO_TITLE_SUFFIX}",
            "description": SEO_DESCRIPTION,
            "canonical": canonical,
            "robots": "noindex,nofollow" if preview else "index,follow",
            "og_image": og_image,
            "json_ld": [
                {
                    "@context": "https://schema.org",
                    "@type": "Organization",
                    "name": brand,
                    "url": site_origin or canonical,
                    "logo": (
                        f"{site_origin}{LANDING_PATH}/assets/favicon-192.png"
                        if site_origin
                        else f"{LANDING_PATH}/assets/favicon-192.png"
                    ),
                    "slogan": MAIN_SLOGAN,
                    "description": POSITIONING,
                    **(
                        {"contactPoint": [{"@type": "ContactPoint", "telephone": hotline, "contactType": "customer service"}]}
                        if hotline
                        else {}
                    ),
                },
                {
                    "@context": "https://schema.org",
                    "@type": "WebSite",
                    "name": brand,
                    "url": site_origin or canonical,
                    "inLanguage": "vi-VN",
                    "description": POSITIONING,
                },
            ],
        },
    }


def render_landing_html(db: Session, *, origin: str = "", path: str = LANDING_PATH) -> str:
    config = public_config(db, origin=origin, path=path)
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    house_url = (config["house"]["site_url"] or "https://bdsnamdanang.vn").rstrip("/")
    price_article_url = f"{house_url}{PRICE_ARTICLE_PATH}"
    hotline = config.get("hotline") or DEFAULT_HOTLINE
    hotline_tel = config.get("hotline_tel") or DEFAULT_HOTLINE_TEL
    zalo = config.get("zalo_url") or DEFAULT_ZALO_URL
    config_json = json.dumps(
        {
            "siteKey": LANDING_SITE_KEY,
            "houseUrl": house_url,
            "priceArticleUrl": price_article_url,
            "eventApi": "/api/public/events",
            "utilityApi": "/api/public/utilities",
            "hotline": hotline,
            "hotlineTel": hotline_tel,
            "zaloUrl": zalo,
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")
    json_ld = json.dumps(config["seo"]["json_ld"], ensure_ascii=False).replace("</", "<\\/")
    replacements = {
        "BRAND": html.escape(config["brand"]),
        "TITLE": html.escape(config["seo"]["title"]),
        "META_DESCRIPTION": html.escape(config["seo"]["description"]),
        "CANONICAL": html.escape(config["seo"]["canonical"]),
        "ROBOTS": html.escape(config["seo"]["robots"]),
        "OG_IMAGE": html.escape(config["seo"]["og_image"]),
        "JSON_LD": json_ld,
        "HOUSE_URL": html.escape(house_url, quote=True),
        "PRICE_ARTICLE_URL": html.escape(price_article_url, quote=True),
        "HOTLINE_LABEL": html.escape(hotline),
        "HOTLINE_TEL": html.escape(hotline_tel, quote=True),
        "ZALO_URL": html.escape(zalo, quote=True),
        "CONFIG_JSON": config_json,
    }
    for token, value in replacements.items():
        template = template.replace("{{" + token + "}}", value)
    return template


def validate_form_guard(payload: dict) -> None:
    if not isinstance(payload, dict):
        raise_error(400, "Dữ liệu gửi lên không hợp lệ.")
    if str(payload.get("website") or "").strip():
        raise_error(400, "Không thể gửi biểu mẫu. Vui lòng thử lại.")
    elapsed_raw = payload.get("elapsed_ms")
    if elapsed_raw is not None and str(elapsed_raw).strip() != "":
        try:
            elapsed = int(float(str(elapsed_raw)))
        except (TypeError, ValueError):
            raise_error(400, "Thời gian gửi biểu mẫu không hợp lệ.")
        if elapsed < 1200:
            raise_error(400, "Bạn gửi biểu mẫu quá nhanh. Vui lòng thử lại.")
        if elapsed > 24 * 60 * 60 * 1000:
            raise_error(400, "Phiên biểu mẫu đã hết hạn. Vui lòng tải lại trang.")


def validate_phone(value: str) -> bool:
    text = str(value or "").strip()
    return bool(text) and bool(PHONE_RE.match(text)) and 9 <= len(re.sub(r"\D", "", text)) <= 11


def validate_house_lead(payload: dict) -> dict:
    validate_form_guard(payload)
    area = str(payload.get("area") or "").strip()
    budget = str(payload.get("budget") or "").strip()
    property_type = str(payload.get("property_type") or "").strip()
    phone = str(payload.get("phone") or payload.get("zalo") or "").strip()
    consent = payload.get("consent")
    errors = []
    if not area:
        errors.append("Vui lòng chọn khu vực.")
    if not budget:
        errors.append("Vui lòng chọn ngân sách.")
    if not property_type:
        errors.append("Vui lòng chọn loại nhà/đất.")
    if not validate_phone(phone):
        errors.append("Số điện thoại/Zalo chưa đúng định dạng.")
    if consent is not True and str(consent).strip().lower() not in ("true", "1", "on", "yes"):
        errors.append("Cần đồng ý để được liên hệ.")
    if errors:
        raise_error(400, " ".join(errors))
    return {
        "area": area[:120],
        "budget": budget[:120],
        "property_type": property_type[:120],
        "phone": phone[:40],
        "consent": True,
        "note": str(payload.get("note") or "").strip()[:500],
        "source": str(payload.get("source") or LANDING_SITE_KEY)[:64],
        "utm_source": str(payload.get("utm_source") or "")[:128],
        "utm_medium": str(payload.get("utm_medium") or "")[:128],
        "utm_campaign": str(payload.get("utm_campaign") or "")[:128],
        "page_path": str(payload.get("page_path") or LANDING_PATH)[:1024],
    }


def validate_life_registration(payload: dict) -> dict:
    validate_form_guard(payload)
    service_key = str(payload.get("service_key") or "").strip().lower()
    channel = str(payload.get("contact_channel") or "").strip().lower()
    contact = str(payload.get("contact_value") or "").strip()
    consent = payload.get("consent")
    errors = []
    if service_key not in ALLOWED_LIFE_SERVICE_KEYS:
        errors.append("Vui lòng chọn dịch vụ quan tâm.")
    if channel not in CONTACT_CHANNELS:
        errors.append("Vui lòng chọn kênh liên hệ.")
    if channel == "email":
        if not EMAIL_RE.match(contact):
            errors.append("Email chưa đúng định dạng.")
    elif channel in ("phone", "zalo"):
        if not validate_phone(contact):
            errors.append("Số điện thoại/Zalo chưa đúng định dạng.")
    else:
        if not contact:
            errors.append("Vui lòng nhập thông tin liên hệ.")
    if consent is not True and str(consent).strip().lower() not in ("true", "1", "on", "yes"):
        errors.append("Cần đồng ý nhận tin để đăng ký.")
    if errors:
        raise_error(400, " ".join(errors))
    return {
        "service_key": service_key,
        "contact_channel": channel,
        "contact_value": contact[:200],
        "consent": True,
        "source": str(payload.get("source") or LANDING_SITE_KEY)[:64],
        "utm_source": str(payload.get("utm_source") or "")[:128],
        "utm_medium": str(payload.get("utm_medium") or "")[:128],
        "utm_campaign": str(payload.get("utm_campaign") or "")[:128],
        "page_path": str(payload.get("page_path") or LANDING_PATH)[:1024],
    }


def forward_house_lead(lead: dict) -> tuple[bool, str]:
    endpoint = get_house_crm_webhook_url()
    if not endpoint:
        return False, "not_configured"
    data = json.dumps(
        {**lead, "form_type": "house_and_life_house", "channel": "website"},
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        endpoint,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "HouseAndLifeLanding/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
            return 200 <= response.status < 300, f"http_{response.status}"
    except (urllib.error.URLError, TimeoutError, ValueError):
        return False, "forward_failed"


def landing_event_fields(
    body: dict,
    *,
    event_type: str,
    metadata: dict,
    user_agent: str | None,
    referrer: str | None,
    client_ip: str | None,
    query_params=None,
    host: str | None,
) -> dict:
    payload = {
        **body,
        "event_type": event_type,
        "site_key": LANDING_SITE_KEY,
        "entity_type": "landing",
        "entity_id": LANDING_SITE_KEY,
        "metadata": {**(body.get("metadata") if isinstance(body.get("metadata"), dict) else {}), **metadata},
    }
    fields = build_event_fields(
        payload,
        user_agent=user_agent,
        referrer_header=referrer,
        client_ip=client_ip,
        query_params=query_params,
        host=host,
    )
    fields["site_key"] = LANDING_SITE_KEY
    return fields


def record_landing_event(
    db: Session,
    *,
    event_type: str,
    request,
    body: dict | None = None,
    metadata: dict | None = None,
    entity_type: str = "landing",
    entity_id: str = LANDING_SITE_KEY,
) -> AnalyticsEvent:
    payload = dict(body or {})
    normalized = normalize_event_type(event_type)
    fields = landing_event_fields(
        payload,
        event_type=normalized,
        metadata=metadata or {},
        user_agent=request.headers.get("user-agent"),
        referrer=request.headers.get("referer"),
        client_ip=request.client.host if request.client else None,
        query_params=request.query_params,
        host=request.headers.get("host"),
    )
    fields["entity_type"] = entity_type
    fields["entity_id"] = entity_id
    return record_event(db, fields.pop("event_type"), **fields)


def create_life_registration(db: Session, data: dict, *, request) -> HouseAndLifeRegistration:
    vn_now = utcnow()
    row = HouseAndLifeRegistration(
        id=f"hol_{uuid.uuid4().hex[:16]}",
        service_key=data["service_key"],
        contact_channel=data["contact_channel"],
        contact_value=data["contact_value"],
        consent=True,
        source=data.get("source") or LANDING_SITE_KEY,
        utm_source=data.get("utm_source") or None,
        utm_medium=data.get("utm_medium") or None,
        utm_campaign=data.get("utm_campaign") or None,
        referrer=(request.headers.get("referer") or None),
        page_path=data.get("page_path") or LANDING_PATH,
        device=detect_device(request.headers.get("user-agent")),
        is_test=is_preview_host(request.headers.get("host")),
        created_at=vn_now,
    )
    db.add(row)
    return row


def landing_summary(db: Session) -> dict:
    events = (
        db.query(AnalyticsEvent)
        .filter(AnalyticsEvent.site_key == LANDING_SITE_KEY)
        .order_by(AnalyticsEvent.occurred_at.asc(), AnalyticsEvent.id.asc())
        .all()
    )
    by_type: dict[str, dict] = {}
    provenance_totals = {"real": 0, "sample": 0, "smoke": 0}
    channels: dict[str, int] = {}
    sources: dict[str, int] = {}
    devices: dict[str, int] = {}
    visitors_real: set[str] = set()
    cta_locations: dict[str, int] = {}
    utility_keys: dict[str, int] = {}
    game_seconds_real = 0
    page_views_real = 0
    returning_page_views_real = 0
    for event in events:
        provenance = event_provenance(event)
        provenance_totals[provenance] = provenance_totals.get(provenance, 0) + 1
        bucket = by_type.setdefault(event.event_type, {"real": 0, "sample": 0, "smoke": 0, "total": 0})
        bucket[provenance] = bucket.get(provenance, 0) + 1
        bucket["total"] += 1
        if provenance != "real":
            continue
        source = source_from_event(event) or "direct"
        sources[source] = sources.get(source, 0) + 1
        channel = str((event.meta or {}).get("channel") or event.utm_medium or source).strip().lower() or "direct"
        channels[channel] = channels.get(channel, 0) + 1
        device = str(event.device or "unknown")
        devices[device] = devices.get(device, 0) + 1
        if event.visitor_id:
            visitors_real.add(str(event.visitor_id))
        if event.event_type == "page_view":
            page_views_real += 1
            if (event.meta or {}).get("is_returning") is True or (event.meta or {}).get("returning_visit") is True:
                returning_page_views_real += 1
        elif event.event_type == "house_click":
            location = str((event.meta or {}).get("cta_location") or "unknown")
            cta_locations[location] = cta_locations.get(location, 0) + 1
        elif event.event_type == "utility_use":
            tool_key = str((event.meta or {}).get("tool_key") or event.entity_id or "unknown")
            utility_keys[tool_key] = utility_keys.get(tool_key, 0) + 1
        elif event.event_type == "game_duration":
            try:
                game_seconds_real += max(0, int(float((event.meta or {}).get("duration_seconds") or 0)))
            except (TypeError, ValueError):
                pass
    registrations = db.query(HouseAndLifeRegistration).all()
    by_service: dict[str, dict] = {}
    reg_test = 0
    for row in registrations:
        if row.is_test:
            reg_test += 1
        bucket = by_service.setdefault(row.service_key, {"total": 0, "real": 0, "test": 0})
        bucket["total"] += 1
        bucket["test" if row.is_test else "real"] += 1
    return {
        "site_key": LANDING_SITE_KEY,
        "generated_at": saigon_iso(utcnow()) or "",
        "events_total": len(events),
        "provenance": provenance_totals,
        "by_event_type": by_type,
        "sources_real": sources,
        "channels_real": channels,
        "devices_real": devices,
        "real_visitors": len(visitors_real),
        "kpis_real": {
            "page_views": page_views_real,
            "returning_page_views": returning_page_views_real,
            "return_rate_percent": (
                round(returning_page_views_real / page_views_real * 100, 1) if page_views_real else 0.0
            ),
            "house_clicks": by_type.get("house_click", {}).get("real", 0),
            "house_clicks_by_location": cta_locations,
            "utility_uses": by_type.get("utility_use", {}).get("real", 0),
            "utility_uses_by_tool": utility_keys,
            "game_plays": by_type.get("game_play", {}).get("real", 0),
            "game_duration_seconds_total": game_seconds_real,
            "affiliate_clicks": by_type.get("affiliate_click", {}).get("real", 0),
            "life_registrations": by_type.get("life_registration", {}).get("real", 0),
            "house_lead_submits": by_type.get("house_lead_submit", {}).get("real", 0),
            "life_registrations_stored_real": len(registrations) - reg_test,
        },
        "registrations": {
            "total": len(registrations),
            "test": reg_test,
            "real": len(registrations) - reg_test,
            "by_service": by_service,
        },
        "deal_placement": DEAL_PLACEMENT,
        "games_status": load_games_catalog()["status"],
        "note": "Chỉ số real tách khỏi sample/smoke; traffic staging/smoke không tính vào KPI thật.",
    }
