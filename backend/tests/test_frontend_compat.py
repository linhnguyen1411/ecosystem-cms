from datetime import timedelta

from app.models import (
    Article,
    CrmCustomer,
    Entitlement,
    Lead,
    Notification,
    Property,
    ShortLink,
    ShortLinkClick,
    TeamMember,
    utcnow,
)
from app.services.pillars import evaluate_pillar_indexability

from .conftest import auth_headers, make_user


def _make_property(db, **overrides) -> Property:
    now = utcnow()
    data = {
        "id": f"prop-{now.timestamp()}-{len(overrides)}",
        "site_key": "bds",
        "title": "Đất nền Nam Hòa Xuân",
        "slug": f"dat-nen-{now.timestamp()}-{len(overrides)}",
        "property_type": "Đất nền",
        "transaction_type": "Bán",
        "location": "Nam Hòa Xuân, Ngũ Hành Sơn, Đà Nẵng",
        "project_name": None,
        "street": "Kiều Phụng",
        "area_m2": 100,
        "price": 3.2,
        "status": "available",
        "rich_description": "",
        "description": "",
        "meta": {},
        "slug_history": [],
        "created_at": now,
        "updated_at": now,
    }
    data.update(overrides)
    prop = Property(**data)
    db.add(prop)
    db.commit()
    return prop


def _make_article(db, slug: str, *, status: str = "published", is_indexable: bool = True) -> Article:
    now = utcnow()
    article = Article(
        id=f"art-{slug}",
        title="Bài viết thử nghiệm",
        slug=slug,
        excerpt="Tóm tắt bài viết",
        content="Nội dung",
        meta_description="Mô tả SEO",
        status=status,
        published_at=now if status == "published" else None,
        is_indexable=is_indexable,
        created_at=now,
        updated_at=now,
    )
    db.add(article)
    db.commit()
    return article


def test_public_seo_menu_counts_and_pillar_indexability(client, db_session):
    for index in range(3):
        _make_property(
            db_session,
            id=f"prop-nhx-{index}",
            slug=f"dat-nen-nhx-{index}",
            title=f"Đất nền Nam Hòa Xuân {index}",
            street="Kiều Phụng",
            rich_description="Lô đẹp #datnen #namhoaxuan",
        )
    _make_property(
        db_session,
        id="prop-hidden",
        slug="dat-nen-an",
        title="Đất nền ẩn",
        status="hidden",
    )
    _make_property(
        db_session,
        id="prop-dup",
        slug="dat-nen-trung",
        title="Đất nền trùng",
        meta={"dedupe": {"status": "duplicate"}},
    )

    menu = client.get("/api/public/menu-counts")
    assert menu.status_code == 200
    data = menu.json()["data"]
    assert data["counts"]["/nam-hoa-xuan"] == 3
    assert data["counts"]["/nam-hoa-xuan/dat-nen"] == 3
    assert data["counts"]["/nam-hoa-xuan/nha-pho"] == 0
    assert data["roads"]["kieu-phung"] == {
        "path": "/nam-hoa-xuan/duong/kieu-phung",
        "street": "Kiều Phụng",
        "count": 3,
    }

    seo = client.get("/api/public/seo")
    assert seo.status_code == 200
    keywords = seo.json()["data"]["keywords"]
    assert "datnen" in keywords
    assert "namhoaxuan" in keywords
    assert "bất động sản nam đà nẵng" in keywords

    props = db_session.query(Property).all()
    assert evaluate_pillar_indexability("/nam-hoa-xuan/dat-nen", props)["indexable"] is True
    not_ready = evaluate_pillar_indexability("/nam-hoa-xuan/nha-pho", props)
    assert not_ready["indexable"] is False
    assert not_ready["reason"] == "inventory"
    road = evaluate_pillar_indexability("/nam-hoa-xuan/duong/kieu-phung", props)
    assert road["indexable"] is True
    assert road["availableCount"] == 3
    unknown = evaluate_pillar_indexability("/khong-ton-tai", props)
    assert unknown["indexable"] is False
    assert unknown["reason"] == "unknown"


