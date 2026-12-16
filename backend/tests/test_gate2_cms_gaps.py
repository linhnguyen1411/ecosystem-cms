"""Cổng 2: bổ sung phần thiếu — hotline thống nhất, xem trước như khách,
mẫu nội dung Fanpage/Group cần người duyệt, bàn làm việc sale."""

from __future__ import annotations

import json
from datetime import timedelta

from app.models import Lead, Notification, Property, Team, User, Viewing, utcnow
from app.services.site_config import get_site_branding

from .conftest import add_team_member, approve_sale, auth_headers, make_user


def _team_setup(db, tag: str = "g2"):
    lead = make_user(db, email=f"lead-{tag}@example.com", role="team_lead", company_id="comp-test")
    member = make_user(
        db,
        email=f"member-{tag}@example.com",
        role="member",
        company_id="comp-test",
        phone="0905123456",
    )
    outsider = make_user(
        db,
        email=f"out-{tag}@example.com",
        role="member",
        company_id="comp-test",
        phone="0905123499",
    )
    db.add(
        Team(
            id=f"team-{tag}",
            name=f"Team {tag}",
            lead_user_id=lead.id,
            is_platform_root=False,
            referral_code=f"REF-G2{tag}",
        )
    )
    db.commit()
    add_team_member(db, f"team-{tag}", member.id)
    approve_sale(db, member)
    approve_sale(db, lead)
    return lead, member, outsider, auth_headers(lead), auth_headers(member), auth_headers(outsider)


