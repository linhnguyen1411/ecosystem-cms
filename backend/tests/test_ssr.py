from app.models import Article, ArticleCategory, ArticleFaq, Property, utcnow


def _make_property(db_session, **overrides):
    now = utcnow()
    data = {
        "id": "prop-ssr-1",
        "site_key": "bds",
        "title": "Nhà phố Hòa Xuân",
        "slug": "nha-pho-hoa-xuan",
        "property_type": "Nhà phố",
        "transaction_type": "Bán",
        "location": "Đà Nẵng",
        "price": 5,
        "area_m2": 100,
        "status": "available",
        "meta": {},
        "selling_points": [],
        "slug_history": [],
        "created_at": now,
        "updated_at": now,
    }
    data.update(overrides)
    prop = Property(**data)
    db_session.add(prop)
    db_session.commit()
    return prop


def _make_article(db_session, category, **overrides):
    now = utcnow()
    data = {
        "id": "art-ssr-1",
        "site_key": "bds",
        "title": "Kinh nghiệm mua đất nền Nam Hòa Xuân",
        "slug": "kinh-nghiem-mua-dat-nen",
        "excerpt": "Tóm tắt kinh nghiệm mua đất nền.",
        "content": "## Tổng quan\n\nNội dung",
        "content_markdown": "## Tổng quan\n\nNội dung",
        "content_html": "<h2>Tổng quan</h2><p>Nội dung bài viết</p><h2>Pháp lý</h2><p>Pháp lý rõ ràng</p>",
        "meta_title": "Kinh nghiệm mua đất nền Nam Hòa Xuân | House & Life",
        "meta_description": "Hướng dẫn mua đất nền Nam Hòa Xuân cho nhà đầu tư Đà Nẵng.",
        "status": "published",
        "is_indexable": True,
        "published_at": now,
        "created_at": now,
        "updated_at": now,
        "category_id": category.id,
        "cover_image": "https://cdn.example.com/cover.jpg",
    }
    data.update(overrides)
    article = Article(**data)
    db_session.add(article)
    db_session.commit()
    return article


