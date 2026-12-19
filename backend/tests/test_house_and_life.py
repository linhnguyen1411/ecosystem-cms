import json
import re
from datetime import timedelta

from app.models import AnalyticsEvent, HouseAndLifeRegistration, Lead, utcnow
from app.services import house_and_life as hol

from .conftest import auth_headers, make_user

HOUSE_URL = "https://bdsnamdanang.vn"
PRICE_ARTICLE_URL = "https://bdsnamdanang.vn/tin-tuc/gia-dat-nam-hoa-xuan-ngan-sach-3-5-4-ty"


def _iso(dt):
    return dt.isoformat() + "Z"


def _deal_item(product_id="p1", shop_id="s1", **overrides):
    base = {
        "product_id": product_id,
        "shop_id": shop_id,
        "name": "Nồi cơm điện gia đình",
        "affiliate_link": f"https://shopee.example/{product_id}?aff=real",
        "current_price": 550000,
        "original_price": 750000,
        "commission_percent": 8,
        "sales": 80,
        "rating": 4.7,
        "stock": 15,
        "shop_name": "Shop Gia Dụng",
        "shop_type": "mall",
        "category": "Đồ nhà ở",
        "shopee_ok": True,
        "promo_expires_at": _iso(utcnow() + timedelta(days=2)),
        "sync_time": _iso(utcnow()),
    }
    base.update(overrides)
    return base


def _forbidden_hits(html: str) -> list[str]:
    forbidden = (
        "staging",
        "bản nháp",
        "chờ duyệt",
        "form test",
        "chưa nối",
        "crm",
        "smoke",
        "mock",
        "demo",
        "dữ liệu mẫu",
        "landing",
        "preview",
        "điều phối",
        "vệ tinh",
        "phiên bản công thức",
    )
    lowered = html.lower()
    hits = [word for word in forbidden if word in lowered]
    if re.search(r"(?<![a-z])utm(?![a-z])", lowered):
        hits.append("utm")
    return hits


