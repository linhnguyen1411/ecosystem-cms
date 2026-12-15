from datetime import timedelta

from app.models import AppSetting, Property, Team, utcnow

from .conftest import add_team_member, approve_sale, auth_headers, make_user


def _team(db, tag: str = "s"):
    lead = make_user(db, email=f"slead{tag}@example.com", role="team_lead", company_id="comp-test")
    member = make_user(
        db,
        email=f"smember{tag}@example.com",
        role="member",
        company_id="comp-test",
        phone="0905123456",
    )
    db.add(
        Team(
            id=f"steam-{tag}",
            name=f"Team {tag}",
            lead_user_id=lead.id,
            is_platform_root=False,
            referral_code=f"REF-S{tag}",
        )
    )
    db.commit()
    add_team_member(db, f"steam-{tag}", member.id)
    return lead, member, auth_headers(lead), auth_headers(member)


def _payload(**overrides):
    data = {
        "title": "Lô đất Nam Hòa Xuân",
        "price": 4.5,
        "area": 120,
        "type": "Đất nền",
        "area_name": "Nam Hòa Xuân",
        "location": "Nam Hòa Xuân, Cẩm Lệ, Đà Nẵng",
        "description": "Lô đất đẹp",
        "images": "https://cdn.example.com/cover.jpg",
    }
    data.update(overrides)
    return data


def _post(client, headers, **overrides):
    return client.post("/api/properties", headers=headers, json=_payload(**overrides))


