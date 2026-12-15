from decimal import Decimal

from scripts.import_legacy import (
    build_property_slug_plan,
    deterministic_id,
    extract_property_images,
    map_article_row,
    map_customer_row,
    map_lead_event_row,
    map_lead_row,
    map_lead_tag_row,
    map_property_histories,
    map_property_row,
    map_user_row,
    normalize_database_url,
    property_image_rows,
    upsert_rows,
)


def test_normalize_database_url_only_rewrites_sqlalchemy_driver():
    assert normalize_database_url("postgresql+psycopg://u:p@h/db") == "postgresql://u:p@h/db"
    assert normalize_database_url("postgresql://u:p@h/db") == "postgresql://u:p@h/db"
    assert normalize_database_url("") == ""


def test_property_slug_plan_preserves_explicit_and_avoids_reserved():
    rows = [
        {"id": "p1", "data": {"title": "Bán lô A", "created_at": "2026-01-01T00:00:00Z"}},
        {
            "id": "p2",
            "data": {"title": "Dự án mới", "slug": "du-an", "created_at": "2026-01-02T00:00:00Z"},
        },
        {
            "id": "p3",
            "data": {"title": "Bán lô A khác", "slug": "ban-lo-a", "created_at": "2026-01-03T00:00:00Z"},
        },
    ]
    plan = build_property_slug_plan(rows)
    assert plan["slugs"]["p3"] == "ban-lo-a"
    assert plan["slugs"]["p1"] == "ban-lo-a-2"
    assert plan["slugs"]["p2"] == "du-an-2"
    assert plan["duplicates"] == [{"id": "p2", "slug": "du-an"}]
    assert plan["redirects"] == []


def test_property_slug_plan_respects_taken_slugs_and_is_stable():
    rows = [{"id": "p1", "data": {"title": "Lô đẹp", "slug": "lo-dep"}}]
    first = build_property_slug_plan(rows, taken_slugs={"lo-dep"})
    assert first["slugs"]["p1"] == "lo-dep-2"
    second = build_property_slug_plan(rows, taken_slugs={"lo-dep"})
    assert second["slugs"] == first["slugs"]


def test_map_property_row_preserves_core_fields_and_images():
    row = {
        "id": "p-1",
        "collection": "properties",
        "company_id": "comp-1",
        "owner_user_id": "u-1",
        "listing_source": "broker",
        "version": 2,
        "created_at": "2026-05-01T00:00:00Z",
        "updated_at": "2026-05-02T00:00:00Z",
        "data": {
            "title": "Bán lô Đô Đốc Lân",
            "type": "đất",
            "transaction_type": "Bán",
            "location": "195 Đô Đốc Lân",
            "area": 100,
            "price": 5.85,
            "road_width": 10.5,
            "direction": "Tây",
            "legal_status": "Sổ hồng riêng",
            "sale_status": "hidden",
            "description": "Mô tả",
            "rich_description": "<p>Rich</p>",
            "internal_notes": "Nội bộ",
            "selling_points": ["Gần trường", "Đường 10m5"],
            "images": "https://cdn.example/cover.jpg",
            "gallery_images": ["https://cdn.example/1.jpg", "https://cdn.example/2.jpg"],
            "garage": True,
            "pool": False,
            "map_latitude": 16.03,
            "dedupe": {"status": "unique"},
            "ai_posts": {"seo": {"title": "SEO title", "meta_description": "SEO desc"}},
            "custom_extra": "giữ lại",
            "view_count": 42,
            "contact_count": 3,
            "is_featured": True,
            "assigned_member_ids": ["u-1", "u-2"],
            "created_at": "2026-05-01T00:00:00Z",
        },
    }
    prop = map_property_row(row, "ban-lo-do-doc-lan")
    assert prop["id"] == "p-1"
    assert prop["slug"] == "ban-lo-do-doc-lan"
    assert prop["status"] == "hidden"
    assert prop["property_type"] == "đất"
    assert prop["price"] == Decimal("5.85")
    assert prop["area_m2"] == Decimal("100")
    assert prop["road_width_m"] == Decimal("10.5")
    assert prop["images_count"] == 3
    assert prop["cover_image"] == "https://cdn.example/cover.jpg"
    assert prop["view_count"] == 42
    assert prop["contact_count"] == 3
    assert prop["is_featured"] is True
    assert prop["assigned_member_ids"] == ["u-1", "u-2"]
    assert prop["seo_title"] == "SEO title"
    assert prop["meta_description"] == "SEO desc"
    assert prop["legacy_id"] == "p-1"
    assert prop["company_id"] == "comp-1"
    assert prop["owner_user_id"] == "u-1"
    assert prop["version"] == 2
    assert prop["metadata"]["garage"] is True
    assert prop["metadata"]["map_latitude"] == 16.03
    assert prop["metadata"]["custom_extra"] == "giữ lại"
    assert "images" not in prop["metadata"]
    assert "gallery_images" not in prop["metadata"]
    assert "slug" not in prop["metadata"]

    _, urls = extract_property_images(row["data"])
    images = property_image_rows(prop, urls)
    assert [item["url"] for item in images] == [
        "https://cdn.example/cover.jpg",
        "https://cdn.example/1.jpg",
        "https://cdn.example/2.jpg",
    ]
    assert images[0]["is_cover"] is True
    assert images[1]["sort_order"] == 1
    assert images[2]["sort_order"] == 2

