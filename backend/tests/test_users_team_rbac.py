from datetime import timedelta

from app.models import (
    CrmCustomer,
    Entitlement,
    Lead,
    Property,
    Team,
    TeamMember,
    User,
    utcnow,
)

from .conftest import add_team_member, auth_headers, make_user


def _future_iso(days: int = 30) -> str:
    return (utcnow() + timedelta(days=days)).isoformat() + "Z"


def _team_setup(db, tag: str):
    lead = make_user(
        db,
        email=f"lead-{tag}@example.com",
        role="team_lead",
        company_id=f"comp-{tag}",
        name=f"Lead {tag}",
    )
    member = make_user(
        db,
        email=f"member-{tag}@example.com",
        role="member",
        company_id=f"comp-{tag}",
        name=f"Member {tag}",
    )
    db.add(
        Team(
            id=f"team-{tag}",
            name=f"Team {tag}",
            lead_user_id=lead.id,
            is_platform_root=False,
            referral_code=f"TEAM-{tag.upper()}",
            company_id=f"comp-{tag}",
        )
    )
    db.commit()
    add_team_member(db, f"team-{tag}", member.id)
    return lead, member, auth_headers(lead), auth_headers(member)


def test_users_list_scope_and_roles(client, db_session, admin_headers):
    member = make_user(db_session, email="member-list@example.com", role="member", company_id="comp-a")
    assert client.get("/api/users", headers=auth_headers(member)).status_code == 403

    response = client.get("/api/users", headers=admin_headers)
    assert response.status_code == 200
    assert any(item["email"] == "admin@bdsdanang.site" for item in response.json()["data"])

    company_admin = make_user(
        db_session, email="company-admin@example.com", role="company", company_id="comp-a"
    )
    same_company = make_user(
        db_session, email="same-company@example.com", role="member", company_id="comp-a"
    )
    other_company = make_user(
        db_session, email="other-company@example.com", role="member", company_id="comp-b"
    )
    owner = make_user(db_session, email="owner-list@example.com", role="owner", company_id=None)
    company_users = client.get("/api/users", headers=auth_headers(company_admin))
    assert company_users.status_code == 200
    emails = {item["email"] for item in company_users.json()["data"]}
    assert {"company-admin@example.com", "same-company@example.com"} <= emails
    assert "other-company@example.com" not in emails
    assert owner.email not in emails

    lead, team_member, lead_headers, _ = _team_setup(db_session, "LIST")
    outsider = make_user(
        db_session, email="outsider-list@example.com", role="member", company_id=lead.company_id
    )
    lead_users = client.get("/api/users", headers=lead_headers)
    assert lead_users.status_code == 200
    lead_emails = {item["email"] for item in lead_users.json()["data"]}
    assert team_member.email in lead_emails
    assert lead.email in lead_emails
    assert outsider.email not in lead_emails
    assert same_company.email not in lead_emails


