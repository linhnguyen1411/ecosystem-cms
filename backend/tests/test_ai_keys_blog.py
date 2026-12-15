from app.models import AiProviderAccount, BlogAiDraft

from .conftest import auth_headers, make_user

SAMPLE_MARKDOWN = """---
title: Phân tích căn hộ Sun Symphony Đà Nẵng
slug: phan-tich-can-ho-sun-symphony-da-nang
category: phan-tich-du-an
tags:
  - Sun Symphony
  - Đà Nẵng
metaTitle: Phân tích căn hộ Sun Symphony Đà Nẵng 2026
metaDescription: Phân tích vị trí, tiện ích, thanh khoản và điểm cần đối chiếu của căn hộ Sun Symphony Đà Nẵng cho người mua ở và nhà đầu tư khu vực Nam Đà Nẵng.
primaryKeyword: căn hộ Sun Symphony Đà Nẵng
targetIntent: tham-dinh
excerpt: Góc nhìn phân tích căn hộ Sun Symphony Đà Nẵng trước khi quyết định.
status: draft
---

## Vị trí ven sông Hàn và hướng kết nối

Căn hộ Sun Symphony nằm gần trục đường ven sông Hàn, thuận tiện di chuyển sang trung tâm thành phố và khu vực biển phía đông. Nhịp giao thông buổi sáng qua cầu Rồng khá ổn định, phù hợp với hộ gia đình làm việc tại trung tâm.

## So sánh với nhóm căn hộ lân cận

Mức giá bình quân tại đây cao hơn nhóm chung cư cũ ven trục Nguyễn Văn Linh nhưng thấp hơn nhóm căn hộ hướng biển trực diện. Sự khác biệt nằm ở chất lượng bàn giao và tiện ích nội khu.

## Thanh khoản theo nhóm khách hàng

Nhóm khách thuê làm việc trong lĩnh vực dịch vụ và công nghệ thường chọn căn hai phòng ngủ vì dễ chia sẻ chi phí. Giao dịch mua bán tập trung ở các căn view sông với diện tích trung bình.

## Pháp lý và hồ sơ cần đối chiếu

Hồ sơ cần đối chiếu gồm hợp đồng mua bán, thông báo bàn giao và xác nhận nghĩa vụ tài chính. Người mua nên kiểm tra tình trạng thế chấp tại văn phòng đăng ký đất đai trước khi đặt cọc.

## FAQ

### Người mua ở nên chọn căn diện tích nào?
Căn hai phòng ngủ phù hợp hộ gia đình nhỏ, trong khi căn ba phòng ngủ rộng hơn cho nhóm nhiều thế hệ.

### Hồ sơ nào cần xem trước khi ký hợp đồng?
Hợp đồng mua bán, phụ lục bàn giao và biên bản thanh toán là ba tài liệu cần đối chiếu trực tiếp.
"""


def _fake_ai(*_args, **_kwargs):
    return SAMPLE_MARKDOWN


# ---------------------------------------------------------------------------
# AI key pool
# ---------------------------------------------------------------------------


