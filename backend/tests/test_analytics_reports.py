from datetime import timedelta

from app.models import AnalyticsEvent, Article, Lead, Property, Team, utcnow

from .conftest import auth_headers, make_user


def _make_team_lead(db, email: str, tag: str):
    lead = make_user(db, email=email, role="team_lead")
    db.add(
        Team(
            id=f"team-report-{tag}",
            name=f"Team report {tag}",
            lead_user_id=lead.id,
            is_platform_root=False,
            referral_code=f"REF-R{tag}",
        )
    )
    db.commit()
    return lead


def _create_property(client, headers, **overrides):
    payload = {
        "title": "Lô đất Nam Hòa Xuân",
        "price": 4.5,
        "area": 120,
        "type": "Đất nền",
        "location": "Nam Hòa Xuân, Cẩm Lệ, Đà Nẵng",
        "description": "Lô đất đẹp",
        "images": "https://cdn.example.com/cover.jpg",
        "project_name": "Nam Hòa Xuân",
    }
    payload.update(overrides)
    res = client.post("/api/properties", headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()["data"]


def _event(client, event_type, headers=None, **extra):
    body = {"event_type": event_type, **extra}
    res = client.post("/api/public/events", json=body, headers=headers or {})
    assert res.status_code == 200, res.text
    return res.json()["data"]


def test_public_event_capture_batch_aliases_and_legacy_mirror(client, db_session):
    captured = client.post(
        "/api/public/events",
        headers={
            "user-agent": "Mozilla/5.0 (Linux; Android 13) Mobile",
            "referer": "https://m.facebook.com/page",
        },
        json={
            "event_type": "phone_click",
            "property_id": "prop-1",
            "page_path": "/p/lo-dat",
            "utm_source": "facebook",
            "session_id": "sess-1",
            "metadata": {"area": "Nam Hòa Xuân", "budget_range": "3-5"},
        },
    )
    assert captured.status_code == 200, captured.text
    data = captured.json()["data"]
    assert data["event_type"] == "call_click"
    assert data["entity_type"] == "property"
    assert data["entity_id"] == "prop-1"
    assert data["recorded_at"].endswith("Z")

    row = db_session.query(AnalyticsEvent).filter(AnalyticsEvent.id == data["id"]).first()
    assert row.device == "mobile"
    assert row.utm_source == "facebook"
    assert row.session_id == "sess-1"
    assert row.ip_hash
    assert row.meta["area"] == "Nam Hòa Xuân"
    assert row.meta["property_id"] == "prop-1"
    assert row.referrer == "https://m.facebook.com/page"

    missing = client.post("/api/public/events", json={})
    assert missing.status_code == 400
    assert missing.json()["message"] == "Thiếu loại sự kiện."

    camel = client.post(
        "/api/public/events",
        headers={"user-agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/120"},
        json={
            "eventType": "Zalo Click",
            "pagePath": "/tien-ich/loan",
            "utility_key": "loan",
            "utmCampaign": "t12",
            "visitorId": "vis-9",
        },
    )
    assert camel.status_code == 200, camel.text
    camel_data = camel.json()["data"]
    assert camel_data["event_type"] == "zalo_click"
    assert camel_data["entity_type"] == "utility"
    assert camel_data["entity_id"] == "loan"
    camel_row = db_session.query(AnalyticsEvent).filter(AnalyticsEvent.id == camel_data["id"]).first()
    assert camel_row.device == "desktop"
    assert camel_row.utm_campaign == "t12"
    assert camel_row.visitor_id == "vis-9"
    assert camel_row.page_path == "/tien-ich/loan"

    batch = client.post(
        "/api/public/events/batch",
        json={
            "session_id": "sess-batch",
            "events": [
                {"event_type": "property_view", "property_id": "p1"},
                {"event_type": "tool_use", "tool_id": "loan", "tool_action": "calculate"},
                {"event_type": "generate_lead", "property_id": "p1"},
            ],
        },
    )
    assert batch.status_code == 200, batch.text
    assert batch.json()["data"]["recorded"] == 3
    batch_rows = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.session_id == "sess-batch")
        .order_by(AnalyticsEvent.id.asc())
        .all()
    )
    assert [item.event_type for item in batch_rows] == [
        "property_view",
        "utility_use",
        "lead_submit",
    ]
    assert batch_rows[1].entity_type == "utility"
    assert batch_rows[1].entity_id == "loan"
    assert batch_rows[2].entity_type == "property"
    assert batch_rows[2].entity_id == "p1"

    empty_batch = client.post("/api/public/events/batch", json={"events": []})
    assert empty_batch.status_code == 400
    assert empty_batch.json()["message"] == "Danh sách sự kiện không hợp lệ."
    too_many = client.post(
        "/api/public/events/batch",
        json={"events": [{"event_type": "page_view"}] * 51},
    )
    assert too_many.status_code == 400
    assert too_many.json()["message"] == "Tối đa 50 sự kiện mỗi lần gửi."

    # Legacy lead event endpoint mirrors clicks/tool usage into unified analytics.
    legacy = client.post(
        "/api/public/leads/event",
        json={
            "event_type": "tool_use",
            "session_id": "sess-legacy",
            "page_path": "/tien-ich/loan",
            "event_data": {"tool_id": "loan", "tool_action": "view"},
        },
    )
    assert legacy.status_code == 200
    legacy_click = client.post(
        "/api/public/leads/event",
        json={
            "event_type": "phone_click",
            "page_path": "/p/a",
            "event_data": {"property_id": "prop-legacy", "link_source": "floating"},
        },
    )
    assert legacy_click.status_code == 200
    dedupe_lead = client.post(
        "/api/public/leads/event",
        json={"event_type": "generate_lead", "event_data": {"property_id": "prop-legacy"}},
    )
    assert dedupe_lead.status_code == 200
    legacy_rows = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.meta.isnot(None))
        .all()
    )
    view_events = [e for e in legacy_rows if e.event_type == "utility_view"]
    assert len(view_events) == 1
    assert view_events[0].entity_type == "utility"
    assert view_events[0].entity_id == "loan"
    call_events = [e for e in legacy_rows if e.event_type == "call_click"]
    assert any(e.entity_id == "prop-legacy" for e in call_events)
    # generate_lead is skipped here to avoid duplicating lead_submit records.
    assert (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "lead_submit", AnalyticsEvent.entity_id == "prop-legacy")
        .count()
        == 0
    )