def test_users_create_update_and_guards(client, db_session, admin, admin_headers):
    missing = client.post("/api/users", headers=admin_headers, json={"name": "A"})
    assert missing.status_code == 400
    assert missing.json()["message"] == "Tên, email và password là bắt buộc."

    weak = client.post(
        "/api/users",
        headers=admin_headers,
        json={"name": "A", "email": "weak@example.com", "password": "123"},
    )
    assert weak.status_code == 400

    created = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "name": "Company User",
            "email": "company-created@example.com",
            "password": "StrongPass123!",
            "role": "company",
            "company_id": "comp-x",
        },
    )
    assert created.status_code == 200, created.text
    created_data = created.json()["data"]
    assert created_data["role"] == "company"
    assert created_data["company_id"] == "comp-x"
    assert created_data["agent_tier"] == "normal"

    duplicate = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "name": "Dup",
            "email": "company-created@example.com",
            "password": "StrongPass123!",
        },
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["message"] == "Email đã tồn tại."

    invalid_role = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "name": "Bad",
            "email": "bad-role@example.com",
            "password": "StrongPass123!",
            "role": "admin",
        },
    )
    assert invalid_role.status_code == 400
    assert invalid_role.json()["message"] == "Role không hợp lệ."

    company_admin = make_user(
        db_session, email="company-creator@example.com", role="company", company_id="comp-a"
    )
    company_created = client.post(
        "/api/users",
        headers=auth_headers(company_admin),
        json={
            "name": "Forced Member",
            "email": "forced-member@example.com",
            "password": "StrongPass123!",
            "role": "owner",
        },
    )
    assert company_created.status_code == 200, company_created.text
    assert company_created.json()["data"]["role"] == "member"
    assert company_created.json()["data"]["company_id"] == "comp-a"

    lead_only = make_user(db_session, email="lead-create@example.com", role="team_lead")
    lead_created = client.post(
        "/api/users",
        headers=auth_headers(lead_only),
        json={
            "name": "Lead Create",
            "email": "lead-create-2@example.com",
            "password": "StrongPass123!",
        },
    )
    assert lead_created.status_code == 403

    target = created_data
    updated = client.put(
        f"/api/users/{target['id']}",
        headers=admin_headers,
        json={"name": "Renamed", "password": "StrongPass456!"},
    )
    assert updated.status_code == 200, updated.text
    updated_data = updated.json()["data"]
    assert updated_data["name"] == "Renamed"
    assert updated_data["token_version"] == target["token_version"] + 1

    bad_tier = client.put(
        f"/api/users/{target['id']}",
        headers=admin_headers,
        json={"agent_tier": "legendary"},
    )
    assert bad_tier.status_code == 400
    assert bad_tier.json()["message"] == "Bậc Administrator chỉ dành cho chủ sở hữu."

    invalid_update_role = client.put(
        f"/api/users/{target['id']}",
        headers=admin_headers,
        json={"role": "boss"},
    )
    assert invalid_update_role.status_code == 400

    email_conflict = client.put(
        f"/api/users/{target['id']}",
        headers=admin_headers,
        json={"email": "admin@bdsdanang.site"},
    )
    assert email_conflict.status_code == 409

    self_deactivate = client.put(
        f"/api/users/{admin.id}",
        headers=admin_headers,
        json={"status": "inactive"},
    )
    assert self_deactivate.status_code == 400
    assert self_deactivate.json()["message"] == "Bạn không thể tự vô hiệu hóa tài khoản của mình."

    owner1 = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "name": "Owner One",
            "email": "owner-one@example.com",
            "password": "StrongPass123!",
            "role": "owner",
        },
    ).json()["data"]
    assert owner1["agent_tier"] == "legendary"
    assert owner1["company_id"] is None

    last_owner_demote = client.put(
        f"/api/users/{owner1['id']}",
        headers=admin_headers,
        json={"role": "member"},
    )
    assert last_owner_demote.status_code == 400
    assert last_owner_demote.json()["message"] == "Không thể hạ quyền owner cuối cùng."

    last_owner_disable = client.put(
        f"/api/users/{owner1['id']}",
        headers=admin_headers,
        json={"status": "inactive"},
    )
    assert last_owner_disable.status_code == 400
    assert last_owner_disable.json()["message"] == "Không thể vô hiệu hóa owner cuối cùng."

    owner2 = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "name": "Owner Two",
            "email": "owner-two@example.com",
            "password": "StrongPass123!",
            "role": "owner",
        },
    ).json()["data"]
    demoted = client.put(
        f"/api/users/{owner1['id']}",
        headers=admin_headers,
        json={"role": "member"},
    )
    assert demoted.status_code == 200
    assert demoted.json()["data"]["role"] == "member"
    assert demoted.json()["data"]["agent_tier"] == "normal"
    assert owner2["id"]

    same_company_member = make_user(
        db_session, email="company-target@example.com", role="member", company_id="comp-a"
    )
    other_company_member = make_user(
        db_session, email="other-target@example.com", role="member", company_id="comp-b"
    )
    same_company_admin = make_user(
        db_session, email="company-peer@example.com", role="company", company_id="comp-a"
    )
    ok_company_update = client.put(
        f"/api/users/{same_company_member.id}",
        headers=auth_headers(company_admin),
        json={"name": "Company Updated"},
    )
    assert ok_company_update.status_code == 200
    assert ok_company_update.json()["data"]["name"] == "Company Updated"

    blocked_company_update = client.put(
        f"/api/users/{other_company_member.id}",
        headers=auth_headers(company_admin),
        json={"name": "Nope"},
    )
    assert blocked_company_update.status_code == 403
    assert blocked_company_update.json()["message"] == "Bạn không có quyền cập nhật user này."

    blocked_peer_update = client.put(
        f"/api/users/{same_company_admin.id}",
        headers=auth_headers(company_admin),
        json={"name": "Nope"},
    )
    assert blocked_peer_update.status_code == 403
    assert blocked_peer_update.json()["message"] == "Company admin chỉ được cập nhật member trong company."

    lead, team_member, lead_headers, _ = _team_setup(db_session, "UPD")
    outsider = make_user(
        db_session, email="outside-upd@example.com", role="member", company_id=lead.company_id
    )
    lead_ok = client.put(
        f"/api/users/{team_member.id}",
        headers=lead_headers,
        json={"name": "Lead Updated", "role": "company"},
    )
    assert lead_ok.status_code == 200
    assert lead_ok.json()["data"]["name"] == "Lead Updated"
    assert lead_ok.json()["data"]["role"] == "member"

    lead_blocked_outside = client.put(
        f"/api/users/{outsider.id}",
        headers=lead_headers,
        json={"name": "Nope"},
    )
    assert lead_blocked_outside.status_code == 403
    assert (
        lead_blocked_outside.json()["message"]
        == "Bạn không có quyền cập nhật user ngoài team của mình."
    )

    owner_target = make_user(
        db_session, email="owner-target@example.com", role="owner", company_id=None
    )
    lead_blocked_owner = client.put(
        f"/api/users/{owner_target.id}",
        headers=lead_headers,
        json={"name": "Nope"},
    )
    assert lead_blocked_owner.status_code == 403
    assert lead_blocked_owner.json()["message"] == "Bạn không có quyền cập nhật user này."

    missing_target = client.put(
        "/api/users/usr-does-not-exist",
        headers=admin_headers,
        json={"name": "Nope"},
    )
    assert missing_target.status_code == 404


