from app.models import ChatMessage, CrmCustomer, Property, PublicChatGuest, utcnow
from app.services.chat import save_chat_message
from app.services.chat_helpers import (
    extract_budget,
    extract_query_tokens,
    format_public_property_suggestions,
    get_property_path,
    is_greeting_only_message,
    is_negotiation_question,
    is_weather_question,
    mask_phone,
    rank_properties,
    property_view,
)
from app.services.rag_knowledge import retrieve_rag_knowledge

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
        "project_name": "KĐT Nam Hòa Xuân",
        "area_m2": 100,
        "price": 3.2,
        "legal_status": "Sổ hồng",
        "status": "available",
        "rich_description": "Đất nền Nam Hòa Xuân đường 7,5m gần sông",
        "description": "Đất nền đẹp",
        "selling_points": ["Gần sông", "Đường 7,5m"],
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


def test_chat_helpers_basic():
    assert extract_query_tokens("Bán đất MT Nam Hòa Xuân 3ty5")[:1]
    assert extract_budget("ngân sách 3ty5") == 3.5
    assert extract_budget("khoảng 5 tỷ") == 5
    assert is_greeting_only_message("Xin chào Lily")
    assert not is_greeting_only_message("Xin chào, có đất Nam Hòa Xuân không?")
    assert is_weather_question("Thời tiết Đà Nẵng hôm nay thế nào?")
    assert is_negotiation_question("Giá này bớt được không em?")
    assert not is_negotiation_question("Cho anh xem đất Nam Hòa Xuân")
    assert mask_phone("0905123456") == "090****456"
    assert mask_phone("123") == "***"


def test_chat_helpers_rank_and_suggestions(db_session):
    p1 = _make_property(db_session, id="p-nhx", slug="dat-nen-nam-hoa-xuan", price=3.2)
    p2 = _make_property(
        db_session,
        id="p-canho",
        slug="can-ho-son-tra",
        title="Căn hộ Sơn Trà",
        property_type="Căn hộ",
        location="Sơn Trà, Đà Nẵng",
        project_name="Chung cư Sơn Trà",
        price=2.5,
    )
    views = [property_view(p1), property_view(p2)]
    ranked = rank_properties(views, "Tìm đất nền Nam Hòa Xuân khoảng 3 tỷ", 5)
    assert ranked and ranked[0]["id"] == "p-nhx"
    assert get_property_path(views[0]) == "/dat-nen-nam-hoa-xuan"
    text = format_public_property_suggestions([views[0]])
    assert "### 1. Đất nền Nam Hòa Xuân" in text
    assert "(/dat-nen-nam-hoa-xuan)" in text
    assert "**Giá:** 3.2 tỷ" in text


def test_rag_retrieval_finds_docs():
    result = retrieve_rag_knowledge("làm sao đăng tin bất động sản", 3)
    assert result["chunks"]
    assert result["formatted_context"]


def test_public_chat_history_and_guest_validation(client):
    missing = client.get("/api/public/chat/history")
    assert missing.status_code == 400
    assert missing.json()["message"] == "Thiếu mã phiên trò chuyện."

    bad_guest = client.post("/api/public/chat/guest", json={"sessionId": "s-bad", "name": "", "phone": ""})
    assert bad_guest.status_code == 400
    assert bad_guest.json()["message"] == "Vui lòng nhập họ tên và số điện thoại để bắt đầu chat."

    no_guest = client.post(
        "/api/public/chat",
        json={"sessionId": "s-no-guest", "message": "Xin chào"},
    )
    assert no_guest.status_code == 403
    assert no_guest.json()["message"] == "Vui lòng nhập họ tên và số điện thoại để bắt đầu chat."


def test_guest_start_creates_guest_customer_and_cookie(client, db_session):
    started = client.post(
        "/api/public/chat/guest",
        json={"sessionId": "sess-abc", "name": "Nguyễn Văn A", "phone": "0905 123 456"},
    )
    assert started.status_code == 200, started.text
    body = started.json()
    assert body["status"] == "success"
    assert body["data"]["session_id"] == "sess-abc"
    assert body["data"]["name"] == "Nguyễn Văn A"
    assert "chat_session_id=sess-abc" in started.headers.get("set-cookie", "")

    guest = db_session.query(PublicChatGuest).filter(PublicChatGuest.session_id == "sess-abc").first()
    assert guest is not None and guest.ai_enabled is True
    customer = db_session.query(CrmCustomer).filter(CrmCustomer.id == "guest-sess-abc").first()
    assert customer is not None
    assert customer.phone == "0905 123 456"
    assert customer.name == "Nguyễn Văn A"

    history = client.get("/api/public/chat/history?sessionId=sess-abc")
    assert history.status_code == 200
    payload = history.json()
    assert payload["status"] == "success"
    assert payload["data"] == []
    assert payload["guest"]["name"] == "Nguyễn Văn A"
    assert payload["guest"]["phone"] == "090****456"
    assert history.headers.get("cache-control") == "no-store"


