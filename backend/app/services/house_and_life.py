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
    "House & Life giúp bạn tìm nhà đất Nam Đà Nẵng, tính chi phí mua nhà "
    "và dùng các tiện ích quanh đời sống gia đình."
)
HOUSE_SLOGAN = "Vững tâm an cư, kiến tạo tương lai."

UTILITY_KEYS = ("loan", "transfer-tax", "price-per-m2")
UTILITY_TITLES = {
    "loan": "Tính lãi vay mua nhà",
    "transfer-tax": "Tính thuế phí sang tên",
    "price-per-m2": "Tính giá mỗi m²",
}

JOURNEY_STAGES = (
    {
        "key": "chuan-bi",
        "title": "Chuẩn bị mua nhà",
        "summary": "Nắm ngân sách, khoản vay, pháp lý và các chi phí trước khi chọn nhà.",
        "bullets": ("Ước tính khoản trả hằng tháng", "Thuế phí sang tên", "Checklist pháp lý"),
    },
    {
        "key": "chon-khu-vuc",
        "title": "Chọn khu vực",
        "summary": "Tìm hiểu Nam Hòa Xuân, trường học, sân thể thao, chợ và tiện ích quanh nhà.",
        "bullets": ("Dữ liệu giá đất theo tuyến", "Tiện ích khu dân cư", "Nhịp sống và giao thông"),
    },
    {
        "key": "chuyen-vao-nha-moi",
        "title": "Chuyển vào nhà mới",
        "summary": "Chuẩn bị đồ gia dụng, sửa chữa, phong thủy và lịch chuyển nhà.",
        "bullets": ("Đồ nhà ở thiết yếu", "Chi phí sinh hoạt", "Sắp xếp ngày chuyển"),
    },
    {
        "key": "song-cung-gia-dinh",
        "title": "Sống cùng gia đình",
        "summary": "Học tập cho trẻ, thể thao, thực phẩm và chi phí sinh hoạt mỗi ngày.",
        "bullets": ("Học và chơi cho trẻ", "Thể thao gia đình", "Bữa ăn theo mùa"),
    },
)