def test_ai_key_crud_masking_quota_and_permissions(client, admin, admin_headers, db_session, monkeypatch):
    from tests.conftest import auth_headers, make_user

    member = make_user(db_session, email="member-keys@example.com", role="member", company_id=None)
    forbidden = client.get("/api/admin/ai-keys", headers=auth_headers(member))
    assert forbidden.status_code == 403
    assert "super admin" in forbidden.json()["message"].lower()
    assert client.get("/api/admin/ai-keys").status_code == 401

    listing = client.get("/api/admin/ai-keys", headers=admin_headers)
    assert listing.status_code == 200
    data = listing.json()["data"]
    assert data["accounts"] == []
    assert data["summary"] == {"total": 0, "enabled": 0, "available": 0, "exhausted": 0}
    assert len(data["presets"]) == 10
    assert any(preset["id"] == "groq" for preset in data["presets"])

    missing_key = client.post(
        "/api/admin/ai-keys",
        headers=admin_headers,
        json={"provider": "groq", "baseUrl": "https://api.groq.com/openai/v1", "model": "qwen/qwen3.8-27b"},
    )
    assert missing_key.status_code == 400
    assert "API key" in missing_key.json()["message"]

    bad_url = client.post(
        "/api/admin/ai-keys",
        headers=admin_headers,
        json={"provider": "custom", "baseUrl": "ftp://example.com", "model": "m", "apiKey": "secret-key-value"},
    )
    assert bad_url.status_code == 400
    assert "http" in bad_url.json()["message"].lower()

    created = client.post(
        "/api/admin/ai-keys",
        headers=admin_headers,
        json={
            "provider": "groq",
            "label": "Groq chính",
            "baseUrl": "https://api.groq.com/openai/v1/",
            "model": "qwen/qwen3.8-27b",
            "apiKey": "gsk_supersecret_value_1234567890",
            "priority": "50",
            "dailyTokenLimit": "1000",
            "monthlyTokenLimit": "",
            "enabled": True,
        },
    )
    assert created.status_code == 201
    account = created.json()["data"]
    assert account["id"].startswith("aikey-")
    assert account["hasKey"] is True
    assert account["apiKeyMasked"] == "gsk••••7890"
    assert account["baseUrl"] == "https://api.groq.com/openai/v1"
    assert account["dailyTokenLimit"] == 1000
    assert account["monthlyTokenLimit"] is None
    assert account["priority"] == 50
    assert "supersecret" not in created.text
    stored = db_session.query(AiProviderAccount).filter(AiProviderAccount.id == account["id"]).first()
    assert stored.api_key_enc.startswith("enc:k1:")
    assert "supersecret" not in stored.api_key_enc

    updated = client.put(
        f"/api/admin/ai-keys/{account['id']}",
        headers=admin_headers,
        json={"enabled": False, "apiKey": account["apiKeyMasked"], "priority": 5},
    )
    assert updated.status_code == 200
    body = updated.json()["data"]
    assert body["enabled"] is False
    assert body["hasKey"] is True
    assert body["priority"] == 5
    assert body["apiKeyMasked"] == "gsk••••7890"

    captured = {}

    def fake_post(url, payload, headers, timeout_seconds):
        captured["url"] = url
        captured["payload"] = payload
        captured["headers"] = headers
        if "chat/completions" in url:
            return {
                "choices": [{"message": {"content": "OK"}}],
                "usage": {"total_tokens": 5},
            }
        return {
            "candidates": [{"content": {"parts": [{"text": "OK"}]}}],
            "usageMetadata": {"totalTokenCount": 8},
        }

    monkeypatch.setattr("app.services.ai_keys._post_json", fake_post)
    draft_test = client.post(
        "/api/admin/ai-keys/test",
        headers=admin_headers,
        json={
            "provider": "groq",
            "baseUrl": "https://api.groq.com/openai/v1",
            "model": "qwen/qwen3.8-27b",
            "apiKey": "draft-secret-key-xyz",
        },
    )
    assert draft_test.status_code == 200
    result = draft_test.json()["data"]
    assert result["ok"] is True
    assert result["tokens"] == 5
    assert result["message"] == "Kết nối OK · qwen/qwen3.8-27b"
    assert result["sample"] == "OK"
    assert "draft-secret" not in draft_test.text
    assert captured["url"].endswith("/chat/completions")
    assert captured["headers"]["Authorization"] == "Bearer draft-secret-key-xyz"

    gemini_test = client.post(
        "/api/admin/ai-keys/test",
        headers=admin_headers,
        json={
            "provider": "gemini",
            "baseUrl": "https://generativelanguage.googleapis.com/v1beta",
            "model": "gemini-3.5-flash-lite",
            "apiKey": "gemini-draft-key",
        },
    )
    assert gemini_test.status_code == 200
    assert gemini_test.json()["data"]["tokens"] == 8
    assert ":generateContent" in captured["url"]
    assert captured["headers"]["x-goog-api-key"] == "gemini-draft-key"

    missing_test_fields = client.post("/api/admin/ai-keys/test", headers=admin_headers, json={"provider": "groq"})
    assert missing_test_fields.status_code == 400

    monkeypatch.setattr(
        "app.services.ai_keys._post_json",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("HTTP 401: invalid api key")),
    )
    saved_test = client.post(f"/api/admin/ai-keys/{account['id']}/test", headers=admin_headers)
    assert saved_test.status_code == 200
    saved_result = saved_test.json()["data"]
    assert saved_result["ok"] is False
    assert "401" in saved_result["message"]

    from app.services import ai_keys

    before_usage = client.get("/api/admin/ai-keys", headers=admin_headers).json()["data"]
    assert before_usage["accounts"][0]["lastError"] and "401" in before_usage["accounts"][0]["lastError"]

    ai_keys.record_account_usage(db_session, account["id"], 321)
    after_usage = client.get("/api/admin/ai-keys", headers=admin_headers).json()["data"]
    row = after_usage["accounts"][0]
    assert row["usedTokensToday"] == 321
    assert row["todayPercent"] == 32.1
    assert row["lastTestOk"] is False

    reset = client.post(f"/api/admin/ai-keys/{account['id']}/reset-usage", headers=admin_headers)
    assert reset.status_code == 200
    assert reset.json()["data"]["usedTokensToday"] == 0
    assert reset.json()["data"]["usedTokensMonth"] == 0

    deleted = client.delete(f"/api/admin/ai-keys/{account['id']}", headers=admin_headers)
    assert deleted.status_code == 200
    assert client.delete(f"/api/admin/ai-keys/{account['id']}", headers=admin_headers).status_code == 404
    assert client.put("/api/admin/ai-keys/missing", headers=admin_headers, json={}).status_code == 404
    assert client.post("/api/admin/ai-keys/missing/test", headers=admin_headers).status_code == 404


