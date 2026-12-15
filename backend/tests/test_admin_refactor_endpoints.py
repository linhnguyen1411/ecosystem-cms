from app.models import Team

from .conftest import add_team_member, approve_sale, auth_headers, make_user


def _lead_and_member(db_session, tag: str = "ar"):
    lead = make_user(db_session, email=f"lead-{tag}@example.com", role="team_lead")
    member = make_user(db_session, email=f"member-{tag}@example.com", role="member")
    db_session.add(
        Team(
            id=f"team-{tag}",
            name=f"Team {tag}",
            lead_user_id=lead.id,
            is_platform_root=False,
            referral_code=f"REF-{tag.upper()}"[:32],
        )
    )
    db_session.commit()
    add_team_member(db_session, f"team-{tag}", member.id)
    approve_sale(db_session, member)
    return lead, member


def test_channels_returns_list_envelope(client, admin_headers):
    res = client.get("/api/channels", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()["data"]
    assert isinstance(data, list) and len(data) >= 4
    assert {"name", "platform", "connected", "last_sync"} <= set(data[0])
    assert client.get("/api/channels").status_code == 401


def test_moderation_policy_get_update_and_validation(client, db_session, admin_headers):
    lead, _member = _lead_and_member(db_session)

    defaults = client.get("/api/moderation/policy", headers=admin_headers)
    assert defaults.status_code == 200
    assert defaults.json()["data"]["require_roles"] == ["member", "pending_member", "independent"]
    assert defaults.json()["data"]["exempt_tiers"] == []

    updated = client.put(
        "/api/moderation/policy",
        headers=admin_headers,
        json={"require_roles": ["independent", "member"], "exempt_tiers": ["gold", "diamond"]},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"] == {
        "require_roles": ["member", "independent"],
        "exempt_tiers": ["diamond", "gold"],
    }
    assert client.get("/api/moderation/policy", headers=admin_headers).json()["data"]["exempt_tiers"] == [
        "diamond",
        "gold",
    ]

    invalid_role = client.put(
        "/api/moderation/policy",
        headers=admin_headers,
        json={"require_roles": ["ghost"], "exempt_tiers": []},
    )
    assert invalid_role.status_code == 400
    invalid_tier = client.put(
        "/api/moderation/policy",
        headers=admin_headers,
        json={"require_roles": [], "exempt_tiers": ["platinum"]},
    )
    assert invalid_tier.status_code == 400
    non_list = client.put(
        "/api/moderation/policy",
        headers=admin_headers,
        json={"require_roles": "member", "exempt_tiers": []},
    )
    assert non_list.status_code == 400

    # Team lead can read policy (property.distribute) but only super admin can change it.
    assert client.get("/api/moderation/policy", headers=auth_headers(lead)).status_code == 200
    forbidden = client.put(
        "/api/moderation/policy",
        headers=auth_headers(lead),
        json={"require_roles": [], "exempt_tiers": []},
    )
    assert forbidden.status_code == 403

    # Restore defaults so other tests see a clean settings document.
    client.put(
        "/api/moderation/policy",
        headers=admin_headers,
        json={"require_roles": ["member", "pending_member", "independent"], "exempt_tiers": []},
    )


def test_wallet_endpoints_for_admin_and_member(client, db_session, admin_headers):
    lead, member = _lead_and_member(db_session, tag="wal")

    wallets = client.get("/api/admin/wallets", headers=admin_headers)
    assert wallets.status_code == 200
    assert isinstance(wallets.json()["data"], list)

    mine = client.get("/api/wallet/my", headers=auth_headers(member))
    assert mine.status_code == 200
    assert "balance" in mine.json()["data"]["wallet"]

    topups = client.get("/api/wallet/topup-requests", headers=auth_headers(member))
    assert topups.status_code == 200

    admin_topups = client.get("/api/admin/wallet/topup-requests", headers=admin_headers)
    assert admin_topups.status_code == 200

    denied = client.get("/api/admin/wallets", headers=auth_headers(lead))
    assert denied.status_code == 403


def test_users_sales_and_settings_stub_endpoints(client, db_session, admin_headers):
    _lead, member = _lead_and_member(db_session, tag="usr")

    users = client.get("/api/users", headers=admin_headers)
    assert users.status_code == 200
    user_ids = {row["id"] for row in users.json()["data"]}
    assert member.id in user_ids

    sales = client.get("/api/sales", headers=admin_headers)
    assert sales.status_code == 200
    assert any(row["user_id"] == member.id for row in sales.json()["data"])

    status = client.get("/api/settings/agent-sync/status", headers=admin_headers)
    assert status.status_code == 200
    assert {"pending", "failed", "synced", "deadLetter"} <= set(status.json()["data"])

    flush = client.post("/api/settings/agent-sync/flush", headers=admin_headers, json={})
    assert flush.status_code == 200

    denied = client.get("/api/settings/agent-sync/status", headers=auth_headers(member))
    assert denied.status_code == 403


def test_dedupe_candidates_report_and_pair(client, db_session, admin_headers):
    from app.models import Property, utcnow

    now = utcnow()
    for idx, price in enumerate((5.0, 5.05)):
        db_session.add(
            Property(
                id=f"dedupe-prop-{idx}",
                slug=f"dedupe-prop-{idx}",
                title="Bán nhà 3 tầng Hòa Xuân 100m2",
                description="Nhà 3 tầng mới xây khu Hòa Xuân đầy đủ nội thất",
                property_type="Nhà phố",
                transaction_type="Bán",
                location="Hòa Xuân, Cẩm Lệ, Đà Nẵng",
                area_m2=100,
                price=price,
                status="available",
                owner_user_id="usr-owner",
                created_by_user_id="usr-owner",
                created_at=now,
                updated_at=now,
            )
        )
    db_session.commit()

    candidates = client.get("/api/properties/dedupe/candidates", headers=admin_headers)
    assert candidates.status_code == 200, candidates.text
    payload = candidates.json()["data"]
    assert "clusters" in payload and "summary" in payload
    assert any(
        {"dedupe-prop-0", "dedupe-prop-1"} <= {member["id"] for member in cluster["members"]}
        for cluster in payload["clusters"]
    )

    pair = client.get(
        "/api/properties/dedupe/pair/dedupe-prop-0/dedupe-prop-1", headers=admin_headers
    )
    assert pair.status_code == 200
    assert pair.json()["data"]["score"] >= 55

    check = client.post(
        "/api/properties/dedupe/check",
        headers=admin_headers,
        json={
            "draft": {
                "title": "Bán nhà 3 tầng Hòa Xuân 100m2",
                "type": "Nhà phố",
                "transaction_type": "Bán",
                "location": "Hòa Xuân, Cẩm Lệ, Đà Nẵng",
                "area": 100,
                "price": 5.0,
                "owner_user_id": "usr-owner",
            }
        },
    )
    assert check.status_code == 200
    assert check.json()["data"]["warnings"]
    other_owner = client.post(
        "/api/properties/dedupe/check",
        headers=admin_headers,
        json={
            "draft": {
                "title": "Bán nhà 3 tầng Hòa Xuân 100m2",
                "type": "Nhà phố",
                "transaction_type": "Bán",
                "location": "Hòa Xuân, Cẩm Lệ, Đà Nẵng",
                "area": 100,
                "price": 5.0,
                "owner_user_id": "usr-other",
            }
        },
    )
    assert other_owner.status_code == 200
    assert other_owner.json()["data"]["warnings"] == []

    report = client.get("/api/properties/dedupe/report", headers=admin_headers)
    assert report.status_code == 200
    assert report.json()["data"]["total_listings"] >= 2


def test_dedupe_is_scoped_to_same_account(client, db_session, admin_headers):
    from app.models import Property, utcnow

    now = utcnow()
    base = {
        "title": "Đất nền Hòa Xuân 100m2 giá 3 tỷ",
        "description": "Đất nền khu Hòa Xuân sổ đỏ chính chủ",
        "property_type": "Đất nền",
        "transaction_type": "Bán",
        "location": "Hòa Xuân, Cẩm Lệ, Đà Nẵng",
        "area_m2": 100,
        "price": 3.0,
        "status": "available",
        "created_at": now,
        "updated_at": now,
    }
    for prop_id, owner in (
        ("scope-a1", "acct-a"),
        ("scope-a2", "acct-a"),
        ("scope-b1", "acct-b"),
    ):
        db_session.add(
            Property(
                **base,
                id=prop_id,
                slug=prop_id,
                owner_user_id=owner,
                created_by_user_id=owner,
            )
        )
    db_session.commit()

    payload = client.get("/api/properties/dedupe/candidates", headers=admin_headers).json()["data"]
    member_sets = [{member["id"] for member in cluster["members"]} for cluster in payload["clusters"]]
    assert {"scope-a1", "scope-a2"} in member_sets
    assert all("scope-b1" not in ids for ids in member_sets)
    assert all({"scope-a1", "scope-b1"} != ids for ids in member_sets)

    # Cross-account mark/merge must be rejected.
    mark = client.post(
        "/api/properties/scope-b1/duplicate",
        headers=admin_headers,
        json={"canonical_property_id": "scope-a1"},
    )
    assert mark.status_code == 400
    merge = client.post(
        "/api/properties/dedupe/merge",
        headers=admin_headers,
        json={"canonicalId": "scope-a1", "duplicateIds": ["scope-b1"], "reason": "Thử gộp khác tài khoản"},
    )
    assert merge.status_code == 400
    assert "cùng một tài khoản" in merge.json()["message"]