def test_user_overview_super_only(client, db_session, admin_headers):
    target = make_user(
        db_session,
        email="overview-target@example.com",
        role="member",
        company_id="comp-ov",
        show_public_profile=True,
        name="Overview Target",
    )
    now = utcnow()
    db_session.add(
        Entitlement(
            id="ent-overview",
            subject_type="user",
            subject_id=target.id,
            plan="pro",
            features=["crm", "investor_leads"],
            starts_at=now - timedelta(days=1),
            expires_at=now + timedelta(days=30),
            source="super_admin",
            granted_by="usr-admin",
        )
    )
    db_session.add(
        Property(
            id="prop-overview",
            title="Tin tổng quan",
            slug="tin-tong-quan",
            location="Đà Nẵng",
            property_type="Đất nền",
            created_by_user_id=target.id,
            owner_user_id=target.id,
            company_id="comp-ov",
        )
    )
    db_session.commit()

    response = client.get(f"/api/users/{target.id}/overview", headers=admin_headers)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["user"]["id"] == target.id
    assert data["publicProfile"]["enabled"] is True
    assert data["publicProfile"]["url"] == f"/moi-gioi/{data['publicProfile']['slug']}"
    assert data["activeEntitlement"]["plan"] == "pro"
    assert len(data["entitlements"]) == 1
    assert data["wallet"] is None
    assert data["licenseKeys"] == []
    assert data["properties"]["total"] == 1
    assert data["properties"]["items"][0]["title"] == "Tin tổng quan"

    company_admin = make_user(
        db_session, email="overview-company@example.com", role="company", company_id="comp-ov"
    )
    forbidden = client.get(f"/api/users/{target.id}/overview", headers=auth_headers(company_admin))
    assert forbidden.status_code == 403
    assert forbidden.json()["message"] == "Chỉ Super Admin mới có quyền xem đầy đủ thông tin người dùng."

    not_found = client.get("/api/users/usr-nope/overview", headers=admin_headers)
    assert not_found.status_code == 404
    assert not_found.json()["message"] == "Không tìm thấy người dùng."