def test_public_chat_greeting_saves_messages(client, db_session):
    _make_property(db_session, id="p-1", slug="dat-nen-1", price=3.2)
    _make_property(db_session, id="p-2", slug="dat-nen-2", price=5.5)
    client.post(
        "/api/public/chat/guest",
        json={"sessionId": "sess-greet", "name": "Khách Test", "phone": "0905123456"},
    )
    res = client.post("/api/public/chat", json={"sessionId": "sess-greet", "message": "Xin chào"})
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert "Em là Lily" in data
    assert "3.2 tỷ đến 6 tỷ" in data

    rows = (
        db_session.query(ChatMessage)
        .filter(ChatMessage.user_id == "public-sess-greet")
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    assert [row.role for row in rows] == ["user", "model"]

    history = client.get("/api/public/chat/history?sessionId=sess-greet").json()
    assert [item["role"] for item in history["data"]] == ["user", "model"]
    assert history["data"][0]["message"] == "Xin chào"
    assert history["data"][1]["message"] == data


def test_public_chat_negotiation_mentions_property(client, db_session):
    prop = _make_property(db_session, id="p-neg", slug="dat-nen-neg", title="Lô đất Kiều Phụng", price=4.5)
    client.post(
        "/api/public/chat/guest",
        json={"sessionId": "sess-neg", "name": "Khách 2", "phone": "0905123457"},
    )
    save_chat_message(
        db_session,
        user_id="public-sess-neg",
        role="model",
        message="Dạ em gợi ý Lô đất Kiều Phụng giá tốt ạ.",
    )
    res = client.post(
        "/api/public/chat",
        json={"sessionId": "sess-neg", "message": "Giá này bớt được không em?"},
    )
    assert res.status_code == 200, res.text
    answer = res.json()["data"]
    assert "Lô đất Kiều Phụng" in answer
    assert "4.5 tỷ" in answer
    assert "Hotline hỗ trợ 24/7" in answer


def test_public_chat_knowledge_uses_ai_and_rag_fallback(client, db_session, monkeypatch):
    client.post(
        "/api/public/chat/guest",
        json={"sessionId": "sess-know", "name": "Khách 3", "phone": "0905123458"},
    )
    prompts: list[tuple[str, str]] = []

    def fake_generate(db, system, prompt, **kwargs):
        prompts.append((system, prompt))
        return "Dạ em Lily hướng dẫn anh/chị đăng tin tại [Đăng tin](/dang-tin) ạ."

    monkeypatch.setattr("app.routers.chat.generate_text", fake_generate)
    res = client.post(
        "/api/public/chat",
        json={"sessionId": "sess-know", "message": "Làm sao để đăng tin vậy em?"},
    )
    assert res.status_code == 200, res.text
    assert "hướng dẫn anh/chị đăng tin" in res.json()["data"]
    assert prompts and "RAG_KNOWLEDGE" in prompts[0][1]

    monkeypatch.setattr(
        "app.routers.chat.generate_text",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("AI down")),
    )
    res2 = client.post(
        "/api/public/chat",
        json={"sessionId": "sess-know", "message": "Hướng dẫn quy trình đăng tin thế nào?"},
    )
    assert res2.status_code == 200
    fallback = res2.json()["data"]
    assert "bdsdanang.site" in fallback or "chưa tìm thấy thông tin" in fallback


def test_public_chat_property_ai_postprocess_and_fallback(client, db_session, monkeypatch):
    _make_property(db_session, id="p-a", slug="dat-nen-a", title="Đất nền A Hòa Xuân", price=3.1)
    _make_property(
        db_session,
        id="p-b",
        slug="dat-nen-b",
        title="Đất nền B Hòa Xuân",
        price=3.6,
        created_at=utcnow(),
    )
    client.post(
        "/api/public/chat/guest",
        json={"sessionId": "sess-ai", "name": "Khách 4", "phone": "0905123459"},
    )
    prompts: list[str] = []

    def fake_generate(db, system, prompt, **kwargs):
        prompts.append(prompt)
        return "Dạ bên em có vài lô đất phù hợp, anh/chị tham khảo nhé."

    monkeypatch.setattr("app.routers.chat.generate_text", fake_generate)
    res = client.post(
        "/api/public/chat",
        json={"sessionId": "sess-ai", "message": "Tìm đất nền Nam Hòa Xuân ngân sách 3 tỷ"},
    )
    assert res.status_code == 200, res.text
    answer = res.json()["data"]
    assert answer.startswith("Dạ, em tách rõ từng sản phẩm")
    assert "### 1." in answer
    assert "](/dat-nen-" in answer
    assert prompts and "GIỎ HÀNG BẤT ĐỘNG SẢN" in prompts[0]

    monkeypatch.setattr(
        "app.routers.chat.generate_text",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("AI down")),
    )
    res2 = client.post(
        "/api/public/chat",
        json={"sessionId": "sess-ai", "message": "Tìm đất nền Nam Hòa Xuân ngân sách 3 tỷ"},
    )
    assert res2.status_code == 200
    fallback = res2.json()["data"]
    assert "### 1." in fallback
    assert "Xem chi tiết sản phẩm" in fallback