LIFE_SERVICES = (
    {
        "key": "varena",
        "name": "V-Arena",
        "default_status": "Đang chuẩn bị",
        "description": "Quản lý câu lạc bộ, chia tiền sân, chọn vợt và cộng đồng cầu lông.",
        "topics": ("Quản lý câu lạc bộ", "Chia tiền sân", "Chọn vợt", "Cộng đồng cầu lông"),
        "icon": "arena",
    },
    {
        "key": "iqkids",
        "name": "IQ Kids",
        "default_status": "Đang chuẩn bị",
        "description": "Trò chơi và bài học miễn phí cho trẻ; gợi ý sách và đồ học tập cho phụ huynh.",
        "topics": ("Học và chơi cho trẻ", "Sách cho trẻ", "Đồ học tập"),
        "icon": "kids",
    },
    {
        "key": "farm",
        "name": "Nông Sản Xanh",
        "default_status": "Đang chuẩn bị",
        "description": "Thực phẩm theo mùa và bữa ăn gia đình.",
        "topics": ("Thực phẩm theo mùa", "Bữa ăn gia đình", "Mẹo bảo quản"),
        "icon": "farm",
    },
    {
        "key": "game",
        "name": "Giải trí",
        "default_status": "Sắp mở",
        "description": "Sàn game HTML thuần giải trí cho người dùng phổ thông, chơi ngay trên trình duyệt.",
        "topics": ("Game HTML chơi trên trình duyệt", "Tách riêng khỏi IQ Kids", "Không phải game học tập"),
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
    return {
        "key": row["key"],
        "title": title,
        "name": row.get("name") or title,
        "description": row.get("description") or "",
        "formula_version": row.get("formula_version") or "",
        "updated_label": _vn_date(row.get("updated_at")),
        "assumptions": assumptions,
        "note": str(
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
        if key == "game":
            has_games = games["status"] == "ready" and bool(games["games"])
            status_label = "Chơi ngay" if has_games else "Sắp mở"
            href = url or (f"{LANDING_PATH}#game-floor" if has_games else "")
            cta = "Chơi ngay" if has_games else "Đăng ký nhận tin"
        else:
            status_label = "Đang mở" if url else spec["default_status"]
            href = url
            cta = "Khám phá" if url else "Đăng ký quan tâm"
        result.append(
            {
                "key": key,
                "name": spec["name"],
                "description": spec["description"],
                "topics": list(spec["topics"]),
                "icon": spec["icon"],
                "status_label": status_label,
                "href": href,
                "external": bool(href.startswith(("http://", "https://"))),
                "cta": cta,
                "is_open": status_label in ("Đang mở", "Chơi ngay"),
                "games": games["games"] if key == "game" else [],
            }
        )
    return result


def _stage_for_article(article: dict) -> str:
    service_key = str(article.get("service_key") or "")
    slug = str(article.get("slug") or "")
    if "chuyen-nha" in slug or "chuyen-vao" in slug or service_key == "farm":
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
        service_key = str(article.get("service_key") or "")
        status = str(article.get("approval_status") or "pending").strip().lower()
        approved = status == "approved"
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
                "status_label": "Đã duyệt" if approved else "Bản nháp — chờ duyệt",
                "pending": not approved,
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
            "title": f"{brand} — {MAIN_SLOGAN} | Kiến tạo giá trị sống",
            "description": (
                f"{brand} — {POSITIONING} Tìm nhà đất Nam Đà Nẵng, tính chi phí mua nhà "
                "và dùng tiện ích quanh đời sống gia đình."
            ),
            "canonical": canonical,
            "robots": "noindex,nofollow" if preview else "index,follow",
            "og_image": og_image,
            "json_ld": [
                {
                    "@context": "https://schema.org",
                    "@type": "Organization",
                    "name": brand,
                    "url": site_origin or canonical,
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


def _assumption_items(utility: dict) -> str:
    rows = "".join(
        f"<li><span>{html.escape(item['label'])}:</span> {html.escape(item['value'])}</li>"
        for item in utility.get("assumptions") or []
    )
    return rows or "<li><span>Đang cập nhật giả định.</span></li>"


def _utility_form(utility: dict) -> str:
    key = utility["key"]
    defaults = utility.get("defaults") or {}
    if key == "loan":
        fields = f"""
        <label for="loan-amount">Số tiền vay (tỷ đồng)</label>
        <input id="loan-amount" name="loan_amount" type="number" inputmode="decimal" min="0.1" step="0.1" value="1" required>
        <label for="loan-rate">Lãi suất năm (%)</label>
        <input id="loan-rate" name="annual_interest_rate" type="number" inputmode="decimal" min="0" step="0.1" value="{html.escape(str(defaults.get('annual_interest_rate', 8.5)))}" required>
        <label for="loan-term">Thời hạn vay (tháng)</label>
        <input id="loan-term" name="term_months" type="number" inputmode="numeric" min="1" max="600" step="1" value="{html.escape(str(defaults.get('term_months', 240)))}" required>
        """
        button = "Tính khoản trả hằng tháng"
    elif key == "transfer-tax":
        fields = """
        <label for="tax-price">Giá chuyển nhượng (tỷ đồng)</label>
        <input id="tax-price" name="price" type="number" inputmode="decimal" min="0.1" step="0.1" value="3" required>
        """
        button = "Tính thuế phí sang tên"
    else:
        fields = """
        <label for="ppm-price">Giá bán (tỷ đồng)</label>
        <input id="ppm-price" name="price" type="number" inputmode="decimal" min="0.1" step="0.1" value="3" required>
        <label for="ppm-area">Diện tích (m²)</label>
        <input id="ppm-area" name="area_m2" type="number" inputmode="decimal" min="1" step="1" value="100" required>
        """
        button = "Tính giá mỗi m²"
    return f"""
    <form class="tool-form" data-tool="{html.escape(key)}" novalidate>
      <div class="field-grid">{fields}</div>
      <button type="submit" class="btn btn-dark">{html.escape(button)}</button>
      <p class="form-msg" data-result-for="{html.escape(key)}" role="status" aria-live="polite"></p>
    </form>
    """


def _render_services(services: list[dict]) -> str:
    cards = []
    for item in services:
        topics = "".join(f"<li>{html.escape(topic)}</li>" for topic in item["topics"])
        games_html = ""
        if item["key"] == "game":
            if item["games"]:
                game_cards = "".join(
                    f"""
                    <div class="game-card">
                      <div>
                        <strong>{html.escape(game['name'])}</strong>
                        <p>{html.escape(game['description'])}</p>
                        <span class="meta">{html.escape(game['age_label'])} · Game HTML giải trí</span>
                      </div>
                      <button type="button" class="btn btn-primary" data-play-game="{html.escape(game['frame_url'])}" data-game-slug="{html.escape(game['slug'])}" data-game-name="{html.escape(game['name'])}">Chơi ngay</button>
                    </div>
                    """
                    for game in item["games"]
                )
                games_html = f'<div class="game-list" id="game-floor">{game_cards}</div>'
            else:
                games_html = """
                <div class="game-empty" id="game-floor">
                  <strong>Sàn game đang chuẩn bị</strong>
                  <p>Danh mục game giải trí đang được kiểm tra nội dung, bản quyền, độ tuổi và hiệu năng mobile trước khi mở. Chưa có game nào được phát hành.</p>
                </div>
                """
        if item["href"]:
            if item["external"]:
                cta = f'<a class="btn btn-outline" href="{html.escape(item["href"])}" target="_blank" rel="noopener">{html.escape(item["cta"])}</a>'
            elif item["key"] == "game" and item["games"]:
                cta = '<a class="btn btn-outline" href="#game-floor">Xem sàn game</a>'
            else:
                cta = f'<a class="btn btn-outline" href="{html.escape(item["href"])}">{html.escape(item["cta"])}</a>'
        else:
            cta = (
                f'<a class="btn btn-outline" href="#dang-ky-life" data-service-select="{html.escape(item["key"])}">'
                f'{html.escape(item["cta"])}</a>'
            )
        cards.append(
            f"""
            <article class="service-card service-{html.escape(item['icon'])}" id="dich-vu-{html.escape(item['key'])}">
              <div class="service-head">
                <div>
                  <h3>{html.escape(item['name'])}</h3>
                  <span class="status-badge {'status-open' if item['is_open'] else 'status-planned'}">{html.escape(item['status_label'])}</span>
                </div>
              </div>
              <p>{html.escape(item['description'])}</p>
              <ul class="mini-list">{topics}</ul>
              {games_html}
              <div class="card-actions">{cta}</div>
            </article>
            """
        )
    return "\n".join(cards)


def _render_utilities(utilities: list[dict], links: dict) -> str:
    cards = []
    for utility in utilities:
        cards.append(
            f"""
            <article class="tool-card" id="tien-ich-{html.escape(utility['key'])}">
              <h3>{html.escape(utility['title'])}</h3>
              <p class="tool-desc">{html.escape(utility['description'])}</p>
              {_utility_form(utility)}
              <details class="assumptions">
                <summary>Giả định &amp; ngày cập nhật</summary>
                <ul>{_assumption_items(utility)}</ul>
                <p class="meta">Cập nhật giả định: {html.escape(utility['updated_label'])} · Phiên bản công thức {html.escape(utility['formula_version'])}</p>
                <p class="meta">{html.escape(utility['note'])}</p>
              </details>
              <div class="tool-next" data-next-for="{html.escape(utility['key'])}" hidden>
                <p class="meta">Bước tiếp theo</p>
                <div class="card-actions">
                  <a class="btn btn-outline" href="{html.escape(links['utility'])}" target="_blank" rel="noopener" data-hol-event="house_click" data-cta-location="utility_result">Xem nhà đất Nam Đà Nẵng</a>
                  <a class="btn btn-ghost" href="#nhu-cau-house">Để lại nhu cầu mua nhà</a>
                  <a class="btn btn-ghost" href="#bai-viet">Đọc bài hướng dẫn</a>
                </div>
              </div>
            </article>
            """
        )
    cards.append(
        f"""
        <article class="tool-card tool-price" id="tien-ich-gia-dat">
          <h3>Xem giá đất Nam Hòa Xuân</h3>
          <p class="tool-desc">Tra cứu giá đất theo tuyến đường và dữ liệu tin đăng do bdsnamdanang.vn cung cấp. Landing không sao chép dữ liệu giá; bạn xem trực tiếp tại trang nguồn.</p>
          <div class="price-link">
            <a class="btn btn-dark" href="{html.escape(links['price_data'])}" target="_blank" rel="noopener" data-hol-event="house_click" data-cta-location="utility_price_data">Mở dữ liệu giá đất Nam Hòa Xuân</a>
          </div>
          <p class="meta">Nguồn dữ liệu: bdsnamdanang.vn. Ngày cập nhật và phạm vi dữ liệu hiển thị theo trang nguồn.</p>
        </article>
        """
    )
    return "\n".join(cards)


def _render_articles(articles: list[dict]) -> str:
    columns = []
    for stage in JOURNEY_STAGES:
        items = [item for item in articles if item["stage_key"] == stage["key"]]
        if items:
            cards = []
            for item in items:
                badge = (
                    '<span class="status-badge status-pending">Bản nháp — chờ duyệt (staging)</span>'
                    if item["pending"]
                    else '<span class="status-badge status-open">Đã duyệt</span>'
                )
                cards.append(
                    f"""
                    <article class="article-card">
                      {badge}
                      <h4>{html.escape(item['title'])}</h4>
                      <p>{html.escape(item['excerpt'])}</p>
                      <span class="meta">{html.escape(item['service_name'])} · {html.escape(item['status_label'])}</span>
                    </article>
                    """
                )
            content = "".join(cards)
        else:
            content = '<p class="empty-note">Chưa có bài trong chặng này.</p>'
        columns.append(
            f"""
            <div class="article-column">
              <h3>{html.escape(stage['title'])}</h3>
              {content}
            </div>
            """
        )
    note = (
        '<p class="meta">Bài vệ tinh chỉ dẫn về House khi thật sự liên quan; hiện các bài đang ở trạng thái nháp chờ duyệt nên chưa xuất bản và chưa có liên kết công khai.</p>'
        if any(item["pending"] for item in articles)
        else '<p class="meta">Chỉ hiển thị bài đã duyệt. Liên kết về House chỉ xuất hiện khi thật sự liên quan và có gắn UTM đo lường.</p>'
    )
    return "\n".join(columns) + note


def _render_deals(deals: dict, preview: bool) -> str:
    payload = deals.get("payload") or {}
    items = payload.get("items") or []
    if not deals.get("show_block"):
        return ""
    if not items:
        note = "Chưa có deal đồ nhà ở thật nào được kết nối từ Shopee Affiliate/ACCESSTRADE. Khối này sẽ tự hiển thị khi kho deal có sản phẩm thật còn hạn và được gán vào vị trí trong CMS."
        if preview:
            note = "Bản staging: khối deal đang ở trạng thái trống an toàn — chưa có deal thật, chưa bịa sản phẩm, giá hay hoa hồng."
        return f"""
        <section class="section" id="deal-do-nha-moi" aria-labelledby="deal-title">
          <div class="container">
            <div class="section-head">
              <p class="eyebrow">Đồ nhà mới</p>
              <h2 id="deal-title">Deal đồ nhà ở được chọn lọc</h2>
              <p>Chỉ hiển thị deal thật, còn hạn và liên quan nhà ở khi đã nối nguồn affiliate. Liên kết affiliate được ghi rõ.</p>
            </div>
            <div id="hol-deals" class="deal-empty" data-placement="{html.escape(deals['placement'])}">
              <p>{html.escape(note)}</p>
            </div>
            <p class="meta">{html.escape(deals.get('disclosure') or '')}</p>
          </div>
        </section>
        """
    cards = []
    for item in items:
        price = item.get("current_price")
        original = item.get("original_price")
        price_label = f"{int(price):,.0f}đ".replace(",", ".") if price is not None else "—"
        old_label = (
            f'<s>{int(original):,.0f}đ</s>'.replace(",", ".")
            if original and price is not None and original > price
            else ""
        )
        promo = item.get("promo_expires_at")
        meta_parts = []
        if item.get("shop_name"):
            meta_parts.append(html.escape(str(item["shop_name"])))
        if item.get("sync_time") or item.get("updated_at"):
            meta_parts.append("Cập nhật: " + _vn_date(item.get("sync_time") or item.get("updated_at")))
        if promo:
            meta_parts.append("Ưu đãi đến: " + _vn_date(promo))
        meta = " · ".join(meta_parts)
        image = item.get("image") or ""
        image_html = (
            f'<img src="{html.escape(image)}" alt="{html.escape(item.get("name") or "")}" loading="lazy" width="72" height="72">'
            if image
            else ""
        )
        cards.append(
            f"""
            <a class="deal-card" href="{html.escape(item.get('click_url') or '#')}" target="_blank" rel="{html.escape(item.get('rel') or 'sponsored nofollow noopener')}">
              {image_html}
              <span class="deal-body">
                <strong>{html.escape(item.get('name') or '')}</strong>
                <span class="deal-price">{price_label} {old_label}</span>
                <span class="meta">{meta}</span>
                <span class="affiliate-note">{html.escape(item.get('affiliate_disclosure') or 'Có thể nhận hoa hồng (affiliate)')}</span>
              </span>
            </a>
            """
        )
    return f"""
    <section class="section" id="deal-do-nha-moi" aria-labelledby="deal-title">
      <div class="container">
        <div class="section-head">
          <p class="eyebrow">Đồ nhà mới</p>
          <h2 id="deal-title">Deal đồ nhà ở được chọn lọc</h2>
          <p>Chỉ hiển thị deal thật, còn hạn và liên quan nhà ở. Bấm vào deal để chuyển qua trang nguồn có ghi nhận click affiliate.</p>
        </div>
        <div id="hol-deals" class="deal-grid" data-placement="{html.escape(deals['placement'])}">{''.join(cards)}</div>
        <p class="meta">{html.escape(deals.get('disclosure') or '')}</p>
      </div>
    </section>
    """


def render_landing_html(db: Session, *, origin: str = "", path: str = LANDING_PATH) -> str:
    config = public_config(db, origin=origin, path=path)
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    services = config["services"]
    utilities = config["utilities"]
    articles = config["articles"]
    links = config["house"]["links"]
    hotline = config["hotline"]
    contact_html = ""
    if hotline:
        contact_html = (
            f'<a class="btn btn-ghost" href="tel:{html.escape(config["hotline_tel"])}" '
            f'data-hol-event="call_click">Gọi {html.escape(hotline)}</a>'
            f'<a class="btn btn-ghost" href="{html.escape(config["zalo_url"])}" target="_blank" rel="noopener" '
            f'data-hol-event="zalo_click">Zalo</a>'
        )
    header_contact = ""
    if hotline:
        header_contact = (
            f'<a class="header-hotline" href="tel:{html.escape(config["hotline_tel"])}" '
            f'data-hol-event="call_click">{html.escape(hotline)}</a>'
        )
    journey_cards = "".join(
        f"""
        <article class="journey-card">
          <span class="journey-step">{index}</span>
          <h3>{html.escape(stage['title'])}</h3>
          <p>{html.escape(stage['summary'])}</p>
          <ul class="mini-list">{''.join(f'<li>{html.escape(item)}</li>' for item in stage['bullets'])}</ul>
        </article>
        """
        for index, stage in enumerate(JOURNEY_STAGES, start=1)
    )
    life_links = []
    for item in services:
        if item["href"] and item["external"]:
            life_links.append(
                f'<li><a href="{html.escape(item["href"])}" target="_blank" rel="noopener">{html.escape(item["name"])}</a></li>'
            )
        elif item["key"] == "game":
            life_links.append(f'<li><a href="#game-floor">{html.escape(item["name"])} / game HTML</a></li>')
        else:
            life_links.append(f'<li><a href="#dich-vu-{html.escape(item["key"])}">{html.escape(item["name"])}</a></li>')
    config_json = json.dumps(
        {
            "siteKey": LANDING_SITE_KEY,
            "placement": DEAL_PLACEMENT,
            "isPreview": config["is_preview"],
            "houseUrl": links["utility"],
            "forms": {"houseTestMode": config["forms"]["house_test_mode"]},
            "services": [{"key": item["key"], "name": item["name"]} for item in services],
            "dealApi": f"/api/public/deal-widget?placement={urllib.parse.quote(DEAL_PLACEMENT)}",
            "dealInitial": config["deals"]["payload"],
            "showDealBlock": config["deals"]["show_block"],
            "eventApi": "/api/public/events",
            "houseLeadApi": "/api/public/house-and-life/house-lead",
            "lifeRegistrationApi": "/api/public/house-and-life/life-registration",
            "utilityApi": "/api/public/utilities",
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")
    json_ld = json.dumps(config["seo"]["json_ld"], ensure_ascii=False).replace("</", "<\\/")
    replacements = {
        "BRAND": html.escape(config["brand"]),
        "MAIN_SLOGAN": html.escape(MAIN_SLOGAN),
        "POSITIONING": html.escape(POSITIONING),
        "HERO_DESCRIPTION": html.escape(HERO_DESCRIPTION),
        "HOUSE_SLOGAN": html.escape(HOUSE_SLOGAN),
        "TITLE": html.escape(config["seo"]["title"]),
        "META_DESCRIPTION": html.escape(config["seo"]["description"]),
        "CANONICAL": html.escape(config["seo"]["canonical"]),
        "ROBOTS": html.escape(config["seo"]["robots"]),
        "OG_IMAGE": html.escape(config["seo"]["og_image"]),
        "JSON_LD": json_ld,
        "HOUSE_HEADER_URL": html.escape(links["header"]),
        "HOUSE_HERO_URL": html.escape(links["hero"]),
        "HOUSE_DOOR_URL": html.escape(links["door"]),
        "HOUSE_FOOTER_URL": html.escape(links["footer"]),
        "HOUSE_UTILITY_URL": html.escape(links["utility"]),
        "PRICE_DATA_URL": html.escape(links["price_data"]),
        "HEADER_CONTACT": header_contact,
        "CONTACT_BUTTONS": contact_html,
        "JOURNEY_CARDS": journey_cards,
        "UTILITY_CARDS": _render_utilities(utilities, links),
        "SERVICE_CARDS": _render_services(services),
        "ARTICLE_COLUMNS": _render_articles(articles),
        "DEAL_SECTION": _render_deals(config["deals"], config["is_preview"]),
        "LIFE_FOOTER_LINKS": "".join(life_links),
        "AREA_OPTIONS": "".join(
            f'<option value="{html.escape(item)}">{html.escape(item)}</option>' for item in HOUSE_AREAS
        ),
        "BUDGET_OPTIONS": "".join(
            f'<option value="{html.escape(item)}">{html.escape(item)}</option>' for item in HOUSE_BUDGETS
        ),
        "TYPE_OPTIONS": "".join(
            f'<option value="{html.escape(item)}">{html.escape(item)}</option>' for item in HOUSE_PROPERTY_TYPES
        ),
        "LIFE_SERVICE_OPTIONS": "".join(
            f'<option value="{html.escape(item["key"])}">{html.escape(item["name"])}</option>' for item in services
        ),
        "HOUSE_FORM_BADGE": (
            '<span class="test-badge">Form test — chưa nối CRM BĐS</span>'
            if config["forms"]["house_test_mode"] or config["forms"]["preview"]
            else ""
        ),
        "LIFE_FORM_BADGE": (
            '<span class="test-badge">Bản ghi test staging</span>' if config["is_preview"] else ""
        ),
        "PREVIEW_NOTE": (
            '<p class="preview-bar">Đây là bản staging/dựng thử. Số liệu đo lường từ máy chủ staging được tách khỏi số thật.</p>'
            if config["is_preview"]
            else ""
        ),
        "HOTLINE_LABEL": html.escape(hotline or "Đang cập nhật"),
        "HOTLINE_TEL": html.escape(config["hotline_tel"] or ""),
        "ZALO_URL": html.escape(config["zalo_url"] or ""),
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
