from types import SimpleNamespace

from app.models import Property, ShortLink, utcnow
from app.services.quick_property_parser import parse_quick_property_text

from .conftest import auth_headers, make_user


QUICK_HIGHLIGHT_SAMPLE = (
    "Chính chủ cần bán gấp lô đất B2-15 lô 45 KĐT Nam Hòa Xuân, "
    "mặt tiền đường 7.5m Minh Mạng, diện tích 100m2 (5x20), hướng Đông Nam mát mẻ, "
    "sổ hồng riêng sẵn sàng sang tên. Giá bán nhanh 3.85 tỷ bớt lộc. "
    "Liên hệ chính chủ: 0905777594."
)


def test_phone_validation_profile_crm_and_users(client, db_session, admin_headers):
    member = make_user(db_session, email="qa-member@example.com", role="member")
    member_headers = auth_headers(member)

    bad_profile = client.put("/api/auth/profile", headers=member_headers, json={"phone": "123"})
    assert bad_profile.status_code == 400
    assert "không hợp lệ" in bad_profile.json()["message"]
    bad_profile_alpha = client.put(
        "/api/auth/profile", headers=member_headers, json={"phone": "abc"}
    )
    assert bad_profile_alpha.status_code == 400
    ok_profile = client.put(
        "/api/auth/profile", headers=member_headers, json={"phone": "0905 777 594"}
    )
    assert ok_profile.status_code == 200, ok_profile.text

    bad_customer = client.post(
        "/api/customers", headers=admin_headers, json={"name": "Khách QA", "phone": "abc"}
    )
    assert bad_customer.status_code == 400
    assert "không hợp lệ" in bad_customer.json()["message"]
    customer = client.post(
        "/api/customers",
        headers=admin_headers,
        json={"name": "Khách QA", "phone": "0905 777 594"},
    )
    assert customer.status_code == 200, customer.text
    customer_id = customer.json()["data"]["id"]
    bad_update = client.put(
        f"/api/customers/{customer_id}", headers=admin_headers, json={"phone": "123"}
    )
    assert bad_update.status_code == 400

    bad_user = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "name": "Sale QA",
            "email": "sale-qa@example.com",
            "password": "StrongPass456!",
            "phone": "123",
        },
    )
    assert bad_user.status_code == 400