def test_landing_ssr_seo_content_and_preview_vs_production(client):
    res = client.get("/house-and-life")
    assert res.status_code == 200, res.text
    html = res.text
    assert "{{" not in html
    assert _forbidden_hits(html) == []
    assert "<title>House &amp; Life" in html or "<title>House & Life" in html
    assert "Nhà đất Nam Đà Nẵng &amp; tiện ích gia đình" in html
    assert 'name="description"' in html
    assert "tiện ích gia đình" in html
    assert 'name="robots" content="noindex,nofollow"' in html
    assert 'rel="canonical" href="http://testserver/house-and-life"' in html
    assert "application/ld+json" in html
    assert '"@type": "Organization"' in html and '"@type": "WebSite"' in html
    assert '"logo": "http://testserver/house-and-life/assets/favicon-192.png"' in html
    assert html.count("<h1") == 1
    assert "House &amp; Life" in html
    assert 'href="/house-and-life/assets/favicon.ico"' in html
    assert 'href="/house-and-life/assets/favicon-32.png"' in html
    assert 'href="/house-and-life/assets/favicon-192.png"' in html
    assert 'href="/house-and-life/assets/apple-touch-icon.png"' in html
    assert 'rel="apple-touch-icon"' in html
    assert html.count('src="/house-and-life/assets/logo-hol.webp"') == 2
    assert "House &amp; Life — More than living." in html

    # Header: brand, five anchors, one hotline/Zalo pair, House CTA.
    for anchor in ("#house", "#tien-ich", "#life", "#giai-tri", "#kien-thuc"):
        assert f'href="{anchor}"' in html
    for label in ("House · Nhà đất", "Tiện ích", "Life · Gia đình", "Giải trí", "Kiến thức"):
        assert label in html
    assert f'href="{HOUSE_URL}"' in html
    assert 'href="tel:+84947924343"' in html
    assert "0947 92 43 43" in html
    assert "https://zalo.me/0947924343" in html
    assert "Tìm nhà đất" in html

    # Hero: exact copy, single H1 with italic terra phrase, checks, photo.
    assert 'Tìm đúng ngôi nhà. Sống trọn <em class="hl-italic">mỗi ngày.</em>' in html
    assert (
        "Kiến tạo giá trị sống, từ ngôi nhà đến cuộc sống mỗi ngày. House giúp gia đình bạn chọn nhà đất "
        "Nam Đà Nẵng với thông tin rõ ràng; Life đồng hành sau ngày về nhà mới — học tập, thể thao, bữa ăn và "
        "những phút thư giãn."
    ) in html
    for line in (
        "Trọng tâm Nam Hòa Xuân — đất nền, nhà phố cho gia đình mua ở thật.",
        "Giá và pháp lý kiểm chứng trước khi giới thiệu, không đăng lại tin cũ.",
        "Tư vấn theo ngân sách thật — tính vay, thuế phí ngay trên trang này.",
    ):
        assert line in html
    assert "hero-home.webp" in html
    assert 'alt="Nhà phố hiện đại' in html
    assert "“Vững tâm an cư, kiến tạo tương lai.”" in html

    # Quick find panel.
    assert 'Bạn đang tìm <em class="hl-italic">nhà ở đâu?</em>' in html
    assert "Chọn nhanh ba tiêu chí, chúng tôi đưa bạn tới đúng nơi xem tin." in html
    for sel_id in ("qf-area", "qf-budget", "qf-type"):
        assert f'id="{sel_id}"' in html
    for option in (
        "Nam Hòa Xuân",
        "Hòa Xuân",
        "Hòa Quý",
        "Nam Đà Nẵng",
        "Chưa cố định khu vực",
        "Dưới 3,5 tỷ",
        "3,5 – 4 tỷ",
        "4 – 6 tỷ",
        "Trên 6 tỷ",
        "Chưa cố định ngân sách",
        "Đất nền",
        "Nhà phố",
        "Căn hộ",
        "Đất hoặc nhà đều được",
    ):
        assert option in html
    assert '<option value="3,5 – 4 tỷ" selected>3,5 – 4 tỷ</option>' in html
    assert "Tìm theo tiêu chí" in html
    assert 'id="qf-result" hidden' in html
    assert "Sao chép tiêu chí" in html
    assert "Gửi qua Zalo" in html
    assert "Xem tin tại bdsnamdanang.vn →" in html

    # Trust strip.
    for title in (
        "Kiểm chứng trước khi giới thiệu",
        "Hiểu rõ khu vực mình bán",
        "Tính trước, quyết định sau",
        "Một đầu mối liên hệ",
    ):
        assert title in html
    assert "Gọi hoặc nhắn Zalo 0947 92 43 43 cho cả nhu cầu House và Life." in html

    # House section.
    assert 'id="house"' in html
    assert "House · Bất động sản" in html
    assert 'Ngôi nhà đúng bắt đầu từ <em class="hl-italic-light">thông tin đúng</em>' in html
    assert "Xem nhà đất đang bán →" in html
    assert "Gọi 0947 92 43 43" in html
    for row in (
        "01",
        "Đất nền Nam Hòa Xuân",
        "02",
        "Nhà phố Nam Đà Nẵng",
        "03",
        "Giá đất Nam Hòa Xuân 3,5–4 tỷ",
        "04",
        "Ký gửi bán nhà đất",
    ):
        assert row in html
    assert f'href="{PRICE_ARTICLE_URL}"' in html
    assert 'href="#lien-he"' in html
    assert "Toàn bộ tin đăng, dữ liệu giá và kiến thức pháp lý nằm tại bdsnamdanang.vn." in html

    # Utilities: three tabs, exact default outputs, assumptions, no server-rendered form spam.
    assert "Tiện ích dùng ngay" in html
    assert 'Tính trước, <em class="hl-italic">vững tâm</em> sau' in html
    assert (
        "Ví dụ: vay 2 tỷ đồng, lãi 8,5%/năm trong 20 năm — mỗi tháng khoảng 17.356.465 đồng, "
        "tổng lãi ước tính hơn 2,16 tỷ đồng."
    ) in html
    assert "Đọc phân tích giá đất Nam Hòa Xuân ngân sách 3,5–4 tỷ →" in html
    assert 'role="tablist"' in html and 'role="tab"' in html and 'role="tabpanel"' in html
    for tab_id, label in (
        ("tab-loan", "Lãi vay mua nhà"),
        ("tab-tax", "Thuế phí sang tên"),
        ("tab-ppm", "Giá theo m²"),
    ):
        assert f'id="{tab_id}"' in html
        assert label in html
    for value in (
        "17.356.465 đ/tháng",
        "2.165.551.520 đ",
        "4.165.551.520 đ",
        "87,5 triệu",
        "17.500.000 đ",
        "70.000.000 đ",
        "35 triệu/m²",
    ):
        assert value in html
    assert 'id="loan-amount"' in html and 'value="2000"' in html
    assert 'id="loan-rate"' in html and 'value="8.5"' in html
    assert 'id="loan-term"' in html and 'value="20"' in html
    assert 'id="tax-price"' in html and 'value="3500"' in html
    assert 'id="ppm-price"' in html and 'value="3500"' in html
    assert 'id="ppm-area"' in html and 'value="100"' in html
    assert 'id="loan-guidance" hidden' in html
    assert 'id="tax-guidance" hidden' in html
    assert 'id="ppm-guidance" hidden' in html
    assert "Giả định: lãi suất cố định trong suốt thời hạn vay" in html
    assert "Giả định: giá chuyển nhượng theo hợp đồng làm căn cứ tính thuế phí" in html
    assert "Giả định: giá bán và diện tích bạn nhập là đúng thực tế" in html

    # Life services: V-Arena and IQ Kids are live, remaining two are upcoming plain text.
    assert 'id="life"' in html
    assert "Life · Tiện ích gia đình" in html
    assert 'Sau cánh cửa nhà, <em class="hl-italic">cuộc sống bắt đầu</em>' in html
    assert (
        "V-Arena và IQ Kids đã chính thức ra mắt. Nông Sản Xanh và Giải trí đang được chuẩn bị ra mắt"
    ) in html
    for name in ("V-Arena", "IQ Kids", "Nông Sản Xanh", "Giải trí"):
        assert name in html
    assert html.count('<span class="life-badge">Sắp ra mắt</span>') == 2
    assert '<span class="life-badge">Đang hoạt động</span>' in html
    assert html.count('<span class="life-badge">Đang hoạt động</span>') == 2
    assert "Học mà chơi" not in html
    assert "không gian giáo dục riêng biệt" in html
    assert html.count('href="https://v-arena.houseandlife.vn"') == 3
    assert (
        'Địa chỉ: <a href="https://v-arena.houseandlife.vn" target="_blank" rel="noopener" '
        'data-hol-event="cta_click" data-cta-location="life_varena">v-arena.houseandlife.vn ↗</a>'
    ) in html
    assert "Khám phá V-Arena ↗" in html
    assert "varena.houseandlife.vn" not in html.replace("v-arena.houseandlife.vn", "")
    assert html.count('href="https://iqkids.houseandlife.vn"') == 3
    assert (
        'Địa chỉ: <a href="https://iqkids.houseandlife.vn" target="_blank" rel="noopener" '
        'data-hol-event="cta_click" data-cta-location="life_iqkids">iqkids.houseandlife.vn ↗</a>'
    ) in html
    assert "Khám phá IQ Kids ↗" in html
    for domain in (
        "nongsan.houseandlife.vn",
        "game.houseandlife.vn",
    ):
        assert f"Sắp ra mắt tại: <span>{domain}</span>" in html
        assert f'href="https://{domain}"' not in html
        assert f'href="http://{domain}"' not in html
    assert html.count("data-life-signup=") == 2
    assert "Chơi thử ngay ↓" in html
    assert "farm-market.webp" in html and "iqkids-study.webp" in html and "varena-badminton.webp" in html
    assert "family-living.webp" in html

    # Games playground (self-contained, no iframe or fake catalog).
    assert 'id="giai-tri"' in html
    assert "Life · Góc giải trí" in html
    assert 'Ba trò chơi nhẹ, <em class="hl-italic-gold">chơi ngay tại đây</em>' in html
    assert "không cài đặt, không đăng ký, không nạp tiền" in html
    for tab_id in ("game-tab-memory", "game-tab-stars", "game-tab-reflex"):
        assert f'id="{tab_id}"' in html
    for panel_id in ("game-panel-memory", "game-panel-stars", "game-panel-reflex"):
        assert f'id="{panel_id}"' in html
    assert 'id="memory-grid"' in html and 'id="stars-grid"' in html and 'id="reflex-pad"' in html
    assert "Chơi lại, xáo thẻ mới" in html
    assert "Bắt đầu chơi" in html
    assert "Nhận tin khi Giải trí ra mắt" in html
    assert 'data-play-game' not in html and "<iframe" not in html

    # Knowledge by journey stage: one live article, three "Sắp xuất bản".
    assert "Kiến thức theo hành trình" in html
    assert 'Đọc đúng bài, <em class="hl-italic">đúng chặng bạn đang ở</em>' in html
    assert html.count("Sắp xuất bản") == 3
    assert "Giá đất Nam Hòa Xuân với ngân sách 3,5–4 tỷ: mua được gì, cần tránh gì?" in html
    assert "Đọc bài ↗" in html
    assert "Chặng 1 · Chuẩn bị tài chính" in html
    assert "Chặng 2 · Chọn nơi ở" in html
    assert "Chặng 3 · Những ngày đầu" in html
    assert "Chặng 4 · Sống cùng gia đình" in html

    # Principles + service ecosystem map.
    assert "Cam kết của chúng tôi" in html
    assert (
        '“Chúng tôi chỉ giới thiệu những gì <em class="hl-italic">đã được kiểm chứng</em>.”'
    ) in html
    for title in (
        "Thông tin được kiểm chứng",
        "Minh bạch nội dung hợp tác",
        "Chất lượng trước số lượng",
        "Đồng hành trọn vẹn",
    ):
        assert title in html
    assert "houseandlife.vn — Hệ sinh thái dịch vụ House &amp; Life" in html
    assert html.count("· Sắp ra mắt") == 2
    assert "bdsnamdanang.vn ↗" in html
    assert 'data-cta-location="domain_map">v-arena.houseandlife.vn ↗</a>' in html
    assert 'data-cta-location="domain_map">iqkids.houseandlife.vn ↗</a>' in html

    # Contact: toggle + compose flow only, honest hint, no fake send.
    assert 'id="lien-he"' in html
    assert "Bắt đầu từ nhu cầu của bạn" in html
    assert 'Một ngôi nhà mới, hay <em class="hl-italic-cream">cuộc sống tốt hơn</em> trong ngôi nhà đó?' in html
    assert 'aria-pressed="true"' in html and 'aria-pressed="false"' in html
    assert "Nhu cầu nhà đất" in html and "Nhu cầu Life" in html
    for option in (
        "Đất nền Nam Hòa Xuân",
        "Nhà phố Nam Đà Nẵng",
        "Căn hộ",
        "Ký gửi bán nhà đất",
        "Tư vấn pháp lý / vay mua nhà",
    ):
        assert option in html
    assert 'autocomplete="name"' in html and 'autocomplete="tel"' in html
    assert "Soạn nội dung gửi" in html
    assert 'id="compose-result" hidden' in html
    assert "trang không tự gửi thay bạn" in html
    assert "Sao chép nội dung" in html and "Mở Zalo để gửi →" in html

    # Footer + mobile action bar.
    assert "More than living." in html
    assert "Khám phá" in html and "Liên hệ" in html
    assert (
        "© House &amp; Life — houseandlife.vn · House: “Vững tâm an cư, kiến tạo tương lai” tại bdsnamdanang.vn"
    ) in html
    assert "Chính sách bảo mật · Điều khoản sử dụng · Nội dung giới thiệu đối tác luôn ghi nhãn" in html
    assert 'class="mobile-bar"' in html
    assert "Gọi ngay" in html and "Tìm nhà đất →" in html
    assert "Chính sách bảo mật</a>" not in html

    # Nothing fake, no legacy blocks, no internal wording.
    assert 'id="hol-deals"' not in html
    assert 'id="hol-deals"' not in html
    assert "house-lead-form" not in html and "life-registration-form" not in html
    for jargon in (
        "Trang mẹ",
        "điều hướng",
        "Điều hướng",
        "Đang hoàn thiện",
        "sắp mở",
        "mũi nhọn",
        "Trạng thái thật",
    ):
        assert jargon not in html, jargon
    assert "Sàn game" not in html
    assert "data-play-game" not in html
    assert "text/html" in res.headers.get("content-type", "")
    assert res.headers.get("x-robots-tag") == "noindex, nofollow"

    prod = client.get("/house-and-life", headers={"host": "houseandlife.vn"})
    assert prod.status_code == 200
    phtml = prod.text
    assert _forbidden_hits(phtml) == []
    assert 'name="robots" content="index,follow"' in phtml
    assert 'rel="canonical" href="http://houseandlife.vn/house-and-life"' in phtml
    assert 'class="preview-bar"' not in phtml
    assert "Bản ghi test staging" not in phtml
    assert 'id="hol-deals"' not in phtml
    assert "bdsnamdanang.vn" in phtml
    assert "bdsdanang.site" not in phtml


