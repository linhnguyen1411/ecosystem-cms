from datetime import timedelta

from app.models import AnalyticsEvent, utcnow
from app.services import deal_vault as vault

from .conftest import auth_headers, make_user


def _iso(dt):
    return dt.isoformat() + "Z"


def _item(product_id, shop_id, **overrides):
    base = {
        "product_id": product_id,
        "shop_id": shop_id,
        "name": f"Sản phẩm {product_id}",
        "affiliate_link": f"https://shopee.example/{product_id}?aff=real",
        "current_price": 100000,
        "original_price": 150000,
        "commission_percent": 10,
        "sales": 120,
        "rating": 4.8,
        "stock": 20,
        "shop_name": "Shop Thật",
        "shop_type": "mall",
        "category": "Nội thất",
        "shopee_ok": True,
        "promo_expires_at": _iso(utcnow() + timedelta(days=3)),
        "sync_time": _iso(utcnow()),
    }
    base.update(overrides)
    return base


def _import(client, headers, service_key="bds", items=None, source="manual"):
    res = client.post(
        "/api/deal-vault/deals/import",
        headers=headers,
        json={"service_key": service_key, "source": source, "items": items or [_item("p1", "s1")]},
    )
    assert res.status_code == 200, res.text
    return res.json()["data"]


def test_deal_vault_rbac_and_manual_provider_status(client, db_session):
    member = make_user(db_session, email="dv-member@example.com", role="member")
    headers = auth_headers(member)
    for path in (
        "/api/deal-vault/summary",
        "/api/deal-vault/providers",
        "/api/deal-vault/deals",
        "/api/deal-vault/carts",
        "/api/deal-vault/assignments",
        "/api/deal-vault/taxonomy",
    ):
        assert client.get(path, headers=headers).status_code == 403, path
    assert client.post("/api/deal-vault/deals/import", headers=headers, json={}).status_code == 403
    assert client.get("/api/deal-vault/deals").status_code == 401

    # Widget công khai vẫn trả empty state an toàn khi chưa có giỏ.
    public_res = client.get("/api/public/deal-widget?placement=bds:trang-chinh")
    assert public_res.status_code == 200
    assert public_res.json()["items"] == []
    assert public_res.json()["empty_state"]["code"] == "no_active_cart"

    admin = make_user(db_session, email="dv-admin@example.com", role="super_admin")
    admin_headers = auth_headers(admin)
    status = client.get("/api/deal-vault/providers?probe=1", headers=admin_headers)
    assert status.status_code == 200, status.text
    data = status.json()["data"]
    providers = {row["provider"]: row for row in data["providers"]}
    assert providers["shopee"]["status"] == "waiting_credentials"
    assert "SHOPEE_AFFILIATE_APP_ID" in providers["shopee"]["missing_env"]
    assert providers["manual"]["status"] == "available"
    assert data["auto_sync_ready"] is False
    probe = client.post("/api/deal-vault/providers/shopee/probe", headers=admin_headers)
    assert probe.status_code == 200
    assert probe.json()["data"]["permission_verified"] is False

    sync = client.post(
        "/api/deal-vault/sync",
        headers=admin_headers,
        json={"service_key": "bds", "provider": "shopee"},
    )
    assert sync.status_code == 200, sync.text
    sdata = sync.json()["data"]
    assert sdata["status"] == "waiting_permission"
    assert sdata["imported"] == 0 and sdata["updated"] == 0
    assert client.get("/api/deal-vault/deals", headers=admin_headers).json()["data"]["total"] == 0

    sync_at = client.post(
        "/api/deal-vault/sync",
        headers=admin_headers,
        json={"service_key": "varena", "provider": "accesstrade"},
    )
    assert sync_at.status_code == 200
    assert sync_at.json()["data"]["status"] == "waiting_permission"

    taxonomy = client.get("/api/deal-vault/taxonomy?service_key=iqkids", headers=admin_headers)
    assert taxonomy.status_code == 200
    cats = taxonomy.json()["data"]["categories"]
    assert "Sách" in cats and "Bàn ghế học tập" in cats
    placements = client.get("/api/deal-vault/placements", headers=admin_headers).json()["data"]
    codes = {row["code"] for row in placements}
    for code in (
        "bds:trang-chinh",
        "varena:ket-qua-cong-cu",
        "iqkids:cuoi-bai",
        "nongsan:trang-chinh",
        "giaitri:trang-chinh",
    ):
        assert code in codes
    assert not any(code.startswith(("farm:", "game:")) for code in codes)
    assert client.get("/api/deal-vault/taxonomy?service_key=farm", headers=admin_headers).status_code == 400
    assert client.get("/api/deal-vault/taxonomy?service_key=game", headers=admin_headers).status_code == 400


