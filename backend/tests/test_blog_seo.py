from app.models import Property, Redirect, utcnow


def _category(client, headers, name="Tin thị trường", slug="tin-thi-truong"):
    response = client.post("/api/blog/categories", headers=headers, json={"name": name, "slug": slug})
    assert response.status_code == 200
    return response.json()["data"]


def _post_payload(category_id, author_id, **overrides):
    payload = {
        "title": "Kinh nghiệm mua đất nền Nam Hòa Xuân 2026",
        "slug": "kinh-nghiem-mua-dat-nen-nam-hoa-xuan",
        "excerpt": "Hướng dẫn chọn đất nền Nam Hòa Xuân cho nhà đầu tư.",
        "contentMarkdown": "## Tổng quan\n\nNội dung bài viết thử nghiệm.\n\n## Pháp lý\n\n[Liên hệ](/lien-he)\n\n## Kết luận\n\n[Danh mục](/du-an)",
        "metaTitle": "Kinh nghiệm mua đất nền Nam Hòa Xuân 2026 | House & Life",
        "metaDescription": "Hướng dẫn chi tiết chọn đất nền Nam Hòa Xuân: vị trí, pháp lý, giá bán và kinh nghiệm thực tế cho nhà đầu tư Đà Nẵng.",
        "categoryId": category_id,
        "authorId": author_id,
        "status": "draft",
    }
    payload.update(overrides)
    return payload


def test_blog_admin_requires_permission(client, admin, admin_headers, db_session):
    from tests.conftest import auth_headers, make_user

    member = make_user(db_session, email="member@example.com", role="member")
    response = client.get("/api/blog/posts", headers=auth_headers(member))
    assert response.status_code == 403
    assert client.get("/api/blog/posts").status_code == 401