def test_lead_capture_and_overview_reports(client, db_session, admin_headers):
    prop1 = _create_property(client, admin_headers, title="Đất Xuân A")
    prop2 = _create_property(client, admin_headers, title="Đất Xuân B")
    art = Article(
        id="art-1",
        site_key="bds",
        title="Kinh nghiệm mua đất",
        slug="kinh-nghiem-mua-dat",
        excerpt="",
        content="",
        status="published",
    )
    db_session.add(art)
    db_session.commit()

    for _ in range(3):
        _event(
            client,
            "property_view",
            property_id=prop1["id"],
            page_path="/p/dat-xuan-a",
            utm_source="facebook",
            utm_medium="social",
            session_id="sess-a",
            visitor_id="vis-a",
        )
    _event(
        client,
        "call_click",
        property_id=prop1["id"],
        page_path="/p/dat-xuan-a",
        utm_source="facebook",
        session_id="sess-a",
        visitor_id="vis-a",
    )
    _event(
        client,
        "zalo_click",
        property_id=prop1["id"],
        page_path="/p/dat-xuan-a",
        utm_source="zalo",
        session_id="sess-a",
    )
    for _ in range(2):
        _event(
            client,
            "property_view",
            property_id=prop2["id"],
            page_path="/p/dat-xuan-b",
            utm_source="google",
            utm_medium="cpc",
            session_id="sess-b",
            visitor_id="vis-b",
        )
    _event(
        client,
        "article_view",
        article_id="art-1",
        page_path="/blog/kinh-nghiem-mua-dat",
        session_id="sess-c",
        visitor_id="vis-c",
    )

    utility = client.post(
        "/api/public/utilities/loan/calculate", json={"loan_amount": 2}
    )
    assert utility.status_code == 200

    lead_res = client.post(
        "/api/public/leads",
        json={
            "name": "Khách A",
            "phone": "0905000111",
            "property_id": prop1["id"],
            "source": "facebook",
            "channel": "facebook",
            "utm_source": "facebook",
            "page_path": "/p/dat-xuan-a",
            "budget_range": "5-10",
        },
    )
    assert lead_res.status_code == 200, lead_res.text
    lead_id = lead_res.json()["data"]["id"]
    lead_event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "lead_submit")
        .first()
    )
    assert lead_event is not None
    assert lead_event.entity_type == "property"
    assert lead_event.entity_id == prop1["id"]
    assert lead_event.meta["lead_id"] == lead_id
    assert lead_event.utm_source == "facebook"

    overview = client.get("/api/analytics/overview", headers=admin_headers, params={"days": 30})
    assert overview.status_code == 200, overview.text
    data = overview.json()["data"]
    totals = data["totals"]
    assert totals["events"] == 10
    assert totals["views"] == 6
    assert totals["actions"] == 4
    assert totals["leads"] == 1
    assert totals["call_clicks"] == 1
    assert totals["zalo_clicks"] == 1
    assert totals["utility_uses"] == 1
    assert totals["visitors"] == 3

    sources = {item["source"]: item for item in data["by_source"]}
    assert sources["facebook"]["views"] == 3
    assert sources["facebook"]["leads"] == 1
    assert sources["google"]["views"] == 2
    assert sources["zalo"]["events"] == 1
    channels = {item["channel"]: item for item in data["by_channel"]}
    assert channels["facebook"]["events"] == 5
    assert channels["zalo"]["events"] == 1
    assert data["by_day"][-1]["date"]
    assert any(item["page_path"] == "/p/dat-xuan-a" and item["views"] == 3 for item in data["by_page"])

    top_props = {item["property_id"]: item for item in data["top_properties"]}
    assert top_props[prop1["id"]]["title"] == "Đất Xuân A"
    assert top_props[prop1["id"]]["views"] == 3
    assert top_props[prop1["id"]]["call_clicks"] == 1
    assert top_props[prop1["id"]]["leads"] == 1
    assert top_props[prop1["id"]]["slug"] == prop1["slug"]
    assert data["top_utilities"][0]["tool_key"] == "loan"
    assert data["top_utilities"][0]["utility_uses"] == 1
    assert data["top_articles"][0]["article_id"] == "art-1"
    assert data["top_articles"][0]["title"] == "Kinh nghiệm mua đất"

    empty = client.get(
        "/api/analytics/overview",
        headers=admin_headers,
        params={"from": "2030-01-01T00:00:00Z", "to": "2030-01-02T00:00:00Z"},
    )
    assert empty.status_code == 200
    assert empty.json()["data"]["totals"]["events"] == 0

    bad_range = client.get(
        "/api/analytics/overview",
        headers=admin_headers,
        params={"from": "2030-01-02T00:00:00Z", "to": "2030-01-01T00:00:00Z"},
    )
    assert bad_range.status_code == 400
    assert bad_range.json()["message"] == "Khoảng thời gian không hợp lệ."
    bad_days = client.get("/api/analytics/overview", headers=admin_headers, params={"days": 0})
    assert bad_days.status_code == 400
    assert bad_days.json()["message"] == "Số ngày phải từ 1 đến 365."

    member = make_user(db_session, email="report-member@example.com", role="member")
    assert client.get("/api/analytics/overview", headers=auth_headers(member)).status_code == 403

    # Team lead without accessible properties must not see property events.
    team_lead = _make_team_lead(db_session, "report-lead@example.com", "1")
    lead_overview = client.get("/api/analytics/overview", headers=auth_headers(team_lead))
    assert lead_overview.status_code == 200
    lead_data = lead_overview.json()["data"]
    assert lead_data["top_properties"] == []
    assert lead_data["totals"]["events"] == 2  # global utility_use + article_view only
    assert lead_data["totals"]["views"] == 1


