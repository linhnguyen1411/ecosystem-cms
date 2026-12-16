"""Bổ sung API còn thiếu cho local: Lead Magnet (admin + công khai) và Tự động hoá mô phỏng."""

from __future__ import annotations

from app.models import AnalyticsEvent, AppSetting, Lead, LeadEvent

from .conftest import auth_headers, make_user


def test_lead_magnet_admin_meta_and_public_unlock(client, db_session, admin_headers):
    assert client.get("/api/lead-magnet-content").status_code == 401
    meta = client.get("/api/lead-magnet-content", headers=admin_headers)
    assert meta.status_code == 200, meta.text
    items = meta.json()["data"]
    by_slug = {item["slug"]: item for item in items}
    assert by_slug["bao-cao-nam-da-nang-2026"]["contentType"] == "report"
    assert by_slug["bao-cao-nam-da-nang-2026"]["itemCount"] == 43
    assert by_slug["top-20-co-hoi-dau-tu"]["contentType"] == "opportunity-framework"
    assert by_slug["top-20-co-hoi-dau-tu"]["itemCount"] == 19
    assert all(item["source"] == "static-framework" for item in items)

    magnets = client.get("/api/public/lead-magnets")
    assert magnets.status_code == 200
    assert {item["slug"] for item in magnets.json()["data"]} == set(by_slug)

    assert client.get("/api/public/lead-magnets/khong-ton-tai/content?token=x").status_code == 404
    no_token = client.get("/api/public/lead-magnets/bao-cao-nam-da-nang-2026/content")
    assert no_token.status_code == 403
    assert no_token.json()["requires_form"] is True
    bad_token = client.get("/api/public/lead-magnets/bao-cao-nam-da-nang-2026/content?token=abc")
    assert bad_token.status_code == 403
    assert bad_token.json()["requires_form"] is True

    captured = client.post(
        "/api/public/leads",
        json={
            "name": "Khách Tài Liệu",
            "phone": "0905123456",
            "email": "tailieu@example.com",
            "source": "lead_magnet_bao-cao-nam-da-nang-2026",
            "magnet_slug": "bao-cao-nam-da-nang-2026",
            "form_type": "lead_magnet",
        },
    )
    assert captured.status_code == 200, captured.text
    token = captured.json()["data"]["access_token"]
    assert token

    wrong_slug = client.get(f"/api/public/lead-magnets/top-20-co-hoi-dau-tu/content?token={token}")
    assert wrong_slug.status_code == 403

    unlocked = client.get(f"/api/public/lead-magnets/bao-cao-nam-da-nang-2026/content?token={token}")
    assert unlocked.status_code == 200, unlocked.text
    payload = unlocked.json()["data"]
    assert payload["magnet"]["slug"] == "bao-cao-nam-da-nang-2026"
    assert payload["content"]["type"] == "investment-report"
    assert len(payload["content"]["chapters"]) == 5
    assert payload["lead_name"] == "Khách Tài Liệu"

    lead = db_session.query(Lead).filter(Lead.access_token == token).first()
    events = db_session.query(LeadEvent).filter(LeadEvent.lead_id == lead.id).all()
    assert any(event.event_type == "download_report" for event in events)


def test_automations_list_toggle_run_demo_and_permissions(client, db_session, admin, admin_headers):
    assert client.get("/api/automations").status_code == 401
    member = make_user(db_session, email="auto-member@example.com", role="member")
    member_headers = auth_headers(member)
    assert client.get("/api/automations", headers=member_headers).status_code == 403

    listed = client.get("/api/automations", headers=admin_headers)
    assert listed.status_code == 200, listed.text
    tasks = listed.json()["data"]
    assert len(tasks) == 3
    assert all(task["status"] == "inactive" for task in tasks)
    assert all(task["run_count"] == 0 for task in tasks)

    toggled = client.post(
        f"/api/automations/{tasks[0]['id']}/toggle", headers=admin_headers
    )
    assert toggled.status_code == 200, toggled.text
    assert toggled.json()["data"]["status"] == "active"
    assert "ACTIVE" in toggled.json()["data"]["logs"][0]

    missing = client.post("/api/automations/khong-co/toggle", headers=admin_headers)
    assert missing.status_code == 404

    demo = client.post("/api/automations/run-demo", headers=admin_headers)
    assert demo.status_code == 200, demo.text
    after = {item["id"]: item for item in demo.json()["data"]}
    assert after[tasks[0]["id"]]["run_count"] == 1
    assert after[tasks[0]["id"]]["last_run"] is not None
    assert "không gửi/đăng ra nền tảng ngoài" in after[tasks[0]["id"]]["logs"][0]
    assert after[tasks[1]["id"]]["run_count"] == 0

    stored = db_session.query(AppSetting).filter(AppSetting.key == "automations").first()
    assert stored is not None
    assert len(stored.data["items"]) == 3
    assert stored.data["items"][0]["status"] == "active"

    # Toggling off persists and run-demo no longer increments that task.
    off = client.post(f"/api/automations/{tasks[0]['id']}/toggle", headers=admin_headers)
    assert off.json()["data"]["status"] == "inactive"
    demo2 = client.post("/api/automations/run-demo", headers=admin_headers)
    assert {item["id"]: item for item in demo2.json()["data"]}[tasks[0]["id"]]["run_count"] == 1


def test_public_track_view_site_event(client, db_session):
    res = client.post("/api/public/track-view", json={"type": "site"})
    assert res.status_code == 200, res.text
    assert res.json()["data"]["tracked"] is True
    event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "page_view")
        .order_by(AnalyticsEvent.occurred_at.desc())
        .first()
    )
    assert event is not None
    assert event.site_key == "bds"

    missing = client.post("/api/public/track-view", json={"type": "property", "propertyId": "khong-co"})
    assert missing.status_code == 404