def _post_property(client, headers, **overrides):
    payload = {
        "title": "Lô đất Nam Hòa Xuân",
        "price": 4.5,
        "area": 120,
        "type": "Đất nền",
        "area_name": "Nam Hòa Xuân",
        "location": "Nam Hòa Xuân, Cẩm Lệ, Đà Nẵng",
        "legal_status": "Sổ hồng",
        "description": "Lô đất đẹp, đường 7.5m, sổ sẵn công chứng.",
        "selling_points": ["Mặt tiền đường 7.5m", "Sổ hồng riêng"],
        "images": "https://cdn.example.com/cover.jpg",
    }
    payload.update(overrides)
    res = client.post("/api/properties", headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()["data"]


def test_branding_hotline_default_and_env_override(client, monkeypatch):
    monkeypatch.delenv("HOTLINE", raising=False)
    monkeypatch.delenv("BRAND_NAME", raising=False)
    branding = get_site_branding()
    assert branding["hotline"] == "0947 92 43 43"

    monkeypatch.setenv("HOTLINE", "0900000111")
    monkeypatch.setenv("BRAND_NAME", "Thương Hiệu Thử")
    branding = get_site_branding()
    assert branding["hotline"] == "0900000111"
    assert branding["site_name"] == "Thương Hiệu Thử"


def test_preview_as_customer_for_draft_and_public_still_hidden(
    client, db_session, admin_headers
):
    lead, member, outsider, lead_headers, member_headers, outsider_headers = _team_setup(
        db_session, "pv"
    )
    draft = _post_property(
        client,
        member_headers,
        title="Tin nháp xem trước",
        status="draft",
        internal_notes="Ghi chú nội bộ không được lộ",
    )
    assert draft["status"] == "draft"
    # Public API không thấy tin nháp.
    public_ids = [item["id"] for item in client.get("/api/public/properties").json()["data"]]
    assert draft["id"] not in public_ids
    assert client.get(f"/api/public/listing/{draft['slug']}").status_code == 404

    preview = client.get(f"/api/properties/{draft['id']}/preview", headers=member_headers)
    assert preview.status_code == 200, preview.text
    data = preview.json()["data"]
    assert data["preview_mode"] is True
    assert data["status"] == "draft"
    assert data["is_public"] is False
    assert data["preview"]["title"] == "Tin nháp xem trước"
    assert data["preview"]["location"] == "Nam Hòa Xuân, Cẩm Lệ, Đà Nẵng"
    assert data["preview"]["price"] == 4.5
    assert data["preview"]["gallery_images"]
    assert data["hotline"] == "0947 92 43 43"
    assert "internal_notes" not in data["preview"]
    assert "Ghi chú nội bộ không được lộ" not in json.dumps(data, ensure_ascii=False)

    # Người ngoài không được xem trước tin chưa công khai.
    denied = client.get(f"/api/properties/{draft['id']}/preview", headers=outsider_headers)
    assert denied.status_code in (403, 404)

    # Admin xem được và preview phản ánh lý do từ chối nếu có.
    rejected = _post_property(
        client, member_headers, title="Tin bị từ chối", status="draft"
    )
    client.post(f"/api/properties/{rejected['id']}/submit", headers=member_headers, json={})
    res = client.post(
        f"/api/properties/{rejected['id']}/reject",
        headers=lead_headers,
        json={"reason": "Ảnh chưa đúng thực tế"},
    )
    assert res.status_code == 200, res.text
    preview_rejected = client.get(
        f"/api/properties/{rejected['id']}/preview", headers=member_headers
    ).json()["data"]
    assert preview_rejected["status"] == "rejected"
    assert preview_rejected["rejection_reason"] == "Ảnh chưa đúng thực tế"


def test_share_templates_require_human_approval_and_never_auto_post(
    client, db_session, admin, admin_headers
):
    lead, member, outsider, lead_headers, member_headers, outsider_headers = _team_setup(
        db_session, "tpl"
    )
    public_before = len(client.get("/api/public/properties").json()["data"])
    prop = _post_property(client, member_headers, title="Nhà phố Hòa Xuân 5x20")
    prop_id = prop["id"]

    empty = client.get(f"/api/properties/{prop_id}/share-templates", headers=member_headers)
    assert empty.status_code == 200
    assert empty.json()["data"]["templates"] == []
    assert empty.json()["data"]["auto_publish"] is False

    generated = client.post(
        f"/api/properties/{prop_id}/share-templates/generate",
        headers=member_headers,
        json={},
    )
    assert generated.status_code == 200, generated.text
    data = generated.json()["data"]
    assert data["requires_human_approval"] is True
    assert data["auto_publish"] is False
    assert len(data["templates"]) == 2
    by_channel = {item["channel"]: item for item in data["templates"]}
    assert set(by_channel) == {"fanpage", "group"}
    fanpage_content = by_channel["fanpage"]["content"]
    assert "Nhà phố Hòa Xuân 5x20" in fanpage_content
    assert "4.5 tỷ" in fanpage_content
    assert "0947 92 43 43" in fanpage_content
    assert "https://" in fanpage_content
    assert "batdongsandanang" in by_channel["group"]["content"]
    for item in data["templates"]:
        assert item["status"] == "pending_approval"
        assert item["requires_human_approval"] is True
        assert item["auto_publish"] is False

    template_id = by_channel["fanpage"]["id"]
    # Sale/member không tự duyệt mẫu của chính mình.
    self_approve = client.post(
        f"/api/properties/{prop_id}/share-templates/{template_id}/approve",
        headers=member_headers,
    )
    assert self_approve.status_code == 403

    # Người duyệt cần quyền distribute.
    approved = client.post(
        f"/api/properties/{prop_id}/share-templates/{template_id}/approve",
        headers=lead_headers,
    )
    assert approved.status_code == 200, approved.text
    approved_data = approved.json()["data"]
    assert approved_data["template"]["status"] == "approved"
    assert approved_data["template"]["reviewed_by"] == lead.id
    assert approved_data["auto_publish"] is False
    assert approved_data["posted"] is False
    assert approved_data["template"]["auto_publish"] is False

    # Reject cần lý do.
    group_id = by_channel["group"]["id"]
    missing = client.post(
        f"/api/properties/{prop_id}/share-templates/{group_id}/reject",
        headers=lead_headers,
        json={},
    )
    assert missing.status_code == 400
    rejected = client.post(
        f"/api/properties/{prop_id}/share-templates/{group_id}/reject",
        headers=lead_headers,
        json={"reason": "Nội dung chưa đúng giá"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["data"]["template"]["status"] == "rejected"
    assert rejected.json()["data"]["template"]["rejection_reason"] == "Nội dung chưa đúng giá"

    # Lưu bền trong metadata tin, không tạo bài đăng công khai mới.
    stored = client.get(f"/api/properties/{prop_id}/share-templates", headers=member_headers)
    stored_by_id = {item["id"]: item for item in stored.json()["data"]["templates"]}
    assert stored_by_id[template_id]["status"] == "approved"
    assert stored_by_id[group_id]["status"] == "rejected"
    assert len(client.get("/api/public/properties").json()["data"]) == public_before

    # Người ngoài không xem được mẫu.
    assert (
        client.get(
            f"/api/properties/{prop_id}/share-templates", headers=outsider_headers
        ).status_code
        in (403, 404)
    )
    logs = client.get(
        "/api/audit-logs",
        headers=admin_headers,
        params={"entity_type": "property_share_template"},
    )
    assert logs.status_code == 200
    assert len(logs.json()["data"]) >= 3


def test_sale_workspace_lists_my_listings_leads_viewings_and_reminders(
    client, db_session
):
    lead, member, outsider, lead_headers, member_headers, outsider_headers = _team_setup(
        db_session, "ws"
    )
    mine = _post_property(client, member_headers, title="Tin của tôi", status="available")
    other = _post_property(client, outsider_headers, title="Tin người khác")

    row = db_session.query(Property).filter_by(id=mine["id"]).first()
    now = utcnow()
    row.status = "available"
    row.view_count = 17
    row.contact_count = 3
    row.expires_at = now + timedelta(days=1)
    row.updated_at = now - timedelta(days=20)
    db_session.commit()

    db_session.add(
        Lead(
            id="lead-ws-1",
            name="Khách được giao",
            phone="0909000111",
            status="new",
            source="website",
            property_id=mine["id"],
            assigned_sale_id=member.id,
            investor_score=80,
            assigned_member_ids=[],
        )
    )
    db_session.add(
        Lead(
            id="lead-ws-other",
            name="Khách người khác",
            phone="0909000222",
            status="new",
            source="website",
            assigned_sale_id= outsider.id,
            investor_score=50,
            assigned_member_ids=[],
        )
    )
    db_session.add(
        Viewing(
            id="vw-ws-1",
            property_id=mine["id"],
            sale_id=member.id,
            scheduled_at=now + timedelta(days=1),
            status="scheduled",
            created_by=member.id,
        )
    )
    db_session.add(
        Notification(
            id="noti-ws-1",
            user_id=member.id,
            type="property_approved",
            title="Tin đã được duyệt",
            created_at=now,
        )
    )
    db_session.commit()

    res = client.get("/api/sales/workspace", headers=member_headers)
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["counts"]["listings"] == 1
    assert data["counts"]["available"] == 1
    assert data["counts"]["needs_update"] == 1
    assert data["counts"]["leads"] == 1
    assert data["counts"]["viewings"] == 1
    assert data["counts"]["unread_notifications"] == 1
    listings = data["listings"]
    assert [item["id"] for item in listings] == [mine["id"]]
    item = listings[0]
    assert item["view_count"] == 17
    assert item["contact_count"] == 3
    assert "expiring_soon" in item["update_reasons"]
    assert "stale_content" in item["update_reasons"]
    assert item["needs_update"] is True
    assert [lead_item["id"] for lead_item in data["leads"]] == ["lead-ws-1"]
    assert data["leads"][0]["name"] == "Khách được giao"
    assert data["viewings"][0]["id"] == "vw-ws-1"
    assert data["notifications"][0]["id"] == "noti-ws-1"
    assert all(entry["id"] != other["id"] for entry in listings)
    assert "0909000222" not in json.dumps(data, ensure_ascii=False)