def test_team_join_flow_and_directory(client, db_session, admin_headers):
    lead, member, lead_headers, member_headers = _team_setup(db_session, "JOIN")
    candidate = make_user(
        db_session,
        email="candidate-join@example.com",
        role="member",
        company_id=None,
        referral_code="REF-SELF01",
        name="Candidate",
    )
    candidate_headers = auth_headers(candidate)

    before = client.get("/api/auth/my-team", headers=candidate_headers)
    assert before.status_code == 200
    before_data = before.json()["data"]
    assert before_data["inTeam"] is False
    assert before_data["canJoinTeam"] is True
    assert before_data["isTeamLead"] is False
    assert before_data["myReferralCode"]
    assert before_data["teams"] == []

    missing = client.post("/api/auth/join-team", headers=candidate_headers, json={})
    assert missing.status_code == 400
    assert missing.json()["message"] == "Vui lòng nhập mã giới thiệu."

    invalid = client.post(
        "/api/auth/join-team", headers=candidate_headers, json={"referralCode": "REF-NOPE99"}
    )
    assert invalid.status_code == 400
    assert invalid.json()["message"] == "Mã giới thiệu không tồn tại hoặc không hợp lệ."

    own = client.post(
        "/api/auth/join-team", headers=candidate_headers, json={"referralCode": "REF-SELF01"}
    )
    assert own.status_code == 400
    assert own.json()["message"] == "Không thể tự nhập mã giới thiệu của chính mình."

    super_join = client.post(
        "/api/auth/join-team", headers=admin_headers, json={"referralCode": "TEAM-JOIN"}
    )
    assert super_join.status_code == 400
    assert "Quản trị viên tối cao" in super_join.json()["message"]

    joined = client.post(
        "/api/auth/join-team", headers=candidate_headers, json={"code": "TEAM-JOIN"}
    )
    assert joined.status_code == 200, joined.text
    joined_data = joined.json()["data"]
    assert joined_data["status"] == "pending"
    assert joined_data["team"]["id"] == "team-JOIN"
    assert joined_data["team"]["leadName"] == lead.name
    assert joined_data["user"]["id"] == candidate.id
    db_session.refresh(candidate)
    assert candidate.referred_by == "TEAM-JOIN"
    assert candidate.company_id == lead.company_id

    membership_row = (
        db_session.query(TeamMember)
        .filter(TeamMember.team_id == "team-JOIN", TeamMember.user_id == candidate.id)
        .first()
    )
    assert membership_row is not None
    assert membership_row.status == "pending"
    assert membership_row.approved_by == lead.id

    pending_again = client.post(
        "/api/auth/join-team", headers=candidate_headers, json={"referralCode": "TEAM-JOIN"}
    )
    assert pending_again.status_code == 200

    approve = client.patch(
        f"/api/team/members/{candidate.id}",
        headers=lead_headers,
        json={"status": "approved"},
    )
    assert approve.status_code == 200, approve.text
    assert approve.json()["message"] == "Đã duyệt thành viên vào team."

    already = client.post(
        "/api/auth/join-team", headers=candidate_headers, json={"referralCode": "TEAM-JOIN"}
    )
    assert already.status_code == 400
    assert already.json()["message"] == "Bạn đã là thành viên chính thức của team này rồi."

    after = client.get("/api/auth/my-team", headers=candidate_headers)
    assert after.status_code == 200
    after_data = after.json()["data"]
    assert after_data["inTeam"] is True
    assert after_data["membership"]["status"] == "approved"
    assert after_data["team"]["referralCode"] == "TEAM-JOIN"
    assert after_data["teams"]
    assert after_data["canJoinTeam"] is True
    assert after_data["referredBy"] == "TEAM-JOIN"

    member_directory = client.get("/api/team/directory", headers=member_headers)
    assert member_directory.status_code == 200
    teams = member_directory.json()["data"]
    assert len(teams) == 1
    assert teams[0]["id"] == "team-JOIN"
    assert teams[0]["role"] == "member"
    assert teams[0]["status"] == "approved"
    member_ids = {item["userId"] for item in teams[0]["members"]}
    assert {member.id, candidate.id} <= member_ids

    lead_directory = client.get("/api/team/directory", headers=lead_headers)
    assert lead_directory.status_code == 200
    lead_team = lead_directory.json()["data"][0]
    assert lead_team["role"] == "lead"
    assert lead_team["status"] == "approved"

    lead_my_team = client.get("/api/auth/my-team", headers=lead_headers)
    assert lead_my_team.status_code == 200
    lead_my_data = lead_my_team.json()["data"]
    assert lead_my_data["isTeamLead"] is True
    assert lead_my_data["ledTeam"]["id"] == "team-JOIN"
    assert any(team["role"] == "lead" for team in lead_my_data["teams"])

    admin_my_team = client.get("/api/auth/my-team", headers=admin_headers)
    assert admin_my_team.status_code == 200
    assert admin_my_team.json()["data"]["canJoinTeam"] is False