def test_lead_edit_delete_conversion_preserves_content_and_reports(
    client, db_session, admin_headers
):
    captured = client.post(
        "/api/public/leads",
        json={
            "name": "Lead QA",
            "phone": "0905123456",
            "city": "Đà Nẵng",
            "interest_type": "dat-nen",
            "budget_range": "3-5-ty",
            "note": "Quan tâm lô Nam Hòa Xuân gần trường học",
            "source": "qa-test",
        },
    )
    assert captured.status_code == 200, captured.text
    lead_id = captured.json()["data"]["id"]

    listed = client.get("/api/investor-leads", headers=admin_headers)
    assert listed.status_code == 200, listed.text
    lead_item = next(item for item in listed.json()["data"] if item["id"] == lead_id)
    assert lead_item["note"]
    assert lead_item["promote_detail"]["originalContent"] == "Quan tâm lô Nam Hòa Xuân gần trường học"
    assert lead_item["promote_detail"]["phone"] == "0905123456"
    assert lead_item["promote_detail"]["primaryPhone"] == "0905123456"
    assert "0905123456" in lead_item["promote_detail"]["phones"]

    bad_patch = client.patch(
        f"/api/investor-leads/{lead_id}", headers=admin_headers, json={"phone": "abc"}
    )
    assert bad_patch.status_code == 400
    patched = client.patch(
        f"/api/investor-leads/{lead_id}",
        headers=admin_headers,
        json={"name": "Lead QA Đã Sửa", "phone": "0912345678", "note": "Ghi chú mới"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["data"]["name"] == "Lead QA Đã Sửa"
    assert patched.json()["data"]["note"] == "Ghi chú mới"

    converted = client.post(
        f"/api/investor-leads/{lead_id}/convert-to-customer", headers=admin_headers
    )
    assert converted.status_code == 200, converted.text
    customer_id = converted.json()["data"]["id"]
    assert "0912345678" in (converted.json()["data"].get("notes") or "")

    active_leads = client.get("/api/investor-leads", headers=admin_headers).json()["data"]
    assert lead_id not in [item["id"] for item in active_leads]
    all_leads = client.get(
        "/api/investor-leads", headers=admin_headers, params={"includeConverted": "true"}
    ).json()["data"]
    assert lead_id in [item["id"] for item in all_leads]

    report = client.get("/api/analytics/overview", headers=admin_headers)
    assert report.status_code == 200, report.text
    overview = report.json()["data"]
    assert overview["totals"]["lead_records"] >= 1
    assert overview["totals"]["crm_customers"] >= 1
    assert any(day.get("lead_records", 0) >= 1 for day in overview["by_day"])
    assert any(day.get("crm_customers", 0) >= 1 for day in overview["by_day"])

    edited_customer = client.put(
        f"/api/customers/{customer_id}",
        headers=admin_headers,
        json={"name": "Khách CRM Đã Sửa", "phone": "0987654321"},
    )
    assert edited_customer.status_code == 200, edited_customer.text
    assert edited_customer.json()["data"]["name"] == "Khách CRM Đã Sửa"
    deleted_customer = client.delete(
        f"/api/customers/{customer_id}", headers=admin_headers
    )
    assert deleted_customer.status_code == 200
    deleted_lead = client.delete(
        f"/api/investor-leads/{lead_id}", headers=admin_headers
    )
    assert deleted_lead.status_code == 200
    remaining = client.get(
        "/api/investor-leads", headers=admin_headers, params={"includeConverted": "true"}
    ).json()["data"]
    assert lead_id not in [item["id"] for item in remaining]


def test_shortlink_localhost_rewrite_and_delete(client, db_session, admin_headers, monkeypatch):
    monkeypatch.setattr(
        "app.routers.seo.get_settings",
        lambda: SimpleNamespace(app_url="https://bdsdanang.site"),
    )
    now = utcnow()
    link = ShortLink(
        id="sl-qa-legacy",
        slug="qa-legacy",
        target_url="http://localhost:5173/tin-mau?utm_source=fb#top",
        title="Link cũ",
        is_active=True,
        created_by="usr-admin",
        created_at=now,
        updated_at=now,
    )
    db_session.add(link)
    db_session.commit()

    listed = client.get("/api/admin/short-links", headers=admin_headers)
    assert listed.status_code == 200, listed.text
    item = next(entry for entry in listed.json()["data"] if entry["id"] == link.id)
    assert item["target_url"] == "https://bdsdanang.site/tin-mau?utm_source=fb#top"
    assert item["short_url"] == "https://bdsdanang.site/s/qa-legacy"

    redirect = client.get("/s/qa-legacy", follow_redirects=False)
    assert redirect.status_code in (301, 302, 307, 308)
    assert redirect.headers["location"] == "https://bdsdanang.site/tin-mau?utm_source=fb#top"

    deleted = client.delete(f"/api/admin/short-links/{link.id}", headers=admin_headers)
    assert deleted.status_code == 200
    assert db_session.query(ShortLink).filter_by(id=link.id).first() is None


def test_public_dto_price_per_m2_listing_source_and_parser(client, db_session, admin_headers):
    payload = {
        "title": "Lô đất QA giá m2",
        "price": 4.5,
        "area": 120,
        "type": "Đất nền",
        "location": "Nam Hòa Xuân, Đà Nẵng",
        "description": "Tin test QA",
        "images": "https://cdn.example.com/cover.jpg",
        "listing_source": "owner",
    }
    created = client.post("/api/properties", headers=admin_headers, json=payload)
    assert created.status_code == 200, created.text
    prop = created.json()["data"]
    assert prop["listing_source"] == "owner"
    public_listed = client.get("/api/public/properties")
    public_item = next(
        item for item in public_listed.json()["data"] if item["id"] == prop["id"]
    )
    assert public_item["price_per_m2"] == 37.5

    bad_source = client.post(
        "/api/properties", headers=admin_headers, json={**payload, "listing_source": "khac"}
    )
    assert bad_source.status_code == 400
    bad_update = client.put(
        f"/api/properties/{prop['id']}",
        headers=admin_headers,
        json={"listing_source": "khac"},
    )
    assert bad_update.status_code == 400

    parsed = parse_quick_property_text(QUICK_HIGHLIGHT_SAMPLE)
    assert parsed["listing_source"] == "owner"
    assert parsed["highlights"]
    assert "Chính chủ" in parsed["title"]
    assert "hướng Đông Nam" in parsed["title"]
    assert "Sổ hồng riêng" in parsed["title"]
    broker_parsed = parse_quick_property_text("Bán lô đất B2-15 lô 45 Nam Hòa Xuân 100m2 giá 3,85 tỷ")
    assert broker_parsed["listing_source"] == "broker"


def test_viewings_user_and_utilities_delete_disable(client, db_session, admin, admin_headers):
    now = utcnow()
    prop = Property(
        id="p-qa-viewing",
        site_key="bds",
        title="Tin QA xem nhà",
        slug="tin-qa-xem-nha",
        property_type="Đất nền",
        transaction_type="Bán",
        location="Đà Nẵng",
        price=4.0,
        area_m2=100,
        status="available",
        rich_description="",
        description="",
        meta={},
        slug_history=[],
        owner_user_id=admin.id,
        created_by_user_id=admin.id,
        created_at=now,
        updated_at=now,
    )
    db_session.add(prop)
    db_session.commit()

    viewing = client.post(
        "/api/viewings",
        headers=admin_headers,
        json={"property_id": prop.id, "scheduled_at": "2026-12-20T09:00:00Z"},
    )
    assert viewing.status_code == 200, viewing.text
    viewing_id = viewing.json()["data"]["id"]
    deleted_viewing = client.delete(f"/api/viewings/{viewing_id}", headers=admin_headers)
    assert deleted_viewing.status_code == 200

    target = make_user(db_session, email="qa-delete-user@example.com", role="member")
    deleted_user = client.delete(f"/api/users/{target.id}", headers=admin_headers)
    assert deleted_user.status_code == 200
    assert client.delete(f"/api/users/{admin.id}", headers=admin_headers).status_code == 400

    put = client.put(
        "/api/utilities/loan", headers=admin_headers, json={"status": "inactive"}
    )
    assert put.status_code == 200
    admin_list = client.get("/api/utilities", headers=admin_headers)
    assert admin_list.status_code == 200
    admin_tools = {item["key"]: item for item in admin_list.json()["data"]}
    assert len(admin_tools) == 24
    assert admin_tools["loan"]["status"] == "inactive"
    public_tools = client.get("/api/public/utilities").json()["data"]
    assert "loan" not in [item["key"] for item in public_tools]
    assert len(public_tools) == 23


def test_ai_gateway_status_matches_dashboard_and_providers(
    client, db_session, admin_headers, monkeypatch
):
    monkeypatch.setattr("app.services.ai._env_value", lambda name: "")
    gateway = client.get("/api/ai-gateway/status", headers=admin_headers)
    assert gateway.status_code == 200, gateway.text
    status = gateway.json()["data"]
    assert status["aiStatus"] in ("Working", "Offline")
    assert status["aiStatusLabel"]
    providers = client.get("/api/ai-gateway/providers", headers=admin_headers)
    assert providers.status_code == 200
    rows = providers.json()["data"]
    assert any(row["id"] == "gemini" for row in rows)

    dash = client.get("/api/dashboard", headers=admin_headers)
    assert dash.status_code == 200
    hero = dash.json()["data"]["hero"]
    assert hero["aiStatus"] == status["aiStatus"]
    assert hero["aiStatusLabel"] == status["aiStatusLabel"]