def test_config_api_assets_and_safety_routes(client, monkeypatch):
    monkeypatch.setenv("VARENA_PUBLIC_URL", "https://v-arena.houseandlife.vn")
    monkeypatch.setenv("IQKIDS_PUBLIC_URL", "https://iqkids.houseandlife.vn")
    cfg = client.get("/api/public/house-and-life/config")
    assert cfg.status_code == 200
    assert cfg.headers.get("cache-control") == "no-store"
    data = cfg.json()["data"]
    assert data["brand"] == "House & Life"
    assert data["is_preview"] is True
    assert data["deals"]["placement"] == "houseandlife:trang-chinh"
    assert data["deals"]["show_block"] is True and data["deals"]["empty"] is True
    assert data["games"] == {"status": "pending_prompt_file", "games": []}
    assert [u["key"] for u in data["utilities"]] == ["loan", "transfer-tax", "price-per-m2"]
    loan = data["utilities"][0]
    assert loan["defaults"]["annual_interest_rate"] == 8.5
    assert loan["defaults"]["term_months"] == 240
    assert loan["assumptions"] and loan["updated_label"] != "—"
    assert [u["description"] for u in data["utilities"]] == [
        "Ước tính khoản trả hằng tháng khi vay mua nhà theo dư nợ giảm dần.",
        "Ước tính lệ phí trước bạ và thuế thu nhập cá nhân khi mua nhà đất.",
        "Ước tính giá mỗi m² từ giá bán và diện tích.",
    ]
    services = {item["key"]: item for item in data["services"]}
    varena = services["varena"]
    assert varena["status_label"] == "Đang hoạt động" and varena["is_open"] is True
    assert varena["href"] == "https://v-arena.houseandlife.vn" and varena["external"] is True
    assert varena["cta"] == "Khám phá"
    iqkids = services["iqkids"]
    assert iqkids["status_label"] == "Đang hoạt động" and iqkids["is_open"] is True
    assert iqkids["href"] == "https://iqkids.houseandlife.vn" and iqkids["external"] is True
    assert iqkids["cta"] == "Khám phá"
    for key in ("nongsan", "giaitri"):
        assert services[key]["status_label"] == "Sắp ra mắt"
        assert services[key]["is_open"] is False
        assert services[key]["href"] == ""
    assert data["articles"] == []
    assert data["forms"]["house_crm_connected"] is False
    assert data["forms"]["house_test_mode"] is True
    assert data["seo"]["robots"] == "noindex,nofollow"
    assert "Nhà đất Nam Đà Nẵng" in data["seo"]["title"]
    assert "tiện ích gia đình" in data["seo"]["title"]
    assert "tiện ích gia đình" in data["seo"]["description"]

    css = client.get("/house-and-life/assets/styles.css")
    assert css.status_code == 200 and "text/css" in css.headers.get("content-type", "")
    assert "--paper: #faf6ee" in css.text or "--paper:#faf6ee" in css.text
    assert "prefers-reduced-motion" in css.text
    assert ".mobile-bar" in css.text
    js = client.get("/house-and-life/assets/app.js")
    assert js.status_code == 200 and "javascript" in js.headers.get("content-type", "")
    assert "__HOL_CONFIG__" in js.text
    assert "memory-grid" in js.text and "stars-grid" in js.text and "reflex-pad" in js.text
    fonts_css = client.get("/house-and-life/assets/fonts.css")
    assert fonts_css.status_code == 200 and "@font-face" in fonts_css.text
    font = client.get("/house-and-life/assets/fonts/playfair-500-normal-vietnamese.woff2")
    assert font.status_code == 200 and len(font.content) > 1000
    img = client.get("/house-and-life/assets/hero-home.webp")
    assert img.status_code == 200
    assert img.headers.get("content-type") == "image/webp"
    assert "house-and-life/assets/hero-home.webp" in cfg.json()["data"]["seo"]["og_image"]
    for name in ("family-living.webp", "varena-badminton.webp", "iqkids-study.webp", "farm-market.webp", "hero-home-640.webp", "logo-hol.webp"):
        asset = client.get(f"/house-and-life/assets/{name}")
        assert asset.status_code == 200, name
        assert asset.headers.get("content-type") == "image/webp"
    for name, ctype in (
        ("favicon.ico", "image/x-icon"),
        ("favicon-32.png", "image/png"),
        ("favicon-192.png", "image/png"),
        ("apple-touch-icon.png", "image/png"),
    ):
        icon = client.get(f"/house-and-life/assets/{name}")
        assert icon.status_code == 200, name
        assert icon.headers.get("content-type", "").startswith(ctype), (name, icon.headers.get("content-type"))
        assert len(icon.content) > 500, name

    for bad in (
        "/house-and-life/assets/../../templates/house_and_life.html",
        "/house-and-life/assets/%2e%2e/%2e%2e/templates/house_and_life.html",
        "/house-and-life/assets/.env",
        "/house-and-life/assets/unknown.txt",
    ):
        assert client.get(bad).status_code == 404, bad

    assert client.get("/house-and-life/game/demo-game").status_code == 404
    assert client.get("/house-and-life/sitemap.xml").status_code == 404
    sitemap = client.get("/house-and-life/sitemap.xml", headers={"host": "houseandlife.vn"})
    assert sitemap.status_code == 200
    assert "application/xml" in sitemap.headers.get("content-type", "")
    assert "<loc>http://houseandlife.vn/house-and-life</loc>" in sitemap.text


