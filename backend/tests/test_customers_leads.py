from app.models import CrmCustomer, Lead, LeadEvent, Team
from app.security import build_token_for_user

from .conftest import add_team_member, auth_headers, make_user


def test_customer_crud_pending_supplement_and_duplicate_phone(client, admin_headers):
    no_phone = client.post(
        "/api/customers",
        headers=admin_headers,
        json={"name": "Khách chưa số", "interested_area": "Hòa Xuân, Hải Châu", "property_type": "Đất nền"},
    )
    assert no_phone.status_code == 200
    data = no_phone.json()["data"]
    assert data["status"] == "pending_supplement"
    assert data["phone"] == ""
    assert data["interested_area"] == "Hòa Xuân, Hải Châu"
    assert data["property_type"] == "Đất nền"

    created = client.post(
        "/api/customers",
        headers=admin_headers,
        json={"name": "Khách A", "phone": "+84 912 345 678", "budget": 4.5, "demand_type": "buy"},
    )
    assert created.status_code == 200
    cust = created.json()["data"]
    assert cust["phone_normalized"] == "0912345678"
    assert cust["budget"] == 4.5
    assert cust["status"] == "new"

    dup = client.post(
        "/api/customers",
        headers=admin_headers,
        json={"name": "Khách B", "phone": "0912345678"},
    )
    assert dup.status_code == 409
    assert dup.json()["message"] == "Số điện thoại đã tồn tại trong CRM (khách hàng: Khách A)."

    updated = client.put(
        f"/api/customers/{cust['id']}",
        headers=admin_headers,
        json={"notes": "Gọi lại chiều", "status": "qualified", "preferred_areas": ["Ngũ Hành Sơn"]},
    )
    assert updated.status_code == 200
    updated_data = updated.json()["data"]
    assert updated_data["notes"] == "Gọi lại chiều"
    assert updated_data["status"] == "qualified"
    assert updated_data["preferred_areas"] == ["Ngũ Hành Sơn"]

    listed = client.get("/api/customers", headers=admin_headers, params={"search": "khách a"})
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["data"]] == [cust["id"]]

    paged = client.get("/api/customers", headers=admin_headers, params={"page": 1, "limit": 1, "sort": "score_desc"})
    assert paged.json()["data"]["pagination"]["total"] == 2

    deleted = client.delete(f"/api/customers/{cust['id']}", headers=admin_headers)
    assert deleted.status_code == 200
    assert deleted.json()["message"] == "Đã xóa khách hàng thành công"
    assert client.put(f"/api/customers/{cust['id']}", headers=admin_headers, json={}).status_code == 404


def test_public_lead_capture_dedupe_and_crm_sync(client, admin_headers):
    first = client.post(
        "/api/public/leads",
        json={
            "name": "Nhà đầu tư Hà Nội",
            "phone": "0987654321",
            "city": "Hà Nội",
            "interest_type": "dat-nen",
            "budget_range": "over-10",
            "source": "lead_magnet",
            "magnet_slug": "tai-lieu-dau-tu",
        },
    )
    assert first.status_code == 200
    first_data = first.json()["data"]
    assert first_data["investor_score"] == 10 + 50 + 30 + 20 + 10
    assert first_data["score_breakdown"]["budget"] == 50

    # Same phone: update instead of duplicate, keep max score, fresh access token
    second = client.post(
        "/api/public/leads",
        json={"name": "Nhà đầu tư Hà Nội 2", "phone": "+84 987 654 321", "city": "Đà Nẵng"},
    )
    assert second.status_code == 200
    second_data = second.json()["data"]
    assert second_data["id"] == first_data["id"]
    assert second_data["investor_score"] == first_data["investor_score"]
    assert second_data["access_token"] != first_data["access_token"]

    leads = client.get("/api/investor-leads", headers=admin_headers)
    assert leads.status_code == 200
    lead_items = leads.json()["data"]
    assert len(lead_items) == 1
    assert lead_items[0]["name"] == "Nhà đầu tư Hà Nội 2"

    events = client.get(f"/api/investor-leads/{first_data['id']}/events", headers=admin_headers)
    assert events.status_code == 200
    event_types = [e["event_type"] for e in events.json()["data"]]
    assert event_types.count("generate_lead") == 2
    assert "download_report" in event_types

    # Auto-created CRM customer with normalized phone
    customers = client.get("/api/customers", headers=admin_headers).json()["data"]
    assert len(customers) == 1
    assert customers[0]["phone_normalized"] == "0987654321"
    assert customers[0]["status"] == "hot"


