"""CMS dịch vụ: phân quyền, cấu hình dịch vụ, đo lường, affiliate, sức khỏe, báo cáo, kế hoạch 14 ngày, bài vệ tinh."""

from __future__ import annotations

from copy import deepcopy

from app.models import AffiliateLink, AffiliateProduct, AnalyticsEvent, AuditLog, SiteProduct
from app.services.analytics import record_event
from app.services.satellite_content import render_article, validate_article, validated_articles

from .conftest import auth_headers, make_user


def _service_admin(ctx):
    return ctx


def test_service_cms_rbac(client, db_session):
    assert client.get("/api/service-cms/services").status_code == 401
    assert client.get("/api/service-cms/overview").status_code == 401
    assert client.get("/api/service-cms/reports").status_code == 401
    assert client.get("/api/service-cms/content-plan").status_code == 401
    member = make_user(db_session, email="cms-member@example.com", role="member")
    headers = auth_headers(member)
    for path in (
        "/api/service-cms/services",
        "/api/service-cms/overview",
        "/api/service-cms/services/bds/dashboard",
        "/api/service-cms/reports",
        "/api/service-cms/health",
        "/api/service-cms/content-plan",
        "/api/service-cms/satellite/articles",
    ):
        res = client.get(path, headers=headers)
        assert res.status_code == 403, (path, res.status_code, res.text)
    assert client.put("/api/service-cms/services/varena", json={"hotline": "0905"}, headers=headers).status_code == 403
    assert client.patch("/api/service-cms/content-plan/items/cp-01", json={"status": "draft"}, headers=headers).status_code == 403


def test_service_config_defaults_update_validation_and_audit(client, db_session, admin_headers):
    listed = client.get("/api/service-cms/services", headers=admin_headers)
    assert listed.status_code == 200, listed.text
    services = {item["key"]: item for item in listed.json()["data"]}
    assert set(services) >= {"houseandlife", "bds", "varena", "iqkids", "nongsan", "giaitri"}
    assert services["bds"]["kind"] == "flagship"
    assert services["bds"]["name"] == "Bất động sản"
    assert services["houseandlife"]["kind"] == "brand"
    assert services["nongsan"]["name"] == "Nông Sản Xanh"
    assert services["giaitri"]["name"] == "Giải trí"
    assert services["varena"]["admin_enabled"] is False
    assert services["varena"]["configured"] is False
    assert services["iqkids"]["status"] == "active"
    assert services["iqkids"]["domain"] == "iqkids.houseandlife.vn"
    assert services["iqkids"]["public_url"] == "https://iqkids.houseandlife.vn"
    assert services["iqkids"]["admin_url"] == "https://iqkids.houseandlife.vn/admin"
    assert services["iqkids"]["admin_enabled"] is True

    updated = client.put(
        "/api/service-cms/services/varena",
        json={
            "domain": "https://varena.example.com/",
            "hotline": "0905000111",
            "admin_url": "https://admin.varena.example.com/quan-tri",
            "admin_enabled": True,
            "status": "active",
            "notes": "Bật nút quản trị riêng cho V-Arena",
        },
        headers=admin_headers,
    )
    assert updated.status_code == 200, updated.text
    data = updated.json()["data"]
    assert data["domain"] == "varena.example.com"
    assert data["admin_url"] == "https://admin.varena.example.com/quan-tri"
    assert data["admin_enabled"] is True
    assert data["hotline"] == "0905000111"
    assert data["configured"] is True
    assert data["status"] == "active"

    # Cập nhật một phần không được xoá các khoá cấu hình đã lưu.
    partial = client.put(
        "/api/service-cms/services/varena",
        json={"hotline": "0905000222"},
        headers=admin_headers,
    )
    assert partial.status_code == 200, partial.text
    assert partial.json()["data"]["admin_url"] == "https://admin.varena.example.com/quan-tri"
    assert partial.json()["data"]["admin_enabled"] is True
    assert partial.json()["data"]["hotline"] == "0905000222"

    bad_cases = [
        {"admin_url": "javascript:alert(1)"},
        {"admin_url": "https://user:pass@admin.example.com"},
        {"admin_enabled": "yes"},
        {"domain": "bad domain!"},
        {"status": "unknown"},
        {"kind": "unknown"},
        {"unknown_field": 1},
    ]
    for payload in bad_cases:
        res = client.put("/api/service-cms/services/varena", json=payload, headers=admin_headers)
        assert res.status_code in (400, 422), (payload, res.status_code, res.text)

    assert client.put("/api/service-cms/services/khong-ton-tai", json={"hotline": "1"}, headers=admin_headers).status_code == 404

    row = db_session.query(SiteProduct).filter(SiteProduct.key == "varena").first()
    assert row is not None and row.domain == "varena.example.com"
    audits = db_session.query(AuditLog).filter(AuditLog.entity_type == "site_product").all()
    assert len(audits) >= 1
    assert any((audit.after or {}).get("admin_enabled") is True for audit in audits)