def test_public_agents_visibility_and_detail(client, db_session):
    visible_user = make_user(
        db_session,
        user_id="usr-agent-visible",
        email="agent-visible@bdsdanang.site",
        role="independent",
        name="Nguyễn Văn A",
        phone="0905123456",
        show_public_profile=True,
        public_slug="nguyen-van-a",
    )
    hidden_user = make_user(
        db_session,
        user_id="usr-agent-hidden",
        email="agent-hidden@bdsdanang.site",
        role="independent",
        name="Trần Văn B",
        show_public_profile=False,
    )
    test_user = make_user(
        db_session,
        user_id="usr-agent-test",
        email="test-agent@bdsdanang.site",
        role="independent",
        name="Test Agent",
        show_public_profile=True,
    )
    empty_user = make_user(
        db_session,
        user_id="usr-agent-empty",
        email="agent-empty@bdsdanang.site",
        role="independent",
        name="Lê Văn C",
        show_public_profile=True,
    )
    _make_property(
        db_session,
        id="prop-agent-1",
        slug="tin-cua-agent-1",
        title="Tin của agent 1",
        created_by_user_id=visible_user.id,
        owner_user_id=visible_user.id,
    )
    _make_property(
        db_session,
        id="prop-agent-hidden",
        slug="tin-cua-agent-an",
        title="Tin của agent ẩn",
        created_by_user_id=hidden_user.id,
        owner_user_id=hidden_user.id,
    )
    _make_property(
        db_session,
        id="prop-agent-test",
        slug="tin-cua-agent-test",
        title="Tin của agent test",
        created_by_user_id=test_user.id,
        owner_user_id=test_user.id,
    )

    listed = client.get("/api/public/agents")
    assert listed.status_code == 200
    agents = listed.json()["data"]
    assert [item["id"] for item in agents] == [visible_user.id]
    assert agents[0]["public_slug"] == "nguyen-van-a"
    assert agents[0]["property_count"] == 1
    assert agents[0]["profile_url"] == "/moi-gioi/nguyen-van-a"

    by_user = client.get(f"/api/public/agents/by-user/{visible_user.id}")
    assert by_user.status_code == 200
    assert by_user.json()["data"]["name"] == "Nguyễn Văn A"

    by_slug = client.get("/api/public/agents/nguyen-van-a")
    assert by_slug.status_code == 200
    payload = by_slug.json()["data"]
    assert [prop["id"] for prop in payload["properties"]] == ["prop-agent-1"]

    missing = client.get("/api/public/agents/by-user/usr-khong-co")
    assert missing.status_code == 404
    assert missing.json()["message"] == "Không tìm thấy môi giới."
    hidden = client.get(f"/api/public/agents/by-user/{hidden_user.id}")
    assert hidden.status_code == 404
    assert hidden.json()["message"] == "Hồ sơ môi giới không công khai."
    test_profile = client.get(f"/api/public/agents/by-user/{test_user.id}")
    assert test_profile.status_code == 404
    empty_profile = client.get(f"/api/public/agents/by-user/{empty_user.id}")
    assert empty_profile.status_code == 404