def test_secret_encryption_roundtrip_and_legacy_plaintext():
    from app.services import ai_keys

    encrypted = ai_keys.encrypt_secret("gsk_plain_secret_abcdef", "ai_key")
    parts = encrypted.split(":")
    assert parts[0] == "enc" and parts[1] == "k1" and len(parts) == 5
    assert "gsk_plain_secret_abcdef" not in encrypted
    assert ai_keys.decrypt_secret(encrypted, "ai_key") == "gsk_plain_secret_abcdef"
    assert ai_keys.decrypt_secret("legacy-plain-token", "ai_key") == "legacy-plain-token"
    assert ai_keys.decrypt_secret("", "ai_key") == ""
    assert ai_keys.encrypt_secret("", "ai_key") == ""
    assert ai_keys.mask_key("short") == "••••"
    assert ai_keys.mask_key("1234567890") == "123••••7890"
    assert ai_keys.decrypt_key("not-encrypted-legacy") == "not-encrypted-legacy"


def test_pool_rotates_priority_tracks_usage_and_skips_exhausted(db_session, monkeypatch):
    from app.services import ai, ai_keys

    first = ai_keys.create_account(
        db_session,
        {
            "provider": "groq",
            "baseUrl": "https://one.example/v1",
            "model": "m-one",
            "apiKey": "key-one-000000000",
            "priority": 10,
        },
    )
    second = ai_keys.create_account(
        db_session,
        {
            "provider": "custom",
            "baseUrl": "https://two.example/v1",
            "model": "m-two",
            "apiKey": "key-two-000000000",
            "priority": 20,
        },
    )
    calls = []

    def fake_post(url, payload, headers, timeout_seconds):
        calls.append(url)
        if "one.example" in url:
            raise RuntimeError("HTTP 429: quota exceeded")
        return {"choices": [{"message": {"content": "Phản hồi từ key hai"}}], "usage": {"total_tokens": 7}}

    monkeypatch.setattr("app.services.ai_keys._post_json", fake_post)
    text = ai.generate_text(
        db_session,
        "Hệ thống",
        "Xin chào",
        preferred_providers=["pool"],
        temperature=0.2,
        max_output_tokens=64,
    )
    assert text == "Phản hồi từ key hai"
    assert len(calls) == 2
    assert ai.provider_order("auto")[0] == "pool"
    assert "pool" in ai.provider_order("gemini")

    accounts = {row["id"]: row for row in ai_keys.list_accounts(db_session)}
    assert "429" in (accounts[first["id"]]["lastError"] or "")
    assert accounts[second["id"]]["usedTokensToday"] == 7
    assert accounts[second["id"]]["usedTokensMonth"] == 7
    assert accounts[second["id"]]["lastError"] is None

    # Gemini nhánh gốc + ghi usage theo usageMetadata
    gem = ai_keys.create_account(
        db_session,
        {
            "provider": "gemini",
            "baseUrl": "https://gemini.example/v1beta",
            "model": "gemini-3.5-flash-lite",
            "apiKey": "gem-key-000000000",
            "priority": 1,
        },
    )
    seen = {}

    def fake_gemini(url, payload, headers, timeout_seconds):
        seen["url"] = url
        seen["headers"] = headers
        seen["payload"] = payload
        return {
            "candidates": [{"content": {"parts": [{"text": "OK gemini"}]}}],
            "usageMetadata": {"totalTokenCount": 11},
        }

    monkeypatch.setattr("app.services.ai_keys._post_json", fake_gemini)
    text = ai.generate_text(
        db_session,
        "Hệ thống",
        "Hỏi",
        preferred_providers=["pool"],
        temperature=0.3,
        max_output_tokens=32,
    )
    assert text == "OK gemini"
    assert seen["url"] == "https://gemini.example/v1beta/models/gemini-3.5-flash-lite:generateContent"
    assert seen["headers"]["x-goog-api-key"] == "gem-key-000000000"
    assert seen["payload"]["systemInstruction"]["parts"][0]["text"] == "Hệ thống"
    gem_row = db_session.query(AiProviderAccount).filter(AiProviderAccount.id == gem["id"]).first()
    assert gem_row.used_tokens_today == 11
    assert gem_row.used_tokens_month == 11

    # Hết hạn mức thì bỏ qua account
    ai_keys.record_account_usage(db_session, gem["id"], 0)
    gem_row = db_session.query(AiProviderAccount).filter(AiProviderAccount.id == gem["id"]).first()
    gem_row.daily_token_limit = 5
    gem_row.used_tokens_today = 5
    db_session.commit()
    picked_ids = [item["id"] for item in ai_keys.pick_pool_accounts(db_session)]
    assert gem["id"] not in picked_ids
    summary = ai_keys.get_pool_summary(db_session)
    assert summary["total"] == 3
    assert summary["exhausted"] >= 1
    assert summary["available"] == len(picked_ids)