def _post_event(client, **payload):
    res = client.post("/api/public/events", json=payload)
    assert res.status_code == 200, res.text
    return res.json()["data"]


def test_measurement_dashboard_overview_and_reports(client, db_session, admin_headers):
    # Chưa có dữ liệu -> not_connected
    empty = client.get("/api/service-cms/services/iqkids/dashboard", headers=admin_headers)
    assert empty.status_code == 200, empty.text
    assert empty.json()["data"]["data_status"] == "not_connected"

    _post_event(
        client,
        event_type="page_view",
        site_key="bds",
        page_path="/nam-hoa-xuan",
        utm_source="google",
        utm_medium="organic",
        metadata={"content_slug": "danh-sach-nam-hoa-xuan", "landing_page": "/nam-hoa-xuan"},
    )
    _post_event(
        client,
        event_type="page_view",
        site_key="bds",
        page_path="/tien-ich/tinh-lai-vay",
        utm_source="facebook",
        metadata={"utility_key": "tinh-lai-vay"},
    )
    _post_event(
        client,
        event_type="cta_click",
        site_key="bds",
        page_path="/nam-hoa-xuan",
        metadata={"cta_label": "Xem nhà theo ngân sách", "cta_location": "hero", "content_slug": "danh-sach-nam-hoa-xuan"},
    )
    _post_event(
        client,
        event_type="utility_use",
        site_key="bds",
        page_path="/tien-ich/tinh-lai-vay",
        metadata={"utility_key": "tinh-lai-vay"},
    )
    _post_event(
        client,
        event_type="page_view",
        site_key="varena",
        page_path="/bai-viet/san-cau-long-quanh-nam-hoa-xuan-nguoi-moi",
        utm_source="facebook",
        utm_campaign="varena_14d",
        utm_content="san-cau-long-quanh-nam-hoa-xuan-nguoi-moi",
        metadata={
            "content_slug": "san-cau-long-quanh-nam-hoa-xuan-nguoi-moi",
            "source_article": "san-cau-long-quanh-nam-hoa-xuan-nguoi-moi",
            "source_service": "bds",
            "landing_page": "/nam-hoa-xuan",
        },
    )
    _post_event(
        client,
        event_type="cta_click",
        site_key="varena",
        page_path="/bai-viet/san-cau-long-quanh-nam-hoa-xuan-nguoi-moi",
        metadata={"cta_label": "Xem khu dân cư Nam Hòa Xuân", "destination": "/nam-hoa-xuan"},
    )
    # Dữ liệu mẫu/seed phải tách khỏi dữ liệu thật.
    record_event(
        db_session,
        "page_view",
        site_key="bds",
        page_path="/mau",
        metadata={"seeded": True},
    )
    db_session.commit()

    bds = client.get("/api/service-cms/services/bds/dashboard", headers=admin_headers)
    assert bds.status_code == 200, bds.text
    payload = bds.json()["data"]
    assert payload["totals"]["views"] == 2
    assert payload["totals"]["sample_events"] == 1
    assert payload["totals"]["real_events"] == 4
    assert payload["totals"]["cta_clicks"] == 1
    assert payload["totals"]["utility_uses"] == 1
    assert payload["data_status"] == "real"
    channels = {row["channel"]: row for row in payload["by_channel"]}
    assert channels["google"]["views"] == 1
    assert channels["facebook"]["views"] == 1
    top_content = {row.get("content_id"): row for row in payload["top_content"] if row.get("content_id")}
    assert top_content["danh-sach-nam-hoa-xuan"]["views"] == 1
    utilities = {row.get("tool_key"): row for row in payload["top_utilities"] if row.get("tool_key")}
    assert utilities["tinh-lai-vay"]["utility_uses"] == 1
    assert payload["health"]["status"] in ("not_checked", "not_connected")

    varena = client.get("/api/service-cms/services/varena/dashboard", headers=admin_headers)
    assert varena.status_code == 200, varena.text
    vdata = varena.json()["data"]
    assert vdata["totals"]["views"] == 1
    assert vdata["totals"]["cta_clicks"] == 1
    assert vdata["totals"]["real_events"] == 2
    vcontent = {row.get("content_id"): row for row in vdata["top_content"] if row.get("content_id")}
    assert vcontent["san-cau-long-quanh-nam-hoa-xuan-nguoi-moi"]["views"] == 1
    vcta = {row.get("cta"): row for row in vdata["top_cta"] if row.get("cta")}
    assert vcta["Xem khu dân cư Nam Hòa Xuân"]["cta_clicks"] == 1

    overview = client.get("/api/service-cms/overview", headers=admin_headers)
    assert overview.status_code == 200, overview.text
    odata = overview.json()["data"]
    assert {card["key"] for card in odata["services"]} == {
        "houseandlife",
        "bds",
        "varena",
        "iqkids",
        "nongsan",
        "giaitri",
    }
    cards = {card["key"]: card for card in odata["services"]}
    assert cards["iqkids"]["data_status"] == "not_connected"
    assert cards["bds"]["totals"]["real_events"] >= 4
    assert "cms" in odata["health"]

    report = client.get(
        "/api/service-cms/reports?service_key=bds&group_by=content",
        headers=admin_headers,
    )
    assert report.status_code == 200, report.text
    rdata = report.json()["data"]
    assert rdata["service_key"] == "bds"
    assert rdata["group_by"] == "content"
    assert rdata["data_status"] == "real"
    rows = {row["content"]: row for row in rdata["rows"]}
    assert rows["danh-sach-nam-hoa-xuan"]["views"] == 1
    assert rows["danh-sach-nam-hoa-xuan"]["cta_clicks"] == 1

    channel_report = client.get(
        "/api/service-cms/reports?group_by=channel&channel=facebook",
        headers=admin_headers,
    )
    assert channel_report.status_code == 200, channel_report.text
    ch_rows = channel_report.json()["data"]["rows"]
    assert all(row["channel"] == "facebook" for row in ch_rows)
    assert sum(row["views"] for row in ch_rows) == 2

    bad_report = client.get("/api/service-cms/reports?group_by=unknown", headers=admin_headers)
    assert bad_report.status_code == 400

    # Dữ liệu mẫu chỉ có sample -> không tính là thật, vẫn tách riêng số mẫu.
    record_event(db_session, "page_view", site_key="nongsan", metadata={"sample": True})
    db_session.commit()
    nongsan = client.get("/api/service-cms/services/nongsan/dashboard", headers=admin_headers)
    fdata = nongsan.json()["data"]
    assert fdata["data_status"] == "not_connected"
    assert fdata["totals"]["views"] == 0
    assert fdata["totals"]["real_events"] == 0
    assert fdata["totals"]["sample_events"] == 1
    assert fdata["totals"]["excluded_events"] == 1


