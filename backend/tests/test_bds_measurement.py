from app.models import AffiliateLink, AffiliateProduct, AnalyticsEvent, utcnow

from .conftest import auth_headers, make_user


def _create_property(client, headers):
    res = client.post(
        "/api/properties",
        headers=headers,
        json={
            "title": "Đất đo lường BĐS",
            "price": 4.2,
            "area": 100,
            "type": "Đất nền",
            "location": "Nam Hòa Xuân, Cẩm Lệ, Đà Nẵng",
            "description": "Lô đất đo lường",
            "project_name": "Nam Hòa Xuân",
        },
    )
    assert res.status_code == 200, res.text
    return res.json()["data"]


def test_track_view_records_attribution_without_pii(client, db_session):
    tracked = client.post(
        "/api/public/track-view",
        headers={
            "user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile",
            "referer": "https://www.google.com/search?q=dat+nen+da+nang",
        },
        json={
            "type": "site",
            "page_path": "/nam-hoa-xuan",
            "landing_page": "/nam-hoa-xuan",
            "session_id": "sess-measure-1",
            "utm_source": "google",
            "utm_medium": "organic",
            "utm_campaign": "bds_do_luong",
            "referrer": "https://www.google.com/search?q=dat+nen+da+nang",
            "metadata": {
                "email": "khach@example.com",
                "phone": "0912345678",
                "content_slug": "nam-hoa-xuan",
            },
        },
    )
    assert tracked.status_code == 200, tracked.text
    assert tracked.json()["data"]["tracked"] is True
    row = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.session_id == "sess-measure-1")
        .one()
    )
    assert row.event_type == "page_view"
    assert row.site_key == "bds"
    assert row.device == "mobile"
    assert row.utm_source == "google"
    assert row.utm_campaign == "bds_do_luong"
    assert row.referrer == "https://www.google.com/search?q=dat+nen+da+nang"
    assert row.ip_hash and len(row.ip_hash) == 64
    meta = row.meta or {}
    assert meta.get("landing_page") == "/nam-hoa-xuan"
    assert meta.get("content_slug") == "nam-hoa-xuan"
    assert "email" not in meta and "phone" not in meta


def test_property_view_and_legacy_mirror_keep_attribution(client, db_session, admin_headers):
    prop = _create_property(client, admin_headers)
    res = client.post(
        "/api/public/track-view",
        headers={"user-agent": "Mozilla/5.0 (Linux; Android 13) Mobile"},
        json={
            "type": "property",
            "propertyId": prop["id"],
            "session_id": "sess-prop-1",
            "utm_source": "facebook",
            "utm_medium": "social",
            "landing_page": "/",
            "metadata": {"landing_page": "/"},
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["view_count"] == 1
    assert data["property"]["id"] == prop["id"]
    assert data["property"]["public_view_count"] == 1

    event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "property_view", AnalyticsEvent.entity_id == prop["id"])
        .order_by(AnalyticsEvent.occurred_at.desc())
        .first()
    )
    assert event is not None
    assert event.site_key == "bds"
    assert event.device == "mobile"
    assert event.utm_source == "facebook"
    assert event.session_id == "sess-prop-1"
    meta = event.meta or {}
    assert meta.get("property_id") == prop["id"]
    assert meta.get("landing_page") == "/"

    legacy = client.post(
        "/api/public/leads/event",
        headers={"user-agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/120"},
        json={
            "event_type": "phone_click",
            "session_id": "sess-legacy-attr",
            "page_path": "/",
            "utm_source": "zalo",
            "utm_medium": "social",
            "event_data": {"property_id": prop["id"], "link_source": "floating"},
        },
    )
    assert legacy.status_code == 200, legacy.text
    call_event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "call_click", AnalyticsEvent.session_id == "sess-legacy-attr")
        .one()
    )
    assert call_event.device == "desktop"
    assert call_event.utm_source == "zalo"
    assert call_event.entity_type == "property"
    assert call_event.entity_id == prop["id"]


