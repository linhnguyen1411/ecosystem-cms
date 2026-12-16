import json
from datetime import timedelta

from app.models import AnalyticsEvent, HouseAndLifeRegistration, Lead, utcnow
from app.services import house_and_life as hol

from .conftest import auth_headers, make_user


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


def test_landing_ssr_seo_content_and_preview_vs_production(client):
    res = client.get("/house-and-life")
    assert res.status_code == 200, res.text
    html = res.text
    assert "{{" not in html
    assert "<title>House &amp; Life" in html or "<title>House & Life" in html
    assert 'name="description"' in html
    assert 'name="robots" content="noindex,nofollow"' in html
    assert 'rel="canonical" href="http://testserver/house-and-life"' in html
    assert "application/ld+json" in html
    assert '"@type": "Organization"' in html and '"@type": "WebSite"' in html
    assert "More than living." in html
    assert "Kiến tạo giá trị sống, từ ngôi nhà đến cuộc sống mỗi ngày." in html
    assert "Vững tâm an cư, kiến tạo tương lai." in html
    assert "House &amp; Life giúp bạn tìm nhà đất Nam Đà Nẵng" in html
    # Two doors, House first.
    assert html.index("Tìm nơi ở phù hợp") < html.index("Sống tốt trong ngôi nhà đó")
    # House links carry UTM source/content and point at configured BĐS URL.
    assert "https://bdsnamdanang.vn?utm_source=houseandlife" in html
    assert "utm_content=hero_xem_nha_dat" in html
    assert "/nam-hoa-xuan/gia-dat?" in html
    # Four journey stages and 3 utilities.
    for stage in ("Chuẩn bị mua nhà", "Chọn khu vực", "Chuyển vào nhà mới", "Sống cùng gia đình"):
        assert stage in html
    for tool in ("loan", "transfer-tax", "price-per-m2"):
        assert f'data-tool="{tool}"' in html
        assert f'data-result-for="{tool}"' in html
    assert "Giả định &amp; ngày cập nhật" in html
    assert "Cập nhật giả định:" in html
    assert "Xem giá đất Nam Hòa Xuân" in html
    # Life services honest statuses; no fabricated game list.
    for name in ("V-Arena", "IQ Kids", "Nông Sản Xanh", "Giải trí"):
        assert name in html
    assert "Đang chuẩn bị" in html
    assert "Sắp mở" in html
    assert "Sàn game đang chuẩn bị" in html
    assert "Chưa có game nào được phát hành" in html
    assert "data-play-game" not in html
    # Pending articles labeled, staging preview and empty deal block labeled.
    assert "Bản nháp — chờ duyệt (staging)" in html
    assert "Bản staging" in html
    assert "Bản ghi test staging" in html
    assert "Form test — chưa nối CRM BĐS" in html
    assert 'data-placement="houseandlife:trang-chinh"' in html
    assert "house-lead-form" in html and "life-registration-form" in html
    assert "text/html" in res.headers.get("content-type", "")
    assert res.headers.get("x-robots-tag") == "noindex, nofollow"

    prod = client.get("/house-and-life", headers={"host": "houseandlife.vn"})
    assert prod.status_code == 200
    phtml = prod.text
    assert 'name="robots" content="index,follow"' in phtml
    assert 'rel="canonical" href="http://houseandlife.vn/house-and-life"' in phtml
    assert "class=\"preview-bar\"" not in phtml
    assert "Bản ghi test staging" not in phtml
    # Deal block hidden in production when there are no real deals.
    assert 'id="hol-deals"' not in phtml
    assert "bdsnamdanang.vn" in phtml
    # No old BĐS test domain hard-coded in new public runtime HTML.
    assert "bdsdanang.site" not in phtml


def test_config_api_assets_and_safety_routes(client):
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
    services = {item["key"]: item for item in data["services"]}
    assert services["game"]["status_label"] == "Sắp mở"
    assert services["varena"]["status_label"] == "Đang chuẩn bị"
    assert all(item["is_open"] is False for item in data["services"])
    assert data["articles"] and all(item["pending"] is True for item in data["articles"])
    assert data["forms"]["house_crm_connected"] is False
    assert data["forms"]["house_test_mode"] is True

    css = client.get("/house-and-life/assets/styles.css")
    assert css.status_code == 200 and "text/css" in css.headers.get("content-type", "")
    js = client.get("/house-and-life/assets/app.js")
    assert js.status_code == 200 and "javascript" in js.headers.get("content-type", "")
    assert "house_and_life" in js.text or "__HOL_CONFIG__" in js.text
    img = client.get("/house-and-life/assets/hero-home.webp")
    assert img.status_code == 200
    assert img.headers.get("content-type") == "image/webp"
    assert "house-and-life/assets/hero-home.webp" in cfg.json()["data"]["seo"]["og_image"]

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