def test_affiliate_management_click_and_revenue_evidence(client, db_session, admin_headers):
    product = client.post(
        "/api/affiliate/products",
        json={
            "name": "Vợt cầu lông mẫu",
            "provider": "Nhà cung cấp demo",
            "url": "https://shop.example.com/vot",
            "service_key": "varena",
            "commission_note": "Hoa hồng 5% theo chính sách nhà cung cấp",
        },
        headers=admin_headers,
    )
    assert product.status_code == 200, product.text
    product_data = product.json()["data"]
    assert product_data["service_key"] == "varena"
    assert product_data["commission_note"].startswith("Hoa hồng 5%")
    assert product_data["revenue_recorded"] is None

    link = client.post(
        "/api/affiliate/links",
        json={
            "product_id": product_data["id"],
            "slug": "vot-varena-demo",
            "target_url": "https://shop.example.com/vot?ref=cms",
            "context_key": "varena_article_vot",
            "service_key": "varena",
            "position": "bài chọn vợt - cuối bài",
        },
        headers=admin_headers,
    )
    assert link.status_code == 200, link.text
    link_data = link.json()["data"]
    assert link_data["service_key"] == "varena"
    assert link_data["position"] == "bài chọn vợt - cuối bài"

    no_evidence = client.post(
        "/api/affiliate/links",
        json={
            "product_id": product_data["id"],
            "slug": "aff-no-evidence",
            "target_url": "https://shop.example.com/khac",
            "service_key": "varena",
            "revenue_amount": 250000,
            "revenue_note": "Tạm tính",
        },
        headers=admin_headers,
    )
    assert no_evidence.status_code == 400
    assert "bằng chứng" in no_evidence.text

    bad_service = client.post(
        "/api/affiliate/links",
        json={
            "product_id": product_data["id"],
            "slug": "aff-bad-service",
            "target_url": "https://shop.example.com/khac",
            "service_key": "khong-co-dich-vu-nay",
        },
        headers=admin_headers,
    )
    assert bad_service.status_code == 400

    with_evidence = client.put(
        f"/api/affiliate/links/{link_data['id']}",
        json={
            "revenue_amount": 150000,
            "revenue_evidence": "Báo cáo đối soát mã đơn DH-001 ngày 2026-12-15",
            "revenue_currency": "VND",
        },
        headers=admin_headers,
    )
    assert with_evidence.status_code == 200, with_evidence.text
    assert with_evidence.json()["data"]["revenue_recorded"] == 150000
    assert with_evidence.json()["data"]["revenue_evidence_present"] is True

    click = client.get(
        "/a/vot-varena-demo?utm_source=varena&utm_medium=satellite&utm_campaign=varena_14d",
        headers={"user-agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile"},
        follow_redirects=False,
    )
    assert click.status_code == 302
    assert click.headers["location"].startswith("https://shop.example.com/vot")

    event = db_session.query(AnalyticsEvent).filter(AnalyticsEvent.event_type == "affiliate_click").first()
    assert event is not None
    assert event.site_key == "varena"
    assert event.utm_source == "varena"
    assert event.device == "mobile"
    meta = event.meta or {}
    assert meta["slug"] == "vot-varena-demo"
    assert meta["service_key"] == "varena"
    assert meta["position"] == "bài chọn vợt - cuối bài"

    dash = client.get("/api/service-cms/services/varena/dashboard", headers=admin_headers)
    assert dash.status_code == 200, dash.text
    aff = dash.json()["data"]["affiliate"]
    assert len(aff["links"]) == 1
    aff_link = aff["links"][0]
    assert aff_link["slug"] == "vot-varena-demo"
    assert aff_link["clicks"] == 1
    assert aff_link["real_clicks"] == 1
    assert aff_link["revenue_recorded"] == 150000
    assert aff["recorded_revenue_total"] == 150000
    assert aff["links_with_revenue_evidence"] == 1

    bds_dash = client.get("/api/service-cms/services/bds/dashboard", headers=admin_headers)
    assert bds_dash.json()["data"]["affiliate"]["links"] == []

    legacy = client.get("/api/analytics/affiliate-clicks?site_key=varena", headers=admin_headers)
    assert legacy.status_code == 200, legacy.text
    legacy_data = legacy.json()["data"]
    assert "by_product" in legacy_data and "by_context" in legacy_data and "by_link" in legacy_data
    assert legacy_data["data_status"] == "real"
    assert legacy_data["real_clicks"] >= 1

    deleted = client.delete(f"/api/affiliate/links/{link_data['id']}", headers=admin_headers)
    assert deleted.status_code == 200, deleted.text
    remaining = db_session.query(AffiliateLink).filter(AffiliateLink.id == link_data["id"]).first()
    assert remaining is None
    assert db_session.query(AnalyticsEvent).filter(AnalyticsEvent.event_type == "affiliate_click").count() == 1