def test_map_property_images_dedupes_and_puts_cover_first():
    data = {
        "images": "https://cdn.example/cover.jpg",
        "gallery_images": [
            "https://cdn.example/1.jpg",
            "https://cdn.example/cover.jpg",
            {"url": "https://cdn.example/2.jpg"},
        ],
    }
    cover, urls = extract_property_images(data)
    assert cover == "https://cdn.example/cover.jpg"
    assert urls == [
        "https://cdn.example/cover.jpg",
        "https://cdn.example/1.jpg",
        "https://cdn.example/2.jpg",
    ]


def test_map_property_histories_and_status_normalization():
    row = {
        "id": "p-1",
        "data": {
            "created_at": "2026-05-01T00:00:00Z",
            "price_history": [
                {"price": 6.0, "changed_at": "2026-05-01T00:00:00Z", "note": "Đăng tin"},
                {"price": 5.85, "changedAt": "2026-05-05T00:00:00Z", "changed_by": "u-1"},
            ],
            "status_history": [
                {"from": "pending", "to": "available", "changed_at": "2026-05-01T01:00:00Z"},
                {"from_status": "available", "to_status": "hidden", "reason": "Chủ bán"},
            ],
        },
    }
    prop = map_property_row(row, "slug")
    prices, statuses = map_property_histories(row, prop)
    assert [item["price"] for item in prices] == [Decimal("6.0"), Decimal("5.85")]
    assert prices[1]["changed_by"] == "u-1"
    assert [item["to_status"] for item in statuses] == ["available", "hidden"]
    assert statuses[1]["from_status"] == "available"
    again_prices, again_statuses = map_property_histories(row, prop)
    assert [item["id"] for item in again_prices] == [item["id"] for item in prices]
    assert [item["id"] for item in again_statuses] == [item["id"] for item in statuses]


