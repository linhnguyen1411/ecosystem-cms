"""Cầu nối vệ tinh: cấu hình contract 2026-12-satellite-v1 và placement affiliate."""

from datetime import timedelta

from app.models import AnalyticsEvent, utcnow


def _iso(dt):
    return dt.isoformat() + "Z"


def _configure_varena(client, admin_headers, **overrides):
    payload = {
        "domain": "v-arena.houseandlife.vn",
        "status": "active",
        "public_url": "https://v-arena.houseandlife.vn",
        "admin_url": "https://v-arena.houseandlife.vn/super-admin",
        "admin_enabled": True,
        "brand": "V-ARENA",
        "features": {},
    }
    payload.update(overrides)
    res = client.put("/api/service-cms/services/varena", json=payload, headers=admin_headers)
    assert res.status_code == 200, res.text
    return res.json()["data"]


def _deal(product_id="v1", **overrides):
    base = {
        "product_id": product_id,
        "shop_id": "shop-varena",
        "name": "Vợt cầu lông Yonex Astrox",
        "affiliate_link": f"https://shopee.example/{product_id}?aff=real",
        "current_price": 1250000,
        "original_price": 1500000,
        "commission_percent": 6,
        "sales": 40,
        "rating": 4.8,
        "stock": 12,
        "shop_name": "Shop Cầu Lông Thật",
        "shop_type": "mall",
        "category": "Vợt cầu lông",
        "promo_expires_at": _iso(utcnow() + timedelta(days=2)),
        "sync_time": _iso(utcnow()),
    }
    base.update(overrides)
    return base


def test_satellite_config_defaults_and_service_cms_fields(client, admin_headers):
    defaults = client.get("/api/public/satellites/varena/config")
    assert defaults.status_code == 200, defaults.text
    data = defaults.json()["data"]
    assert data["serviceKey"] == "varena"
    assert data["serviceStatus"] == "disabled"
    assert data["featureFlags"] == {"affiliatePlacements": False}
    assert set(data["affiliatePlacements"]) == {"varena:home", "varena:tool-result"}
    assert all(item["enabled"] is False for item in data["affiliatePlacements"].values())
    assert data["affiliatePlacements"]["varena:home"]["intent"] == "home"
    assert data["brand"]["name"] == "V-Arena"
    assert data["brand"]["owner"] == "House & Life"
    assert data["publicUrl"] == ""
    assert data["adminUrl"] == ""
    assert data["contentPlanState"] == "pending_approval"

    _configure_varena(client, admin_headers, hotline="0905777594")
    configured = client.get("/api/public/satellites/varena/config").json()["data"]
    assert configured["serviceStatus"] == "active"
    assert configured["featureFlags"] == {"affiliatePlacements": False}
    assert configured["affiliatePlacements"]["varena:home"]["enabled"] is False
    assert configured["affiliatePlacements"]["varena:tool-result"]["enabled"] is False
    assert configured["brand"]["name"] == "V-ARENA"
    assert configured["brand"]["hotline"] == "0905777594"
    assert configured["brand"]["owner"] == "House & Life"
    assert configured["publicUrl"] == "https://v-arena.houseandlife.vn"
    assert configured["adminUrl"] == "https://v-arena.houseandlife.vn/super-admin"
    assert configured["updatedAt"]

    enabled = _configure_varena(client, admin_headers, features={"affiliate_placements": True})
    assert enabled["features"]["affiliate_placements"] is True
    on = client.get("/api/public/satellites/varena/config").json()["data"]
    assert on["featureFlags"] == {"affiliatePlacements": True}
    assert on["affiliatePlacements"]["varena:home"]["enabled"] is True
    assert on["affiliatePlacements"]["varena:tool-result"]["enabled"] is True

    paused = _configure_varena(client, admin_headers, status="inactive", features={"affiliate_placements": True})
    assert paused["status"] == "inactive"
    off = client.get("/api/public/satellites/varena/config").json()["data"]
    assert off["serviceStatus"] == "paused"
    assert off["featureFlags"] == {"affiliatePlacements": False}
    assert all(item["enabled"] is False for item in off["affiliatePlacements"].values())

    assert client.get("/api/public/satellites/khong-ton-tai/config").status_code == 404