def test_utility_and_affiliate_clicks_keep_source_context(client, db_session, admin_headers):
    calc = client.post(
        "/api/public/utilities/loan/calculate",
        headers={"user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile"},
        json={"loan_amount": 2, "session_id": "sess-util-1", "page_path": "/tien-ich/tinh-lai-vay"},
    )
    assert calc.status_code == 200, calc.text
    util_event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "utility_use", AnalyticsEvent.session_id == "sess-util-1")
        .one()
    )
    assert util_event.device == "mobile"
    assert util_event.site_key == "bds"
    assert (util_event.meta or {}).get("tool_key") == "loan"
    assert util_event.entity_type == "utility"

    now = utcnow()
    product = AffiliateProduct(
        id="ap-measure",
        name="Sản phẩm đo lường",
        provider="Nhà cung cấp",
        url="https://shop.example.com/sp",
        status="active",
        meta={"service_key": "bds"},
        created_at=now,
        updated_at=now,
    )
    link = AffiliateLink(
        id="al-measure",
        product_id=product.id,
        slug="do-luong-bds",
        target_url="https://shop.example.com/sp?ref=cms",
        context_key="bds_home",
        status="active",
        created_at=now,
    )
    db_session.add_all([product, link])
    db_session.commit()

    click = client.get(
        "/a/do-luong-bds?utm_source=facebook&utm_medium=social&utm_campaign=bds_aff",
        headers={
            "user-agent": "Mozilla/5.0 (Linux; Android 13) Mobile",
            "referer": "https://bdsnamdanang.vn/nam-hoa-xuan",
        },
        follow_redirects=False,
    )
    assert click.status_code == 302
    aff_event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "affiliate_click", AnalyticsEvent.entity_id == link.id)
        .one()
    )
    assert aff_event.site_key == "bds"
    assert aff_event.device == "mobile"
    assert aff_event.utm_source == "facebook"
    assert (aff_event.meta or {}).get("slug") == "do-luong-bds"
    assert (aff_event.meta or {}).get("landing_page") == "/nam-hoa-xuan"


def test_bds_dashboard_separates_real_measurement_and_counts_cta(client, db_session, admin_headers):
    admin = make_user(db_session, email="bds-measure-admin@example.com", role="super_admin")
    headers = auth_headers(admin)
    prop = _create_property(client, headers)

    for payload in (
        {
            "event_type": "page_view",
            "page_path": "/nam-hoa-xuan",
            "utm_source": "google",
            "session_id": "sess-bds-real",
            "metadata": {"content_slug": "nam-hoa-xuan", "landing_page": "/nam-hoa-xuan"},
        },
        {
            "event_type": "cta_click",
            "page_path": "/nam-hoa-xuan",
            "session_id": "sess-bds-real",
            "metadata": {"cta_label": "Xem nhà theo ngân sách", "cta_location": "pillar:/nam-hoa-xuan"},
        },
        {
            "event_type": "phone_click",
            "page_path": "/nam-hoa-xuan",
            "session_id": "sess-bds-real",
            "metadata": {"link_source": "header", "cta_label": "Gọi điện (header)", "cta_location": "header"},
        },
        {
            "event_type": "affiliate_click",
            "page_path": "/nam-hoa-xuan",
            "session_id": "sess-bds-real",
            "metadata": {"slug": "aff-bds", "service_key": "bds", "cta_label": "Mua đồ nội thất"},
        },
        {
            "event_type": "utility_view",
            "utility_key": "tinh-lai-vay",
            "page_path": "/tien-ich/tinh-lai-vay",
            "session_id": "sess-bds-real",
        },
        {
            "event_type": "property_view",
            "property_id": prop["id"],
            "page_path": f"/{prop['slug']}",
            "session_id": "sess-bds-real",
            "utm_source": "facebook",
        },
    ):
        res = client.post("/api/public/events", json=payload)
        assert res.status_code == 200, res.text

    # Sample/seeded events must stay separate and never count as real views.
    sample = client.post(
        "/api/public/events",
        json={
            "event_type": "page_view",
            "page_path": "/mau",
            "utm_source": "dev-seed",
            "metadata": {"seeded": True},
        },
    )
    assert sample.status_code == 200

    dash = client.get("/api/service-cms/services/bds/dashboard", headers=headers)
    assert dash.status_code == 200, dash.text
    data = dash.json()["data"]
    assert data["data_status"] == "real"
    # phone_click (call_click) thuộc nhóm liên hệ BĐS, CMS chung bỏ qua.
    assert data["totals"]["real_events"] == 5
    assert data["totals"]["sample_events"] == 1
    assert data["totals"]["views"] == 3  # page_view + utility_view + property_view; sample excluded
    assert data["totals"]["sample_views"] == 1
    assert data["totals"]["cta_clicks"] == 1  # chỉ cta_click tường minh; phone_click không tính
    assert "call_clicks" not in data["totals"]
    assert data["totals"]["affiliate_clicks"] == 1
    channels = {row["channel"]: row for row in data["by_channel"]}
    assert channels["google"]["views"] == 1
    assert channels["facebook"]["views"] == 1
    top_cta = {row["cta"]: row for row in data["top_cta"] if row.get("cta")}
    assert top_cta["Xem nhà theo ngân sách"]["cta_clicks"] == 1
    assert "Gọi điện (header)" not in top_cta

    report = client.get("/api/service-cms/reports?service_key=bds&group_by=channel", headers=headers)
    assert report.status_code == 200, report.text
    rdata = report.json()["data"]
    assert rdata["data_status"] == "real"
    assert rdata["totals"]["real_events"] == 5
    assert rdata["totals"]["sample_events"] == 1