def test_pool_errors_when_empty_or_all_fail(db_session, monkeypatch):
    from app.services import ai, ai_keys

    with pytest_raises_message(RuntimeError, "Chưa có API key"):
        ai_keys.pool_chat(db_session, "sys", "prompt", 0.2, 16, 5.0)

    ai_keys.create_account(
        db_session,
        {
            "provider": "custom",
            "baseUrl": "https://fail.example/v1",
            "model": "m",
            "apiKey": "bad-key-000000000",
        },
    )
    monkeypatch.setattr(
        "app.services.ai_keys._post_json",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("HTTP 401: bad")),
    )
    with pytest_raises_message(RuntimeError, "Tất cả key trong kho đều lỗi"):
        ai.generate_text(db_session, "sys", "prompt", preferred_providers=["pool"], max_output_tokens=16)


def pytest_raises_message(exc_type, text):
    import pytest

    class _Ctx:
        def __enter__(self):
            self._ctx = pytest.raises(exc_type)
            self._value = self._ctx.__enter__()
            return self._value

        def __exit__(self, *args):
            result = self._ctx.__exit__(*args)
            assert text in str(self._value.value)
            return result

    return _Ctx()


# ---------------------------------------------------------------------------
# Blog AI prompts / generate / assist / drafts
# ---------------------------------------------------------------------------