def test_team_management_and_permissions(client, db_session, admin_headers):
    lead, member, lead_headers, member_headers = _team_setup(db_session, "MGMT")
    other_lead, other_member, other_lead_headers, _ = _team_setup(db_session, "OTHER")

    forbidden_member = client.get("/api/team/members", headers=member_headers)
    assert forbidden_member.status_code == 403

    members_response = client.get("/api/team/members", headers=lead_headers)
    assert members_response.status_code == 200
    rows = members_response.json()["data"]
    assert len(rows) == 1
    row = rows[0]
    assert row["userId"] == member.id
    assert row["teamId"] == "team-MGMT"
    assert row["teamReferralCode"] == "TEAM-MGMT"
    assert row["leadName"] == lead.name
    assert row["email"] == member.email
    assert row["status"] == "approved"

    locked = client.get(
        "/api/team/members", headers=lead_headers, params={"teamId": "team-OTHER"}
    )
    assert locked.status_code == 200
    assert all(item["teamId"] != "team-OTHER" for item in locked.json()["data"])

    all_members = client.get(
        "/api/team/members", headers=admin_headers, params={"all": "true"}
    )
    assert all_members.status_code == 200
    all_team_ids = {item["teamId"] for item in all_members.json()["data"]}
    assert {"team-MGMT", "team-OTHER"} <= all_team_ids

    invalid_status = client.patch(
        f"/api/team/members/{member.id}",
        headers=lead_headers,
        json={"status": "bogus"},
    )
    assert invalid_status.status_code == 400
    assert (
        invalid_status.json()["message"]
        == 'Trạng thái không hợp lệ. Chỉ chấp nhận "approved", "suspended" hoặc "pending".'
    )

    wrong_lead = client.patch(
        f"/api/team/members/{member.id}",
        headers=other_lead_headers,
        json={"status": "approved", "teamId": "team-MGMT"},
    )
    assert wrong_lead.status_code == 403
    assert wrong_lead.json()["message"] == "Bạn không phải chủ team này."

    unknown_member = client.patch(
        "/api/team/members/usr-ghost",
        headers=lead_headers,
        json={"status": "approved"},
    )
    assert unknown_member.status_code == 404
    assert (
        unknown_member.json()["message"]
        == "Thành viên không thuộc team của bạn hoặc không tồn tại."
    )

    suspended = client.patch(
        f"/api/team/members/{member.id}",
        headers=lead_headers,
        json={"status": "suspended"},
    )
    assert suspended.status_code == 200
    assert suspended.json()["message"] == "Đã tạm đình chỉ thành viên."
    assert suspended.json()["data"]["status"] == "suspended"

    pending = client.patch(
        f"/api/team/members/{member.id}",
        headers=lead_headers,
        json={"status": "pending"},
    )
    assert pending.status_code == 200
    assert pending.json()["message"] == "Đã chuyển về chờ duyệt."

    approved = client.patch(
        f"/api/team/members/{member.id}",
        headers=lead_headers,
        json={"status": "approved"},
    )
    assert approved.status_code == 200

    rotated = client.post("/api/team/rotate-referral-code", headers=lead_headers)
    assert rotated.status_code == 200
    new_code = rotated.json()["data"]["referralCode"]
    assert new_code.startswith("TEAM-")
    assert new_code != "TEAM-MGMT"
    assert (
        rotated.json()["message"]
        == "Mã giới thiệu của team đã được làm mới thành công."
    )
    db_session.expire_all()
    team_row = db_session.query(Team).filter(Team.id == "team-MGMT").first()
    assert team_row.referral_code == new_code

    perms_initial = client.get("/api/team/permissions", headers=lead_headers)
    assert perms_initial.status_code == 200
    assert perms_initial.json()["data"] == {}

    updated_perms = client.put(
        "/api/team/permissions",
        headers=lead_headers,
        json={
            "overrides": {
                "property.read": "all",
                "property.write": "none",
                "unknown.key": "own",
            }
        },
    )
    assert updated_perms.status_code == 200, updated_perms.text
    saved = updated_perms.json()["data"]
    assert saved["property.read"] == "team"
    assert saved["property.write"] == "none"
    assert saved["unknown.key"] == "none"
    assert (
        updated_perms.json()["message"]
        == "Cập nhật phân quyền giới hạn cho team thành công."
    )
    perms_after = client.get("/api/team/permissions", headers=lead_headers)
    assert perms_after.json()["data"]["property.read"] == "team"
    assert perms_after.json()["data"]["property.write"] == "none"

    member_perms = client.get("/api/team/permissions", headers=member_headers)
    assert member_perms.status_code == 403
    member_put = client.put(
        "/api/team/permissions", headers=member_headers, json={"overrides": {}}
    )
    assert member_put.status_code == 403

    self_delete = client.delete(
        f"/api/team/members/{lead.id}", headers=lead_headers, params={"teamId": "team-MGMT"}
    )
    assert self_delete.status_code == 400
    assert self_delete.json()["message"] == "Không thể tự xoá chính mình khỏi team."

    deleted = client.delete(f"/api/team/members/{member.id}", headers=lead_headers)
    assert deleted.status_code == 200
    assert deleted.json()["message"] == "Đã xoá thành viên khỏi team."
    deleted_again = client.delete(f"/api/team/members/{member.id}", headers=lead_headers)
    assert deleted_again.status_code == 404
    assert deleted_again.json()["message"] == "Thành viên không thuộc team này."

    new_owner = make_user(
        db_session, email="ensure-own@example.com", role="member", company_id="comp-ensure"
    )
    ensure_headers = auth_headers(new_owner)
    ensured = client.post("/api/team/ensure-own", headers=ensure_headers)
    assert ensured.status_code == 200, ensured.text
    ensured_data = ensured.json()["data"]
    assert ensured_data["id"] == f"team-{new_owner.id}"
    assert ensured_data["referralCode"].startswith("TEAM-")
    assert ensured_data["pendingCount"] == 0
    assert ensured_data["memberCount"] == 0
    ensured_again = client.post("/api/team/ensure-own", headers=ensure_headers)
    assert ensured_again.json()["data"]["id"] == ensured_data["id"]
    assert ensured_again.json()["data"]["referralCode"] == ensured_data["referralCode"]

    lead_leave = client.post(
        "/api/team/leave",
        headers=ensure_headers,
        json={"teamId": ensured_data["id"]},
    )
    assert lead_leave.status_code == 400
    assert "không thể tự rời" in lead_leave.json()["message"]

    db_session.add(
        TeamMember(
            team_id=ensured_data["id"],
            user_id=other_member.id,
            status="pending",
            approved_by=new_owner.id,
            joined_at=utcnow(),
        )
    )
    db_session.commit()
    left = client.post(
        "/api/team/leave",
        headers=auth_headers(other_member),
        json={"teamId": ensured_data["id"]},
    )
    assert left.status_code == 200
    assert left.json()["message"] == "Đã rời team."
    left_again = client.post(
        "/api/team/leave",
        headers=auth_headers(other_member),
        json={"teamId": ensured_data["id"]},
    )
    assert left_again.status_code == 404
    assert left_again.json()["message"] == "Bạn không thuộc team này."


