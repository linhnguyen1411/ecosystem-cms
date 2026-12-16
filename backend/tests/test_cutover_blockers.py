from types import SimpleNamespace

import pytest

from app import rate_limit
from app.models import AppSetting
from app.services import ai
from app.services.ai_keys import decrypt_secret, encrypt_secret
from app.services.settings import get_app_settings

PNG_1X1_BASE64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def test_settings_legacy_encrypted_secrets_decrypt_and_reencrypt(client, db_session, admin_headers):
    now = AppSetting
    row = db_session.query(now).filter(now.key == "app").first()
    if row is None:
        row = AppSetting(key="app", data={})
        db_session.add(row)
    row.data = {
        "gemini_api_key": encrypt_secret("gemini-legacy-secret-9999", "gemini"),
        "openai_api_key": encrypt_secret("sk-legacy-openai-8888", "openai"),
        "telegram_bot_token": encrypt_secret("123456:telegram-secret-7777", "telegram"),
        "agent_sync_secret": encrypt_secret("sync-secret-6666", "agent_sync"),
    }
    db_session.commit()

    current = client.get("/api/settings", headers=admin_headers).json()["data"]
    assert current["gemini_api_key"] == "••••9999"
    assert current["openai_api_key"] == "••••8888"
    assert current["telegram_bot_token"] == "••••7777"
    assert current["agent_sync_secret"] == "••••6666"

    settings = get_app_settings(db_session)
    assert settings["gemini_api_key"] == "gemini-legacy-secret-9999"
    assert settings["openai_api_key"] == "sk-legacy-openai-8888"
    assert settings["telegram_bot_token"] == "123456:telegram-secret-7777"
    assert settings["agent_sync_secret"] == "sync-secret-6666"
    assert ai.resolve_gemini_api_key(settings) == "gemini-legacy-secret-9999"
    assert ai.resolve_openai_api_key(settings) == "sk-legacy-openai-8888"
    # Raw encrypted values passed directly to AI resolver still decrypt.
    assert (
        ai.resolve_gemini_api_key({"gemini_api_key": row.data["gemini_api_key"]})
        == "gemini-legacy-secret-9999"
    )

    # Non-secret update keeps ciphertext intact.
    old_gemini = row.data["gemini_api_key"]
    updated = client.put("/api/settings", headers=admin_headers, json={"hotline": "0947 92 43 43"})
    assert updated.status_code == 200
    db_session.refresh(row)
    assert row.data["gemini_api_key"] == old_gemini

    # New plaintext secret is encrypted with the matching legacy context.
    rotated = client.put(
        "/api/settings", headers=admin_headers, json={"gemini_api_key": "new-gemini-key-5555"}
    )
    assert rotated.status_code == 200
    assert rotated.json()["data"]["gemini_api_key"] == "••••5555"
    db_session.refresh(row)
    assert row.data["gemini_api_key"].startswith("enc:k1:")
    assert row.data["gemini_api_key"] != "new-gemini-key-5555"
    assert decrypt_secret(row.data["gemini_api_key"], "gemini") == "new-gemini-key-5555"
    assert get_app_settings(db_session)["gemini_api_key"] == "new-gemini-key-5555"


def test_uploaded_media_is_served_by_fastapi(client, db_session, admin_headers, tmp_path, monkeypatch):
    from app.services import blog_content

    monkeypatch.setattr(blog_content, "get_settings", lambda: SimpleNamespace(media_root=str(tmp_path)))
    res = client.post(
        "/api/blog/upload-cover",
        headers=admin_headers,
        json={"image": f"data:image/png;base64,{PNG_1X1_BASE64}", "slug": "demo"},
    )
    assert res.status_code == 200
    url = res.json()["data"]["url"]
    assert url.startswith("/blog-covers/") and url.endswith(".png")

    served = client.get(url)
    assert served.status_code == 200
    assert served.headers["content-type"].startswith("image/png")
    assert "max-age=86400" in served.headers["cache-control"]

    content_res = client.post(
        "/api/blog/upload-content-image",
        headers=admin_headers,
        json={"image": f"data:image/png;base64,{PNG_1X1_BASE64}", "slug": "demo"},
    )
    assert content_res.status_code == 200
    content_url = content_res.json()["data"]["url"]
    assert client.get(content_url).status_code == 200

    # Path traversal / arbitrary folders are never served.
    (tmp_path / "secret.png").write_bytes(b"secret")
    for path in (
        "/blog-covers/%2e%2e/secret.png",
        "/blog-covers/..%2fsecret.png",
        "/secret.png",
        "/blog-covers/.hidden.png",
    ):
        assert client.get(path).status_code == 404