def test_health_endpoints_and_probe(client, db_session, admin_headers):
    health = client.get("/api/service-cms/health", headers=admin_headers)
    assert health.status_code == 200, health.text
    data = health.json()["data"]
    assert data["cms"]["status"] == "online"
    assert data["cms"]["db"] == "ok"
    assert "disk" in data["cms"]
    assert {item["service_key"] for item in data["services"]} == {
        "houseandlife",
        "bds",
        "varena",
        "iqkids",
        "nongsan",
        "giaitri",
    }
    assert all(item["status"] in ("not_checked", "not_connected") for item in data["services"])

    # Cấu hình URL không kết nối được, probe phải trả offline và có lỗi gần nhất.
    updated = client.put(
        "/api/service-cms/services/iqkids",
        json={"admin_url": "http://127.0.0.1:9/", "admin_enabled": True, "domain": "iqkids.example.com"},
        headers=admin_headers,
    )
    assert updated.status_code == 200, updated.text
    probed = client.get("/api/service-cms/services/iqkids/health?probe=true", headers=admin_headers)
    assert probed.status_code == 200, probed.text
    pdata = probed.json()["data"]
    assert pdata["status"] == "offline"
    assert pdata["last_error"]
    assert pdata["target"] == "http://127.0.0.1:9/"

    cached = client.get("/api/service-cms/services/iqkids/health", headers=admin_headers)
    assert cached.json()["data"]["status"] == "offline"
    assert cached.json()["data"]["checked_at"]