def test_effectiveness_groupings_and_filters(client, db_session, admin_headers):
    prop1 = _create_property(client, admin_headers, title="Đất Xuân A")
    prop2 = _create_property(client, admin_headers, title="Đất Xuân B")
    sale = make_user(db_session, email="sale-one@example.com", role="member", name="Sale Một")
    p1 = db_session.query(Property).filter(Property.id == prop1["id"]).first()
    p1.assigned_sale_id = sale.id
    p2 = db_session.query(Property).filter(Property.id == prop2["id"]).first()
    p2.assigned_sale_id = None
    db_session.commit()

    for _ in range(3):
        _event(
            client,
            "property_view",
            property_id=prop1["id"],
            page_path="/p/dat-xuan-a",
            utm_source="facebook",
        )
    _event(client, "call_click", property_id=prop1["id"], page_path="/p/dat-xuan-a", utm_source="facebook")
    _event(client, "lead_submit", property_id=prop1["id"], page_path="/p/dat-xuan-a", utm_source="facebook")
    for _ in range(2):
        _event(
            client,
            "property_view",
            property_id=prop2["id"],
            page_path="/p/dat-xuan-b",
            utm_source="google",
        )
    _event(client, "zalo_click", property_id=prop2["id"], page_path="/p/dat-xuan-b", utm_source="google")

    by_property = client.get(
        "/api/analytics/effectiveness",
        headers=admin_headers,
        params={"group_by": "property"},
    )
    assert by_property.status_code == 200, by_property.text
    data = by_property.json()["data"]
    assert data["group_by"] == "property"
    items = {item["key"]: item for item in data["items"]}
    assert items[prop1["id"]]["title"] == "Đất Xuân A"
    assert items[prop1["id"]]["slug"] == prop1["slug"]
    assert items[prop1["id"]]["views"] == 3
    assert items[prop1["id"]]["call_clicks"] == 1
    assert items[prop1["id"]]["leads"] == 1
    assert items[prop1["id"]]["contacts"] == 2
    assert items[prop1["id"]]["contact_rate"] == round(2 / 3, 4)
    assert items[prop2["id"]]["views"] == 2
    assert items[prop2["id"]]["zalo_clicks"] == 1
    assert data["items"][0]["key"] == prop1["id"]

    by_channel = client.get(
        "/api/analytics/effectiveness",
        headers=admin_headers,
        params={"group_by": "channel"},
    ).json()["data"]
    channels = {item["key"]: item for item in by_channel["items"]}
    assert channels["facebook"]["views"] == 3
    assert channels["facebook"]["leads"] == 1
    assert channels["google"]["views"] == 2

    only_fb = client.get(
        "/api/analytics/effectiveness",
        headers=admin_headers,
        params={"group_by": "channel", "channel": "facebook"},
    ).json()["data"]
    assert [item["key"] for item in only_fb["items"]] == ["facebook"]

    by_sale = client.get(
        "/api/analytics/effectiveness",
        headers=admin_headers,
        params={"entity_type": "sale"},
    ).json()["data"]
    assert by_sale["group_by"] == "sale"
    sale_item = next(item for item in by_sale["items"] if item["key"] == sale.id)
    assert sale_item["title"] == "Sale Một"
    assert sale_item["views"] == 3
    assert sale_item["leads"] == 1
    unassigned = next(item for item in by_sale["items"] if item["key"] == "unassigned")
    assert unassigned["views"] == 2

    by_content = client.get(
        "/api/analytics/effectiveness",
        headers=admin_headers,
        params={"group_by": "content"},
    ).json()["data"]
    assert by_content["group_by"] == "page"
    pages = {item["key"]: item for item in by_content["items"]}
    assert pages["/p/dat-xuan-a"]["views"] == 3

    limited = client.get(
        "/api/analytics/effectiveness",
        headers=admin_headers,
        params={"group_by": "property", "limit": 1},
    ).json()["data"]
    assert len(limited["items"]) == 1
    assert limited["limit"] == 1

    bad_group = client.get(
        "/api/analytics/effectiveness", headers=admin_headers, params={"group_by": "bogus"}
    )
    assert bad_group.status_code == 400
    assert bad_group.json()["message"] == "Nhóm báo cáo không hợp lệ."
    bad_limit = client.get(
        "/api/analytics/effectiveness", headers=admin_headers, params={"limit": 0}
    )
    assert bad_limit.status_code == 400
    assert bad_limit.json()["message"] == "Giới hạn phải từ 1 đến 200."

    member = make_user(db_session, email="eff-member@example.com", role="member")
    assert client.get("/api/analytics/effectiveness", headers=auth_headers(member)).status_code == 403