def test_manual_import_dedupe_history_and_validation(client, db_session, admin_headers):
    first = _import(client, admin_headers)
    assert first["created"] == 1 and first["updated"] == 0
    deal = first["deals"][0]
    assert deal["source"] == "manual"
    assert deal["discount_percent"] == 33.3
    assert deal["estimated_commission"] == 10000.0
    history = client.get(f"/api/deal-vault/deals/{deal['id']}/history", headers=admin_headers)
    assert history.status_code == 200
    assert len(history.json()["data"]["history"]) == 1

    updated = _import(
        client,
        admin_headers,
        items=[_item("p1", "s1", current_price=80000, stock=5)],
    )
    assert updated["created"] == 0 and updated["updated"] == 1
    assert updated["deals"][0]["id"] == deal["id"]
    listed = client.get("/api/deal-vault/deals", headers=admin_headers).json()["data"]
    assert listed["total"] == 1
    history = client.get(f"/api/deal-vault/deals/{deal['id']}/history", headers=admin_headers)
    rows = history.json()["data"]["history"]
    assert len(rows) == 2
    assert rows[-1]["current_price"] == 80000 and rows[-1]["stock"] == 5

    # Link affiliate thật được tạo tự động để đo click trên dashboard affiliate.
    links = client.get("/api/affiliate/links", headers=admin_headers).json()["data"]
    assert any(row["slug"] == updated["deals"][0]["affiliate_link_slug"] for row in links)

    for bad in (
        _item("p2", "s1", affiliate_link="javascript:alert(1)"),
        _item("p2", "s1", current_price=None),
        _item("", "s1"),
        _item("p2", "s1", original_price=50000, current_price=80000),
        _item("p2", "s1", rating=6),
    ):
        res = client.post(
            "/api/deal-vault/deals/import",
            headers=admin_headers,
            json={"service_key": "bds", "items": [bad]},
        )
        assert res.status_code == 400, (bad, res.status_code, res.text)
    assert client.post(
        "/api/deal-vault/deals/import",
        headers=admin_headers,
        json={"service_key": "unknown", "items": [_item("p3", "s1")]},
    ).status_code == 400