def test_content_plan_14_days(client, db_session, admin_headers):
    plan = client.get("/api/service-cms/content-plan?start_date=2026-12-16", headers=admin_headers)
    assert plan.status_code == 200, plan.text
    data = plan.json()["data"]
    assert data["start_date"] == "2026-12-16"
    assert len(data["items"]) == 14
    assert data["review_date"] == "2026-12-30"
    by_service = {}
    for item in data["items"]:
        by_service.setdefault(item["service_key"], []).append(item)
        assert item["scheduled_date"]
        assert item["decision"] == "pending"
        assert item["status"] in ("draft", "planned")
        assert item["approval_status"] == "pending"
        assert item["target_bds_url"] == "" or f"utm_content={item['id']}" in item["target_bds_url"]
        assert set(item["metrics"]) == {"views", "clicks", "utility_uses", "affiliate_clicks"}
        assert "leads" not in item["metrics"] and "orders" not in item["metrics"]
    assert len(by_service["bds"]) >= 4
    assert len(by_service["varena"]) >= 1
    assert len(by_service["iqkids"]) >= 1
    assert len(by_service["nongsan"]) >= 1
    assert data["summary"]["total"] == 14
    assert data["summary"]["pending_approval"] == 14
    assert data["total_days"] == 14
    assert "Chưa nối dữ liệu" in data["decision_rule"]
    assert any(item["service_key"] == "nongsan" and item["target_bds_url"] == "" for item in data["items"])

    unapproved = client.patch(
        "/api/service-cms/content-plan/items/cp-01",
        json={"status": "published", "metrics_source": "real"},
        headers=admin_headers,
    )
    assert unapproved.status_code == 400
    assert "duyệt chính xác từng chữ" in unapproved.text

    patched = client.patch(
        "/api/service-cms/content-plan/items/cp-01",
        json={
            "status": "published",
            "approval_status": "approved",
            "distribution_source": "SEO + Facebook Page BĐS",
            "metrics": {"views": 10, "clicks": 2, "utility_uses": 1, "affiliate_clicks": 0, "leads": 1, "orders": 0},
            "metrics_source": "manual",
            "decision": "keep",
            "decision_note": "Nội dung được xem nhiều, giữ để làm tiếp",
        },
        headers=admin_headers,
    )
    assert patched.status_code == 200, patched.text
    item = next(i for i in patched.json()["data"]["items"] if i["id"] == "cp-01")
    assert item["status"] == "published"
    assert item["approval_status"] == "approved"
    assert item["metrics"]["views"] == 10
    assert "leads" not in item["metrics"] and "orders" not in item["metrics"]
    assert item["decision"] == "keep"

    bad = client.patch(
        "/api/service-cms/content-plan/items/cp-01",
        json={"status": "khong-hop-le"},
        headers=admin_headers,
    )
    assert bad.status_code == 400
    assert client.patch("/api/service-cms/content-plan/items/cp-999", json={"status": "draft"}, headers=admin_headers).status_code == 404

    put = client.put(
        "/api/service-cms/content-plan",
        json={
            "start_date": "2026-12-17",
            "items": [
                {
                    "id": "cp-01",
                    "service_key": "bds",
                    "day": 1,
                    "title": "Bài thử nghiệm BĐS",
                    "content_type": "article",
                    "channel": "seo",
                    "distribution_source": "SEO",
                    "target_bds_url": "/nam-hoa-xuan",
                    "status": "planned",
                    "decision": "pending",
                }
            ],
        },
        headers=admin_headers,
    )
    assert put.status_code == 200, put.text
    saved = put.json()["data"]
    assert saved["start_date"] == "2026-12-17"
    assert len(saved["items"]) == 1
    assert saved["review_date"] == "2026-12-31"
    audits = db_session.query(AuditLog).filter(AuditLog.entity_type == "content_plan").all()
    assert len(audits) >= 1


