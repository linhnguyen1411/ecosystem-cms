from app.models import AnalyticsEvent, AppSetting

from .conftest import auth_headers, make_user


def test_settings_public_and_secret_masking(client, db_session, admin_headers):
    public = client.get("/api/public/settings")
    assert public.status_code == 200
    assert public.json()["data"]["hotline"] == "0947 92 43 43"
    assert public.json()["data"]["site_name"] == "House & Life"

    denied = client.get("/api/settings")
    # No auth token at all is rejected as unauthorized.
    assert denied.status_code == 401

    current = client.get("/api/settings", headers=admin_headers)
    assert current.status_code == 200
    assert current.json()["data"]["hotline"] == "0947 92 43 43"

    updated = client.put(
        "/api/settings",
        headers=admin_headers,
        json={"site_name": "BĐS Đà Nẵng", "telegram_bot_token": "1234567890abcdef"},
    )
    assert updated.status_code == 200
    data = updated.json()["data"]
    assert data["site_name"] == "BĐS Đà Nẵng"
    assert data["telegram_bot_token"] == "••••cdef"

    row = db_session.query(AppSetting).filter(AppSetting.key == "app").first()
    assert row.data["telegram_bot_token"].startswith("enc:k1:")
    assert row.data["telegram_bot_token"] != "1234567890abcdef"
    from app.services.ai_keys import decrypt_secret

    assert decrypt_secret(row.data["telegram_bot_token"], "telegram") == "1234567890abcdef"

    # Submitting the masked placeholder must not overwrite the real secret.
    stored_ciphertext = row.data["telegram_bot_token"]
    client.put(
        "/api/settings",
        headers=admin_headers,
        json={"telegram_bot_token": "••••cdef", "hotline": "0947 92 43 43"},
    )
    db_session.refresh(row)
    assert row.data["telegram_bot_token"] == stored_ciphertext

    # Empty secret values must not wipe stored secrets (legacy parity).
    client.put(
        "/api/settings",
        headers=admin_headers,
        json={"telegram_bot_token": "", "hotline": "0947 92 43 43"},
    )
    db_session.refresh(row)
    assert row.data["telegram_bot_token"] == stored_ciphertext

    public_after = client.get("/api/public/settings").json()["data"]
    assert public_after["site_name"] == "BĐS Đà Nẵng"
    assert "telegram_bot_token" not in public_after

    team_member = make_user(db_session, email="settings-member@example.com", role="member")
    member_put = client.put(
        "/api/settings", headers=auth_headers(team_member), json={"site_name": "Hack"}
    )
    assert member_put.status_code == 403


def test_shortlinks_crud_scope_redirect_and_clicks(client, db_session, admin_headers):
    bad = client.post("/api/shortlinks", headers=admin_headers, json={"target_url": "javascript:alert(1)"})
    assert bad.status_code == 400
    created = client.post(
        "/api/shortlinks",
        headers=admin_headers,
        json={
            "target_url": "https://example.com/landing?x=1",
            "slug": "uu-dai",
            "title": "Ưu đãi",
            "utm_source": "fb",
            "utm_campaign": "t12",
        },
    )
    assert created.status_code == 200, created.text
    link = created.json()["data"]
    assert link["slug"] == "uu-dai"
    assert link["click_count"] == 0

    duplicate = client.post(
        "/api/shortlinks",
        headers=admin_headers,
        json={"target_url": "https://example.com/2", "slug": "uu-dai"},
    )
    assert duplicate.status_code == 409

    auto = client.post(
        "/api/shortlinks",
        headers=admin_headers,
        json={"title": "Tự sinh mã", "target_url": "https://example.com/auto"},
    )
    assert auto.status_code == 200
    assert auto.json()["data"]["slug"].startswith("tu-sinh-ma-")

    redirected = client.get(
        "/s/uu-dai",
        headers={"user-agent": "Mozilla/5.0 (Linux; Android 13) Zalo/9.0 Mobile"},
        follow_redirects=False,
    )
    assert redirected.status_code == 302
    location = redirected.headers["location"]
    assert location.startswith("https://example.com/landing?")
    assert "x=1" in location
    assert "utm_source=fb" in location
    assert "utm_campaign=t12" in location

    clicks = client.get(f"/api/shortlinks/{link['id']}/clicks", headers=admin_headers)
    assert clicks.status_code == 200
    data = clicks.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["device"] == "mobile"
    assert data["items"][0]["browser"] == "Zalo"
    assert data["items"][0]["os"] == "Android"

    listed = client.get("/api/shortlinks", headers=admin_headers).json()["data"]
    by_slug = {item["slug"]: item for item in listed}
    assert by_slug["uu-dai"]["click_count"] == 1

    independent = make_user(db_session, email="sl-independent@example.com", role="independent")
    ind_headers = auth_headers(independent)
    own_list = client.get("/api/shortlinks", headers=ind_headers).json()["data"]
    assert own_list == []
    denied_update = client.put(
        f"/api/shortlinks/{link['id']}", headers=ind_headers, json={"title": "Hack"}
    )
    assert denied_update.status_code == 403
    own_created = client.post(
        "/api/shortlinks",
        headers=ind_headers,
        json={"target_url": "https://example.com/own", "slug": "cua-toi"},
    )
    assert own_created.status_code == 200
    assert [item["slug"] for item in client.get("/api/shortlinks", headers=ind_headers).json()["data"]] == [
        "cua-toi"
    ]

    expired = client.post(
        "/api/shortlinks",
        headers=admin_headers,
        json={
            "target_url": "https://example.com/old",
            "slug": "het-han",
            "expires_at": "2020-01-01T00:00:00Z",
        },
    )
    assert expired.status_code == 200
    expired_redirect = client.get("/s/het-han", follow_redirects=False)
    assert expired_redirect.status_code == 404

    deactivated = client.delete(f"/api/shortlinks/{link['id']}", headers=admin_headers)
    assert deactivated.status_code == 200
    assert client.get("/s/uu-dai", follow_redirects=False).status_code == 404