def test_boilerplate_rules_and_prompt_layers():
    from app.services import blog_prompts

    assert blog_prompts.normalize_text("Đất nền Hòa Xuân!") == "dat nen hoa xuan"
    repeated = "Cụm trong bối cảnh xuất hiện nhiều lần: trong bối cảnh A, trong bối cảnh B, trong bối cảnh C."
    assert any("trong bối cảnh" in item["message"] for item in blog_prompts.detect_banned_phrases(repeated))
    assert blog_prompts.detect_banned_headings("## Bối cảnh thị trường\nNội dung")
    assert blog_prompts.detect_banned_headings("## Vị trí ven sông\nNội dung") == []
    assert blog_prompts.detect_fpt_dominance("FPT FPT FPT", "Sun Symphony") != []
    assert blog_prompts.detect_fpt_dominance("FPT FPT FPT", "FPT City") == []
    same_paragraphs = ("Một đoạn văn dài về vị trí căn hộ ven sông Hàn với nhiều quan sát cụ thể. " * 2) + "\n\n" + (
        "Một đoạn văn dài về vị trí căn hộ ven sông Hàn với nhiều quan sát cụ thể. " * 2
    )
    assert blog_prompts.detect_paragraph_similarity(same_paragraphs)
    assert blog_prompts.detect_duplicate_sentences("Câu này lặp lại nhiều lần trong bài viết thử nghiệm. " * 4)

    passed = blog_prompts.validate_generated_content(SAMPLE_MARKDOWN, "Sun Symphony")
    assert passed["passed"] is True, passed["violations"]

    system = blog_prompts.assemble_blog_system_prompt()
    assert "House & Life" in system
    assert "CẤM HEADING" in system
    user = blog_prompts.assemble_blog_user_prompt({"keyword": "Sun Symphony, vị trí", "articleType": "review-project"})
    assert "H2 loại \"location\"" in user
    assert "Tách từng ý" in user
    assert "OUTLINE SECTION" in blog_prompts.build_section_outline_instruction("market-news")
    validator_prompt = blog_prompts.build_validator_rewrite_prompt("bài", ["vi phạm A"])
    assert "VI PHẠM PHÁT HIỆN" in validator_prompt and "vi phạm A" in validator_prompt


