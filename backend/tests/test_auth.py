import base64
import hashlib

from app.models import User
from app.security import verify_password

from .conftest import auth_headers, make_user


def test_register_login_me(client, db_session):
    res = client.post(
        "/api/auth/register",
        json={"name": "Nguyen Van A", "email": "a@example.com", "password": "StrongPass123!", "phone": "0912345678"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "success"
    assert body["message"] == "Đăng ký tài khoản thành công."
    token = body["data"]["token"]
    user_id = body["data"]["user"]["id"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    me_data = me.json()["data"]
    assert me_data["id"] == user_id
    assert me_data["roleKey"] == "independent"
    assert "permissions" in me_data

    login = client.post("/api/auth/login", json={"email": "a@example.com", "password": "StrongPass123!"})
    assert login.status_code == 200
    assert login.json()["data"]["user"]["email"] == "a@example.com"

    wrong = client.post("/api/auth/login", json={"email": "a@example.com", "password": "WrongPass123!"})
    assert wrong.status_code == 401
    assert wrong.json() == {"status": "error", "message": "Email hoặc mật khẩu không đúng."}

    dup = client.post(
        "/api/auth/register",
        json={"name": "Dup", "email": "a@example.com", "password": "StrongPass123!"},
    )
    assert dup.status_code == 400
    assert dup.json()["message"] == "Email đã được sử dụng."


def test_login_accepts_name_and_email_prefix(client, db_session):
    user = make_user(db_session, email="prefix@example.com", role="member", name="Unique Broker", company_id=None)
    assert user

    by_name = client.post("/api/auth/login", json={"email": "unique broker", "password": "StrongPass123!"})
    assert by_name.status_code == 200
    by_prefix = client.post("/api/auth/login", json={"email": "prefix", "password": "StrongPass123!"})
    assert by_prefix.status_code == 200


def test_legacy_plaintext_login_upgrades_to_argon2(client, db_session):
    user = make_user(
        db_session,
        email="legacy@example.com",
        role="member",
        password="",
        company_id=None,
        data={"password": "LegacyPass123!", "username": "legacyuser"},
    )
    res = client.post("/api/auth/login", json={"email": "legacyuser", "password": "LegacyPass123!"})
    assert res.status_code == 200
    db_session.refresh(user)
    assert user.password_hash.startswith("$argon2id$")
    assert "password" not in (user.data or {})


def test_legacy_scrypt_login_upgrades(client, db_session):
    salt = b"salt-for-test-01"
    derived = hashlib.scrypt(b"ScryptPass123!", salt=salt, n=16384, r=8, p=1, dklen=64)
    stored = "scrypt$16384$8$1${}${}".format(
        base64.b64encode(salt).decode(), base64.b64encode(derived).decode()
    )
    user = make_user(db_session, email="scrypt@example.com", role="member", password="", company_id=None)
    user.password_hash = stored
    db_session.commit()

    res = client.post("/api/auth/login", json={"email": "scrypt@example.com", "password": "ScryptPass123!"})
    assert res.status_code == 200
    db_session.refresh(user)
    assert user.password_hash.startswith("$argon2id$")
    assert verify_password("ScryptPass123!", user.password_hash)


def test_change_password_revokes_old_token(client, db_session):
    user = make_user(db_session, email="revoke@example.com", role="member", company_id=None)
    headers = auth_headers(user)

    res = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "StrongPass123!", "new_password": "NewStrongPass456!"},
    )
    assert res.status_code == 200
    assert "Đổi mật khẩu thành công" in res.json()["message"]

    old = client.get("/api/auth/me", headers=headers)
    assert old.status_code == 401
    assert "hết hiệu lực" in old.json()["message"]

    login = client.post("/api/auth/login", json={"email": "revoke@example.com", "password": "NewStrongPass456!"})
    assert login.status_code == 200
    new_headers = {"Authorization": f"Bearer {login.json()['data']['token']}"}
    assert client.get("/api/auth/me", headers=new_headers).status_code == 200


def test_must_change_password_blocks_other_endpoints(client, db_session):
    user = make_user(
        db_session,
        email="mustchange@example.com",
        role="super_admin",
        must_change_password=True,
    )
    headers = auth_headers(user)
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    blocked = client.get("/api/properties", headers=headers)
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "MUST_CHANGE_PASSWORD"


def test_profile_update_and_slug_conflict(client, db_session):
    user = make_user(db_session, email="profile@example.com", role="member", company_id=None)
    other = make_user(db_session, email="other@example.com", role="member", company_id=None, public_slug="taken-slug")
    headers = auth_headers(user)

    res = client.put(
        "/api/auth/profile",
        headers=headers,
        json={"name": "Updated Name", "bio": "Bio here", "public_slug": "my-new-slug", "show_public_profile": True},
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["name"] == "Updated Name"
    assert data["public_slug"] == "my-new-slug"
    assert data["show_public_profile"] is True

    conflict = client.put("/api/auth/profile", headers=headers, json={"public_slug": "taken-slug"})
    assert conflict.status_code == 409
    assert other.public_slug == "taken-slug"


def test_unauthenticated_401_envelope(client):
    res = client.get("/api/properties")
    assert res.status_code == 401
    assert res.json() == {"status": "error", "message": "Bạn cần đăng nhập để truy cập hệ thống."}

    bad = client.get("/api/properties", headers={"Authorization": "Bearer invalid.token"})
    assert bad.status_code == 401
    assert bad.json()["status"] == "error"