def test_utilities_site_key_and_landing_events(client, db_session):
    res = client.post(
        "/api/public/utilities/loan/calculate",
        json={
            "inputs": {"loan_amount": 1, "annual_interest_rate": 10, "term_months": 12},
            "site_key": "houseandlife",
            "source": "houseandlife",
            "channel": "landing",
            "landing_page": "/house-and-life",
            "page_path": "/house-and-life",
        },
    )
    assert res.status_code == 200, res.text
    result = res.json()["data"]["result"]
    monthly_rate = 10 / 100 / 12
    factor = (1 + monthly_rate) ** 12
    expected = round(1_000_000_000 * monthly_rate * factor / (factor - 1))
    assert result["monthly_payment_vnd"] == expected
    event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.site_key == "houseandlife", AnalyticsEvent.event_type == "utility_use")
        .first()
    )
    assert event is not None
    assert event.entity_id == "loan"
    assert event.meta["tool_key"] == "loan"
    assert event.meta["channel"] == "landing"
    assert event.page_path == "/house-and-life"

    # Existing BĐS callers without site_key remain on bds.
    old = client.post("/api/public/utilities/price-per-m2/calculate", json={"price": 3, "area_m2": 100})
    assert old.status_code == 200
    old_event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "utility_use", AnalyticsEvent.entity_id == "price-per-m2")
        .first()
    )
    assert old_event.site_key == "bds"

    for event_type, expected in (
        ("page_view", "page_view"),
        ("house_click", "house_click"),
        ("game_play", "game_play"),
        ("game_duration", "game_duration"),
        ("life_registration", "life_registration"),
        ("house_lead_submit", "house_lead_submit"),
    ):
        resp = client.post(
            "/api/public/events",
            json={
                "event_type": event_type,
                "site_key": "houseandlife",
                "entity_type": "landing",
                "entity_id": "houseandlife",
                "page_path": "/house-and-life",
                "utm_source": "facebook",
                "utm_medium": "social",
                "metadata": {"cta_location": "hero", "phone": "0905000001"},
            },
        )
        assert resp.status_code == 200, resp.text
        row = (
            db_session.query(AnalyticsEvent)
            .filter(AnalyticsEvent.id == resp.json()["data"]["id"])
            .first()
        )
        assert row.event_type == expected
        assert row.site_key == "houseandlife"
        meta_text = json.dumps(row.meta or {}, ensure_ascii=False)
        assert "0905000001" not in meta_text