def test_blog_ai_generate_and_assist(client, admin, admin_headers, db_session, monkeypatch):
    import app.services.blog_ai as blog_ai

    category = client.post(
        "/api/blog/categories",
        headers=admin_headers,
        json={"name": "Phân tích dự án", "slug": "phan-tich-du-an"},
    )
    assert category.status_code == 200

    captured = {}

    def fake_generate(db, system, prompt, **kwargs):
        captured.setdefault("calls", []).append({"system": system, "prompt": prompt, "kwargs": kwargs})
        if "FAQ cho bài BĐS" in prompt:
            return "### Câu hỏi một?\nTrả lời một.\n\n### Câu hỏi hai?\nTrả lời hai."
        if "internal link" in prompt:
            return (
                "[Dự án](/du-an)\n"
                "[Bất động sản](/bat-dong-san)\n"
                "[Tài liệu](/tai-lieu-dau-tu)\n"
                "[Tin tức](/tin-tuc)\n"
                "[Thừa](/nam-da-nang)"
            )
        if "meta title" in prompt:
            return "   Phân tích căn hộ Sun Symphony Đà Nẵng 2026  \nDòng hai"
        if "meta description" in prompt:
            return "Phân tích vị trí, tiện ích và thanh khoản căn hộ Sun Symphony Đà Nẵng cho người mua ở và nhà đầu tư.\nDòng hai"
        if "Viết lại đoạn sau" in prompt:
            return "Đoạn đã viết lại."
        if "Tiếp tục viết bài markdown" in prompt:
            return "## Phần tiếp theo\n\nNội dung viết tiếp."
        return SAMPLE_MARKDOWN

    monkeypatch.setattr(blog_ai, "generate_text", fake_generate)

    generated = client.post(
        "/api/blog/ai/generate",
        headers=admin_headers,
        json={"keyword": "Sun Symphony Đà Nẵng", "articleType": "review-project"},
    )
    assert generated.status_code == 200
    draft = generated.json()["data"]
    assert draft["title"] == "Phân tích căn hộ Sun Symphony Đà Nẵng"
    assert draft["slug"] == "phan-tich-can-ho-sun-symphony-da-nang"
    assert draft["categorySlug"] == "phan-tich-du-an"
    assert draft["categoryId"] == "cat-phan-tich-du-an"
    assert draft["markdown"].startswith("## Vị trí ven sông Hàn")
    assert draft["faqs"] and draft["faqs"][0]["question"] == "Người mua ở nên chọn căn diện tích nào?"
    assert draft["bannedCheck"]["passed"] is True
    assert draft["audit"]["score"] > 0
    assert draft["duplicate"]["passed"] is True
    assert "tagNames" in draft and "Sun Symphony" in draft["tagNames"]
    first_call = captured["calls"][0]
    assert "Viết tiếng Việt" in first_call["system"]
    assert "Tạo bài SEO draft" in first_call["prompt"]
    assert first_call["kwargs"]["temperature"] == 0.42
    assert first_call["kwargs"]["max_output_tokens"] == 8192

    # Assist: continue / rewrite / faq / internal-links / meta-title / meta-description
    continue_resp = client.post(
        "/api/blog/ai/assist",
        headers=admin_headers,
        json={"action": "continue", "title": "Tiêu đề", "primaryKeyword": "Sun Symphony", "content": "Nội dung cũ"},
    )
    assert continue_resp.status_code == 200
    assert continue_resp.json()["data"].startswith("## Phần tiếp theo")

    rewrite = client.post(
        "/api/blog/ai/assist",
        headers=admin_headers,
        json={"action": "rewrite", "title": "Tiêu đề", "selection": "Đoạn cũ cần sửa"},
    )
    assert rewrite.status_code == 200
    assert rewrite.json()["data"] == "Đoạn đã viết lại."
    assert any("Đoạn cũ cần sửa" in call["prompt"] for call in captured["calls"])

    faq_resp = client.post(
        "/api/blog/ai/assist",
        headers=admin_headers,
        json={"action": "faq", "title": "Tiêu đề", "content": "Nội dung bài viết"},
    )
    assert faq_resp.status_code == 200
    faqs = faq_resp.json()["data"]
    assert len(faqs) == 2
    assert faqs[0] == {"question": "Câu hỏi một?", "answer": "Trả lời một."}

    links_resp = client.post(
        "/api/blog/ai/assist",
        headers=admin_headers,
        json={"action": "internal-links", "title": "Tiêu đề", "content": "Nội dung"},
    )
    assert links_resp.status_code == 200
    links = links_resp.json()["data"]
    assert len(links) == 4
    assert links[0] == {"label": "Dự án", "href": "/du-an"}

    meta_title = client.post(
        "/api/blog/ai/assist",
        headers=admin_headers,
        json={"action": "meta-title", "title": "Tiêu đề", "primaryKeyword": "Sun Symphony"},
    )
    assert meta_title.status_code == 200
    assert meta_title.json()["data"] == "Phân tích căn hộ Sun Symphony Đà Nẵng 2026"

    meta_desc = client.post(
        "/api/blog/ai/assist",
        headers=admin_headers,
        json={"action": "meta-description", "title": "Tiêu đề", "excerpt": "Tóm tắt"},
    )
    assert meta_desc.status_code == 200
    assert meta_desc.json()["data"].startswith("Phân tích vị trí")

    assert client.post("/api/blog/ai/assist", headers=admin_headers, json={}).status_code == 400
    invalid = client.post("/api/blog/ai/assist", headers=admin_headers, json={"action": "unknown"})
    assert invalid.status_code == 400
    assert "Action không hợp lệ" in invalid.json()["message"]

    fallback_faq = lambda *_a, **_k: "Không có format"
    monkeypatch.setattr(blog_ai, "generate_text", fallback_faq)
    faq_default = client.post(
        "/api/blog/ai/assist",
        headers=admin_headers,
        json={"action": "faq", "title": "Tiêu đề"},
    )
    assert faq_default.status_code == 200
    assert faq_default.json()["data"][0]["question"] == "Có nên đầu tư ngay không?"


def test_blog_ai_generation_retries_banned_heading_and_validator(client, admin, admin_headers, db_session, monkeypatch):
    import app.services.blog_ai as blog_ai

    calls = {"n": 0}

    def fake_generate(db, system, prompt, **kwargs):
        calls["n"] += 1
        if "LẦN TRƯỚC VI PHẠM HEADING" in prompt:
            return SAMPLE_MARKDOWN
        return "---\ntitle: Bài lỗi\nslug: bai-loi\n---\n\n## Bối cảnh thị trường\n\nNội dung ngắn."

    monkeypatch.setattr(blog_ai, "generate_text", fake_generate)
    result = blog_ai.generate_ai_draft_markdown(db_session, {"keyword": "Sun Symphony", "articleType": "review-project"})
    assert result["markdown"] == SAMPLE_MARKDOWN.strip()
    assert result["bannedCheck"]["passed"] is True
    assert calls["n"] >= 2

    # Validator rewrite khi nội dung có cụm cấm lặp
    dirty = SAMPLE_MARKDOWN + "\n\n" + "Điều đáng chú ý và đáng chú ý cùng đáng chú ý trong bối cảnh này."
    state = {"rewrites": 0}

    def fake_with_dirty(db, system, prompt, **kwargs):
        if "VI PHẠM PHÁT HIỆN" in prompt:
            state["rewrites"] += 1
            return SAMPLE_MARKDOWN
        return dirty

    monkeypatch.setattr(blog_ai, "generate_text", fake_with_dirty)
    polished = blog_ai.generate_ai_draft_markdown(db_session, {"keyword": "Sun Symphony", "articleType": "review-project"})
    assert polished["contentValidation"]["passed"] is True
    assert state["rewrites"] >= 1