def test_rate_limits_disabled_in_test_env(client, db_session, monkeypatch):
    monkeypatch.setattr(rate_limit.public_api_limiter, "limit", 1)
    rate_limit.reset_rate_limits()
    assert client.get("/api/public/settings").status_code == 200
    assert client.get("/api/public/settings").status_code == 200
    rate_limit.reset_rate_limits()


def test_public_api_and_chat_rate_limits_in_production(client, db_session, monkeypatch):
    monkeypatch.setattr(
        rate_limit, "get_settings", lambda: SimpleNamespace(env="production", trust_proxy_hops=0)
    )
    rate_limit.reset_rate_limits()
    try:
        monkeypatch.setattr(rate_limit.public_api_limiter, "limit", 2)
        assert client.get("/api/public/settings").status_code == 200
        assert client.get("/api/public/settings").status_code == 200
        blocked = client.get("/api/public/settings")
        assert blocked.status_code == 429
        assert blocked.json() == {"status": "error", "message": rate_limit.PUBLIC_API_MESSAGE}
        assert blocked.headers["ratelimit-limit"] == "2"
        assert int(blocked.headers["retry-after"]) >= 1

        rate_limit.reset_rate_limits()
        monkeypatch.setattr(rate_limit.public_api_limiter, "limit", 120)
        monkeypatch.setattr(rate_limit.public_chat_send_limiter, "limit", 2)
        first = client.post("/api/public/chat", json={"message": "hi"})
        second = client.post("/api/public/chat", json={"message": "hi"})
        assert first.status_code != 429 and second.status_code != 429
        chat_blocked = client.post("/api/public/chat", json={"message": "hi"})
        assert chat_blocked.status_code == 429
        assert chat_blocked.json()["message"] == rate_limit.CHAT_SEND_MESSAGE

        # With trusted proxy hops, each forwarded client IP has its own bucket.
        rate_limit.reset_rate_limits()
        monkeypatch.setattr(
            rate_limit, "get_settings", lambda: SimpleNamespace(env="production", trust_proxy_hops=1)
        )
        headers_a = {"X-Forwarded-For": "203.0.113.10"}
        headers_b = {"X-Forwarded-For": "203.0.113.20"}
        assert client.post("/api/public/chat", headers=headers_a, json={"message": "hi"}).status_code != 429
        assert client.post("/api/public/chat", headers=headers_a, json={"message": "hi"}).status_code != 429
        assert client.post("/api/public/chat", headers=headers_a, json={"message": "hi"}).status_code == 429
        assert client.post("/api/public/chat", headers=headers_b, json={"message": "hi"}).status_code != 429
    finally:
        rate_limit.reset_rate_limits()