def test_satellite_articles_public_and_validation(client, db_session, admin_headers):
    report = client.get("/api/service-cms/satellite/articles", headers=admin_headers)
    assert report.status_code == 200, report.text
    rdata = report.json()["data"]
    assert rdata["total"] == 3
    assert rdata["valid"] == 3
    assert rdata["errors"] == []
    by_service = {item["service_key"]: item for item in rdata["articles"]}
    assert set(by_service) == {"varena", "iqkids", "nongsan"}
    for item in rdata["articles"]:
        assert len(item["bds_links"]) <= 3
        assert item["internal_links"]
        assert item["approval_status"] == "pending"
        assert item["public_visible"] is False
        assert "noindex" in item["robots"]
        assert item["sitemap"] is False
        if item["service_key"] == "nongsan":
            assert item["bds_links"] == []
        for link in item["bds_links"]:
            assert "utm_source=" in link["href"] and "utm_medium=satellite" in link["href"]
            assert "utm_content=" in link["href"]

    # Bài nháp/chờ duyệt không được tự xuất bản công khai hay vào sitemap.
    listed = client.get("/api/public/satellite/articles")
    assert listed.status_code == 200, listed.text
    assert listed.json()["data"] == []
    only_varena = client.get("/api/public/satellite/articles?service_key=varena")
    assert only_varena.json()["data"] == []
    detail = client.get("/api/public/satellite/articles/iqkids/chon-khu-dan-cu-gan-truong-cho-phu-huynh")
    assert detail.status_code == 404
    assert client.get("/api/public/satellite/articles/iqkids/khong-ton-tai").status_code == 404
    assert client.get("/api/public/satellite/articles/bds/x").status_code == 404

    # Chưa cấu hình miền -> sitemap báo lỗi rõ ràng, robots vẫn trả được.
    assert client.get("/api/public/satellite/varena/sitemap.xml").status_code == 400
    robots = client.get("/api/public/satellite/varena/robots.txt")
    assert robots.status_code == 200
    assert "User-agent: *" in robots.text

    # Cấu hình miền dịch vụ + miền BĐS -> sitemap rỗng vì chưa bài nào được duyệt.
    assert client.put(
        "/api/service-cms/services/iqkids",
        json={"domain": "iqkids.example.com"},
        headers=admin_headers,
    ).status_code == 200
    assert client.put(
        "/api/service-cms/services/bds",
        json={"domain": "bds.example.com"},
        headers=admin_headers,
    ).status_code == 200
    sitemap = client.get("/api/public/satellite/iqkids/sitemap.xml")
    assert sitemap.status_code == 200
    assert "<url>" not in sitemap.text
    assert "iqkids.example.com/sitemap.xml" in client.get("/api/public/satellite/iqkids/robots.txt").text

    # Bản đã duyệt mới được render công khai với canonical/link theo miền cấu hình.
    base = deepcopy(
        next(a for a in validated_articles()["articles"] if a.get("bds_links"))
    )
    assert validate_article(base) == []
    approved = deepcopy(base)
    approved["approval_status"] = "approved"
    approved["robots"] = "index,follow"
    approved["sitemap"] = True
    assert validate_article(approved) == []
    rendered = render_article(
        approved,
        {"domain": "iqkids.example.com"},
        bds_base="https://bds.example.com",
    )
    assert rendered["canonical_url"] == f"https://iqkids.example.com{approved['canonical_path']}"
    assert all(link["href"].startswith("https://bds.example.com/") for link in rendered["bds_links"])
    assert 'href="https://bds.example.com/' in rendered["body_html"]
    assert rendered["links_summary"]["bds_editorial"] == len(approved["bds_links"])
    public_draft = deepcopy(base)
    public_draft["robots"] = "index,follow"
    public_draft["sitemap"] = True
    assert any("noindex" in err for err in validate_article(public_draft))
    approved_noindex = deepcopy(approved)
    approved_noindex["robots"] = "noindex,nofollow"
    approved_noindex["sitemap"] = False
    assert any("index,follow" in err for err in validate_article(approved_noindex))
    assert validate_article({k: v for k, v in base.items() if k != "author"})
    no_utm = deepcopy(base)
    no_utm["bds_links"][0]["href"] = "/nam-hoa-xuan"
    no_utm["body_html"] = no_utm["body_html"].replace(
        base["bds_links"][0]["href"], "/nam-hoa-xuan", 1
    )
    assert any("utm_source" in err for err in validate_article(no_utm))
    hidden = deepcopy(base)
    hidden["body_html"] = hidden["body_html"].replace("<article>", '<article><span style="display: none">', 1)
    assert any("link ẩn" in err for err in validate_article(hidden))
    too_many = deepcopy(base)
    extra = dict(too_many["bds_links"][0])
    extra["href"] = extra["href"].replace("/nam-hoa-xuan", "/tien-ich/tinh-lai-vay") + "x"
    too_many["bds_links"] = too_many["bds_links"] + [extra, deepcopy(extra), deepcopy(extra)]
    assert any("tối đa 3" in err for err in validate_article(too_many))
    thin = deepcopy(base)
    thin["body_html"] = "<article><p>Bài mỏng chỉ để chèn link.</p></article>"
    thin["internal_links"] = []
    thin["bds_links"] = []
    assert any("quá mỏng" in err for err in validate_article(thin))
    dup = deepcopy(base)
    assert validate_article(dup, others=[base]) is not None
    # Bài affiliate thiếu rel sponsored/nofollow bị chặn.
    aff_article = deepcopy(base)
    aff_article["affiliate_links"] = [
        {"href": "https://shop.example.com/vot", "anchor": "vợt demo", "rel": "noopener"}
    ]
    assert any("sponsored" in err for err in validate_article(aff_article))