def _house_payload(**overrides):
    base = {
        "area": "Nam Hòa Xuân",
        "budget": "2 - 3 tỷ",
        "property_type": "Đất nền",
        "phone": "0905123456",
        "note": "Cần hỗ trợ pháp lý",
        "consent": True,
        "elapsed_ms": 5000,
        "website": "",
        "source": "houseandlife",
        "page_path": "/house-and-life",
    }
    base.update(overrides)
    return base


def _life_payload(**overrides):
    base = {
        "service_key": "varena",
        "contact_channel": "phone",
        "contact_value": "0905987654",
        "consent": True,
        "elapsed_ms": 5000,
        "website": "",
        "source": "houseandlife",
        "page_path": "/house-and-life",
    }
    base.update(overrides)
    return base


def test_forms_split_storage_validation_and_honest_modes(client, db_session, monkeypatch):
    # Validation failures: missing consent, honeypot, too fast, invalid contact.
    assert client.post("/api/public/house-and-life/house-lead", json=_house_payload(consent=False)).status_code == 400
    assert client.post("/api/public/house-and-life/house-lead", json=_house_payload(website="spam")).status_code == 400
    assert client.post("/api/public/house-and-life/house-lead", json=_house_payload(elapsed_ms=100)).status_code == 400
    assert client.post("/api/public/house-and-life/house-lead", json=_house_payload(phone="abc")).status_code == 400
    assert client.post("/api/public/house-and-life/life-registration", json=_life_payload(service_key="unknown")).status_code == 400
    for old_key in ("farm", "game"):
        assert client.post(
            "/api/public/house-and-life/life-registration",
            json=_life_payload(service_key=old_key),
        ).status_code == 400
    assert client.post(
        "/api/public/house-and-life/life-registration",
        json=_life_payload(contact_channel="email", contact_value="not-an-email"),
    ).status_code == 400
    assert db_session.query(AnalyticsEvent).count() == 0

    # Staging/preview house form: test mode, no shared CMS lead, no external send.
    res = client.post("/api/public/house-and-life/house-lead", json=_house_payload())
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["data"]["test_mode"] is True
    assert body["data"]["forwarded"] is False
    assert body["data"]["stored_in_shared_cms"] is False
    assert "test staging" in body["message"]
    assert db_session.query(Lead).count() == 0
    assert db_session.query(HouseAndLifeRegistration).count() == 0
    event = db_session.query(AnalyticsEvent).filter(AnalyticsEvent.event_type == "house_lead_submit").one()
    assert event.site_key == "houseandlife"
    assert event.meta["forward_status"] == "not_configured"
    assert event.meta["area"] == "Nam Hòa Xuân" and event.meta["budget"] == "2 - 3 tỷ"
    assert "0905123456" not in json.dumps(event.meta or {}, ensure_ascii=False)

    # Production host with no CRM webhook must fail honestly, not pretend success.
    prod = client.post(
        "/api/public/house-and-life/house-lead",
        headers={"host": "houseandlife.vn"},
        json=_house_payload(phone="0905111222"),
    )
    assert prod.status_code == 503
    assert prod.json()["status"] == "error"
    assert db_session.query(Lead).count() == 0

    # Production host with configured webhook forwards but still does not store in shared CMS.
    monkeypatch.setenv("HOUSE_CRM_LEAD_WEBHOOK", "https://crm.example.test/lead")
    monkeypatch.setattr(hol, "forward_house_lead", lambda lead: (True, "http_200"))
    ok = client.post(
        "/api/public/house-and-life/house-lead",
        headers={"host": "houseandlife.vn"},
        json=_house_payload(phone="0905333444"),
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["data"]["forwarded"] is True
    assert ok.json()["data"]["test_mode"] is False
    assert db_session.query(Lead).count() == 0
    latest = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "house_lead_submit")
        .order_by(AnalyticsEvent.occurred_at.desc())
        .first()
    )
    assert latest.meta["forward_status"] == "forwarded"

    monkeypatch.setattr(hol, "forward_house_lead", lambda lead: (False, "forward_failed"))
    failed = client.post(
        "/api/public/house-and-life/house-lead",
        headers={"host": "houseandlife.vn"},
        json=_house_payload(phone="0905333444"),
    )
    assert failed.status_code == 502
    assert failed.json()["status"] == "error"
    monkeypatch.delenv("HOUSE_CRM_LEAD_WEBHOOK", raising=False)

    # Life registration: stored by service, test flagged on staging, no PII in event metadata.
    life = client.post("/api/public/house-and-life/life-registration", json=_life_payload())
    assert life.status_code == 200, life.text
    life_body = life.json()
    assert life_body["status"] == "success"
    assert "test staging" in life_body["message"]
    assert life_body["data"]["is_test"] is True
    row = db_session.query(HouseAndLifeRegistration).one()
    assert row.id == life_body["data"]["id"]
    assert row.service_key == "varena" and row.contact_channel == "phone"
    assert row.contact_value == "0905987654" and row.consent is True and row.is_test is True
    life_event = db_session.query(AnalyticsEvent).filter(AnalyticsEvent.event_type == "life_registration").one()
    assert life_event.meta["service_key"] == "varena"
    assert life_event.entity_id == "varena"
    assert "0905987654" not in json.dumps(life_event.meta or {}, ensure_ascii=False)
    assert "contact_value" not in json.dumps(life_event.meta or {}, ensure_ascii=False)

    prod_life = client.post(
        "/api/public/house-and-life/life-registration",
        headers={"host": "houseandlife.vn"},
        json=_life_payload(service_key="iqkids", contact_channel="email", contact_value="parent@example.com"),
    )
    assert prod_life.status_code == 200
    assert prod_life.json()["data"]["is_test"] is False
    assert "test staging" not in prod_life.json()["message"]
    assert db_session.query(HouseAndLifeRegistration).count() == 2