def test_filters_scoring_and_auto_hide(client, db_session, admin_headers):
    now = utcnow()
    items = [
        _item("visible", "s1", category="Nội thất", current_price=100000, commission_percent=12),
        _item("expired", "s2", promo_expires_at=_iso(now - timedelta(hours=2))),
        _item("oos", "s3", stock=0),
        _item("stale", "s4", sync_time=_iso(now - timedelta(days=10))),
        _item(
            "cheap", "s5", category="Đồ bếp", current_price=50000, original_price=60000,
            commission_percent=20, sales=10, rating=4.1, shop_type="shop",
        ),
    ]
    data = _import(client, admin_headers, items=items)
    by_name = {deal["name"]: deal for deal in data["deals"]}
    visible = by_name["Sản phẩm visible"]
    assert visible["is_visible"] is True and visible["status"] == "visible"
    assert visible["score"] > 0 and visible["score_reasons"]
    assert any("Hoa hồng" in reason for reason in visible["score_reasons"])
    assert by_name["Sản phẩm expired"]["is_visible"] is False
    assert any("hết hạn" in r for r in by_name["Sản phẩm expired"]["hidden_reasons"])
    assert any("Hết hàng" in r for r in by_name["Sản phẩm oos"]["hidden_reasons"])
    assert any("quá 168 giờ" in r for r in by_name["Sản phẩm stale"]["hidden_reasons"])

    broken_id = by_name["Sản phẩm visible"]["id"]
    patched = client.patch(
        f"/api/deal-vault/deals/{broken_id}",
        headers=admin_headers,
        json={"link_status": "broken"},
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["is_visible"] is False
    assert any("đánh dấu lỗi" in r for r in patched.json()["data"]["hidden_reasons"])

    visible_only = client.get(
        "/api/deal-vault/deals?service_key=bds&visible_only=1", headers=admin_headers
    ).json()["data"]
    assert [d["source_product_id"] for d in visible_only["deals"]] == ["cheap"]
    assert visible_only["warnings"]

    filtered = client.get(
        "/api/deal-vault/deals?service_key=bds&category=Đồ bếp&min_discount=10"
        "&min_commission=15&max_price=80000&min_sales=5&min_rating=4&shop_type=shop"
        "&in_stock=1&expiring_soon=1&sort=commission",
        headers=admin_headers,
    ).json()["data"]
    assert [d["source_product_id"] for d in filtered["deals"]] == ["cheap"]

    summary = client.get("/api/deal-vault/summary", headers=admin_headers).json()["data"]
    assert summary["total_deals"] == 5
    assert summary["hidden_reasons"]


def _setup_cart_with_assignment(client, headers, service_key="bds", placement="bds:trang-chinh"):
    imported = _import(
        client,
        headers,
        service_key=service_key,
        items=[
            _item("vis", "s1", name="Deal hiển thị", category="Nội thất"),
            _item("hidden", "s2", name="Deal hết hàng", stock=0),
        ],
    )
    ids = [d["id"] for d in imported["deals"]]
    cart = client.post(
        "/api/deal-vault/carts",
        headers=headers,
        json={
            "service_key": service_key,
            "name": "Giỏ trang chính",
            "note": "Ghi chú giỏ",
            "deal_ids": ids,
        },
    )
    assert cart.status_code == 200, cart.text
    cart_data = cart.json()["data"]
    assignment = client.post(
        "/api/deal-vault/assignments",
        headers=headers,
        json={
            "placement_code": placement,
            "cart_id": cart_data["id"],
            "starts_at": _iso(utcnow() - timedelta(hours=1)),
            "ends_at": _iso(utcnow() + timedelta(hours=4)),
        },
    )
    assert assignment.status_code == 200, assignment.text
    return imported, cart_data, assignment.json()["data"]


def test_carts_placements_schedule_widget_cache_and_embed(client, db_session, admin_headers):
    imported, cart, assignment = _setup_cart_with_assignment(client, admin_headers)
    assert cart["deal_count"] == 2
    assert cart["estimated_commission_total"] == 20000.0
    visible_id = next(d["id"] for d in imported["deals"] if d["source_product_id"] == "vis")
    hidden_id = next(d["id"] for d in imported["deals"] if d["source_product_id"] == "hidden")

    reordered = client.put(
        f"/api/deal-vault/carts/{cart['id']}",
        headers=admin_headers,
        json={"deal_ids": [visible_id, hidden_id], "note": "Đã sắp xếp"},
    )
    assert reordered.status_code == 200
    assert reordered.json()["data"]["deal_ids"] == [visible_id, hidden_id]

    # Không cho trùng thời gian gán trên cùng vị trí; cho phép lịch kế tiếp không chồng lấn.
    now = utcnow()
    overlap = client.post(
        "/api/deal-vault/assignments",
        headers=admin_headers,
        json={"placement_code": "bds:trang-chinh", "cart_id": cart["id"], "enabled": True},
    )
    assert overlap.status_code == 409
    future = client.post(
        "/api/deal-vault/assignments",
        headers=admin_headers,
        json={
            "placement_code": "bds:trang-chinh",
            "cart_id": cart["id"],
            "starts_at": _iso(now + timedelta(hours=5)),
            "ends_at": _iso(now + timedelta(hours=8)),
        },
    )
    assert future.status_code == 200, future.text

    # Vị trí không có giỏ active -> empty state rõ ràng.
    empty = client.get("/api/public/deal-widget?placement=varena:ket-qua-cong-cu")
    assert empty.status_code == 200
    assert empty.json()["items"] == [] and empty.json()["empty_state"]

    widget = client.get("/api/public/deal-widget?placement=bds:trang-chinh")
    assert widget.status_code == 200
    assert widget.headers.get("cache-control", "").startswith("public, max-age=")
    etag = widget.headers.get("etag")
    assert etag
    payload = widget.json()
    assert payload["cart"]["id"] == cart["id"]
    assert [item["name"] for item in payload["items"]] == ["Deal hiển thị"]
    item = payload["items"][0]
    assert item["rel"] == "sponsored nofollow noopener"
    assert "affiliate" in item["affiliate_disclosure"].lower()
    assert payload["disclosure"].startswith("Tiết lộ:")
    assert f"/go/deal/{visible_id}" in item["click_url"]

    cached = client.get(
        "/api/public/deal-widget?placement=bds:trang-chinh",
        headers={"If-None-Match": etag},
    )
    assert cached.status_code == 304
    after_patch = client.patch(
        f"/api/deal-vault/deals/{visible_id}",
        headers=admin_headers,
        json={"current_price": 90000},
    )
    assert after_patch.status_code == 200
    refreshed = client.get("/api/public/deal-widget?placement=bds:trang-chinh")
    assert refreshed.status_code == 200
    assert refreshed.headers.get("etag") != etag
    assert refreshed.json()["items"][0]["current_price"] == 90000

    # Giỏ tắt -> widget empty state.
    client.put(
        f"/api/deal-vault/carts/{cart['id']}",
        headers=admin_headers,
        json={"enabled": False},
    )
    disabled = client.get("/api/public/deal-widget?placement=bds:trang-chinh").json()
    assert disabled["items"] == [] and disabled["empty_state"]["code"] == "cart_inactive"
    client.put(
        f"/api/deal-vault/carts/{cart['id']}",
        headers=admin_headers,
        json={"enabled": True},
    )

    # Lịch đổi ca: tại thời điểm +6h giỏ chuyển sang assignment kế tiếp (cùng cart nhưng khác assignment).
    payload_later, _ = vault._widget_payload(db_session, "bds:trang-chinh", now=now + timedelta(hours=6))
    assert payload_later["items"], payload_later

    embed = client.get(
        "/api/deal-vault/placements/bds:trang-chinh/embed", headers=admin_headers
    )
    assert embed.status_code == 200
    html = embed.json()["data"]["embed_html"]
    assert 'data-deal-widget="bds:trang-chinh"' in html
    assert "/widgets/deal-widget.js" in html
    script = client.get("/widgets/deal-widget.js")
    assert script.status_code == 200
    assert "api/public/deal-widget" in script.text

    # Không cho gán/xóa chéo dịch vụ hoặc xóa giỏ đang gán.
    bad_cart = client.post(
        "/api/deal-vault/carts",
        headers=admin_headers,
        json={"service_key": "varena", "name": "Giỏ V-Arena", "deal_ids": [visible_id]},
    )
    assert bad_cart.status_code == 400
    assert client.delete(f"/api/deal-vault/carts/{cart['id']}", headers=admin_headers).status_code == 409
    assert client.delete(
        f"/api/deal-vault/assignments/{assignment['id']}", headers=admin_headers
    ).status_code == 200


def test_deal_click_counts_then_redirects_with_tags(client, db_session, admin_headers):
    imported, _, _ = _setup_cart_with_assignment(client, admin_headers)
    visible = next(d for d in imported["deals"] if d["source_product_id"] == "vis")
    hidden = next(d for d in imported["deals"] if d["source_product_id"] == "hidden")

    click = client.get(
        f"/go/deal/{visible['id']}?placement=bds:trang-chinh&cart=cart-demo"
        "&utm_source=facebook&utm_medium=social&utm_campaign=deal_smoke&page_path=/nam-hoa-xuan",
        headers={
            "user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile",
            "referer": "https://bdsnamdanang.vn/nam-hoa-xuan",
        },
        follow_redirects=False,
    )
    assert click.status_code == 302
    location = click.headers["location"]
    assert location.startswith("https://shopee.example/vis?aff=real")
    for tag in ("ec_service=bds", "ec_placement=bds%3Atrang-chinh", "ec_cart=cart-demo", f"ec_deal={visible['id']}"):
        assert tag in location, (tag, location)
    assert "ec_product=vis" in location
    assert click.headers.get("x-robots-tag", "").startswith("noindex")

    event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.entity_type == "deal", AnalyticsEvent.entity_id == visible["id"])
        .one()
    )
    assert event.event_type == "affiliate_click"
    assert event.site_key == "bds"
    assert event.device == "mobile"
    assert event.utm_source == "facebook"
    meta = event.meta or {}
    assert meta.get("placement") == "bds:trang-chinh"
    assert meta.get("cart_id") == "cart-demo"
    assert meta.get("product_id") == "vis"
    assert meta.get("shop_id") == "s1"
    assert meta.get("slug") == visible["affiliate_link_slug"]

    hidden_click = client.get(f"/go/deal/{hidden['id']}", follow_redirects=False)
    assert hidden_click.status_code == 410
    assert client.get("/go/deal/khong-ton-tai", follow_redirects=False).status_code == 404

    dash = client.get("/api/service-cms/services/bds/dashboard", headers=admin_headers).json()["data"]
    assert dash["totals"]["affiliate_clicks"] == 1
    slugs = {row["slug"]: row for row in dash["affiliate"]["links"]}
    link_row = slugs[visible["affiliate_link_slug"]]
    assert link_row["clicks"] == 1 and link_row["real_clicks"] == 1