def test_alerts_detection_contact_suppression_and_scope(client, db_session, admin_headers):
    hot = _create_property(client, admin_headers, title="Tin nhiều view chưa liên hệ")
    expired_prop = _create_property(client, admin_headers, title="Tin hết hạn còn view")
    stale = _create_property(client, admin_headers, title="Tin giá cũ")
    normal = _create_property(client, admin_headers, title="Tin bình thường")

    now = utcnow()
    rows = {p.id: p for p in db_session.query(Property).all()}
    rows[hot["id"]].view_count = 15
    rows[hot["id"]].contact_count = 0
    rows[hot["id"]].updated_at = now
    rows[expired_prop["id"]].status = "expired"
    rows[expired_prop["id"]].expires_at = now - timedelta(days=5)
    rows[expired_prop["id"]].view_count = 5
    rows[expired_prop["id"]].updated_at = now
    rows[stale["id"]].view_count = 2
    rows[stale["id"]].updated_at = now - timedelta(days=40)
    rows[normal["id"]].view_count = 1
    rows[normal["id"]].updated_at = now
    db_session.commit()

    res = client.get(
        "/api/analytics/alerts",
        headers=admin_headers,
        params={"min_views": 10, "stale_days": 30},
    )
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["total"] >= 3
    assert data["counts"]["high_views_no_contact"] == 1
    assert data["counts"]["expired_with_traffic"] == 1
    assert data["counts"]["stale_price"] == 1
    by_type = {}
    for alert in data["alerts"]:
        by_type.setdefault(alert["type"], []).append(alert)
    assert by_type["high_views_no_contact"][0]["property_id"] == hot["id"]
    assert by_type["high_views_no_contact"][0]["metrics"]["views"] == 15
    assert by_type["high_views_no_contact"][0]["severity"] == "warning"
    assert by_type["expired_with_traffic"][0]["property_id"] == expired_prop["id"]
    assert by_type["expired_with_traffic"][0]["severity"] == "error"
    assert by_type["expired_with_traffic"][0]["metrics"]["days_expired"] == 5
    assert by_type["stale_price"][0]["property_id"] == stale["id"]
    assert by_type["stale_price"][0]["metrics"]["days_since_update"] >= 40
    alert_ids = {alert["property_id"] for alert in data["alerts"]}
    assert normal["id"] not in alert_ids
    assert data["alerts"][0]["severity"] == "error"

    # A contact action suppresses high-views-no-contact alert.
    _event(client, "call_click", property_id=hot["id"], page_path="/p/hot")
    after_contact = client.get(
        "/api/analytics/alerts",
        headers=admin_headers,
        params={"min_views": 10, "stale_days": 30},
    ).json()["data"]
    assert after_contact["counts"].get("high_views_no_contact", 0) == 0

    # Lead created for property also counts as contact.
    _event(client, "property_view", property_id=hot["id"], page_path="/p/hot")
    hot_row = db_session.query(Property).filter(Property.id == hot["id"]).first()
    hot_row.contact_count = 0
    db_session.commit()
    db_session.query(AnalyticsEvent).filter(
        AnalyticsEvent.entity_id == hot["id"], AnalyticsEvent.event_type == "call_click"
    ).delete()
    db_session.commit()
    db_session.add(
        Lead(
            id="lead-alert-1",
            site_key="bds",
            name="Khách",
            phone="0905000222",
            source="website",
            status="new",
            property_id=hot["id"],
            investor_score=10,
            call_count=0,
            first_seen_at=utcnow(),
            last_seen_at=utcnow(),
            created_at=utcnow(),
            updated_at=utcnow(),
        )
    )
    db_session.commit()
    after_lead = client.get(
        "/api/analytics/alerts",
        headers=admin_headers,
        params={"min_views": 10, "stale_days": 30},
    ).json()["data"]
    assert after_lead["counts"].get("high_views_no_contact", 0) == 0

    team_lead = _make_team_lead(db_session, "alert-lead@example.com", "2")
    scoped = client.get("/api/analytics/alerts", headers=auth_headers(team_lead))
    assert scoped.status_code == 200
    assert scoped.json()["data"]["alerts"] == []

    member = make_user(db_session, email="alert-member@example.com", role="member")
    assert client.get("/api/analytics/alerts", headers=auth_headers(member)).status_code == 403

    bad = client.get("/api/analytics/alerts", headers=admin_headers, params={"min_views": 0})
    assert bad.status_code == 400
    assert bad.json()["message"] == "Ngưỡng lượt xem phải từ 1 đến 1000000."