def test_affiliate_links_ad_slots_and_click_tracking(client, db_session, admin_headers):
    product = client.post(
        "/api/affiliate/products",
        headers=admin_headers,
        json={"name": "Vay mua nhà", "provider": "Bank X", "url": "https://bank.example/loan"},
    )
    assert product.status_code == 200
    product_data = product.json()["data"]

    # Link can inherit the product URL when target_url is omitted.
    link_res = client.post(
        "/api/affiliate/links",
        headers=admin_headers,
        json={
            "product_id": product_data["id"],
            "slug": "vay-mua-nha",
            "context_key": "utility:loan",
        },
    )
    assert link_res.status_code == 200, link_res.text
    link = link_res.json()["data"]
    assert link["target_url"] == "https://bank.example/loan"

    public_match = client.get("/api/public/affiliate", params={"context_key": "utility:loan"})
    assert [item["slug"] for item in public_match.json()["data"]] == ["vay-mua-nha"]
    public_other = client.get("/api/public/affiliate", params={"context_key": "utility:tax"})
    assert public_other.json()["data"] == []

    redirect = client.get("/a/vay-mua-nha", follow_redirects=False)
    assert redirect.status_code == 302
    assert redirect.headers["location"] == "https://bank.example/loan"
    click_events = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "affiliate_click")
        .all()
    )
    assert len(click_events) == 1
    assert click_events[0].entity_id == link["id"]
    assert click_events[0].meta["context_key"] == "utility:loan"

    updated = client.put(
        f"/api/affiliate/links/{link['id']}",
        headers=admin_headers,
        json={"status": "inactive"},
    )
    assert updated.status_code == 200
    assert client.get("/a/vay-mua-nha", follow_redirects=False).status_code == 404
    assert client.post(
        "/api/affiliate/links",
        headers=admin_headers,
        json={"slug": "vay-mua-nha", "target_url": "https://bank.example/other"},
    ).status_code == 409

    slot = client.post(
        "/api/ad-slots",
        headers=admin_headers,
        json={
            "slot_key": "home-banner",
            "title": "Banner trang chủ",
            "html": "<div>Ads</div>",
            "context_key": "home",
        },
    )
    assert slot.status_code == 200
    slot_id = slot.json()["data"]["id"]
    assert slot.json()["data"]["slot_key"] == "home-banner"
    public_slots = client.get(
        "/api/public/ad-slots", params={"slot_key": "home-banner", "context_key": "home"}
    ).json()["data"]
    assert len(public_slots) == 1
    assert public_slots[0]["html"] == "<div>Ads</div>"

    client.put(f"/api/ad-slots/{slot_id}", headers=admin_headers, json={"is_active": False})
    assert client.get("/api/public/ad-slots").json()["data"] == []

    member = make_user(db_session, email="aff-member@example.com", role="member")
    denied = client.get("/api/affiliate/products", headers=auth_headers(member))
    assert denied.status_code == 403