def _category(db_session, slug="tin-thi-truong", name="Tin thị trường", hub_path="/tin-tuc/chuyen-muc/tin-thi-truong"):
    now = utcnow()
    cat = ArticleCategory(
        id=f"cat-{slug}",
        name=name,
        slug=slug,
        hub_path=hub_path,
        sort_order=0,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    db_session.add(cat)
    db_session.commit()
    return cat


def test_ssr_home_contact_private_and_static_pages(client, db_session):
    _make_property(
        db_session,
        rich_description="Nhà phố trung tâm Nam Hòa Xuân, sổ hồng riêng.",
        selling_points=["Gần cầu Hòa Xuân", "Đường 10m5"],
        location="Nam Hòa Xuân, Đà Nẵng",
        legal_status="Sổ hồng",
        price=5.5,
        area_m2=100,
    )
    home = client.get("/")
    assert home.status_code == 200
    assert home.headers["content-type"].startswith("text/html")
    html = home.text
    assert '<title data-seo-ssr="1">House &amp; Life | BĐS Đà Nẵng' in html
    assert 'name="robots" content="index, follow, max-image-preview:large"' in html
    assert 'rel="canonical" href="https://bdsdanang.site/"' in html
    assert 'property="og:type" content="website"' in html
    assert 'property="og:image" content="https://bdsdanang.site/logo_hl.png"' in html
    assert "application/ld+json" in html
    assert '"@type": "RealEstateAgent"' in html
    assert '"@type": "FAQPage"' in html
    assert "/hero-da-nang-1600.avif" in html
    assert 'id="ssr-seo" data-ssr="1"' in html
    assert 'href="/nha-pho-hoa-xuan"' in html
    assert '<div id="root"><div id="ssr-seo"' in html

    contact = client.get("/lien-he")
    assert contact.status_code == 200
    contact_html = contact.text
    assert "Hằng Lê BĐS Đà Nẵng" in contact_html
    assert 'rel="canonical" href="https://bdsdanang.site/lien-he"' in contact_html
    assert 'content="index, follow, max-image-preview:large"' in contact_html
    assert "0947 92 43 43" in contact_html
    assert "tel:+84947924343" in contact_html
    assert '"@type": "LocalBusiness"' in contact_html
    assert "hanglethi0211@gmail.com" in contact_html
    assert "linhnguyendn2305@gmail.com" not in contact_html

    tools = client.get("/tien-ich/tinh-lai-vay")
    assert tools.status_code == 200
    assert '"@type": "WebApplication"' in tools.text
    assert 'rel="canonical" href="https://bdsdanang.site/tien-ich/tinh-lai-vay"' in tools.text

    private = client.get("/admin/crm")
    assert private.status_code == 200
    assert "<title>Quản trị | House &amp; Life</title>" in private.text
    assert 'content="noindex, nofollow"' in private.text
    assert "og:title" not in private.text

    login = client.get("/dang-nhap")
    assert login.status_code == 200
    assert "<title>Đăng nhập | House &amp; Life</title>" in login.text
    assert 'content="noindex, nofollow"' in login.text


def test_ssr_property_article_and_not_found(client, db_session):
    _make_property(
        db_session,
        id="prop-ssr-main",
        slug="nha-pho-hoa-xuan",
        title="Nhà phố Hòa Xuân view sông",
        location="Nam Hòa Xuân, Đà Nẵng",
        property_type="Nhà phố",
        legal_status="Sổ hồng riêng",
        selling_points=["View sông", "Gần công viên"],
        price=5.5,
        area_m2=112.5,
        rich_description="Mô tả chi tiết căn nhà phố.",
    )
    _make_property(db_session, id="prop-ssr-sold", slug="tin-da-ban", status="sold", title="Tin đã bán")
    _make_property(db_session, id="prop-ssr-hidden", slug="tin-an-ssr", status="hidden", title="Tin ẩn")
    _make_property(db_session, id="prop-ssr-dup", slug="tin-trung", status="available", title="Tin trùng")

    page = client.get("/nha-pho-hoa-xuan")
    assert page.status_code == 200
    html = page.text
    assert 'rel="canonical" href="https://bdsdanang.site/nha-pho-hoa-xuan"' in html
    assert 'name="robots" content="index, follow, max-image-preview:large"' in html
    assert "Giá:</strong> 5.5 tỷ" in html
    assert "Vị trí:</strong> Nam Hòa Xuân, Đà Nẵng" in html
    assert "Diện tích:</strong> 112.5 m²" in html
    assert "Pháp lý:</strong> Sổ hồng riêng" in html
    assert "View sông" in html
    assert "Mô tả chi tiết căn nhà phố." in html
    assert '"@type": "Product"' in html
    assert '"@type": "Residence"' in html
    assert '"price": 5500000000' in html
    assert '"@type": "BreadcrumbList"' in html

    sold = client.get("/tin-da-ban")
    assert sold.status_code == 200
    assert 'name="robots" content="noindex, follow"' in sold.text

    hidden = client.get("/tin-an-ssr")
    assert hidden.status_code == 404
    assert 'name="robots" content="noindex, nofollow"' in hidden.text
    assert 'rel="canonical" href="https://bdsdanang.site/tin-an-ssr"' in hidden.text
    assert "Không tìm thấy trang" in hidden.text

    # Duplicate without redirect_approved stays noindex with canonical to primary.
    dup_prop = db_session.query(Property).filter(Property.id == "prop-ssr-dup").first()
    dup_prop.meta = {"dedupe": {"status": "duplicate", "canonical_property_id": "prop-ssr-main"}}
    db_session.commit()
    dup = client.get("/tin-trung")
    assert dup.status_code == 200
    assert 'name="robots" content="noindex, follow"' in dup.text
    assert 'rel="canonical" href="https://bdsdanang.site/nha-pho-hoa-xuan"' in dup.text

    # With redirect_approved the duplicate 301s to the canonical listing.
    dup_prop = db_session.query(Property).filter(Property.id == "prop-ssr-dup").first()
    dup_prop.meta = {
        "dedupe": {
            "status": "duplicate",
            "canonical_property_id": "prop-ssr-main",
            "redirect_approved": True,
        }
    }
    db_session.commit()
    moved = client.get("/tin-trung", follow_redirects=False)
    assert moved.status_code == 301
    assert moved.headers["location"] == "/nha-pho-hoa-xuan"

    home_redirect = client.get("/?property=prop-ssr-main", follow_redirects=False)
    assert home_redirect.status_code == 301
    assert home_redirect.headers["location"] == "/nha-pho-hoa-xuan"
    hidden_redirect = client.get("/?property=prop-ssr-hidden", follow_redirects=False)
    assert hidden_redirect.status_code == 200

    # XSS in title is escaped in head and body.
    _make_property(
        db_session,
        id="prop-ssr-xss",
        slug="nha-pho-xss",
        title="<script>alert(1)</script> Nhà phố Hòa Xuân Đà Nẵng",
        location="Đà Nẵng",
    )
    xss = client.get("/nha-pho-xss")
    assert xss.status_code == 200
    assert "<script>alert(1)</script>" not in xss.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in xss.text

    category = _category(db_session)
    article = _make_article(db_session, category)
    now = utcnow()
    db_session.add(
        ArticleFaq(
            id="faq-ssr-1",
            article_id=article.id,
            question="Có nên mua đất nền?",
            answer="Có nếu pháp lý rõ ràng.",
            sort_order=0,
        )
    )
    db_session.commit()
    post = client.get(f"/tin-tuc/{article.slug}")
    assert post.status_code == 200
    post_html = post.text
    assert 'rel="canonical" href="https://bdsdanang.site/tin-tuc/kinh-nghiem-mua-dat-nen"' in post_html
    assert 'property="og:type" content="article"' in post_html
    assert 'property="article:published_time"' in post_html
    assert '"@type": "Article"' in post_html
    assert '"headline": "Kinh nghiệm mua đất nền Nam Hòa Xuân"' in post_html
    assert '"@type": "FAQPage"' in post_html
    assert "Có nên mua đất nền?" in post_html
    assert '<a href="#muc-1">Tổng quan</a>' in post_html

    draft = _make_article(db_session, category, id="art-ssr-draft", slug="bai-nhap", status="draft")
    assert client.get(f"/tin-tuc/{draft.slug}").status_code == 404
    noindex_article = _make_article(
        db_session, category, id="art-ssr-noidx", slug="bai-an", is_indexable=False
    )
    assert client.get(f"/tin-tuc/{noindex_article.slug}").status_code == 404


def test_ssr_pillar_inventory_gate_sitemap_and_road_cluster(client, db_session):
    gate = client.get("/nam-hoa-xuan/dat-nen")
    assert gate.status_code == 200
    assert 'name="robots" content="noindex, follow"' in gate.text
    pages_xml = client.get("/sitemap-pages.xml").text
    assert "https://bdsdanang.site/nam-hoa-xuan/dat-nen</loc>" not in pages_xml
    assert "https://bdsdanang.site/lien-he</loc>" in pages_xml

    for index in range(3):
        _make_property(
            db_session,
            id=f"prop-land-{index}",
            slug=f"dat-nen-hoa-xuan-{index}",
            title=f"Đất nền Hòa Xuân lô {index + 1}",
            property_type="Đất nền",
            transaction_type="Bán",
            location="Nam Hòa Xuân, Đà Nẵng",
            street="Kiều Phụng",
            price=3.2 + index,
            area_m2=100,
        )

    open_gate = client.get("/nam-hoa-xuan/dat-nen")
    assert open_gate.status_code == 200
    assert 'name="robots" content="index, follow, max-image-preview:large"' in open_gate.text
    pages_xml = client.get("/sitemap-pages.xml").text
    assert "https://bdsdanang.site/nam-hoa-xuan/dat-nen</loc>" in pages_xml
    assert "https://bdsdanang.site/nam-hoa-xuan/duong/kieu-phung</loc>" in pages_xml

    road = client.get("/nam-hoa-xuan/duong/kieu-phung")
    assert road.status_code == 200
    assert 'name="robots" content="index, follow, max-image-preview:large"' in road.text
    assert "Nhà đất đường Kiều Phụng, Nam Hòa Xuân" in road.text
    assert "3 tin còn hàng" in road.text
    assert '"@type": "FAQPage"' in road.text
    assert 'rel="canonical" href="https://bdsdanang.site/nam-hoa-xuan/duong/kieu-phung"' in road.text

    missing_road = client.get("/nam-hoa-xuan/duong/khong-ton-tai")
    assert missing_road.status_code == 404
    assert "noindex, nofollow" in missing_road.text

    # Unknown pillar-family path and unknown top-level slug are HTML 404s.
    unknown_family = client.get("/khu-vuc/da-nang/khong-co")
    assert unknown_family.status_code == 404
    assert 'name="robots" content="noindex, nofollow"' in unknown_family.text
    unknown_slug = client.get("/some-random-property-slug")
    assert unknown_slug.status_code == 404
    assert "noindex, nofollow" in unknown_slug.text


def test_ssr_filtered_listing_noindex_and_share_routes(client, db_session, admin):
    _make_property(
        db_session,
        id="prop-ssr-share",
        slug="nha-pho-share",
        title="Nhà phố chia sẻ",
        location="Hòa Xuân",
        price=4.2,
        area_m2=90,
        cover_image="https://cdn.example.com/hero.jpg",
        owner_user_id=admin.id,
        created_by_user_id=admin.id,
    )
    filtered = client.get("/bat-dong-san?q=nha")
    assert filtered.status_code == 200
    assert 'name="robots" content="noindex, follow"' in filtered.text
    tracking = client.get("/bat-dong-san?utm_source=facebook")
    assert tracking.status_code == 200
    assert 'name="robots" content="index, follow, max-image-preview:large"' in tracking.text

    share = client.get("/api/public/properties/nha-pho-share/share-card")
    assert share.status_code == 200
    data = share.json()["data"]
    assert data["id"] == "prop-ssr-share"
    assert data["priceDisplay"] == "4.2 tỷ"
    assert data["areaDisplay"] == "90 m²"
    assert data["heroImage"] == "https://cdn.example.com/hero.jpg"
    assert data["shareUrl"] == "https://bdsdanang.site/p/nha-pho-share"
    assert data["hotline"]
    assert data["zaloUrl"].startswith("https://zalo.me/")
    missing_share = client.get("/api/public/properties/khong-co/share-card")
    assert missing_share.status_code == 404
    assert missing_share.json()["status"] == "error"

    mini = client.get("/p/nha-pho-share")
    assert mini.status_code == 200
    assert 'rel="canonical" href="https://bdsdanang.site/nha-pho-share"' in mini.text
    assert 'name="robots" content="noindex, follow"' in mini.text
    assert "Nhà phố chia sẻ" in mini.text
    missing_mini = client.get("/p/khong-co", follow_redirects=False)
    assert missing_mini.status_code == 302
    assert missing_mini.headers["location"] == "/"

    # Unknown API paths stay JSON 404.
    api_404 = client.get("/api/does-not-exist")
    assert api_404.status_code == 404
    assert api_404.json()["status"] == "error"