def test_blog_ai_drafts_background_flow(client, admin, admin_headers, db_session, monkeypatch):
    import app.services.blog_ai as blog_ai

    client.post(
        "/api/blog/categories",
        headers=admin_headers,
        json={"name": "Phân tích dự án", "slug": "phan-tich-du-an"},
    )

    def fake_generate(db, system, prompt, **kwargs):
        if "VI PHẠM" in prompt:
            return SAMPLE_MARKDOWN
        return SAMPLE_MARKDOWN

    monkeypatch.setattr(blog_ai, "generate_text", fake_generate)

    assert client.post("/api/blog/ai-drafts", headers=admin_headers, json={}).status_code == 400

    created = client.post(
        "/api/blog/ai-drafts",
        headers=admin_headers,
        json={
            "keyword": "Sun Symphony Đà Nẵng",
            "articleType": "review-project",
            "authorId": admin.id,
        },
    )
    assert created.status_code == 200
    created_data = created.json()["data"]
    assert created_data["id"].startswith("aidraft-")

    detail = client.get(f"/api/blog/ai-drafts/{created_data['id']}", headers=admin_headers)
    assert detail.status_code == 200
    data = detail.json()["data"]
    assert data["status"] == "completed"
    assert data["postId"]
    assert data["post"]["id"] == data["postId"]
    assert data["post"]["status"] == "draft"
    assert data["post"]["sourceType"] == "ai_draft"
    assert data["outputMarkdown"].startswith("---")
    assert data["audit"] and data["duplicate"]
    assert data["bannedCheck"]["passed"] is True
    assert data["articleType"] == "review-project"

    listing = client.get("/api/blog/ai-drafts", headers=admin_headers)
    assert listing.status_code == 200
    rows = listing.json()["data"]
    assert rows[0]["id"] == created_data["id"]
    assert rows[0]["post"]["id"] == data["postId"]
    assert set(rows[0]["post"].keys()) == {"id", "slug", "title", "status"}

    assert client.get("/api/blog/ai-drafts/aidraft-missing", headers=admin_headers).status_code == 404

    # Thiếu authorId -> background đánh dấu failed
    no_author = client.post(
        "/api/blog/ai-drafts",
        headers=admin_headers,
        json={"keyword": "Sun Symphony Đà Nẵng", "articleType": "review-project"},
    )
    assert no_author.status_code == 200
    missing = client.get(f"/api/blog/ai-drafts/{no_author.json()['data']['id']}", headers=admin_headers).json()["data"]
    assert missing["status"] == "failed"
    assert missing["errorMessage"] == "Thiếu authorId"
    assert missing["outputMarkdown"].startswith("---")

    # AI lỗi -> failed + errorMessage
    monkeypatch.setattr(
        blog_ai,
        "generate_text",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("Không có nhà cung cấp AI khả dụng")),
    )
    failed = client.post(
        "/api/blog/ai/generate",
        headers=admin_headers,
        json={"keyword": "Sun Symphony"},
    )
    assert failed.status_code == 500
    assert "Không có nhà cung cấp AI khả dụng" in failed.json()["message"]

    error_draft = client.post(
        "/api/blog/ai-drafts",
        headers=admin_headers,
        json={"keyword": "Sun Symphony", "authorId": admin.id},
    )
    failed_detail = client.get(
        f"/api/blog/ai-drafts/{error_draft.json()['data']['id']}", headers=admin_headers
    ).json()["data"]
    assert failed_detail["status"] == "failed"
    assert "Không có nhà cung cấp AI khả dụng" in failed_detail["errorMessage"]
    assert db_session.query(BlogAiDraft).count() == 3