def test_public_lead_validation_and_contact(client, admin_headers):
    bad = client.post("/api/public/leads", json={"name": "No phone"})
    assert bad.status_code == 400
    assert bad.json()["message"] == "Vui lòng nhập họ tên và số điện thoại."

    bad_contact = client.post("/api/public/contact", json={"name": "", "phone": ""})
    assert bad_contact.status_code == 400
    assert bad_contact.json()["message"] == "Vui lòng nhập tên và số điện thoại."

    contact = client.post(
        "/api/public/contact",
        json={"name": "Khách form cũ", "phone": "0911111111", "area": "Hòa Xuân", "budget": "5-10 tỷ"},
    )
    assert contact.status_code == 200
    assert contact.json()["data"]["id"]

    lead = client.get("/api/investor-leads", headers=admin_headers).json()["data"][0]
    assert lead["source"] == "contact_form_legacy"
    assert lead["budget_range"] == "5-10"


def test_lead_call_status_convert_and_events(client, db_session, admin_headers):
    lead_res = client.post(
        "/api/public/leads",
        json={
            "name": "Lead Convert",
            "phone": "0933333333",
            "city": "Đà Nẵng",
            "budget_range": "5-10",
            "interest_type": "can-ho",
        },
    )
    lead_id = lead_res.json()["data"]["id"]

    invalid = client.patch(
        f"/api/investor-leads/{lead_id}/status",
        headers=admin_headers,
        json={"status": "nonsense"},
    )
    assert invalid.status_code == 400
    assert invalid.json()["message"] == "Status không hợp lệ."

    called = client.post(
        f"/api/investor-leads/{lead_id}/call",
        headers=admin_headers,
        json={"status": "called", "note": "Đã gọi, hẹn xem đất", "callbackAt": "2026-12-20T09:00:00Z"},
    )
    assert called.status_code == 200
    assert called.json()["data"]["callCount"] == 1

    forbidden_call = client.post(
        f"/api/investor-leads/{lead_id}/call",
        headers=admin_headers,
        json={"status": "converted_to_customer"},
    )
    assert forbidden_call.status_code == 400

    converted = client.post(
        f"/api/investor-leads/{lead_id}/convert-to-customer",
        headers=admin_headers,
    )
    assert converted.status_code == 200
    customer = converted.json()["data"]
    assert customer["phone_normalized"] == "0933333333"

    from app.models import Lead

    db_session.expire_all()
    lead = db_session.query(Lead).filter(Lead.id == lead_id).first()
    assert lead.status == "converted_to_customer"
    assert lead.converted_customer_id == customer["id"]

    # Default list hides converted leads; includeConverted shows them
    default_list = client.get("/api/investor-leads", headers=admin_headers)
    assert default_list.json()["data"] == []
    with_converted = client.get(
        "/api/investor-leads", headers=admin_headers, params={"includeConverted": "true"}
    )
    assert [item["id"] for item in with_converted.json()["data"]] == [lead_id]

    # Calling convert again reuses same customer
    again = client.post(f"/api/investor-leads/{lead_id}/convert-to-customer", headers=admin_headers)
    assert again.status_code == 200
    assert again.json()["data"]["id"] == customer["id"]


def test_member_crm_requires_entitlement(client, db_session, admin):
    db_session.add(
        Team(
            id="team-1",
            name="Team 1",
            lead_user_id=admin.id,
            is_platform_root=False,
            referral_code="REF-TEAM1",
        )
    )
    db_session.commit()
    member = make_user(db_session, email="crm-member@example.com", role="member", company_id="comp-test")
    add_team_member(db_session, "team-1", member.id)
    headers = auth_headers(member)

    denied = client.get("/api/customers", headers=headers)
    assert denied.status_code == 403
    assert denied.json()["message"] == "Tính năng này yêu cầu gói cao cấp."

    from app.models import Entitlement, utcnow
    from datetime import timedelta

    now = utcnow()
    db_session.add(
        Entitlement(
            id="ent-1",
            subject_type="user",
            subject_id=member.id,
            plan="pro",
            features=["crm", "investor_leads"],
            starts_at=now - timedelta(days=1),
            expires_at=now + timedelta(days=30),
            source="admin_grant",
        )
    )
    db_session.commit()

    allowed = client.get("/api/customers", headers=headers)
    assert allowed.status_code == 200
    leads_allowed = client.get("/api/investor-leads", headers=headers)
    assert leads_allowed.status_code == 200
