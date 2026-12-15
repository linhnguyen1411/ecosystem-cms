from datetime import timedelta

from app.models import Property, Team, utcnow

from .conftest import add_team_member, approve_sale, auth_headers, make_user


def _team_setup(db, tag: str = "1"):
    lead = make_user(db, email=f"lead{tag}@example.com", role="team_lead", company_id="comp-test")
    member = make_user(db, email=f"member{tag}@example.com", role="member", company_id="comp-test")
    db.add(
        Team(
            id=f"team-{tag}",
            name=f"Team {tag}",
            lead_user_id=lead.id,
            is_platform_root=False,
            referral_code=f"REF-T{tag}",
        )
    )
    db.commit()
    add_team_member(db, f"team-{tag}", member.id)
    approve_sale(db, member)
    return lead, member, auth_headers(lead), auth_headers(member)


def _post_property(client, headers, **overrides):
    payload = {
        "title": "Lô đất Nam Hòa Xuân",
        "price": 4.5,
        "area": 120,
        "type": "Đất nền",
        "area_name": "Nam Hòa Xuân",
        "location": "Nam Hòa Xuân, Cẩm Lệ, Đà Nẵng",
        "description": "Lô đất đẹp",
        "images": "https://cdn.example.com/cover.jpg",
    }
    payload.update(overrides)
    res = client.post("/api/properties", headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()["data"]


def test_submit_approve_reject_notifications_and_queue(client, db_session, admin):
    lead, member, lead_headers, member_headers = _team_setup(db_session)

    draft = _post_property(client, member_headers, title="Tin nháp member", status="draft")
    submitted = client.post(f"/api/properties/{draft['id']}/submit", headers=member_headers, json={})
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["data"]["status"] == "pending"

    lead_noti = client.get("/api/notifications", headers=lead_headers).json()["data"]
    assert len(lead_noti) == 1
    assert lead_noti[0]["type"] == "property_submitted"

    queue = client.get("/api/moderation/queue", headers=lead_headers)
    assert queue.status_code == 200
    queue_data = queue.json()["data"]
    assert queue_data["counts"]["pending"] == 1
    assert queue_data["counts"]["missing_images"] == 0
    assert queue_data["items"][0]["id"] == draft["id"]
    assert "pending" in queue_data["items"][0]["queue_reasons"]

    approved = client.post(
        f"/api/properties/{draft['id']}/approve",
        headers=lead_headers,
        json={"expires_in_days": 15},
    )
    assert approved.status_code == 200, approved.text
    approved_data = approved.json()["data"]
    assert approved_data["status"] == "available"
    assert approved_data["approved_by"] == lead.id
    assert approved_data["expires_at"] is not None
    assert approved_data["status_history"][-1]["to"] == "available"

    member_noti = client.get("/api/notifications", headers=member_headers).json()["data"]
    assert len(member_noti) == 1
    assert member_noti[0]["type"] == "property_approved"
    noti_id = member_noti[0]["id"]
    read = client.post(f"/api/notifications/{noti_id}/read", headers=member_headers)
    assert read.status_code == 200
    assert read.json()["data"]["is_read"] is True
    assert client.post("/api/notifications/read-all", headers=member_headers).status_code == 200

    # Reject requires a reason and notifies the owner.
    draft2 = _post_property(client, member_headers, title="Tin nháp 2", status="draft")
    client.post(f"/api/properties/{draft2['id']}/submit", headers=member_headers, json={})
    missing_reason = client.post(
        f"/api/properties/{draft2['id']}/reject", headers=lead_headers, json={}
    )
    assert missing_reason.status_code == 400
    assert missing_reason.json()["message"] == "Vui lòng nhập lý do từ chối tin."
    rejected = client.post(
        f"/api/properties/{draft2['id']}/reject",
        headers=lead_headers,
        json={"reason": "Thiếu ảnh mặt tiền"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["data"]["status"] == "rejected"
    reject_noti = client.get(
        "/api/notifications", headers=member_headers, params={"type": "property_rejected"}
    ).json()["data"]
    assert reject_noti[0]["data"]["reason"] == "Thiếu ảnh mặt tiền"

    # Member cannot see moderation queue.
    denied = client.get("/api/moderation/queue", headers=member_headers)
    assert denied.status_code == 403

    # Submit again after rejection is allowed.
    resubmitted = client.post(
        f"/api/properties/{draft2['id']}/submit", headers=member_headers, json={}
    )
    assert resubmitted.status_code == 200
    assert resubmitted.json()["data"]["status"] == "pending"

    # Audit logs admin only.
    assert client.get("/api/audit-logs", headers=member_headers).status_code == 403
    logs = client.get(
        "/api/audit-logs",
        headers=auth_headers(admin),
        params={"entity_type": "property", "entity_id": draft["id"], "action": "approve"},
    ).json()["data"]
    assert any(log["id"] for log in logs)
    assert logs[0]["after"]["status"] == "available"


def test_property_reports_and_queue_alerts(client, db_session, admin):
    prop = _post_property(client, auth_headers(admin), title="Tin bị báo cáo")
    missing_reason = client.post("/api/public/reports", json={"property_id": prop["id"], "reason": ""})
    assert missing_reason.status_code == 400
    missing_prop = client.post(
        "/api/public/reports", json={"property_id": "missing", "reason": "Sai giá"}
    )
    assert missing_prop.status_code == 404
    created = client.post(
        "/api/public/reports", json={"slug": prop["slug"], "reason": "Giá không đúng thực tế"}
    )
    assert created.status_code == 200
    report = created.json()["data"]
    assert report["status"] == "open"

    # Make another property stale.
    stale = _post_property(client, auth_headers(admin), title="Tin cũ")
    row = db_session.query(Property).filter_by(id=stale["id"]).first()
    row.updated_at = utcnow() - timedelta(days=45)
    db_session.commit()

    queue = client.get("/api/moderation/queue", headers=auth_headers(admin)).json()["data"]
    assert queue["counts"]["reported"] == 1
    assert queue["counts"]["stale_price"] == 1
    by_id = {item["id"]: item for item in queue["items"]}
    assert "reported" in by_id[prop["id"]]["queue_reasons"]
    assert by_id[prop["id"]]["open_reports"][0]["reason"] == "Giá không đúng thực tế"
    assert "stale_price" in by_id[stale["id"]]["queue_reasons"]

    reports = client.get("/api/reports", headers=auth_headers(admin), params={"status": "open"}).json()["data"]
    assert reports[0]["id"] == report["id"]
    resolved = client.put(
        f"/api/reports/{report['id']}",
        headers=auth_headers(admin),
        json={"status": "resolved"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["data"]["status"] == "resolved"
    bad_status = client.put(
        f"/api/reports/{report['id']}", headers=auth_headers(admin), json={"status": "nope"}
    )
    assert bad_status.status_code == 400


def test_duplicate_detection_mark_unmark_and_public_behavior(client, admin_headers):
    first = _post_property(
        client,
        admin_headers,
        title="Lô 12 khu B Nam Hòa Xuân",
        project_name="Nam Hòa Xuân",
        block="B",
        lot="12",
        price=4.5,
        area=120,
    )
    second = _post_property(
        client,
        admin_headers,
        title="Bán lô 12 khu B Nam Hòa Xuân đẹp",
        project_name="Nam Hòa Xuân",
        block="B",
        lot="12",
        price=4.5,
        area=120,
    )
    unrelated = _post_property(
        client,
        admin_headers,
        title="Căn hộ ven biển",
        project_name="Sun Symphony",
        block="A",
        lot="9",
        price=8.0,
        area=75,
        type="Căn hộ",
    )

    candidates = client.get(
        f"/api/properties/{second['id']}/duplicates", headers=admin_headers
    ).json()["data"]
    assert candidates[0]["property"]["id"] == first["id"]
    assert candidates[0]["score"] >= 80
    assert "same_project" in candidates[0]["reasons"]
    assert all(item["property"]["id"] != unrelated["id"] for item in candidates)

    marked = client.post(
        f"/api/properties/{second['id']}/duplicate",
        headers=admin_headers,
        json={"canonical_property_id": first["id"], "redirect_approved": True},
    )
    assert marked.status_code == 200, marked.text
    assert marked.json()["data"]["dedupe"]["status"] == "duplicate"
    assert marked.json()["data"]["dedupe"]["canonical_property_id"] == first["id"]

    public_ids = [item["id"] for item in client.get("/api/public/properties").json()["data"]]
    assert first["id"] in public_ids and second["id"] not in public_ids
    detail = client.get(f"/api/public/listing/{second['slug']}").json()["data"]
    assert detail["noindex"] is True
    assert detail["canonical_path"] == f"/{first['slug']}"
    assert detail["redirect_approved"] is True

    audit_logs = client.get(
        "/api/audit-logs",
        headers=admin_headers,
        params={"entity_type": "property", "entity_id": second["id"], "action": "mark_duplicate"},
    ).json()["data"]
    assert audit_logs[0]["after"]["dedupe"]["canonical_property_id"] == first["id"]

    self_mark = client.post(
        f"/api/properties/{second['id']}/duplicate",
        headers=admin_headers,
        json={"canonical_property_id": second["id"]},
    )
    assert self_mark.status_code == 400

    unmarked = client.delete(f"/api/properties/{second['id']}/duplicate", headers=admin_headers)
    assert unmarked.status_code == 200
    assert unmarked.json()["data"]["dedupe"]["status"] == "unique"
    public_ids = [item["id"] for item in client.get("/api/public/properties").json()["data"]]
    assert second["id"] in public_ids


def test_sale_quality_score_and_access(client, db_session, admin):
    lead, member, lead_headers, member_headers = _team_setup(db_session, tag="q")
    good = _post_property(client, member_headers, title="Tin tốt", status="draft", images="https://cdn.example.com/a.jpg")
    client.post(f"/api/properties/{good['id']}/submit", headers=member_headers, json={})
    client.post(f"/api/properties/{good['id']}/approve", headers=lead_headers, json={})
    bad = _post_property(client, member_headers, title="Tin xấu", status="pending", images="")
    client.post(
        f"/api/properties/{bad['id']}/reject",
        headers=lead_headers,
        json={"reason": "Thiếu ảnh"},
    )
    dup = _post_property(client, member_headers, title="Tin trùng", status="available")
    client.post(
        f"/api/properties/{dup['id']}/duplicate",
        headers=auth_headers(admin),
        json={"canonical_property_id": good["id"]},
    )

    res = client.get("/api/sales/quality", headers=member_headers)
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["user_id"] == member.id
    assert data["metrics"]["total"] == 3
    assert data["metrics"]["duplicates"] == 1
    assert data["metrics"]["statuses"]["available"] == 1
    assert data["metrics"]["statuses"]["pending"] == 1
    assert data["metrics"]["statuses"]["rejected"] == 1
    assert 0 <= data["score"] <= 100
    assert data["breakdown"]["duplicate_penalty"] == 10.0
    assert data["breakdown"]["rejected_penalty"] == 5.0

    as_admin = client.get(f"/api/sales/{member.id}/quality", headers=auth_headers(admin))
    assert as_admin.status_code == 200
    assert as_admin.json()["data"]["score"] == data["score"]

    independent = make_user(db_session, email="independent@example.com", role="independent")
    denied = client.get(f"/api/sales/{member.id}/quality", headers=auth_headers(independent))
    assert denied.status_code == 403


def test_customer_interactions_and_matching(client, admin_headers):
    customer_res = client.post(
        "/api/customers",
        headers=admin_headers,
        json={
            "name": "Anh Minh",
            "phone": "0905111222",
            "budget": 5,
            "interested_area": "Nam Hòa Xuân",
            "property_type": "Đất nền",
        },
    )
    assert customer_res.status_code == 200, customer_res.text
    customer = customer_res.json()["data"]
    cid = customer["id"]

    best = _post_property(
        client,
        admin_headers,
        title="Đất Nam Hòa Xuân 4 tỷ 5",
        area_name="Nam Hòa Xuân",
        type="Đất nền",
        price=4.5,
        area=120,
    )
    over_budget = _post_property(
        client,
        admin_headers,
        title="Đất Nam Hòa Xuân 8 tỷ",
        area_name="Nam Hòa Xuân",
        type="Đất nền",
        price=8.0,
        area=150,
    )
    other_area = _post_property(
        client,
        admin_headers,
        title="Căn hộ trung tâm",
        area_name="Hải Châu",
        type="Căn hộ",
        price=4.0,
        area=80,
    )
    pending = _post_property(
        client,
        admin_headers,
        title="Đất chờ duyệt",
        area_name="Nam Hòa Xuân",
        type="Đất nền",
        price=4.2,
        area=110,
        status="pending",
    )

    matches = client.get(f"/api/customers/{cid}/matches", headers=admin_headers)
    assert matches.status_code == 200
    match_data = matches.json()["data"]
    ids = [item["property"]["id"] for item in match_data]
    assert ids[0] == best["id"]
    assert over_budget["id"] not in ids
    assert pending["id"] not in ids
    assert other_area["id"] in ids
    assert "trong_ngan_sach" in match_data[0]["reasons"]
    assert "dung_khu_vuc" in match_data[0]["reasons"]
    assert "dung_loai_tai_san" in match_data[0]["reasons"]
    assert match_data[0]["matched"]["area"] is True

    bad_kind = client.post(
        f"/api/customers/{cid}/interactions",
        headers=admin_headers,
        json={"kind": "unknown"},
    )
    assert bad_kind.status_code == 400
    added = client.post(
        f"/api/customers/{cid}/interactions",
        headers=admin_headers,
        json={
            "kind": "call",
            "note": "Khách quan tâm lô góc",
            "happened_at": "2026-12-15T08:00:00Z",
            "next_follow_up_at": "2026-12-17T09:00:00Z",
        },
    )
    assert added.status_code == 200, added.text
    interaction = added.json()["data"]
    assert interaction["kind"] == "call"
    assert interaction["happened_at"] == "2026-12-15T08:00:00Z"
    assert interaction["next_follow_up_at"] == "2026-12-17T09:00:00Z"
    listed = client.get(f"/api/customers/{cid}/interactions", headers=admin_headers).json()["data"]
    assert len(listed) == 1
    assert listed[0]["note"] == "Khách quan tâm lô góc"


def test_viewings_lifecycle_and_scope(client, db_session, admin):
    lead, member, lead_headers, member_headers = _team_setup(db_session, tag="v")
    prop = _post_property(client, member_headers, title="Tin có lịch xem", status="available")
    customer = client.post(
        "/api/customers",
        headers=auth_headers(admin),
        json={"name": "Chị Lan", "phone": "0905333444"},
    ).json()["data"]

    missing_property = client.post("/api/viewings", headers=member_headers, json={})
    assert missing_property.status_code == 400
    missing_time = client.post(
        "/api/viewings",
        headers=member_headers,
        json={"property_id": prop["id"]},
    )
    assert missing_time.status_code == 400

    created = client.post(
        "/api/viewings",
        headers=member_headers,
        json={
            "property_id": prop["id"],
            "scheduled_at": "2026-12-20T09:00:00Z",
            "result_note": "Hẹn tại cổng dự án",
        },
    )
    assert created.status_code == 200, created.text
    viewing = created.json()["data"]
    assert viewing["status"] == "scheduled"
    assert viewing["scheduled_at"] == "2026-12-20T09:00:00Z"
    assert viewing["sale_id"] == member.id

    mine = client.get("/api/viewings", headers=member_headers).json()["data"]
    assert [item["id"] for item in mine] == [viewing["id"]]

    other_member = make_user(db_session, email="other@example.com", role="member", company_id="comp-test")
    add_team_member(db_session, "team-v", other_member.id)
    # Team member can access team property/viewing via appointments.manage team scope.
    team_view = client.get("/api/viewings", headers=auth_headers(other_member))
    assert team_view.status_code == 200

    updated = client.put(
        f"/api/viewings/{viewing['id']}",
        headers=member_headers,
        json={"status": "done", "result_note": "Khách đồng ý đặt cọc"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["status"] == "done"
    assert updated.json()["data"]["result_note"] == "Khách đồng ý đặt cọc"

    bad_status = client.put(
        f"/api/viewings/{viewing['id']}",
        headers=member_headers,
        json={"status": "bogus"},
    )
    assert bad_status.status_code == 400

    with_customer = client.post(
        "/api/viewings",
        headers=auth_headers(admin),
        json={
            "property_id": prop["id"],
            "customer_id": customer["id"],
            "scheduled_at": "2026-12-21T10:00:00Z",
            "sale_id": lead.id,
        },
    )
    assert with_customer.status_code == 200
    noti = client.get("/api/notifications", headers=lead_headers, params={"type": "viewing_scheduled"}).json()["data"]
    assert len(noti) == 1
    assert noti[0]["data"]["property_id"] == prop["id"]