def test_login_ip_limit_and_email_lockout(client, db_session, monkeypatch):
    email = "lockout-target@example.com"
    rate_limit.clear_login_failures(email)
    try:
        for attempt in range(4):
            assert rate_limit.record_failed_login(email, now=1000)["isLocked"] is False
        fifth = rate_limit.record_failed_login(email, now=1000)
        assert fifth["isLocked"] is True
        assert fifth["remainingSec"] == 15 * 60
        locked = rate_limit.is_email_locked(email, now=1000 + 60)
        assert locked["isLocked"] is True
        assert locked["remainingSec"] == 14 * 60
        assert rate_limit.is_email_locked(email, now=1000 + 901)["isLocked"] is False
        sixth = rate_limit.record_failed_login(email, now=1000 + 901)
        assert sixth["isLocked"] is True
        assert sixth["remainingSec"] == 15 * 60
        seventh = rate_limit.record_failed_login(email, now=1000 + 1802)
        assert seventh["isLocked"] is True
        assert seventh["remainingSec"] == 30 * 60
        for _ in range(3):
            rate_limit.record_failed_login(email, now=1000 + 1802)
        assert rate_limit.is_email_locked(email, now=1000 + 1802)["remainingSec"] == 60 * 60
        rate_limit.clear_login_failures(email)
        assert rate_limit.is_email_locked(email, now=1000 + 2000)["isLocked"] is False
    finally:
        rate_limit.clear_login_failures(email)

    monkeypatch.setattr(
        rate_limit, "get_settings", lambda: SimpleNamespace(env="production", trust_proxy_hops=0)
    )
    rate_limit.reset_rate_limits()
    try:
        for idx in range(10):
            res = client.post(
                "/api/auth/login",
                json={"email": f"ghost-{idx}@example.com", "password": "WrongPass123!"},
            )
            assert res.status_code == 401
        blocked = client.post(
            "/api/auth/login",
            json={"email": "ghost-10@example.com", "password": "WrongPass123!"},
        )
        assert blocked.status_code == 429
        assert blocked.json()["message"] == rate_limit.LOGIN_IP_MESSAGE
    finally:
        rate_limit.reset_rate_limits()


def test_normalize_database_url_drops_prisma_schema_param():
    from app.database import normalize_database_url

    assert (
        normalize_database_url("postgresql://u:p@localhost:5432/real_estate_ai?schema=public")
        == "postgresql+psycopg://u:p@localhost:5432/real_estate_ai"
    )
    assert (
        normalize_database_url("postgresql://u:p@localhost:5432/db?schema=public&sslmode=require")
        == "postgresql+psycopg://u:p@localhost:5432/db?sslmode=require"
    )
    assert normalize_database_url("sqlite://") == "sqlite://"

    from scripts.import_legacy import normalize_database_url as normalize_script_url

    assert (
        normalize_script_url("postgresql://u:p@localhost:5432/real_estate_ai?schema=public")
        == "postgresql://u:p@localhost:5432/real_estate_ai"
    )


def test_public_property_dto_maps_base64_images_to_property_image_urls(db_session):
    from app.models import Property, PropertyImage, utcnow
    from app.services.properties import public_property_dto

    from .conftest import make_user

    owner = make_user(db_session, email="agentpub@example.com", role="member")
    now = utcnow()
    prop = Property(
        id="p-pub-img",
        site_key="bds",
        title="Tin có ảnh base64",
        slug="tin-co-anh-base64",
        property_type="dat_nen",
        transaction_type="ban",
        price=3,
        price_unit="ty",
        status="available",
        owner_user_id=owner.id,
        created_by_user_id=owner.id,
        created_at=now,
        updated_at=now,
    )
    db_session.add(prop)
    db_session.flush()
    for idx, (url, order) in enumerate(
        [
            ("data:image/png;base64,iVBORw0KGgo=", 0),
            ("data:image/png;base64,iVBORw0KGgo=", 1),
        ]
    ):
        db_session.add(
            PropertyImage(
                id=f"pimg-{idx}",
                property_id=prop.id,
                url=url,
                sort_order=order,
                is_cover=idx == 0,
                created_at=now,
            )
        )
    db_session.commit()

    dto = public_property_dto(db_session, prop)
    assert dto["images"] == "/property-images/p-pub-img/0.jpg"
    assert dto["gallery_images"] == [
        "/property-images/p-pub-img/0.jpg",
        "/property-images/p-pub-img/1.jpg",
    ]
    assert "data:image" not in str(dto)