def test_shared_cms_excludes_smoke_staging_and_lead_events(client, db_session, admin_headers):
    # Sự kiện smoke/staging host, dữ liệu mẫu và liên hệ BĐS đều không được tính vào KPI chung.
    for payload in (
        {
            "event_type": "page_view",
            "site_key": "bds",
            "page_path": "/nam-hoa-xuan",
            "utm_source": "google",
            "session_id": "sess-real",
            "metadata": {"host": "112.213.87.124:3180"},
        },
        {
            "event_type": "page_view",
            "site_key": "bds",
            "page_path": "/mau-staging",
            "utm_source": "google",
            "metadata": {"sample": True},
        },
        {
            "event_type": "lead_submit",
            "site_key": "bds",
            "page_path": "/nam-hoa-xuan",
            "metadata": {"name": "Khách", "phone": "0905000111"},
        },
        {
            "event_type": "call_click",
            "site_key": "bds",
            "page_path": "/nam-hoa-xuan",
            "metadata": {"cta_label": "Gọi điện"},
        },
        {
            "event_type": "page_view",
            "site_key": "bds",
            "page_path": "/nam-hoa-xuan",
            "utm_source": "google",
            "session_id": "sess-real",
        },
    ):
        _post_event(client, **payload)

    dash = client.get("/api/service-cms/services/bds/dashboard", headers=admin_headers)
    assert dash.status_code == 200, dash.text
    data = dash.json()["data"]
    assert data["totals"]["real_events"] == 1
    assert data["totals"]["smoke_events"] == 1
    assert data["totals"]["sample_events"] == 1
    assert data["totals"]["excluded_events"] == 2
    assert data["totals"]["views"] == 1
    assert "leads" not in data["totals"]
    assert "call_clicks" not in data["totals"]

    report = client.get("/api/service-cms/reports?service_key=bds&group_by=channel", headers=admin_headers)
    rdata = report.json()["data"]
    assert rdata["available_channels"] == ["google"]
    bad_channel = client.get(
        "/api/service-cms/reports?service_key=bds&group_by=channel&channel=112.213.87.124:3180",
        headers=admin_headers,
    )
    assert bad_channel.status_code == 400
    assert rdata["totals"]["real_events"] == 1
    assert rdata["totals"]["excluded_events"] == 2