def test_admin_chat_controls_and_ai_paused(client, db_session):
    admin = make_user(db_session, email="chatadmin@bdsdanang.site", role="super_admin", name="Chat Admin")
    headers = auth_headers(admin)
    member = make_user(db_session, email="chatmember@example.com", role="member", company_id=None, name="Member")
    _make_property(db_session, id="p-admin", slug="dat-nen-admin", price=3.0)

    started = client.post(
        "/api/public/chat/guest",
        json={"sessionId": "sess-admin", "name": "Khách 5", "phone": "0905123460"},
    )
    assert started.status_code == 200
    greeting = client.post(
        "/api/public/chat",
        json={"sessionId": "sess-admin", "message": "Hello"},
    )
    assert greeting.status_code == 200

    assert client.get("/api/chat/guests").status_code == 401
    assert client.get("/api/chat/guests", headers=auth_headers(member)).status_code == 403

    guests = client.get("/api/chat/guests", headers=headers)
    assert guests.status_code == 200, guests.text
    guest_rows = guests.json()["data"]
    assert guest_rows and guest_rows[0]["session_id"] == "sess-admin"
    assert guest_rows[0]["message_count"] == 2
    assert guest_rows[0]["ai_enabled"] == 1

    guest_history = client.get("/api/chat/guests/sess-admin/history", headers=headers)
    assert guest_history.status_code == 200
    assert [item["role"] for item in guest_history.json()["data"]] == ["user", "model"]

    paused = client.put(
        "/api/chat/guests/sess-admin/ai",
        headers=headers,
        json={"ai_enabled": False},
    )
    assert paused.status_code == 200
    assert paused.json()["data"]["ai_enabled"] == 0

    after_pause = client.post(
        "/api/public/chat",
        json={"sessionId": "sess-admin", "message": "Còn căn nào không em?"},
    )
    assert after_pause.status_code == 200
    body = after_pause.json()
    assert body["aiPaused"] is True
    assert body["data"] == ""
    assert body["message"] == "Admin đang trực tiếp hỗ trợ cuộc trò chuyện này."

    reply = client.post(
        "/api/chat/guests/sess-admin/messages",
        headers=headers,
        json={"message": "Dạ em chào anh/chị, admin đang hỗ trợ ạ."},
    )
    assert reply.status_code == 200
    assert reply.json()["data"]["role"] == "model"
    assert reply.json()["data"]["user_id"] == "public-sess-admin"

    missing_reply = client.post(
        "/api/chat/guests/khong-ton-tai/messages",
        headers=headers,
        json={"message": "hi"},
    )
    assert missing_reply.status_code == 404

    history_all = client.get("/api/chat/history", headers=headers)
    assert history_all.status_code == 200
    assert any(item["user_id"] == "public-sess-admin" for item in history_all.json()["data"])
    history_mine = client.get("/api/chat/history?scope=mine", headers=headers)
    assert history_mine.status_code == 200
    assert all(item["user_id"] == admin.id for item in history_mine.json()["data"])

    deleted = client.post("/api/chat/sessions/public-sess-admin/delete", headers=headers)
    assert deleted.status_code == 200, deleted.text
    payload = deleted.json()["data"]
    assert payload["guestDeleted"] is True
    assert payload["deletedMessages"] >= 4
    assert db_session.query(PublicChatGuest).filter(PublicChatGuest.session_id == "sess-admin").first() is None
    assert (
        db_session.query(ChatMessage).filter(ChatMessage.user_id == "public-sess-admin").count() == 0
    )


def test_internal_ai_chat_and_status(client, db_session, monkeypatch):
    status = client.get("/api/ai/status")
    assert status.status_code == 200
    data = status.json()
    assert {item["provider"] for item in data["data"]} == {"gemini", "openai", "ollama"}

    assert client.post("/api/ai/chat", json={"message": "hi"}).status_code == 401
    admin = make_user(db_session, email="aichat@bdsdanang.site", role="super_admin", name="AI Admin")
    headers = auth_headers(admin)
    monkeypatch.setattr("app.routers.chat.generate_text", lambda *args, **kwargs: "Dạ em trả lời nội bộ.")
    res = client.post("/api/ai/chat", headers=headers, json={"message": "Hướng dẫn đăng tin"})
    assert res.status_code == 200, res.text
    assert res.json()["data"] == "Dạ em trả lời nội bộ."
    mine = client.get("/api/chat/history?scope=mine", headers=headers).json()["data"]
    assert [item["role"] for item in mine[:2]] == ["model", "user"]
    assert mine[0]["message"] == "Dạ em trả lời nội bộ."

    empty = client.post("/api/ai/chat", headers=headers, json={"message": "   "})
    assert empty.status_code == 400
    assert empty.json()["message"] == "Tin nhắn không được trống"
