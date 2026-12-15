from types import SimpleNamespace

from app.models import Team

from .conftest import add_team_member, approve_sale, auth_headers, make_user


QUICK_SAMPLE = """Bán căn hộ Sun Symphony Residence Đà Nẵng
Vị trí: đường Trần Hưng Đạo, phường Nại Hiên Đông, Sơn Trà
Diện tích 85m2, 2 phòng ngủ, 2 WC, tầng 12
Hướng Đông Nam, ban công view sông Hàn
Giá 3,2 tỷ, pháp lý sổ hồng
Liên hệ 0905 123 456"""


def test_quick_parse_admin_and_user_routes(client, admin_headers):
    for path in ("/api/admin/properties/quick-parse", "/api/properties/quick-parse"):
        res = client.post(path, headers=admin_headers, json={"rawText": QUICK_SAMPLE})
        assert res.status_code == 200, res.text
        data = res.json()["data"]
        assert data["type"] == "Căn Hộ"
        assert data["transaction_type"] == "Bán"
        assert data["project_name"] == "Sun Symphony Residence"
        assert data["area"] == 85
        assert data["price"] == 3.2
        assert data["bedrooms"] == 2
        assert data["bathrooms"] == 2
        assert data["legal_status"] == "Sổ hồng"
        assert data["contact_phone"] == "0905123456"
        assert data["slug"]
        assert data["title"]
        assert data["seo_title"]
        assert data["meta_description"]
        assert data["rich_description"]
        assert isinstance(data["selling_points"], list) and data["selling_points"]
        assert data["schema_json_ld"]["@context"] == "https://schema.org"

    empty = client.post(
        "/api/admin/properties/quick-parse", headers=admin_headers, json={"rawText": "   "}
    )
    assert empty.status_code == 400
    assert empty.json()["message"] == "Vui lòng cung cấp nội dung bài đăng thô."

    unauth = client.post("/api/admin/properties/quick-parse", json={"rawText": QUICK_SAMPLE})
    assert unauth.status_code == 401


def test_forgot_and_reset_password_flow(client, db_session, monkeypatch):
    user = make_user(db_session, email="resetme@example.com", role="member", company_id=None)
    old_headers = auth_headers(user)
    sent = []
    monkeypatch.setattr(
        "app.routers.auth.send_password_reset_email",
        lambda email, name, reset_url: sent.append((email, name, reset_url)),
    )
    local_settings = SimpleNamespace(app_url="http://localhost:5173", env="test")
    monkeypatch.setattr("app.routers.auth.get_settings", lambda: local_settings)

    missing = client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert missing.status_code == 200
    generic = "Nếu email tồn tại trong hệ thống, liên kết đặt lại mật khẩu đã được gửi."
    assert missing.json()["message"] == generic
    assert not missing.json().get("data")
    assert sent == []

    res = client.post("/api/auth/forgot-password", json={"email": "ResetMe@example.com"})
    assert res.status_code == 200
    assert res.json()["message"] == generic
    reset_url = res.json()["data"]["reset_url"]
    assert reset_url.startswith("http://localhost:5173/dang-nhap?reset=")
    assert sent and sent[0][0] == "resetme@example.com"
    token = reset_url.split("reset=", 1)[1]

    weak = client.post("/api/auth/reset-password", json={"token": token, "password": "123"})
    assert weak.status_code == 400

    invalid = client.post(
        "/api/auth/reset-password", json={"token": "not-a-token", "password": "NewStrongPass456!"}
    )
    assert invalid.status_code == 400
    assert invalid.json()["message"] == "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn."

    ok = client.post(
        "/api/auth/reset-password", json={"token": token, "password": "NewStrongPass456!"}
    )
    assert ok.status_code == 200
    assert ok.json()["message"] == "Đặt lại mật khẩu thành công. Vui lòng đăng nhập."

    reused = client.post(
        "/api/auth/reset-password", json={"token": token, "password": "AnotherStrongPass789!"}
    )
    assert reused.status_code == 400

    assert client.get("/api/auth/me", headers=old_headers).status_code == 401
    old_login = client.post(
        "/api/auth/login", json={"email": "resetme@example.com", "password": "StrongPass123!"}
    )
    assert old_login.status_code == 401
    new_login = client.post(
        "/api/auth/login", json={"email": "resetme@example.com", "password": "NewStrongPass456!"}
    )
    assert new_login.status_code == 200


def test_forgot_password_hides_reset_url_in_production(client, db_session, monkeypatch):
    make_user(db_session, email="prodreset@example.com", role="member", company_id=None)
    monkeypatch.setattr("app.routers.auth.send_password_reset_email", lambda *args: None)
    prod_settings = SimpleNamespace(app_url="https://bdsdanang.site", env="production")
    monkeypatch.setattr("app.routers.auth.get_settings", lambda: prod_settings)

    res = client.post("/api/auth/forgot-password", json={"email": "prodreset@example.com"})
    assert res.status_code == 200
    assert not res.json().get("data")

    local_prod = SimpleNamespace(app_url="http://localhost:5173", env="production")
    monkeypatch.setattr("app.routers.auth.get_settings", lambda: local_prod)
    res2 = client.post("/api/auth/forgot-password", json={"email": "prodreset@example.com"})
    assert not res2.json().get("data")


def test_approved_saler_listing_appears_in_public_list_and_search(client, db_session, admin):
    lead = make_user(db_session, email="lead-pub@example.com", role="team_lead", company_id="comp-test")
    member = make_user(db_session, email="saler-pub@example.com", role="member", company_id="comp-test")
    db_session.add(
        Team(
            id="team-pub",
            name="Team Pub",
            lead_user_id=lead.id,
            is_platform_root=False,
            referral_code="REF-PUB",
        )
    )
    db_session.commit()
    add_team_member(db_session, "team-pub", member.id)
    approve_sale(db_session, member)
    member_headers = auth_headers(member)

    created = client.post(
        "/api/properties",
        headers=member_headers,
        json={
            "title": "Căn hộ saler chờ duyệt công khai",
            "price": 2.9,
            "area": 70,
            "type": "Căn hộ",
            "location": "Sơn Trà, Đà Nẵng",
            "description": "Tin test saler",
            "images": "https://cdn.example.com/cover.jpg",
            "status": "draft",
        },
    )
    assert created.status_code == 200, created.text
    prop_id = created.json()["data"]["id"]
    submitted = client.post(f"/api/properties/{prop_id}/submit", headers=member_headers, json={})
    assert submitted.status_code == 200, submitted.text

    before = client.get("/api/public/properties")
    assert prop_id not in [item["id"] for item in before.json()["data"]]

    approved = client.post(
        f"/api/properties/{prop_id}/approve", headers=auth_headers(admin), json={}
    )
    assert approved.status_code == 200, approved.text
    slug = approved.json()["data"]["slug"]

    listing = client.get("/api/public/properties")
    assert listing.status_code == 200
    assert listing.headers.get("cache-control") == "no-store"
    ids = [item["id"] for item in listing.json()["data"]]
    assert prop_id in ids

    detail = client.get(f"/api/public/listing/{slug}")
    assert detail.status_code == 200
    assert detail.json()["data"]["property"]["id"] == prop_id