def test_service_order_public_url_and_audit_readable(client, db_session, admin_headers):
    listed = client.get("/api/service-cms/services", headers=admin_headers).json()["data"]
    assert [item["key"] for item in listed[:6]] == [
        "houseandlife",
        "bds",
        "varena",
        "iqkids",
        "nongsan",
        "giaitri",
    ]
    updated = client.put(
        "/api/service-cms/services/varena",
        json={"public_url": "https://varena.example.com/", "notes": "Trang công khai thử"},
        headers=admin_headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["public_url"] == "https://varena.example.com"
    bad = client.put(
        "/api/service-cms/services/varena",
        json={"public_url": "ftp://varena.example.com"},
        headers=admin_headers,
    )
    assert bad.status_code == 400

    logs = client.get(
        "/api/audit-logs",
        headers=admin_headers,
        params={
            "entity_type": "site_product",
            "entity_id": updated.json()["data"]["id"],
            "page": 1,
            "limit": 20,
        },
    )
    assert logs.status_code == 200, logs.text
    items = logs.json()["data"]["items"]
    item = next((row for row in items if "URL công khai" in row["summary"]), None)
    assert item is not None, [row["summary"] for row in items]
    assert "dịch vụ/sản phẩm vận hành" in item["summary"]
    assert item["actor_label"]
    assert item["created_at"].endswith("+07:00")
    assert "." not in item["created_at"].split("+")[0]