def test_map_customer_row_pending_supplement_and_budget_in_ty():
    row = {
        "id": "c-1",
        "collection": "customers",
        "company_id": "comp-1",
        "owner_user_id": "u-1",
        "version": 1,
        "data": {
            "name": "Bùi Minh Khánh",
            "phone": "0983666777",
            "email": "khanh@example.com",
            "source": "zalo",
            "budget": 3.8,
            "interested_area": "Liên Chiểu, Thanh Khê",
            "property_type": "nhà phố",
            "status": "warm",
            "notes": "Ghi chú",
            "ai_summary": "Tóm tắt",
            "lead_score": 85,
            "assigned_member_ids": ["u-member-a"],
            "created_at": "2026-05-20T08:00:00Z",
        },
    }
    customer = map_customer_row(row)
    assert customer["phone_normalized"] == "0983666777"
    assert customer["budget_max"] == Decimal("3.8")
    assert customer["preferred_areas"] == ["Liên Chiểu", "Thanh Khê"]
    assert customer["property_types"] == ["nhà phố"]
    assert customer["status"] == "warm"
    assert customer["lead_score"] == 85
    assert customer["assigned_member_ids"] == ["u-member-a"]
    assert customer["legacy_id"] == "c-1"

    no_phone = map_customer_row({"id": "c-2", "data": {"name": "Khách chờ bổ sung"}})
    assert no_phone["phone"] is None
    assert no_phone["phone_normalized"] is None
    assert no_phone["status"] == "pending_supplement"
    assert no_phone["lead_score"] == 50


def test_map_lead_row_preserves_legacy_fields_and_extras():
    row = {
        "id": "lead-1",
        "name": "Nguyễn Văn A",
        "phone": "+84 987 654 321",
        "email": "a@example.com",
        "city": "Đà Nẵng",
        "interest_type": "dat-nen",
        "budget_range": "over-10",
        "source": "website",
        "channel": "website",
        "utm_source": "google",
        "page_path": "/nam-hoa-xuan",
        "magnet_slug": "tai-lieu-dau-tu",
        "short_link_slug": "abc",
        "investor_score": 100,
        "status": "called",
        "access_token": "tok123",
        "assigned_member_ids": ["u-1"],
        "emails_sent": 2,
        "first_message": "Xin chào",
        "metadata": {"resolver": {"score": 1}},
        "priority": "high",
        "need_summary": "Cần đất nền",
        "property_types": ["Đất nền"],
        "budget_min": 10000000000,
        "budget_max": 20000000000,
        "call_count": 3,
        "last_called_at": "2026-05-10T03:00:00Z",
        "last_called_by": "u-1",
        "callback_at": "2026-05-11T03:00:00Z",
        "call_note": "Khách quan tâm",
        "converted_customer_id": "c-9",
        "converted_at": "2026-05-12T03:00:00Z",
        "converted_by": "u-1",
        "first_seen_at": "2026-05-01T03:00:00Z",
        "last_seen_at": "2026-05-12T03:00:00Z",
        "created_at": "2026-05-01T03:00:00Z",
        "updated_at": "2026-05-12T03:00:00Z",
    }
    lead = map_lead_row(row)
    assert lead["id"] == "lead-1"
    assert lead["phone"] == "+84 987 654 321"
    assert lead["note"] == "Cần đất nền"
    assert lead["call_note"] == "Khách quan tâm"
    assert lead["call_count"] == 3
    assert lead["investor_score"] == 100
    assert lead["assigned_member_ids"] == ["u-1"]
    assert lead["legacy_id"] == "lead-1"
    assert lead["metadata"]["resolver"] == {"score": 1}
    assert lead["metadata"]["legacy_extra"]["priority"] == "high"
    assert lead["metadata"]["legacy_extra"]["need_summary"] == "Cần đất nền"
    assert lead["created_at"].isoformat() == "2026-05-01T03:00:00"

    event, orphan = map_lead_event_row(
        {
            "id": "ev-1",
            "lead_id": "lead-1",
            "event_type": "generate_lead",
            "event_data": {"score": 100},
            "page_path": "/p/x",
            "created_at": "2026-05-01T03:00:00Z",
        },
        {"lead-1"},
    )
    assert event and event["event_data"] == {"score": 100}
    assert orphan is False
    orphan_event, is_orphan = map_lead_event_row(
        {"id": "ev-2", "lead_id": "missing", "event_type": "contact_submit"}, {"lead-1"}
    )
    assert orphan_event and orphan_event["lead_id"] is None
    assert is_orphan is True

    tag = map_lead_tag_row({"lead_id": "lead-1", "tag": "VIP", "created_at": "2026-05-01T00:00:00Z"})
    assert tag and tag["tag"] == "VIP"
    assert tag["id"] == deterministic_id("ltag", "lead-1", "VIP")