def test_sale_profile_phone_verification_and_approval_gate(client, db_session, admin_headers):
    lead, member, lead_headers, member_headers = _team(db_session, "v")
    profile = client.get("/api/sales/profile", headers=member_headers)
    assert profile.status_code == 200
    data = profile.json()["data"]
    assert data["status"] == "unverified"
    assert data["phone_verified"] is False
    assert data["quality"]["grade"] == "C"

    draft = _post(client, member_headers, title="Tin nháp sale", status="draft", description="Nháp 1")
    assert draft.status_code == 200, draft.text
    draft_id = draft.json()["data"]["id"]
    blocked = client.post(f"/api/properties/{draft_id}/submit", headers=member_headers, json={})
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "SALE_NOT_APPROVED"

    put = client.put(
        "/api/sales/profile",
        headers=member_headers,
        json={
            "exchange_name": "Sàn ABC",
            "areas": ["Nam Hòa Xuân", "Hòa Xuân"],
            "property_types": ["Đất nền"],
            "experience_years": 5,
        },
    )
    assert put.status_code == 200, put.text
    put_data = put.json()["data"]
    assert put_data["areas"] == ["Nam Hòa Xuân", "Hòa Xuân"]
    assert put_data["exchange_name"] == "Sàn ABC"
    assert put_data["status"] == "unverified"

    no_phone = client.post("/api/sales/profile/submit", headers=member_headers)
    assert no_phone.status_code == 400
    assert no_phone.json()["code"] == "PHONE_NOT_VERIFIED"

    sent = client.post("/api/sales/phone/send-code", headers=member_headers)
    assert sent.status_code == 200, sent.text
    sent_data = sent.json()["data"]
    assert sent_data["phone"] == "090***456"
    assert sent_data["delivery"] == "dev"
    code = sent_data["dev_code"]
    assert len(code) == 6
    resend = client.post("/api/sales/phone/send-code", headers=member_headers)
    assert resend.status_code == 429
    assert resend.json()["code"] == "OTP_RATE_LIMIT"

    wrong_code = "000000" if code != "000000" else "111111"
    wrong = client.post("/api/sales/phone/verify", headers=member_headers, json={"code": wrong_code})
    assert wrong.status_code == 400
    bad_format = client.post("/api/sales/phone/verify", headers=member_headers, json={"code": "abc"})
    assert bad_format.status_code == 400
    verified = client.post("/api/sales/phone/verify", headers=member_headers, json={"code": code})
    assert verified.status_code == 200, verified.text
    assert verified.json()["data"]["phone_verified"] is True

    pending = client.post("/api/sales/profile/submit", headers=member_headers)
    assert pending.status_code == 200, pending.text
    assert pending.json()["data"]["status"] == "pending"

    independent = make_user(db_session, email="other-ind@example.com", role="independent")
    ind_headers = auth_headers(independent)
    assert client.get("/api/sales", headers=ind_headers).status_code == 403
    assert client.post(f"/api/sales/{member.id}/approve", headers=ind_headers).status_code == 403

    listed = client.get("/api/sales", headers=admin_headers, params={"status": "pending"})
    assert listed.status_code == 200
    assert member.id in [item["user_id"] for item in listed.json()["data"]]

    missing_reason = client.post(f"/api/sales/{member.id}/reject", headers=lead_headers, json={})
    assert missing_reason.status_code == 400
    approved = client.post(f"/api/sales/{member.id}/approve", headers=lead_headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["status"] == "approved"
    notis = client.get(
        "/api/notifications", headers=member_headers, params={"type": "sale_profile_approved"}
    ).json()["data"]
    assert len(notis) >= 1

    submitted = client.post(f"/api/properties/{draft_id}/submit", headers=member_headers, json={})
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["data"]["status"] == "pending"

    changed = client.put(
        "/api/sales/profile", headers=member_headers, json={"phone": "0905999888"}
    )
    assert changed.status_code == 200
    assert changed.json()["data"]["phone_verified"] is False
    draft2 = _post(client, member_headers, title="Tin nháp sale 2", status="draft", description="Nháp 2")
    draft2_id = draft2.json()["data"]["id"]
    blocked_phone = client.post(f"/api/properties/{draft2_id}/submit", headers=member_headers, json={})
    assert blocked_phone.status_code == 403
    assert blocked_phone.json()["code"] == "PHONE_NOT_VERIFIED"

    bad_phone = client.put("/api/sales/profile", headers=member_headers, json={"phone": "12345"})
    assert bad_phone.status_code == 400
    manual = client.post(
        f"/api/sales/{member.id}/verify-phone", headers=lead_headers, json={"note": "Gọi xác minh"}
    )
    assert manual.status_code == 200
    assert manual.json()["data"]["phone_verified"] is True
    ok2 = client.post(f"/api/properties/{draft2_id}/submit", headers=member_headers, json={})
    assert ok2.status_code == 200


def test_sale_profile_reject_and_resubmit(client, db_session, admin_headers):
    user = make_user(db_session, email="sale-reject@example.com", role="independent", phone="0912000111")
    headers = auth_headers(user)
    put = client.put(
        "/api/sales/profile",
        headers=headers,
        json={"name": "Sale Mới", "exchange_name": "Tự do", "areas": ["Liên Chiểu"]},
    )
    assert put.status_code == 200
    verified = client.post(f"/api/sales/{user.id}/verify-phone", headers=admin_headers, json={})
    assert verified.status_code == 200
    assert client.post("/api/sales/profile/submit", headers=headers).json()["data"]["status"] == "pending"
    rejected = client.post(
        f"/api/sales/{user.id}/reject",
        headers=admin_headers,
        json={"reason": "Thiếu thông tin kinh nghiệm"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["data"]["status"] == "rejected"
    assert rejected.json()["data"]["rejection_reason"] == "Thiếu thông tin kinh nghiệm"
    notis = client.get(
        "/api/notifications", headers=headers, params={"type": "sale_profile_rejected"}
    ).json()["data"]
    assert notis[0]["body"] == "Thiếu thông tin kinh nghiệm"
    resubmit = client.post("/api/sales/profile/submit", headers=headers)
    assert resubmit.status_code == 200
    assert resubmit.json()["data"]["status"] == "pending"
    approved = client.post(f"/api/sales/{user.id}/approve", headers=admin_headers)
    assert approved.status_code == 200
    assert approved.json()["data"]["status"] == "approved"


def test_posting_quotas_and_edit_limits(client, db_session, admin_headers):
    lead, member, lead_headers, member_headers = _team(db_session, "l")
    approve_sale(db_session, member)
    limits = client.get("/api/sales/limits", headers=member_headers).json()["data"]
    assert limits["grade"] == "C"
    assert limits["limits"]["max_daily"] == 6
    assert limits["limits"]["price_edits_per_day"] == 2
    assert limits["limits"]["edits_per_listing_per_day"] == 8
    assert limits["usage"]["created_24h"] == 0

    forced = _post(
        client,
        member_headers,
        title="Tin tự đăng công khai",
        status="available",
        description="Mô tả 0",
        images="",
    )
    assert forced.status_code == 200, forced.text
    first = forced.json()["data"]
    assert first["status"] == "pending"
    bypass = client.put(
        f"/api/properties/{first['id']}",
        headers=member_headers,
        json={"status": "available"},
    )
    assert bypass.status_code == 403
    assert bypass.json()["code"] == "MODERATION_REQUIRED"

    created_ids = [first["id"]]
    for index in range(1, 6):
        res = _post(
            client,
            member_headers,
            title=f"Tin sale {index}",
            status="draft",
            description=f"Mô tả riêng {index}",
            price=4.5 + index * 0.1,
            images="",
        )
        assert res.status_code == 200, res.text
        created_ids.append(res.json()["data"]["id"])
    over = _post(
        client, member_headers, title="Tin sale 6", status="draft", description="Mô tả riêng 6", images=""
    )
    assert over.status_code == 429
    assert over.json()["code"] == "POSTING_LIMIT_DAILY"

    for new_price in (5.5, 5.6):
        updated = client.put(
            f"/api/properties/{first['id']}",
            headers=member_headers,
            json={"price": new_price, "price_change_note": "Chủ đổi giá"},
        )
        assert updated.status_code == 200, updated.text
    blocked_price = client.put(
        f"/api/properties/{first['id']}",
        headers=member_headers,
        json={"price": 5.7, "price_change_note": "Đổi tiếp"},
    )
    assert blocked_price.status_code == 429
    assert blocked_price.json()["code"] == "PRICE_EDIT_LIMIT"

    edit_id = created_ids[1]
    for index in range(8):
        res = client.put(
            f"/api/properties/{edit_id}",
            headers=member_headers,
            json={"description": f"Nội dung chỉnh sửa lần {index}"},
        )
        assert res.status_code == 200, res.text
    blocked_edit = client.put(
        f"/api/properties/{edit_id}",
        headers=member_headers,
        json={"description": "Chỉnh sửa lần 9"},
    )
    assert blocked_edit.status_code == 429
    assert blocked_edit.json()["code"] == "EDIT_LIMIT"

    # Admin is not bound by sale quotas.
    admin_created = _post(client, admin_headers, title="Tin admin không giới hạn", price=6.0)
    assert admin_created.status_code == 200
    for new_price in (6.1, 6.2, 6.3):
        res = client.put(
            f"/api/properties/{admin_created.json()['data']['id']}",
            headers=admin_headers,
            json={"price": new_price},
        )
        assert res.status_code == 200


def test_active_listing_limit(client, db_session):
    lead, member, lead_headers, member_headers = _team(db_session, "a")
    approve_sale(db_session, member)
    now = utcnow()
    for index in range(60):
        db_session.add(
            Property(
                id=f"p-bulk-{index}",
                title=f"Tin active {index}",
                slug=f"tin-active-{index}",
                property_type="Đất nền",
                transaction_type="Bán",
                location="Đà Nẵng",
                area_name="Hòa Xuân",
                area_m2=100,
                price=4,
                price_per_m2=0.04,
                status="available",
                owner_user_id=member.id,
                created_by_user_id=member.id,
                company_id="comp-test",
                created_at=now,
                updated_at=now,
            )
        )
    db_session.commit()
    res = _post(client, member_headers, title="Tin vượt hạn mức active", status="draft")
    assert res.status_code == 429
    assert res.json()["code"] == "POSTING_LIMIT_ACTIVE"


def test_renew_property_rules_and_quota(client, db_session, admin_headers):
    admin_prop = _post(client, admin_headers, title="Tin admin gia hạn", price=4.0).json()["data"]
    first = client.post(f"/api/properties/{admin_prop['id']}/renew", headers=admin_headers, json={})
    assert first.status_code == 200, first.text
    assert first.json()["data"]["expires_at"] is not None
    too_early = client.post(f"/api/properties/{admin_prop['id']}/renew", headers=admin_headers, json={})
    assert too_early.status_code == 400
    assert "3 ngày" in too_early.json()["message"]

    lead, member, lead_headers, member_headers = _team(db_session, "r")
    approve_sale(db_session, member)
    draft = _post(client, member_headers, title="Tin sale gia hạn", status="draft", description="Mô tả r")
    prop_id = draft.json()["data"]["id"]
    not_ready = client.post(f"/api/properties/{prop_id}/renew", headers=member_headers, json={})
    assert not_ready.status_code == 400
    assert client.post(f"/api/properties/{prop_id}/submit", headers=member_headers, json={}).status_code == 200
    approved = client.post(
        f"/api/properties/{prop_id}/approve", headers=lead_headers, json={"expires_in_days": 1}
    )
    assert approved.status_code == 200

    row = db_session.query(AppSetting).filter(AppSetting.key == "app").first()
    if row:
        data = dict(row.data or {})
        data["listing_expiry_days"] = 1
        row.data = data
    else:
        db_session.add(AppSetting(key="app", data={"listing_expiry_days": 1}, updated_at=utcnow()))
    db_session.commit()

    # After approval the listing is public, lifting the member to grade A (10 renewals/day).
    for _index in range(10):
        renewed = client.post(f"/api/properties/{prop_id}/renew", headers=member_headers, json={})
        assert renewed.status_code == 200, renewed.text
        assert renewed.json()["data"]["status"] == "available"
    over = client.post(f"/api/properties/{prop_id}/renew", headers=member_headers, json={})
    assert over.status_code == 429
    assert over.json()["code"] == "RENEW_LIMIT"
    limits = client.get("/api/sales/limits", headers=member_headers).json()["data"]
    assert limits["usage"]["renewals_24h"] == 10

    expired_prop = _post(client, admin_headers, title="Tin hết hạn cần đăng lại", price=4.2).json()["data"]
    db_row = db_session.query(Property).filter(Property.id == expired_prop["id"]).first()
    db_row.status = "expired"
    db_row.expires_at = utcnow() - timedelta(days=1)
    db_session.commit()
    revived = client.post(f"/api/properties/{expired_prop['id']}/renew", headers=admin_headers, json={})
    assert revived.status_code == 200, revived.text
    revived_data = revived.json()["data"]
    assert revived_data["status"] == "available"
    assert revived_data["status_history"][-1]["from"] == "expired"
    assert revived_data["status_history"][-1]["to"] == "available"

    audit_logs = client.get(
        "/api/audit-logs",
        headers=admin_headers,
        params={"entity_type": "property", "entity_id": prop_id, "action": "renew"},
    ).json()["data"]
    assert len(audit_logs) == 10


def test_spam_flags_bait_price_duplicate_and_content(client, db_session, admin_headers):
    for index in range(3):
        res = _post(
            client,
            admin_headers,
            title=f"Tin thị trường {index}",
            description=f"Mô tả thị trường {index}",
            price=4.0,
            area=100,
            project_name="Dự án Spam",
            area_name="Hòa Xuân",
        )
        assert res.status_code == 200, res.text
        assert res.json()["data"]["spam_flags"] == []

    bait = _post(
        client,
        admin_headers,
        title="Tin mồi giá rẻ giật mình",
        description="Giá đầu tư cực rẻ",
        price=1.0,
        area=100,
        project_name="Dự án Spam",
        area_name="Hòa Xuân",
        status="pending",
    )
    assert bait.status_code == 200, bait.text
    bait_data = bait.json()["data"]
    bait_codes = [flag["code"] for flag in bait_data["spam_flags"]]
    assert "bait_price" in bait_codes
    bait_flag = next(flag for flag in bait_data["spam_flags"] if flag["code"] == "bait_price")
    assert bait_flag["comparable_count"] == 3

    queue = client.get("/api/moderation/queue", headers=admin_headers).json()["data"]
    assert queue["counts"]["spam_suspect"] >= 1
    by_id = {item["id"]: item for item in queue["items"]}
    assert "spam_suspect" in by_id[bait_data["id"]]["queue_reasons"]
    assert by_id[bait_data["id"]]["spam_flags"]

    first_dup = _post(
        client,
        admin_headers,
        title="Lô trùng nội dung đặc biệt",
        description="Mô tả trùng riêng biệt một",
        price=4.0,
        area=100,
        project_name="Dự án Khác",
        area_name="Thanh Khê",
        type="Nhà phố",
    )
    assert first_dup.status_code == 200, first_dup.text
    assert first_dup.json()["data"]["spam_flags"] == []
    second_dup = _post(
        client,
        admin_headers,
        title="Lô trùng nội dung đặc biệt",
        description="Mô tả trùng riêng biệt hai",
        price=4.0,
        area=100,
        project_name="Dự án Khác",
        area_name="Thanh Khê",
        type="Nhà phố",
    )
    assert second_dup.status_code == 200, second_dup.text
    dup_codes = [flag["code"] for flag in second_dup.json()["data"]["spam_flags"]]
    assert "duplicate_content" in dup_codes
    dup_flag = next(
        flag for flag in second_dup.json()["data"]["spam_flags"] if flag["code"] == "duplicate_content"
    )
    assert dup_flag["duplicate_property_id"] == first_dup.json()["data"]["id"]

    spam = _post(
        client,
        admin_headers,
        title="Tin liên hệ nhiều số",
        description="Liên hệ 0905000111 hoặc gọi 0905000222 để biết thêm",
        price=3.5,
        area=100,
        project_name="Dự án Khác 2",
        area_name="Liên Chiểu",
        type="Nhà phố",
    )
    assert spam.status_code == 200, spam.text
    spam_codes = [flag["code"] for flag in spam.json()["data"]["spam_flags"]]
    assert "spam_content" in spam_codes
