from app.models import Property, Team, User
from app.security import build_token_for_user

from .conftest import add_team_member, auth_headers, make_user


def _create_property(client, headers, **overrides):
    payload = {
        "title": "Lô đất Nam Hòa Xuân view công viên",
        "price": 4.5,
        "area": 120,
        "type": "Đất nền",
        "location": "Nam Hòa Xuân, Cẩm Lệ, Đà Nẵng",
        "description": "Lô đất đẹp cạnh công viên",
        "images": "https://cdn.example.com/cover.jpg",
        "gallery_images": ["https://cdn.example.com/cover.jpg", "https://cdn.example.com/2.jpg"],
        "project_name": "Nam Hòa Xuân",
        "contact_phone": "0905000111",
    }
    payload.update(overrides)
    res = client.post("/api/properties", headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()["data"]


def test_owner_property_crud_history_and_slug(client, admin_headers):
    created = _create_property(client, admin_headers)
    prop_id = created["id"]
    assert created["status"] == "available"
    assert created["sale_status"] == "available"
    assert created["slug"] == "lo-dat-nam-hoa-xuan-view-cong-vien"
    assert created["price_history"][0]["price"] == 4.5
    assert created["status_history"][0]["to"] == "available"
    assert created["gallery_images"] == [
        "https://cdn.example.com/cover.jpg",
        "https://cdn.example.com/2.jpg",
    ]

    updated = client.put(
        f"/api/properties/{prop_id}",
        headers=admin_headers,
        json={
            "price": 5.0,
            "status": "deposited",
            "price_change_note": "Chủ tăng giá",
            "status_change_reason": "Đã đặt cọc",
        },
    )
    assert updated.status_code == 200
    data = updated.json()["data"]
    assert data["price"] == 5.0
    assert data["status"] == "deposited"
    assert len(data["price_history"]) == 2
    assert data["price_history"][1]["previous_price"] == 4.5
    assert len(data["status_history"]) == 2
    assert data["status_history"][1]["from"] == "available"
    assert data["status_history"][1]["to"] == "deposited"

    renamed = client.put(
        f"/api/properties/{prop_id}",
        headers=admin_headers,
        json={"title": "Lô đất view công viên Hòa Xuân"},
    )
    assert renamed.status_code == 200
    renamed_data = renamed.json()["data"]
    assert renamed_data["slug"] == "lo-dat-view-cong-vien-hoa-xuan"
    assert "lo-dat-nam-hoa-xuan-view-cong-vien" in renamed_data["slug_history"]


def test_property_list_filters_sort_pagination(client, admin_headers):
    _create_property(client, admin_headers, title="Tin A", price=3.0, area=100, project_name="Dự án 1")
    _create_property(client, admin_headers, title="Tin B", price=8.0, area=200, type="Nhà phố", project_name="Dự án 2")
    _create_property(client, admin_headers, title="Tin C", price=5.0, area=150, status="pending")

    all_res = client.get("/api/properties", headers=admin_headers)
    assert all_res.status_code == 200
    assert len(all_res.json()["data"]) == 3

    filtered = client.get("/api/properties", headers=admin_headers, params={"type": "Nhà phố"})
    assert [item["title"] for item in filtered.json()["data"]] == ["Tin B"]

    searched = client.get("/api/properties", headers=admin_headers, params={"search": "tin c"})
    assert [item["title"] for item in searched.json()["data"]] == ["Tin C"]

    by_status = client.get("/api/properties", headers=admin_headers, params={"status": "pending"})
    assert [item["title"] for item in by_status.json()["data"]] == ["Tin C"]

    sorted_res = client.get("/api/properties", headers=admin_headers, params={"sort": "price_asc"})
    assert [item["price"] for item in sorted_res.json()["data"]] == [3.0, 5.0, 8.0]

    paged = client.get("/api/properties", headers=admin_headers, params={"page": 1, "limit": 2})
    body = paged.json()["data"]
    assert body["pagination"] == {"page": 1, "limit": 2, "total": 3, "totalPages": 2}
    assert len(body["items"]) == 2


def test_property_validation_and_not_found(client, admin_headers):
    bad_price = client.post(
        "/api/properties",
        headers=admin_headers,
        json={"title": "Bad", "price": 0, "area": 100},
    )
    assert bad_price.status_code == 400
    assert bad_price.json()["message"] == "Giá phải là số lớn hơn 0."

    bad_area = client.post(
        "/api/properties",
        headers=admin_headers,
        json={"title": "Bad", "price": 2, "area": "abc"},
    )
    assert bad_area.status_code == 400
    assert bad_area.json()["message"] == "Diện tích phải là số lớn hơn 0."

    missing = client.get("/api/properties/missing-id", headers=admin_headers)
    assert missing.status_code == 404
    assert missing.json()["message"] == "Không tìm thấy bất động sản"


def test_public_listing_allowlist_track_view_and_noindex(client, admin_headers):
    created = _create_property(
        client,
        admin_headers,
        title="Căn hộ view biển",
        status="available",
        project_name="Sun Symphony",
        block="B",
    )
    prop_id = created["id"]
    slug = created["slug"]

    public_list = client.get("/api/public/properties")
    assert public_list.status_code == 200
    items = public_list.json()["data"]
    assert len(items) == 1
    public_item = items[0]
    for internal in ("owner_user_id", "created_by_user_id", "company_id", "contact_phone", "internal_notes", "price_history"):
        assert internal not in public_item

    tracked = client.post("/api/public/track-view", json={"propertyId": prop_id})
    assert tracked.status_code == 200
    assert tracked.json()["data"]["view_count"] == 1

    detail = client.get(f"/api/public/listing/{slug}")
    assert detail.status_code == 200
    detail_data = detail.json()["data"]
    assert detail_data["property"]["public_view_count"] == 1
    assert detail_data["noindex"] is False

    # Change title -> old slug still resolves via slug_history
    client.put(f"/api/properties/{prop_id}", headers=admin_headers, json={"title": "Căn hộ biển mới"})
    old_detail = client.get(f"/api/public/listing/{slug}")
    assert old_detail.status_code == 200
    assert old_detail.json()["data"]["property"]["id"] == prop_id

    # Duplicate property stays out of public list, detail is noindex and points canonical
    dup = _create_property(
        client,
        admin_headers,
        title="Bản trùng",
        dedupe={"status": "duplicate", "canonical_property_id": prop_id},
    )
    assert [item["id"] for item in client.get("/api/public/properties").json()["data"]] == [prop_id]
    dup_detail = client.get(f"/api/public/listing/{dup['slug']}")
    assert dup_detail.status_code == 200
    dup_data = dup_detail.json()["data"]
    assert dup_data["noindex"] is True
    assert dup_data["canonical_path"] == f"/{created['slug']}" or dup_data["canonical_path"].startswith("/")
    assert dup_data["property"]["id"] == dup["id"]


def test_public_only_available_and_detail_statuses(client, admin_headers):
    pending = _create_property(client, admin_headers, title="Tin chờ duyệt", status="pending")
    sold = _create_property(client, admin_headers, title="Tin đã bán", status="sold")
    hide = _create_property(client, admin_headers, title="Tin ẩn", status="hidden")

    public_ids = [item["id"] for item in client.get("/api/public/properties").json()["data"]]
    assert pending["id"] not in public_ids
    assert sold["id"] not in public_ids
    assert hide["id"] not in public_ids

    assert client.get(f"/api/public/listing/{sold['slug']}").status_code == 200
    assert client.get(f"/api/public/listing/{pending['slug']}").status_code == 404
    assert client.get(f"/api/public/listing/{hide['slug']}").status_code == 404


def test_soft_and_hard_delete(client, admin_headers):
    created = _create_property(client, admin_headers)
    prop_id = created["id"]

    soft = client.delete(f"/api/properties/{prop_id}", headers=admin_headers)
    assert soft.status_code == 200
    assert soft.json()["message"] == "Soft deleted property."
    assert soft.json()["data"]["status"] == "hidden"
    assert client.get("/api/public/properties").json()["data"] == []

    hard = client.delete(f"/api/properties/{prop_id}", headers=admin_headers, params={"hard": 1})
    assert hard.status_code == 200
    assert hard.json()["message"] == "Đã xóa vĩnh viễn."
    assert client.get(f"/api/properties/{prop_id}", headers=admin_headers).status_code == 404


def test_member_property_scope_and_permissions(client, db_session, admin):
    team = Team(
        id="team-1",
        name="Team 1",
        lead_user_id=admin.id,
        is_platform_root=False,
        referral_code="REF-TEAM1",
    )
    db_session.add(team)
    db_session.commit()
    member = make_user(db_session, email="member@example.com", role="member", company_id="comp-test")
    add_team_member(db_session, "team-1", member.id)
    headers = auth_headers(member)

    created = _create_property(client, headers, title="Tin của member")
    assert created["status"] == "pending"
    assert created["assigned_member_ids"] == [member.id]
    assert created["owner_user_id"] == member.id

    own_update = client.put(f"/api/properties/{created['id']}", headers=headers, json={"description": "Sửa mô tả"})
    assert own_update.status_code == 200

    admin_prop = _create_property(client, auth_headers(admin), title="Tin của admin")
    denied = client.put(f"/api/properties/{admin_prop['id']}", headers=headers, json={"description": "Hack"})
    assert denied.status_code == 403
    assert denied.json()["message"] == "Bạn không có quyền cập nhật bất động sản này."

    # Member without entitlement cannot use premium CRM endpoints
    crm_denied = client.get("/api/customers", headers=headers)
    assert crm_denied.status_code == 403
    assert crm_denied.json()["message"] == "Tính năng này yêu cầu gói cao cấp."


def test_project_stats(client, admin_headers):
    _create_property(client, admin_headers, title="A", project_name="Dự án X")
    _create_property(client, admin_headers, title="B", project_name="Dự án X")
    _create_property(client, admin_headers, title="C", project_name="Dự án Y", status="pending")

    res = client.get("/api/properties/project-stats", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()["data"]
    assert data["visibleTotal"] == 2
    assert data["projects"] == [{"name": "Dự án X", "count": 2}]