def test_blog_crud_revision_publish_and_public(client, admin, admin_headers, db_session):
    category = _category(client, admin_headers)
    assert category["id"] == "cat-tin-thi-truong"
    assert category["postCount"] == 0

    duplicate_cat = client.post(
        "/api/blog/categories", headers=admin_headers, json={"name": "Trùng", "slug": "tin-thi-truong"}
    )
    assert duplicate_cat.status_code == 409

    tag_response = client.post("/api/blog/tags", headers=admin_headers, json={"name": "Đất nền"})
    assert tag_response.status_code == 200
    tag = tag_response.json()["data"]
    assert tag["id"] == "tag-dat-nen"

    payload = _post_payload(category["id"], admin.id, tagIds=[tag["id"]])
    payload["faqs"] = [{"question": "Có nên mua?", "answer": "Có, nếu pháp lý rõ ràng."}]
    payload["internalLinks"] = [{"label": "Liên hệ", "href": "/lien-he"}]
    created = client.post("/api/blog/posts", headers=admin_headers, json=payload)
    assert created.status_code == 200
    post = created.json()["data"]
    assert post["id"] == "blog-kinh-nghiem-mua-dat-nen-nam-hoa-xuan"
    assert post["status"] == "draft"
    assert post["publishedAt"] is None
    assert post["seoScore"] is not None
    assert post["tags"][0]["slug"] == "dat-nen"
    assert post["faqs"][0]["question"] == "Có nên mua?"
    assert post["internalLinks"][0]["href"] == "/lien-he"
    assert post["author"]["id"] == admin.id
    assert post["category"]["slug"] == "tin-thi-truong"

    conflict = client.post("/api/blog/posts", headers=admin_headers, json=payload)
    assert conflict.status_code == 409
    assert "Slug hoặc ID bài viết đã tồn tại" in conflict.json()["message"]

    updated = client.put(
        f"/api/blog/posts/{post['id']}",
        headers=admin_headers,
        json={"title": "Kinh nghiệm mua đất nền Nam Hòa Xuân 2026 (cập nhật)", "status": "review"},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["status"] == "review"
    assert updated.json()["data"]["title"].endswith("(cập nhật)")

    revisions = client.get(f"/api/blog/posts/{post['id']}/revisions", headers=admin_headers).json()["data"]
    assert len(revisions) >= 1
    assert revisions[0]["note"] == "auto-save"

    audits = client.get(f"/api/blog/posts/{post['id']}/seo-audits", headers=admin_headers).json()["data"]
    assert len(audits) >= 2
    assert "checks" in audits[0]["results"][0] or isinstance(audits[0]["results"], list)

    # Public list should hide drafts
    public_before = client.get("/api/public/blog/posts")
    assert public_before.status_code == 200
    assert public_before.json()["data"] == []

    published = client.post(f"/api/blog/posts/{post['id']}/publish", headers=admin_headers, json={})
    assert published.status_code == 200
    result = published.json()["data"]
    assert result["ok"] is True
    assert result["post"]["status"] == "published"
    assert result["post"]["publishedAt"] is not None

    public_posts = client.get("/api/public/blog/posts").json()["data"]
    assert len(public_posts) == 1
    assert "content" not in public_posts[0]
    assert "contentMarkdown" not in public_posts[0]
    assert "contentHtml" not in public_posts[0]

    detail = client.get(f"/api/public/blog/posts/{post['slug']}")
    assert detail.status_code == 200
    assert detail.json()["data"]["content"].startswith("## Tổng quan")

    cats = client.get("/api/public/blog/categories").json()["data"]
    assert cats[0]["slug"] == "tin-thi-truong"
    assert cats[0]["postCount"] == 1

    # Unindexable post must 404 publicly even when published
    hidden = client.post(
        "/api/blog/posts",
        headers=admin_headers,
        json=_post_payload(
            category["id"],
            admin.id,
            title="Bài ẩn khỏi tìm kiếm",
            slug="bai-an-khoi-tim-kiem",
            isIndexable=False,
            status="published",
        ),
    )
    assert hidden.status_code == 200
    assert client.get("/api/public/blog/posts/bai-an-khoi-tim-kiem").status_code == 404

    deleted = client.delete(f"/api/blog/posts/{hidden.json()['data']['id']}", headers=admin_headers)
    assert deleted.status_code == 200
    assert deleted.json() == {"status": "success"}


def test_publish_blocks_duplicate_and_force_overrides(client, admin, admin_headers):
    category = _category(client, admin_headers)
    first = client.post(
        "/api/blog/posts",
        headers=admin_headers,
        json=_post_payload(category["id"], admin.id, status="published"),
    )
    assert first.status_code == 200

    duplicate_payload = _post_payload(
        category["id"],
        admin.id,
        slug="bai-trung-lap",
        title="Kinh nghiệm mua đất nền Nam Hòa Xuân 2026",
    )
    second = client.post("/api/blog/posts", headers=admin_headers, json=duplicate_payload)
    assert second.status_code == 200
    second_id = second.json()["data"]["id"]

    blocked = client.post(f"/api/blog/posts/{second_id}/publish", headers=admin_headers, json={})
    assert blocked.status_code == 422
    body = blocked.json()
    assert body["status"] == "error"
    assert "Nội dung trùng" in body["message"]
    assert body["data"]["ok"] is False
    assert body["data"]["duplicate"]["passed"] is False

    forced = client.post(f"/api/blog/posts/{second_id}/publish", headers=admin_headers, json={"force": True})
    assert forced.status_code == 200
    assert forced.json()["data"]["post"]["status"] == "published"


def test_parse_markdown_preview_checks_and_import(client, admin, admin_headers):
    category = _category(client, admin_headers)
    markdown = """title: Kinh nghiệm mua đất nền Nam Hòa Xuân
slug: kinh-nghiem-mua-dat-nen
excerpt: Tóm tắt bài viết về đất nền Nam Hòa Xuân.
metaTitle: Kinh nghiệm mua đất nền Nam Hòa Xuân 2026 | House & Life
metaDescription: Hướng dẫn chọn đất nền Nam Hòa Xuân cho nhà đầu tư Đà Nẵng với pháp lý, vị trí và dòng tiền thực tế.
primaryKeyword: đất nền Nam Hòa Xuân
Tags:
* Đất nền
* Nam Đà Nẵng

# Mở đầu

Nội dung tóm tắt thử nghiệm cho bài viết đất nền.

## Vị trí

Phân tích vị trí.

## Pháp lý

Phân tích pháp lý.

## Kết luận

[Danh mục](/du-an) và [Liên hệ](/lien-he).
"""
    parsed = client.post("/api/blog/parse-markdown", headers=admin_headers, json={"markdown": markdown})
    assert parsed.status_code == 200
    data = parsed.json()["data"]
    assert data["title"] == "Kinh nghiệm mua đất nền Nam Hòa Xuân"
    assert data["slug"] == "kinh-nghiem-mua-dat-nen"
    assert data["tagNames"] == ["Đất nền", "Nam Đà Nẵng"]
    assert "tag-dat-nen" in data["tagIds"]
    assert data["audit"]["checks"]
    assert data["duplicate"]["passed"] is True
    assert data["cta"]["leadIntent"]
    assert isinstance(data["suggestedRelated"], list)

    missing = client.post("/api/blog/parse-markdown", headers=admin_headers, json={"markdown": ""})
    assert missing.status_code == 400
    assert missing.json()["message"] == "Thiếu markdown"

    preview = client.post(
        "/api/blog/ai/preview-checks",
        headers=admin_headers,
        json={
            "title": "Bài xem trước",
            "slug": "bai-xem-truoc",
            "excerpt": "Mô tả",
            "content": "## A\n\nNội dung\n\n## B\n\nNội dung\n\n## C\n\nNội dung",
            "metaTitle": "Meta title cho bài xem trước",
            "metaDescription": "Mô tả meta",
            "primaryKeyword": "đất nền",
            "faqs": [{"question": "Q1", "answer": "A1"}],
        },
    )
    assert preview.status_code == 200
    assert "audit" in preview.json()["data"]
    assert "duplicate" in preview.json()["data"]

    import_md = """---
title: Bài nhập tự động từ Markdown
slug: bai-nhap-tu-dong
excerpt: Mô tả bài nhập tự động.
metaTitle: Bài nhập tự động từ Markdown | House & Life
metaDescription: Mô tả meta cho bài nhập tự động với nội dung đủ dài để kiểm tra pipeline nhập markdown.
category: tin-thi-truong
tags: [thị trường, đà nẵng]
---
## Phần một

Nội dung phần một.

## Phần hai

Nội dung phần hai.

## FAQ

### Câu hỏi một?

Trả lời một.
"""
    imported = client.post(
        "/api/blog/posts/import-markdown",
        headers=admin_headers,
        json={"markdown": import_md, "authorId": admin.id},
    )
    assert imported.status_code == 200
    imported_post = imported.json()["data"]
    assert imported_post["slug"] == "bai-nhap-tu-dong"
    assert imported_post["categoryId"] == category["id"]
    assert imported_post["sourceType"] == "imported"
    assert imported_post["faqs"][0]["question"] == "Câu hỏi một?"
    assert imported_post["status"] == "draft"

    missing_author = client.post(
        "/api/blog/posts/import-markdown", headers=admin_headers, json={"markdown": import_md}
    )
    assert missing_author.status_code == 400
    assert missing_author.json()["message"] == "Thiếu markdown hoặc authorId"

    authors = client.get("/api/blog/authors", headers=admin_headers)
    assert authors.status_code == 200
    assert any(author["id"] == admin.id for author in authors.json()["data"])


def test_blog_upload_validation_and_tags_suggest(client, admin, admin_headers):
    category = _category(client, admin_headers)
    missing = client.post("/api/blog/upload-cover", headers=admin_headers, json={})
    assert missing.status_code == 400
    assert missing.json()["message"] == "Thiếu dữ liệu ảnh."

    bad = client.post(
        "/api/blog/upload-cover",
        headers=admin_headers,
        json={"image": "data:image/svg+xml;base64,PHN2Zz48L3N2Zz4="},
    )
    assert bad.status_code == 400

    client.post("/api/blog/posts", headers=admin_headers, json=_post_payload(category["id"], admin.id, status="published"))
    suggestions = client.post(
        "/api/blog/posts/suggest",
        headers=admin_headers,
        json={
            "title": "Kinh nghiệm mua đất nền Nam Hòa Xuân",
            "content": "Nội dung về đất nền Hòa Xuân và pháp lý sổ hồng.",
            "primaryKeyword": "đất nền Nam Hòa Xuân",
        },
    )
    assert suggestions.status_code == 200
    data = suggestions.json()["data"]
    assert data["categories"]
    assert data["tags"]
    assert any(link["href"].startswith("/tin-tuc/") for link in data["internalLinks"])

    audit = client.post(f"/api/blog/posts/blog-kinh-nghiem-mua-dat-nen-nam-hoa-xuan/audit", headers=admin_headers)
    assert audit.status_code == 200
    dup = client.post(
        f"/api/blog/posts/blog-kinh-nghiem-mua-dat-nen-nam-hoa-xuan/duplicate-check", headers=admin_headers
    )
    assert dup.status_code == 200
    assert dup.json()["data"]["passed"] is True

    updated_cat = client.put(
        f"/api/blog/categories/{category['id']}",
        headers=admin_headers,
        json={"name": "Tin thị trường mới", "isActive": True},
    )
    assert updated_cat.status_code == 200
    assert updated_cat.json()["data"]["name"] == "Tin thị trường mới"

    ai_missing_keyword = client.post("/api/blog/ai/generate", headers=admin_headers, json={})
    assert ai_missing_keyword.status_code == 400


def _make_property(db_session, **overrides):
    now = utcnow()
    data = {
        "id": "prop-seo-1",
        "site_key": "bds",
        "title": "Nhà phố Hòa Xuân",
        "slug": "nha-pho-hoa-xuan",
        "property_type": "Nhà phố",
        "transaction_type": "Bán",
        "location": "Đà Nẵng",
        "price": 5,
        "area_m2": 100,
        "status": "available",
        "slug_history": ["nha-pho-hoa-xuan-cu"],
        "created_at": now,
        "updated_at": now,
    }
    data.update(overrides)
    prop = Property(**data)
    db_session.add(prop)
    db_session.commit()
    return prop


def test_seo_robots_sitemaps_and_redirects(client, admin, admin_headers, db_session):
    _make_property(db_session)
    _make_property(
        db_session,
        id="prop-seo-hidden",
        slug="tin-an",
        title="Tin ẩn",
        status="hidden",
    )
    category = _category(client, admin_headers)
    client.post(
        "/api/blog/posts",
        headers=admin_headers,
        json=_post_payload(
            category["id"],
            admin.id,
            slug="bai-sitemap",
            title="Bài sitemap",
            metaTitle="Bài sitemap | House & Life",
            metaDescription="Mô tả bài sitemap đủ dài cho kiểm thử.",
            status="published",
        ),
    )
    client.post(
        "/api/blog/posts",
        headers=admin_headers,
        json=_post_payload(
            category["id"],
            admin.id,
            slug="bai-khong-index",
            title="Bài không index",
            metaTitle="Bài không index | House & Life",
            metaDescription="Mô tả bài không index đủ dài cho kiểm thử.",
            status="published",
            isIndexable=False,
        ),
    )

    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert "User-agent: *" in robots.text
    assert "Disallow: /api/" in robots.text
    assert "Sitemap: https://bdsdanang.site/sitemap.xml" in robots.text

    index = client.get("/sitemap.xml")
    assert index.status_code == 200
    assert index.headers["content-type"].startswith("text/xml")
    assert "public, max-age=86400" in index.headers["cache-control"]
    assert "sitemap-posts.xml" in index.text

    pages = client.get("/sitemap-pages.xml")
    assert pages.status_code == 200
    assert "<urlset" in pages.text
    assert "<loc>https://bdsdanang.site</loc>" in pages.text
    assert "https://bdsdanang.site/lien-he" in pages.text
    assert "https://bdsdanang.site/dat-nen</loc>" not in pages.text

    properties_xml = client.get("/sitemap-properties.xml")
    assert properties_xml.status_code == 200
    assert "https://bdsdanang.site/nha-pho-hoa-xuan" in properties_xml.text
    assert "tin-an" not in properties_xml.text

    projects_xml = client.get("/sitemap-projects.xml")
    assert projects_xml.status_code == 200
    assert "https://bdsdanang.site/du-an/sun-symphony" in projects_xml.text

    posts_xml = client.get("/sitemap-posts.xml")
    assert posts_xml.status_code == 200
    assert "https://bdsdanang.site/tin-tuc</loc>" in posts_xml.text
    assert "https://bdsdanang.site/tin-tuc/bai-sitemap" in posts_xml.text
    assert "bai-khong-index" not in posts_xml.text

    no_follow = client.get("/dat-nen", follow_redirects=False)
    assert no_follow.status_code == 301
    assert no_follow.headers["location"] == "/nam-hoa-xuan/dat-nen"

    legacy_prop = client.get("/bds-da-nang/nha-pho-hoa-xuan-cu", follow_redirects=False)
    assert legacy_prop.status_code == 301
    assert legacy_prop.headers["location"] == "/nha-pho-hoa-xuan-cu"

    listings = client.get("/listings?property=prop-seo-1", follow_redirects=False)
    assert listings.status_code == 301
    assert listings.headers["location"] == "/nha-pho-hoa-xuan"

    db_session.add(
        Redirect(
            id="redirect-1",
            from_path="/old-url",
            to_path="/lien-he",
            status_code=301,
            created_at=utcnow(),
        )
    )
    db_session.commit()
    db_redirect = client.get("/old-url", follow_redirects=False)
    assert db_redirect.status_code == 301
    assert db_redirect.headers["location"] == "/lien-he"

    slug_history = client.get("/nha-pho-hoa-xuan-cu", follow_redirects=False)
    assert slug_history.status_code == 301
    assert slug_history.headers["location"] == "/nha-pho-hoa-xuan"