def test_shortlink_admin_aliases_analytics_and_public_resolve(
    client, db_session, admin, admin_headers
):
    created = client.post(
        "/api/admin/short-links",
        headers=admin_headers,
        json={
            "target_url": "https://bdsdanang.site/abc",
            "slug": "uu-dai",
            "title": "Ưu đãi",
        },
    )
    assert created.status_code == 200, created.text
    link = created.json()["data"]
    assert link["slug"] == "uu-dai"
    assert link["utm_medium"] == "short_link"
    assert link["utm_campaign"] == "uu-dai"
    assert link["short_url"].endswith("/s/uu-dai")
    assert link["click_count"] == 0

    duplicate = client.post(
        "/api/admin/short-links",
        headers=admin_headers,
        json={"target_url": "https://bdsdanang.site/xyz", "slug": "uu-dai"},
    )
    assert duplicate.status_code == 200
    link2 = duplicate.json()["data"]
    assert link2["slug"] == "uu-dai-2"

    blocked = client.post(
        "/api/admin/short-links",
        headers=admin_headers,
        json={"target_url": "https://evil.example.net/x", "slug": "xau"},
    )
    assert blocked.status_code == 400
    missing_target = client.post(
        "/api/admin/short-links",
        headers=admin_headers,
        json={"slug": "thieu"},
    )
    assert missing_target.status_code == 400

    patched = client.patch(
        f"/api/admin/short-links/{link['id']}",
        headers=admin_headers,
        json={"title": "Ưu đãi mới", "slug": "uu-dai-moi"},
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["slug"] == "uu-dai-moi"
    assert patched.json()["data"]["title"] == "Ưu đãi mới"

    client.get(
        "/s/uu-dai-2",
        headers={
            "user-agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/120.0",
            "referer": "https://facebook.com/post/1",
        },
        follow_redirects=False,
    )
    client.get(
        "/s/uu-dai-2",
        headers={
            "user-agent": "Mozilla/5.0 (Linux; Android 13) Zalo/9.0 Mobile",
            "referer": "https://facebook.com/post/2",
        },
        follow_redirects=False,
    )

    analytics = client.get(
        f"/api/admin/short-links/{link2['id']}/analytics", headers=admin_headers
    )
    assert analytics.status_code == 200
    stats = analytics.json()["data"]
    assert stats["total_clicks"] == 2
    assert stats["unique_devices"] == 2
    assert stats["by_device"]["desktop"] == 1
    assert stats["by_device"]["mobile"] == 1
    assert stats["by_referer"]["facebook.com"] == 2
    assert len(stats["recent_clicks"]) == 2

    listed = client.get("/api/admin/short-links", headers=admin_headers)
    assert listed.status_code == 200
    assert {item["id"] for item in listed.json()["data"]} == {link["id"], link2["id"]}

    independent = make_user(
        db_session,
        email="sl-compat@example.com",
        role="independent",
        company_id=None,
    )
    ind_headers = auth_headers(independent)
    assert client.get("/api/admin/short-links", headers=ind_headers).json()["data"] == []
    forbidden = client.patch(
        f"/api/admin/short-links/{link['id']}",
        headers=ind_headers,
        json={"title": "Hack"},
    )
    assert forbidden.status_code == 403

    deleted = client.delete(
        f"/api/admin/short-links/{link2['id']}", headers=admin_headers
    )
    assert deleted.status_code == 200
    assert db_session.query(ShortLinkClick).filter_by(short_link_id=link2["id"]).count() == 0
    assert db_session.query(ShortLink).filter_by(id=link2["id"]).first() is None

    prop = _make_property(
        db_session,
        id="prop-resolve",
        slug="mau-dat-nen",
        title="Đất nền mẫu",
        location="Nam Hòa Xuân",
        property_type="Đất nền",
        area_m2=100,
        created_by_user_id=admin.id,
        owner_user_id=admin.id,
    )
    resolved = client.get(
        f"/api/public/short-links/resolve?entityType=property&entityId={prop.id}"
    )
    assert resolved.status_code == 200, resolved.text
    resolved_data = resolved.json()["data"]
    assert resolved_data["slug"] == "hoaxuan100"
    assert resolved_data["target_url"].endswith("/mau-dat-nen")
    assert resolved_data["utm_source"] == "share"
    assert resolved_data["utm_medium"] == "short_link"
    assert resolved_data["utm_campaign"] == "hoaxuan100"
    again = client.get(
        f"/api/public/short-links/resolve?entityType=property&entityId={prop.id}"
    )
    assert again.json()["data"]["id"] == resolved_data["id"]

    sold = _make_property(
        db_session,
        id="prop-sold",
        slug="tin-da-ban",
        title="Tin đã bán",
        status="sold",
    )
    sold_resolve = client.get(
        f"/api/public/short-links/resolve?entityType=property&entityId={sold.id}"
    )
    assert sold_resolve.status_code == 404
    assert sold_resolve.json()["message"] == "Không tìm thấy bất động sản."

    _make_article(db_session, "bai-viet-moi-chia-se")
    _make_article(db_session, "bai-nhap", status="draft")
    blog_resolved = client.get(
        "/api/public/short-links/resolve?entityType=blog_post&entityId=bai-viet-moi-chia-se"
    )
    assert blog_resolved.status_code == 200
    blog_data = blog_resolved.json()["data"]
    assert blog_data["target_url"].endswith("/tin-tuc/bai-viet-moi-chia-se")
    assert blog_data["slug"] == "bai-viet-moi-chia-se"[:20]
    draft_resolved = client.get(
        "/api/public/short-links/resolve?entityType=blog_post&entityId=bai-nhap"
    )
    assert draft_resolved.status_code == 404
    assert draft_resolved.json()["message"] == "Không tìm thấy bài viết."

    assert client.get("/api/public/short-links/resolve").status_code == 400
    unsupported = client.get(
        "/api/public/short-links/resolve?entityType=other&entityId=1"
    )
    assert unsupported.status_code == 400
    assert unsupported.json()["message"] == "entityType không hỗ trợ."


def test_dashboard_navigation_counts_and_license(client, db_session, admin, admin_headers, monkeypatch):
    monkeypatch.setattr("app.services.ai._env_value", lambda name: "")
    own_prop = _make_property(
        db_session,
        id="prop-dash-1",
        slug="tin-dash-1",
        title="Tin dashboard 1",
        created_by_user_id=admin.id,
        owner_user_id=admin.id,
    )
    _make_property(
        db_session,
        id="prop-dash-pending",
        slug="tin-dash-cho-duyet",
        title="Tin chờ duyệt",
        status="pending",
        created_by_user_id=admin.id,
        owner_user_id=admin.id,
    )
    db_session.add(
        CrmCustomer(
            id="crm-dash-1",
            site_key="bds",
            name="Khách Dashboard",
            owner_user_id=admin.id,
            created_by_user_id=admin.id,
        )
    )
    db_session.add(
        Lead(
            id="lead-dash-1",
            site_key="bds",
            name="Lead Dashboard",
            status="new",
            assigned_sale_id=admin.id,
            assigned_member_ids=[],
        )
    )
    db_session.add(
        Notification(
            id="notif-dash-1",
            user_id=admin.id,
            type="system",
            title="Thông báo thử",
        )
    )
    _make_article(db_session, "bai-dashboard")
    _make_article(db_session, "bai-nhap-dashboard", status="draft")
    db_session.commit()

    dash = client.get("/api/dashboard", headers=admin_headers)
    assert dash.status_code == 200, dash.text
    data = dash.json()["data"]
    assert data["version"] == "h052_executive_command"
    assert data["generatedAt"].endswith("Z")
    assert data["hero"]["aiStatus"] == "Offline"
    assert isinstance(data["hero"]["aiStatusLabel"], str)
    assert isinstance(data["snapshot"], list)
    metrics = {item["id"]: item for item in data["snapshot"]}
    assert metrics["properties"]["valueNumeric"] == 1
    assert metrics["crm"]["valueNumeric"] == 1
    assert metrics["investorLeads"]["valueNumeric"] == 1
    assert metrics["pendingModeration"]["valueNumeric"] == 1
    assert metrics["posts"]["valueNumeric"] == 1
    assert data["kpis"] == []
    assert data["quickActions"]
    assert "summary" in data and data["summary"]
    assert data["attention"]

    counts = client.get("/api/navigation-counts", headers=admin_headers)
    assert counts.status_code == 200
    nav = counts.json()["data"]
    assert nav["properties"] == 2
    assert nav["crm"] == 1
    assert nav["investorLeads"] == 1
    assert nav["notifications"] == 1
    assert nav["posts"] == 2
    assert nav["pendingInbox"] == 0

    license_info = client.get("/api/license/my-license", headers=admin_headers)
    assert license_info.status_code == 200
    lic = license_info.json()["data"]
    assert lic == {
        "hasKey": False,
        "plan": "platform_root",
        "features": ["*"],
        "expiresAt": None,
    }
    my_key = client.get("/api/license/my-key", headers=admin_headers)
    assert my_key.json()["data"]["plan"] == "platform_root"

    independent = make_user(
        db_session,
        email="dash-independent@example.com",
        role="independent",
        company_id=None,
    )
    ind_headers = auth_headers(independent)
    ind_counts = client.get("/api/navigation-counts", headers=ind_headers).json()["data"]
    assert ind_counts["properties"] == 0
    assert ind_counts["crm"] == 0
    assert ind_counts["investorLeads"] == 0
    assert ind_counts["posts"] == 0
    ind_dash = client.get("/api/dashboard", headers=ind_headers)
    assert ind_dash.status_code == 200
    ind_metrics = {item["id"]: item for item in ind_dash.json()["data"]["snapshot"]}
    assert "pendingModeration" not in ind_metrics
    assert "posts" not in ind_metrics
    assert ind_dash.json()["data"]["quickActions"] == [
        {"label": "Tin đăng", "href": "/my/properties"},
    ]

    ind_license = client.get("/api/license/my-license", headers=ind_headers)
    assert ind_license.json()["data"] == {
        "hasKey": False,
        "plan": "none",
        "features": [],
        "expiresAt": None,
    }
    now = utcnow()
    db_session.add(
        Entitlement(
            id="ent-dash-1",
            subject_type="user",
            subject_id=independent.id,
            plan="pro",
            features=["tool.exe", "crm"],
            starts_at=now - timedelta(days=1),
            expires_at=now + timedelta(days=30),
            source="test",
        )
    )
    db_session.commit()
    upgraded = client.get("/api/license/my-license", headers=ind_headers).json()["data"]
    assert upgraded["plan"] == "pro"
    assert upgraded["features"] == ["tool.exe", "crm"]
    assert upgraded["expiresAt"] is not None
    assert upgraded["hasKey"] is False

    request_pem = client.post("/api/license/request-pem", headers=ind_headers)
    assert request_pem.status_code == 501
    pending = make_user(
        db_session,
        email="pending-license@example.com",
        role="independent",
        company_id=None,
    )
    db_session.add(
        TeamMember(
            team_id="team-pending-license",
            user_id=pending.id,
            status="pending",
            joined_at=now,
        )
    )
    db_session.commit()
    pending_resp = client.post("/api/license/request-pem", headers=auth_headers(pending))
    assert pending_resp.status_code == 403
    assert pending_resp.json()["code"] == "PENDING_MEMBER"
    upgrade_denied = client.post(
        "/api/license/upgrade-plan",
        headers=ind_headers,
        json={"plan": "pro", "periodDays": 30},
    )
    assert upgrade_denied.status_code == 403
    upgrade_stub = client.post(
        "/api/license/upgrade-plan",
        headers=admin_headers,
        json={"plan": "pro", "periodDays": 30},
    )
    assert upgrade_stub.status_code == 501
    assert own_prop.id