def test_satellite_placement_alias_empty_and_errors(client, admin_headers):
    _configure_varena(client, admin_headers)
    empty = client.get("/api/public/affiliate/placements/varena%3Ahome?service_key=varena&page=/")
    assert empty.status_code == 200, empty.text
    data = empty.json()["data"]
    assert data["serviceKey"] == "varena"
    assert data["placementCode"] == "varena:home"
    assert data["cartId"] is None
    assert data["source"] == "CMS"
    assert data["dataState"] == "empty"
    assert data["items"] == []
    assert data["disclosure"]

    tool = client.get("/api/public/affiliate/placements/varena:tool-result?service_key=varena")
    assert tool.status_code == 200
    assert tool.json()["data"]["placementCode"] == "varena:tool-result"

    # Canonical CMS code vẫn đọc được và giữ nguyên mã gửi vào.
    canonical = client.get("/api/public/affiliate/placements/varena:trang-chinh?service_key=varena")
    assert canonical.status_code == 200
    assert canonical.json()["data"]["placementCode"] == "varena:trang-chinh"

    assert client.get("/api/public/affiliate/placements/varena:khong-co?service_key=varena").status_code == 404
    assert client.get("/api/public/affiliate/placements/varena:home?service_key=iqkids").status_code == 404


def test_satellite_placement_real_deals_and_cms_click(client, db_session, admin_headers):
    _configure_varena(client, admin_headers, features={"affiliate_placements": True})
    imported = client.post(
        "/api/deal-vault/deals/import",
        headers=admin_headers,
        json={"service_key": "varena", "source": "manual", "items": [_deal()]},
    )
    assert imported.status_code == 200, imported.text
    deal_id = imported.json()["data"]["deals"][0]["id"]
    cart = client.post(
        "/api/deal-vault/carts",
        headers=admin_headers,
        json={"service_key": "varena", "name": "Giỏ đồ cầu lông", "deal_ids": [deal_id]},
    )
    assert cart.status_code == 200, cart.text
    cart_id = cart.json()["data"]["id"]
    assignment = client.post(
        "/api/deal-vault/assignments",
        headers=admin_headers,
        json={"placement_code": "varena:trang-chinh", "cart_id": cart_id, "enabled": True},
    )
    assert assignment.status_code == 200, assignment.text

    res = client.get("/api/public/affiliate/placements/varena%3Ahome?service_key=varena&page=/clb")
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["dataState"] == "real"
    assert data["cartId"] == cart_id
    assert data["updatedAt"]
    assert len(data["items"]) == 1
    item = data["items"][0]
    assert item["productId"] == deal_id
    assert item["name"] == "Vợt cầu lông Yonex Astrox"
    assert item["provider"] == "Shop Cầu Lông Thật"
    assert item["status"] == "active"
    assert item["currency"] == "VND"
    assert item["price"] == 1250000
    assert item["demo"] is False
    assert item["inStock"] is True
    assert item["clickUrl"].startswith(f"/go/deal/{deal_id}?")
    assert item["clickUrl"].endswith(f"&cart={cart_id}")

    click = client.get(item["clickUrl"], follow_redirects=False)
    assert click.status_code == 302, click.text
    event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "affiliate_click")
        .order_by(AnalyticsEvent.occurred_at.desc())
        .first()
    )
    assert event is not None and event.site_key == "varena"

    # Tắt tính năng affiliate của dịch vụ -> placement trả rỗng, không lộ deal.
    _configure_varena(client, admin_headers, features={})
    hidden = client.get("/api/public/affiliate/placements/varena%3Ahome?service_key=varena")
    assert hidden.status_code == 200
    assert hidden.json()["data"]["items"] == []
    assert hidden.json()["data"]["dataState"] == "empty"