def test_member_permissions_bulk(client, db_session, admin_headers):
    lead, member, lead_headers, member_headers = _team_setup(db_session, "BULK")
    pending_user = make_user(
        db_session, email="pending-bulk@example.com", role="member", company_id=lead.company_id
    )
    add_team_member(db_session, "team-BULK", pending_user.id, status="pending")

    prop = Property(
        id="prop-bulk-1",
        title="Tin phân quyền",
        slug="tin-phan-quyen",
        location="Đà Nẵng",
        property_type="Đất nền",
        created_by_user_id=member.id,
        owner_user_id=member.id,
        company_id=lead.company_id,
        team_id="team-BULK",
        assigned_member_ids=[],
    )
    customer = CrmCustomer(
        id="cust-bulk-1",
        name="Khách phân quyền",
        created_by_user_id=member.id,
        owner_user_id=member.id,
        company_id=lead.company_id,
        team_id="team-BULK",
        assigned_member_ids=[],
    )
    lead_row = Lead(
        id="lead-bulk-1",
        name="Lead phân quyền",
        phone="0905000111",
        assigned_member_ids=[],
    )
    db_session.add_all([prop, customer, lead_row])
    db_session.commit()

    bad_collection = client.post(
        "/api/member-permissions/bulk",
        headers=lead_headers,
        json={"member_id": member.id, "collection": "bogus"},
    )
    assert bad_collection.status_code == 400
    assert bad_collection.json()["message"] == "Thiếu member_id hoặc collection không hợp lệ."

    missing_member = client.post(
        "/api/member-permissions/bulk",
        headers=lead_headers,
        json={"collection": "properties"},
    )
    assert missing_member.status_code == 400

    member_denied = client.post(
        "/api/member-permissions/bulk",
        headers=member_headers,
        json={"member_id": member.id, "collection": "properties"},
    )
    assert member_denied.status_code == 403

    pending_denied = client.post(
        "/api/member-permissions/bulk",
        headers=lead_headers,
        json={
            "member_id": pending_user.id,
            "collection": "properties",
            "resource_ids": [prop.id],
        },
    )
    assert pending_denied.status_code == 403
    assert (
        pending_denied.json()["message"]
        == "Người được cấp quyền phải là thành viên đã duyệt của team bạn."
    )

    assigned = client.post(
        "/api/member-permissions/bulk",
        headers=lead_headers,
        json={
            "member_id": member.id,
            "collection": "properties",
            "resource_ids": [prop.id],
        },
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["data"]["updated"] == 1
    assert member.id in assigned.json()["data"]["items"][0]["assigned_member_ids"]
    assert assigned.json()["data"]["items"][0]["title"] == "Tin phân quyền"
    db_session.refresh(prop)
    assert member.id in prop.assigned_member_ids

    assigned_again = client.post(
        "/api/member-permissions/bulk",
        headers=lead_headers,
        json={
            "member_id": member.id,
            "collection": "properties",
            "resource_ids": [prop.id],
        },
    )
    assert assigned_again.json()["data"]["updated"] == 0

    revoked = client.post(
        "/api/member-permissions/bulk",
        headers=lead_headers,
        json={
            "member_id": member.id,
            "collection": "properties",
            "resource_ids": [prop.id],
            "assign": False,
        },
    )
    assert revoked.status_code == 200
    assert revoked.json()["data"]["updated"] == 1
    db_session.refresh(prop)
    assert member.id not in prop.assigned_member_ids

    customer_assigned = client.post(
        "/api/member-permissions/bulk",
        headers=lead_headers,
        json={
            "member_id": member.id,
            "collection": "customers",
            "resource_ids": [customer.id],
        },
    )
    assert customer_assigned.status_code == 200
    assert customer_assigned.json()["data"]["updated"] == 1
    assert customer_assigned.json()["data"]["items"][0]["name"] == "Khách phân quyền"
    db_session.refresh(customer)
    assert member.id in customer.assigned_member_ids

    lead_assigned = client.post(
        "/api/member-permissions/bulk",
        headers=lead_headers,
        json={
            "member_id": member.id,
            "collection": "leads",
            "resource_ids": [lead_row.id],
        },
    )
    assert lead_assigned.status_code == 200
    assert lead_assigned.json()["data"]["updated"] == 1
    assert lead_assigned.json()["data"]["items"][0]["name"] == "Lead phân quyền"
    db_session.refresh(lead_row)
    assert member.id in lead_row.assigned_member_ids

    lead_revoked = client.post(
        "/api/member-permissions/bulk",
        headers=lead_headers,
        json={
            "member_id": member.id,
            "collection": "leads",
            "resource_ids": [lead_row.id],
            "assign": False,
        },
    )
    assert lead_revoked.json()["data"]["updated"] == 1
    db_session.refresh(lead_row)
    assert member.id not in lead_row.assigned_member_ids

    posts_noop = client.post(
        "/api/member-permissions/bulk",
        headers=lead_headers,
        json={"member_id": member.id, "collection": "posts"},
    )
    assert posts_noop.status_code == 200
    assert posts_noop.json()["data"]["updated"] == 0
    assert posts_noop.json()["data"]["items"] == []

    super_bulk = client.post(
        "/api/member-permissions/bulk",
        headers=admin_headers,
        json={
            "member_id": member.id,
            "collection": "customers",
            "resource_ids": [customer.id],
            "assign": False,
        },
    )
    assert super_bulk.status_code == 200
    assert super_bulk.json()["data"]["updated"] == 1


def test_rbac_matrix_permissions(client, db_session, admin_headers):
    member = make_user(db_session, email="matrix-member@example.com", role="member")
    assert client.get("/api/rbac/matrix", headers=auth_headers(member)).status_code == 403

    matrix = client.get("/api/rbac/matrix", headers=admin_headers)
    assert matrix.status_code == 200
    rules = matrix.json()["data"]
    assert rules
    sample = rules[0]
    assert {"roleKey", "permissionKey", "scope", "premiumOnly"} <= set(sample.keys())
    assert "role_key" not in sample
    assert any(
        rule["roleKey"] == "super_admin"
        and rule["permissionKey"] == "rbac.matrix"
        and rule["scope"] == "all"
        for rule in rules
    )

    missing = client.put(
        "/api/rbac/matrix",
        headers=admin_headers,
        json={"roleKey": "member", "scope": "own"},
    )
    assert missing.status_code == 400
    assert missing.json()["message"] == "Thiếu thông tin roleKey, permissionKey hoặc scope."

    updated = client.put(
        "/api/rbac/matrix",
        headers=admin_headers,
        json={
            "roleKey": "member",
            "permissionKey": "property.write",
            "scope": "team",
            "premiumOnly": True,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["message"] == "Cập nhật phân quyền ma trận thành công."

    matrix_after = client.get("/api/rbac/matrix", headers=admin_headers)
    assert matrix_after.status_code == 200
    updated_rule = next(
        rule
        for rule in matrix_after.json()["data"]
        if rule["roleKey"] == "member" and rule["permissionKey"] == "property.write"
    )
    assert updated_rule["scope"] == "team"
    assert updated_rule["premiumOnly"] is True
    assert any(
        rule["roleKey"] == "super_admin" and rule["permissionKey"] == "rbac.matrix"
        for rule in matrix_after.json()["data"]
    )


def test_entitlements_flow(client, db_session, admin_headers):
    member = make_user(db_session, email="ent-member@example.com", role="member")
    member_headers = auth_headers(member)
    assert client.get("/api/entitlements", headers=member_headers).status_code == 403

    incomplete = client.post(
        "/api/entitlements",
        headers=admin_headers,
        json={"subjectType": "user", "subjectId": member.id, "plan": "pro"},
    )
    assert incomplete.status_code == 400
    assert (
        incomplete.json()["message"]
        == "Dữ liệu gói dịch vụ không đầy đủ (subjectType, subjectId, plan, features, expiresAt)."
    )

    created = client.post(
        "/api/entitlements",
        headers=admin_headers,
        json={
            "subjectType": "user",
            "subjectId": member.id,
            "plan": "custom",
            "features": ["crm"],
            "expiresAt": _future_iso(15),
        },
    )
    assert created.status_code == 200, created.text
    created_data = created.json()["data"]
    assert created_data["id"]
    assert created_data["subjectType"] == "user"
    assert created_data["subjectId"] == member.id
    assert created_data["plan"] == "custom"
    assert created_data["features"] == ["crm"]
    assert created.json()["message"] == "Cấp gói tính năng thành công."

    listed = client.get("/api/entitlements", headers=admin_headers)
    assert listed.status_code == 200
    assert any(item["id"] == created_data["id"] for item in listed.json()["data"])

    bad_plan = client.post(
        "/api/entitlements/grant-plan",
        headers=admin_headers,
        json={"subjectId": member.id, "plan": "free", "expiresAt": _future_iso(30)},
    )
    assert bad_plan.status_code == 400
    assert bad_plan.json()["message"] == "Gói dịch vụ không hợp lệ."

    past_expiry = client.post(
        "/api/entitlements/grant-plan",
        headers=admin_headers,
        json={
            "subjectId": member.id,
            "plan": "pro",
            "expiresAt": (utcnow() - timedelta(days=1)).isoformat() + "Z",
        },
    )
    assert past_expiry.status_code == 400
    assert past_expiry.json()["message"] == "Ngày kết thúc gói phải ở tương lai."

    unknown_user = client.post(
        "/api/entitlements/grant-plan",
        headers=admin_headers,
        json={"subjectId": "usr-missing", "plan": "pro", "expiresAt": _future_iso(30)},
    )
    assert unknown_user.status_code == 404
    assert unknown_user.json()["message"] == "Không tìm thấy user cần cấp gói."

    granted = client.post(
        "/api/entitlements/grant-plan",
        headers=admin_headers,
        json={"subjectId": member.id, "plan": "pro", "expiresAt": _future_iso(30)},
    )
    assert granted.status_code == 200, granted.text
    granted_data = granted.json()["data"]
    assert granted_data["licenseKeyCreated"] is False
    assert granted_data["entitlement"]["plan"] == "pro"
    assert "crm" in granted_data["entitlement"]["features"]
    assert granted.json()["message"] == "Cấp gói dịch vụ thành công."

    listed_after = client.get("/api/entitlements", headers=admin_headers)
    member_ents = [
        item for item in listed_after.json()["data"] if item["subjectId"] == member.id
    ]
    assert [item["plan"] for item in member_ents] == ["pro"]

    me_after = client.get("/api/auth/me", headers=member_headers)
    assert me_after.status_code == 200
    assert me_after.json()["data"]["permissions"]["crm"]["hasAccess"] is True
    assert "crm" in me_after.json()["data"]["entitlements"]

    delete_missing = client.delete("/api/entitlements/ent-missing", headers=admin_headers)
    assert delete_missing.status_code == 404
    assert delete_missing.json()["message"] == "Không tìm thấy gói hoặc thu hồi thất bại."

    revoked = client.delete(
        f"/api/entitlements/{granted_data['entitlement']['id']}", headers=admin_headers
    )
    assert revoked.status_code == 200
    assert revoked.json()["message"] == "Thu hồi gói tính năng thành công."

    me_revoked = client.get("/api/auth/me", headers=member_headers)
    assert me_revoked.status_code == 200
    assert me_revoked.json()["data"]["permissions"]["crm"]["hasAccess"] is False
    assert me_revoked.json()["data"]["permissions"]["crm"]["requiresPremiumUpgrade"] is True
    assert db_session.query(Entitlement).filter(Entitlement.subject_id == member.id).count() == 0
    assert db_session.query(User).filter(User.id == member.id).count() == 1


def test_account_tier_matches_role_and_active_plan(client, db_session, admin_headers):
    owner = make_user(db_session, email="tier-owner@example.com", role="owner", company_id=None)
    company = make_user(
        db_session, email="tier-company@example.com", role="company", company_id="comp-tier"
    )
    normal = make_user(db_session, email="tier-normal@example.com", role="member")
    vip = make_user(db_session, email="tier-vip@example.com", role="member")
    expired = make_user(db_session, email="tier-expired@example.com", role="member")
    now = utcnow()
    db_session.add(
        Entitlement(
            id="ent-tier-vip",
            subject_type="user",
            subject_id=vip.id,
            plan="pro",
            features=["crm"],
            starts_at=now - timedelta(days=1),
            expires_at=now + timedelta(days=30),
            source="super_admin",
        )
    )
    db_session.add(
        Entitlement(
            id="ent-tier-expired",
            subject_type="user",
            subject_id=expired.id,
            plan="enterprise",
            features=["crm"],
            starts_at=now - timedelta(days=60),
            expires_at=now - timedelta(days=1),
            source="super_admin",
        )
    )
    db_session.commit()

    response = client.get("/api/users", headers=admin_headers)
    assert response.status_code == 200
    tiers = {item["email"]: item["account_tier"] for item in response.json()["data"]}
    assert tiers[owner.email] == "admin"
    assert tiers[company.email] == "admin"
    assert tiers[normal.email] == "normal"
    assert tiers[vip.email] == "vip"
    assert tiers[expired.email] == "normal"

    me_vip = client.get("/api/auth/me", headers=auth_headers(vip))
    assert me_vip.status_code == 200
    assert me_vip.json()["data"]["account_tier"] == "vip"

    login_vip = client.post(
        "/api/auth/login",
        json={"email": vip.email, "password": "StrongPass123!"},
    )
    assert login_vip.status_code == 200, login_vip.text
    assert login_vip.json()["data"]["user"]["account_tier"] == "vip"

    overview = client.get(f"/api/users/{vip.id}/overview", headers=admin_headers)
    assert overview.status_code == 200
    assert overview.json()["data"]["user"]["account_tier"] == "vip"