def test_house_and_life_deal_placement_and_admin_summary(client, db_session, admin_headers):
    placements = client.get("/api/deal-vault/placements?service_key=houseandlife", headers=admin_headers)
    assert placements.status_code == 200
    codes = [row["code"] for row in placements.json()["data"]]
    assert codes == ["houseandlife:trang-chinh"]
    assert len(vault_placements()) >= 6

    empty = client.get("/api/public/deal-widget?placement=houseandlife:trang-chinh")
    assert empty.status_code == 200
    assert empty.json()["items"] == []
    assert empty.json()["placement"]["code"] == "houseandlife:trang-chinh"

    imported = client.post(
        "/api/deal-vault/deals/import",
        headers=admin_headers,
        json={"service_key": "houseandlife", "source": "manual", "items": [_deal_item()]},
    )
    assert imported.status_code == 200, imported.text
    deal_id = imported.json()["data"]["deals"][0]["id"]
    cart = client.post(
        "/api/deal-vault/carts",
        headers=admin_headers,
        json={"service_key": "houseandlife", "name": "Giỏ đồ nhà mới", "deal_ids": [deal_id]},
    )
    assert cart.status_code == 200, cart.text
    cart_id = cart.json()["data"]["id"]
    assignment = client.post(
        "/api/deal-vault/assignments",
        headers=admin_headers,
        json={"placement_code": "houseandlife:trang-chinh", "cart_id": cart_id, "enabled": True},
    )
    assert assignment.status_code == 200, assignment.text
    widget = client.get("/api/public/deal-widget?placement=houseandlife:trang-chinh")
    payload = widget.json()
    assert [item["name"] for item in payload["items"]] == ["Nồi cơm điện gia đình"]
    item = payload["items"][0]
    assert "houseandlife:trang-chinh" in item["click_url"] or "placement=houseandlife" in item["click_url"]
    assert item["sync_time"] and item["updated_at"]

    summary_url = "/api/house-and-life/summary"
    assert client.get(summary_url).status_code == 401
    member = make_user(db_session, email="hol-member@example.com", role="member")
    assert client.get(summary_url, headers=auth_headers(member)).status_code == 403
    summary = client.get(summary_url, headers=admin_headers)
    assert summary.status_code == 200, summary.text
    data = summary.json()["data"]
    assert data["site_key"] == "houseandlife"
    assert data["deal_placement"] == "houseandlife:trang-chinh"
    assert data["games_status"] == "pending_prompt_file"
    assert data["registrations"]["total"] == 0

    prod_host = {"host": "houseandlife.vn"}
    for body in (
        {"event_type": "page_view", "site_key": "houseandlife", "visitor_id": "v1", "metadata": {"is_returning": True}},
        {"event_type": "house_click", "site_key": "houseandlife", "visitor_id": "v1", "metadata": {"cta_location": "hero"}},
        {"event_type": "utility_use", "site_key": "houseandlife", "entity_id": "loan", "metadata": {"tool_key": "loan"}},
        {"event_type": "game_play", "site_key": "houseandlife", "metadata": {"game_slug": "demo"}},
        {"event_type": "game_duration", "site_key": "houseandlife", "metadata": {"game_slug": "demo", "duration_seconds": 42}},
        {"event_type": "affiliate_click", "site_key": "houseandlife", "metadata": {"deal_id": "d1"}},
        {"event_type": "life_registration", "site_key": "houseandlife", "metadata": {"service_key": "varena"}},
        {"event_type": "house_lead_submit", "site_key": "houseandlife", "metadata": {"form_type": "house_and_life_house"}},
    ):
        recorded = client.post("/api/public/events", json=body, headers=prod_host)
        assert recorded.status_code == 200, recorded.text
    kpis = client.get(summary_url, headers=admin_headers).json()["data"]["kpis_real"]
    assert kpis["page_views"] == 1
    assert kpis["returning_page_views"] == 1
    assert kpis["return_rate_percent"] == 100.0
    assert kpis["house_clicks"] == 1
    assert kpis["house_clicks_by_location"] == {"hero": 1}
    assert kpis["utility_uses"] == 1
    assert kpis["utility_uses_by_tool"] == {"loan": 1}
    assert kpis["game_plays"] == 1
    assert kpis["game_duration_seconds_total"] == 42
    assert kpis["affiliate_clicks"] == 1
    assert kpis["life_registrations"] == 1
    assert kpis["house_lead_submits"] == 1


def vault_placements():
    from app.services import deal_vault as vault

    return vault.placements_for()