def test_test_deals_are_hidden_rejected_from_cart_and_embed_staging_note(client, db_session, admin_headers):
    imported = _import(
        client,
        admin_headers,
        items=[
            _item(
                "smoke-1",
                "s1",
                name="[SMOKE TEST] Sản phẩm thử",
                affiliate_link="https://example.com/smoke",
            )
        ],
    )
    deal = imported["deals"][0]
    assert deal["is_test"] is True
    assert deal["is_visible"] is False
    assert any("kiểm thử" in reason for reason in deal["hidden_reasons"])

    summary = client.get("/api/deal-vault/summary", headers=admin_headers).json()["data"]
    assert summary["test_deals"] == 1
    assert summary["real_deals"] == 0
    assert summary["by_service"]["bds"]["test"] == 1

    cart = client.post(
        "/api/deal-vault/carts",
        headers=admin_headers,
        json={"service_key": "bds", "name": "Giỏ thật", "deal_ids": [deal["id"]]},
    )
    assert cart.status_code == 400
    assert "kiểm thử" in cart.text

    assignment = client.post(
        "/api/deal-vault/assignments",
        headers=admin_headers,
        json={"placement_code": "bds:trang-chinh", "cart_id": "cart-x"},
    )
    assert assignment.status_code in (400, 404)

    # Không còn deal thật -> widget không được lộ deal smoke dù có dữ liệu cũ.
    widget = client.get("/api/public/deal-widget?placement=bds:trang-chinh")
    assert widget.status_code == 200
    assert widget.json()["items"] == []
    assert all(item["is_test"] is False for item in widget.json().get("items", []))

    embed = client.get("/api/deal-vault/placements/bds:trang-chinh/embed", headers=admin_headers)
    assert embed.status_code == 200
    edata = embed.json()["data"]
    assert edata["environment"] == "staging"
    assert edata["is_production_ready"] is False
    assert "staging" in edata["note"]

    import os

    old = os.environ.get("CMS_PUBLIC_URL")
    os.environ["CMS_PUBLIC_URL"] = "https://cms.example.com"
    try:
        prod_embed = client.get(
            "/api/deal-vault/placements/bds:trang-chinh/embed", headers=admin_headers
        ).json()["data"]
        assert prod_embed["environment"] == "production"
        assert prod_embed["is_production_ready"] is True
        assert "https://cms.example.com/widgets/deal-widget.js" in prod_embed["embed_html"]
    finally:
        if old is None:
            os.environ.pop("CMS_PUBLIC_URL", None)
        else:
            os.environ["CMS_PUBLIC_URL"] = old

    status = client.get("/api/deal-vault/providers", headers=admin_headers).json()["data"]
    joined = " ".join(str(item.get("message") or item.get("note") or "") for item in status["providers"])
    assert "SHOPEE_AFFILIATE_APP_ID" not in joined
    assert "ACCESSTRADE_API_KEY" not in joined