def test_map_user_row_password_migration_rules():
    plaintext_only = map_user_row(
        {
            "id": "u-1",
            "email": "owner@example.com",
            "role": "owner",
            "status": "active",
            "created_at": "2026-05-01T00:00:00Z",
            "data": {
                "name": "System Owner",
                "password": "plain-secret",
                "show_public_profile": False,
            },
        }
    )
    assert plaintext_only["password_hash"] is None
    assert plaintext_only["data"]["password"] == "plain-secret"
    assert plaintext_only["name"] == "System Owner"
    assert plaintext_only["show_public_profile"] is False
    assert plaintext_only["token_version"] == 1
    assert plaintext_only["must_change_password"] is False

    hashed = map_user_row(
        {
            "id": "u-2",
            "email": "admin@example.com",
            "role": "company",
            "company_id": "comp-1",
            "password_hash": "argon2-hash",
            "token_version": 4,
            "referral_code": "REF-ABC123",
            "created_at": "2026-05-01T00:00:00Z",
            "data": {
                "name": "Company Admin",
                "password": "plain-should-drop",
                "password_hash": "argon2-hash",
                "phone": "0905000000",
                "agent_tier": "pro",
                "must_change_password": True,
            },
        }
    )
    assert hashed["password_hash"] == "argon2-hash"
    assert "password" not in hashed["data"]
    assert "password_hash" not in hashed["data"]
    assert hashed["token_version"] == 4
    assert hashed["referral_code"] == "REF-ABC123"
    assert hashed["phone"] == "0905000000"
    assert hashed["must_change_password"] is True
    assert hashed["agent_tier"] == "pro"
    assert hashed["company_id"] == "comp-1"


def test_map_article_row_keeps_slug_status_and_author():
    row = {
        "id": "post-1",
        "title": "Kinh nghiệm mua đất",
        "slug": "kinh-nghiem-mua-dat",
        "excerpt": "Tóm tắt",
        "content": "Nội dung",
        "content_markdown": "# Nội dung",
        "meta_title": "Meta",
        "meta_description": "Meta desc",
        "status": "published",
        "category_id": "cat-1",
        "author_id": "author-1",
        "published_at": "2026-05-01T00:00:00Z",
        "is_pillar": True,
        "is_indexable": True,
        "secondary_keywords": ["đất nền", "hòa xuân"],
        "created_at": "2026-04-30T00:00:00Z",
        "updated_at": "2026-05-01T00:00:00Z",
    }
    article = map_article_row(row, author_name="Nguyễn Văn B")
    assert article["id"] == "post-1"
    assert article["slug"] == "kinh-nghiem-mua-dat"
    assert article["status"] == "published"
    assert article["author_name"] == "Nguyễn Văn B"
    assert article["kind"] == "blog"
    assert article["site_key"] == "bds"
    assert article["secondary_keywords"] == ["đất nền", "hòa xuân"]
    assert map_article_row({"id": "post-2", "title": "Thiếu slug"}) is None


class _FakeCursor:
    def __init__(self):
        self.statements = []
        self.params = []

    def executemany(self, statement, params):
        self.statements.append(statement)
        self.params.append(params)


def test_upsert_rows_builds_on_conflict_query_and_json_adapters():
    cur = _FakeCursor()
    upsert_rows(
        cur,
        "bds",
        "crm_customers",
        [{"id": "c-1", "name": "A", "preferred_areas": ["Liên Chiểu"]}],
        ["id"],
        update_cols=["name", "preferred_areas"],
    )
    assert len(cur.statements) == 1
    assert len(cur.params[0]) == 1
    values = cur.params[0][0]
    assert values[0] == "c-1"
    assert hasattr(values[2], "obj") and values[2].obj == ["Liên Chiểu"]
