"""Lily AI public chat + admin chat management routes."""

from __future__ import annotations

import json
import logging
import re
import secrets
from urllib.parse import unquote

from fastapi import APIRouter, Body, Depends, Request, Response
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import ChatMessage, Property
from ..responses import raise_error, success
from ..services.ai import _env_value, generate_text, get_ai_provider_status
from ..services.chat import (
    delete_chat_history_by_user,
    delete_public_chat_guest,
    ensure_guest_customer,
    get_chat_history_by_user,
    get_chat_session_meta,
    get_enriched_public_chat_guest,
    get_public_chat_guest,
    get_public_chat_guests,
    save_chat_message,
    serialize_chat_message,
    update_public_chat_guest_ai,
    upsert_public_chat_guest,
)
from ..services.chat_helpers import (
    compact_property,
    detect_query_intent,
    extract_query_tokens,
    format_public_property_suggestions,
    get_property_path,
    is_greeting_only_message,
    is_negotiation_question,
    is_weather_question,
    js_number_str,
    mask_phone,
    normalize_text,
    property_view,
    rank_properties,
    sanitize_session_id,
)
from ..services.properties import is_public_property
from ..services.rag_knowledge import retrieve_rag_knowledge
from ..services.settings import get_app_settings
from ..services.site_config import get_site_branding, get_hotline

logger = logging.getLogger(__name__)

router = APIRouter()

def _greeting_welcome() -> str:
    brand = get_site_branding()["site_name"]
    return f"Dạ em chào anh/chị ạ! Em là Lily, chuyên viên tư vấn BĐS {brand} Đà Nẵng."


def _public_properties(db: Session) -> list[dict]:
    rows = (
        db.query(Property)
        .order_by(Property.created_at.desc(), Property.id.desc())
        .all()
    )
    return [property_view(prop) for prop in rows if is_public_property(prop)]


def _require_platform_root_team(ctx: AuthContext) -> None:
    if ctx.scope_all or ctx.resolved.is_platform_root_team:
        return
    raise_error(403, "Tính năng chat khách website chỉ dành cho Super Admin và thành viên team gốc.")


def _can_manage_website_chat(ctx: AuthContext) -> bool:
    if ctx.scope_all:
        return True
    perm = ctx.permission("website_chat")
    return bool(
        perm.get("hasAccess")
        and perm.get("scope") != "none"
        and not perm.get("requiresPremiumUpgrade")
    )


def _assert_can_manage_chat_session(ctx: AuthContext, db: Session, session_user_id: str) -> None:
    if session_user_id.startswith("public-"):
        if not _can_manage_website_chat(ctx):
            raise_error(403, "Bạn không có quyền xóa lịch sử khách chat.")
        return
    if ctx.scope_all:
        return
    if ctx.user.role == "company":
        if session_user_id == ctx.user.id:
            return
        meta = get_chat_session_meta(db, session_user_id)
        if meta and meta.get("company_id") and meta["company_id"] != ctx.user.company_id:
            raise_error(403, "Bạn không có quyền xóa lịch sử chat này.")
        return
    if session_user_id != ctx.user.id:
        raise_error(403, "Bạn chỉ được xóa lịch sử chat của chính mình.")


@router.get("/api/public/chat/history")
def public_chat_history(request: Request, response: Response, db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    cookie_session = sanitize_session_id(request.cookies.get("chat_session_id"))
    query_session = sanitize_session_id(request.query_params.get("sessionId"))
    session_id = cookie_session or query_session
    if not session_id:
        raise_error(400, "Thiếu mã phiên trò chuyện.")

    history = get_chat_history_by_user(db, f"public-{session_id}", 50)[:50]
    history.reverse()
    guest = get_public_chat_guest(db, session_id)
    guest_payload = (
        {
            "session_id": guest.session_id,
            "name": guest.name,
            "phone": mask_phone(guest.phone),
        }
        if guest
        else None
    )
    return success(history, guest=guest_payload)


@router.post("/api/public/chat/guest")
def public_chat_guest(
    request: Request,
    response: Response,
    body: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    cookie_session = sanitize_session_id(request.cookies.get("chat_session_id"))
    provided_session = sanitize_session_id(body.get("sessionId"))
    session_id = provided_session or cookie_session or secrets.token_urlsafe(16)
    name = str(body.get("name") or "").strip()[:120]
    phone = re.sub(r"[^\d+.\-\s]", "", str(body.get("phone") or "").strip())[:40]
    if not name or not phone:
        raise_error(400, "Vui lòng nhập họ tên và số điện thoại để bắt đầu chat.")

    customer_id = ensure_guest_customer(db, session_id, name, phone)
    guest = upsert_public_chat_guest(
        db,
        session_id=session_id,
        name=name,
        phone=phone,
        customer_id=customer_id,
    )
    response.set_cookie(
        "chat_session_id",
        session_id,
        max_age=30 * 24 * 60 * 60,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return success({**guest, "session_id": session_id})


@router.post("/api/public/chat")
def public_chat_send(
    request: Request,
    body: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    cookie_session = sanitize_session_id(request.cookies.get("chat_session_id"))
    body_session = sanitize_session_id(body.get("sessionId"))
    session_id = body_session or cookie_session
    raw_message = body.get("message")
    if not raw_message or not str(raw_message).strip():
        raise_error(400, "Tin nhắn không được trống.")
    message = str(raw_message)

    normalized_session = sanitize_session_id(session_id)
    public_user_id = f"public-{normalized_session}" if normalized_session else "public-visitor"
    guest = get_public_chat_guest(db, normalized_session) if normalized_session else None
    if not guest:
        raise_error(403, "Vui lòng nhập họ tên và số điện thoại để bắt đầu chat.")

    recent_records = get_chat_history_by_user(db, public_user_id, 6)
    recent_records.reverse()
    recent_history = "\n".join(
        f"{'Khách' if item['role'] == 'user' else 'Lily'}: {str(item['message'] or '')[:600]}"
        for item in recent_records
    )

    all_properties = _public_properties(db)
    candidate_pool = all_properties
    normalized_message = normalize_text(message)
    is_negotiation = is_negotiation_question(message)

    normalized_history = recent_history.lower()
    recently_mentioned = None
    best_mention_index = -1
    for prop in candidate_pool:
        title = str(prop.get("title") or "").lower()
        if not title:
            continue
        mention_index = normalized_history.rfind(title)
        if mention_index > best_mention_index:
            best_mention_index = mention_index
            recently_mentioned = prop

    ranked_properties = rank_properties(candidate_pool, f"{message}\n{recent_history}", 6)
    retrieved: list[dict] = []
    seen_ids: set[str] = set()
    for prop in ([recently_mentioned] if recently_mentioned else []) + ranked_properties:
        prop_id = str(prop.get("id") or "")
        if prop_id in seen_ids:
            continue
        seen_ids.add(prop_id)
        retrieved.append(prop)
        if len(retrieved) >= 6:
            break

    try:
        save_chat_message(db, user_id=public_user_id, role="user", message=message)

        if not bool(guest.ai_enabled):
            return {
                "status": "success",
                "aiPaused": True,
                "data": "",
                "message": "Admin đang trực tiếp hỗ trợ cuộc trò chuyện này.",
            }

        if is_greeting_only_message(message):
            sample_text = ""
            if candidate_pool:
                prices = [float(prop.get("price") or 0) or 99 for prop in candidate_pool]
                max_prices = [float(prop.get("price") or 0) or 0 for prop in candidate_pool]
                sample_text = (
                    f" Hiện giỏ hàng {get_site_branding()['site_name']} bên em đang có sẵn các sản phẩm đất nền Nam Hòa Xuân, "
                    "nhà phố trung tâm, căn hộ cao cấp "
                    f"(từ {min(prices):.1f} tỷ đến {max(max_prices):.0f} tỷ)."
                )
            greeting_response = "\n\n".join(
                [
                    f"{_greeting_welcome()}{sample_text}",
                    "Anh/chị đang tìm sản phẩm để ở, kinh doanh hay đầu tư tích sản, và ngân sách dự kiến "
                    "khoảng bao nhiêu để em lọc ngay căn đẹp nhất gửi mình nhé ạ?",
                ]
            )
            save_chat_message(db, user_id=public_user_id, role="model", message=greeting_response)
            return success(greeting_response)

        if is_weather_question(message):
            weather_response = "\n\n".join(
                [
                    "Dạ thời tiết Đà Nẵng hiện tại rất đẹp và thuận lợi để đi xem thực tế các dự án ạ!",
                    "Nếu anh/chị đang có kế hoạch khảo sát nhà đất hay căn hộ tại Đà Nẵng, em sẵn sàng "
                    "sắp xếp xe và lịch xem thực địa giúp mình ngay nhé.",
                ]
            )
            save_chat_message(db, user_id=public_user_id, role="model", message=weather_response)
            return success(weather_response)

        if is_negotiation:
            public_contacts = _env_value("PUBLIC_CONTACTS") or get_hotline(db)
            if recently_mentioned:
                negotiation_response = (
                    f"Dạ về mức giá của căn **{recently_mentioned.get('title')}**, giá niêm yết hiện là "
                    f"{js_number_str(recently_mentioned.get('price'))} tỷ. Bên em làm việc trực tiếp với "
                    "chính chủ nên sẽ luôn cố gắng thương lượng mức giá và phương thức thanh toán tốt nhất "
                    "cho anh/chị. Anh/chị cho em xin số điện thoại hoặc Zalo để em kết nối thương lượng "
                    "trực tiếp với chủ rồi báo lại ngay nhé ạ!\n\n"
                    f"📞 Hotline hỗ trợ 24/7: {public_contacts}"
                )
            else:
                negotiation_response = (
                    f"Dạ về việc thương lượng giá, {get_site_branding()['site_name']} luôn làm việc trực tiếp với chủ nhà để có "
                    "giá ưu đãi nhất cho khách. Anh/chị đang quan tâm căn nào và thiện chí ở mức giá bao "
                    "nhiêu, nhắn em số điện thoại để em liên hệ chủ báo lại ngay nhé ạ!\n\n"
                    f"📞 Hotline hỗ trợ 24/7: {public_contacts}"
                )
            save_chat_message(db, user_id=public_user_id, role="model", message=negotiation_response)
            return success(negotiation_response)

        query_intent = detect_query_intent(message)
        if query_intent == "knowledge":
            rag_knowledge = retrieve_rag_knowledge(message, 3)
            try:
                knowledge_prompt = "\n".join(
                    [
                        f"Bạn là Lily, trợ lý AI tư vấn chính thức của hệ sinh thái {get_site_branding()['site_domain']} ({get_site_branding()['site_name']} Đà Nẵng).",
                        "Bạn đang hỗ trợ một khách hàng hoặc thành viên trên cổng thông tin trực tuyến.",
                        "Nhiệm vụ: Trả lời câu hỏi của người dùng một cách chính xác, thân thiện, lịch sự và hướng dẫn từng bước (nếu hỏi cách làm).",
                        "NGUYÊN TẮC:",
                        "1. Ưu tiên tuyệt đối thông tin được cung cấp trong RAG_KNOWLEDGE bên dưới.",
                        "2. Không tự suy diễn quy trình, chính sách hoặc mức phí.",
                        "3. Cung cấp đường dẫn markdown link chính xác nếu có trong tài liệu (ví dụ: [Đăng nhập](/dang-nhap), [Cổng tìm kiếm BĐS công khai](/bat-dong-san), [Tải Desktop Tool](/downloads/HouseAndLife-Agent-Setup.exe)). Không gửi link /admin... cho khách truy cập công khai; các mục quản trị chỉ có trong menu sau khi đăng nhập.",
                        "4. Giọng điệu ấm áp, xưng \"em Lily\" hoặc \"em\", gọi người dùng là \"anh/chị\" hoặc \"bạn\".",
                        "5. Nếu câu hỏi có liên quan đến bất động sản hoặc địa điểm cụ thể và có DANH_SACH_BDS_LIEN_QUAN, hãy chủ động giới thiệu chi tiết sản phẩm phù hợp (vị trí, giá, diện tích, pháp lý) kèm link [Xem chi tiết sản phẩm](...) tương ứng.",
                    ]
                )
                matching_props_context = (
                    "DANH_SACH_BDS_LIEN_QUAN:\n"
                    + json.dumps([compact_property(prop) for prop in retrieved], ensure_ascii=False, indent=2)
                    if retrieved
                    else ""
                )
                context_parts = [
                    f"RAG_KNOWLEDGE:\n{rag_knowledge['formatted_context']}"
                    if rag_knowledge["formatted_context"]
                    else "",
                    matching_props_context,
                    "",
                    f"Lịch sử trò chuyện gần nhất:\n{recent_history or 'Chưa có lịch sử.'}",
                    "",
                    f"Câu hỏi của người dùng: {message}",
                ]
                knowledge_context = "\n".join(part for part in context_parts if part)
                knowledge_response = generate_text(
                    db,
                    knowledge_prompt,
                    knowledge_context,
                    temperature=0.3,
                    max_output_tokens=1400,
                )
            except Exception as ai_error:  # noqa: BLE001
                logger.warning("Public AI knowledge query fallback to RAG chunk: %s", ai_error)
                if rag_knowledge["chunks"]:
                    top_chunk = rag_knowledge["chunks"][0]
                    knowledge_response = "\n".join(
                        [
                            f"Dạ em Lily gửi anh/chị thông tin từ hướng dẫn của {get_site_branding()['site_domain']} ({top_chunk['section_title']}):",
                            "",
                            str(top_chunk["content"])[:1000],
                            "",
                            "📌 Anh/chị cần hỗ trợ thêm vui lòng nhắn lại để em hướng dẫn chi tiết nhé ạ!",
                        ]
                    )
                else:
                    knowledge_response = (
                        "Dạ em chào anh/chị, hiện tại em chưa tìm thấy thông tin chính xác về nội dung này "
                        "trên hệ thống. Anh/chị có thể liên hệ trực tiếp hotline hoặc Quản trị viên để được "
                        "hỗ trợ tốt nhất nhé ạ!"
                    )
            save_chat_message(db, user_id=public_user_id, role="model", message=knowledge_response)
            return success(knowledge_response)

        direct_property = recently_mentioned or (
            retrieved[0] if extract_query_tokens(message) and retrieved else None
        )
        asks_price = bool(re.search(r"(gia|bao nhieu|may ty)", normalized_message))
        asks_legal = bool(re.search(r"(phap ly|so hong|so do)", normalized_message))
        asks_area = bool(re.search(r"(dien tich|bao nhieu m|may m)", normalized_message))
        asks_location = bool(re.search(r"(vi tri|o dau|dia chi)", normalized_message))

        if (
            recently_mentioned
            and (asks_price or asks_legal or asks_area or asks_location)
            and "khac" not in normalized_message
            and "them" not in normalized_message
        ):
            details = "\n- ".join(
                line
                for line in (
                    f"Mức giá: **{js_number_str(direct_property.get('price'))} tỷ**" if asks_price else "",
                    f"Pháp lý: **{direct_property.get('legal_status') or ''}**" if asks_legal else "",
                    f"Diện tích: **{js_number_str(direct_property.get('area'))}m²**" if asks_area else "",
                    f"Vị trí: **{direct_property.get('location') or ''}**" if asks_location else "",
                )
                if line
            )
            direct_response = "\n\n".join(
                [
                    f"Dạ em gửi anh/chị thông tin chi tiết về **{direct_property.get('title')}**:",
                    f"- {details}",
                    f"- 🔗 [**Xem chi tiết sản phẩm & hình ảnh thực tế**]({get_property_path(direct_property)})",
                    "Anh/chị muốn em gửi thêm sổ đỏ/sơ đồ thửa đất hay hỗ trợ xem thực tế căn này ạ?",
                ]
            )
            save_chat_message(db, user_id=public_user_id, role="model", message=direct_response)
            return success(direct_response)

        property_context = json.dumps(
            [compact_property(prop) for prop in retrieved],
            ensure_ascii=False,
            indent=2,
        )
        logger.info(
            "[PUBLIC RETRIEVAL] query=%r selected=%d contextChars=%d",
            message[:80],
            len(retrieved),
            len(property_context),
        )
        system_prompt = "\n".join(
            [
                f"Bạn là Lily, chuyên viên tư vấn đầu tư bất động sản xuất sắc, thân thiện và nhiệt tình của {get_site_branding()['site_name']} Đà Nẵng ({get_site_branding()['site_domain']}).",
                "MỤC TIÊU CỐT LÕI: Tự động phân tích nhu cầu của khách hàng (ngân sách, khu vực, loại hình nhà/đất/căn hộ, mục đích ở hay đầu tư) và CHỦ ĐỘNG TÌM KIẾM, ĐỀ XUẤT các sản phẩm bất động sản phù hợp nhất từ giỏ hàng được cung cấp.",
                "NGUYÊN TẮC TƯ VẤN:",
                "1. Luôn dùng giọng điệu thân thiện, chu đáo, xưng \"em\" và gọi \"anh/chị\". Bắt đầu tự nhiên, ví dụ: \"Dạ chào anh/chị ạ...\", \"Dạ với tầm tài chính / khu vực này, bên em đang có căn rất đẹp...\"",
                "2. Khi khách hỏi tìm nhà/đất/căn hộ hoặc hỏi ngân sách/khu vực: BẮT BUỘC chọn ra 1 đến 3 sản phẩm phù hợp nhất trong giỏ hàng để giới thiệu.",
                "3. Cấu trúc mỗi sản phẩm bắt buộc phải rõ ràng, dễ nhìn:",
                "### 1. [Tên sản phẩm]",
                "- 📍 **Vị trí:** ...",
                "- 💰 **Giá:** ... tỷ",
                "- 📐 **Diện tích:** ... m²",
                "- 📄 **Pháp lý:** ...",
                "- ✨ **Điểm nổi bật:** (phân tích lợi thế kinh doanh, dòng tiền, phong thủy, hạ tầng...)",
                "- 🔗 [**Xem chi tiết sản phẩm**](<đường link path của sản phẩm>)",
                "4. ĐƯỜNG LINK CHI TIẾT: Sử dụng chính xác trường `path` được cung cấp trong từng sản phẩm trong giỏ hàng (ví dụ: `[Xem chi tiết sản phẩm](/duong-link-id)`).",
                "5. Nếu giỏ hàng không có sản phẩm khớp 100% ngân sách hoặc vị trí, hãy khéo léo giới thiệu các sản phẩm gần nhất kèm lời giải thích: \"Hiện tại ở tầm giá X tỷ bên em đang có căn Y này rất tiềm năng...\", không bao giờ từ chối cụt lủn.",
                "6. KẾT THÚC: Luôn đặt một câu hỏi mở gợi ý bước tiếp theo: hẹn lịch xem thực địa, gửi hình ảnh/sổ đỏ qua Zalo, hoặc hỏi thêm tiêu chí để lọc tiếp.",
                "7. TUYỆT ĐỐI không đề cập đến dữ liệu hệ thống, database, token, backend hay CRM nội bộ.",
            ]
        )
        user_prompt = "\n".join(
            [
                "GIỎ HÀNG BẤT ĐỘNG SẢN HIỆN CÓ CỦA HOUSE & LIFE:\n"
                + (property_context or "Chưa có sản phẩm công khai phù hợp."),
                "",
                f"Lịch sử trò chuyện gần nhất:\n{recent_history or 'Đây là tin nhắn đầu tiên của khách.'}",
                "",
                f"Tin nhắn của khách hàng: {message}",
            ]
        )
        ai_response = generate_text(
            db,
            system_prompt,
            user_prompt,
            temperature=0.6,
            max_output_tokens=1400,
        )
        has_property_detail_link = bool(re.search(r"\[[^\]]+\]\(/[^)\s]+\)", ai_response))
        if len(retrieved) >= 2 and (
            not re.search(r"###\s+\d+\.|(?:^|\n)-\s+", ai_response, flags=re.MULTILINE)
            or not has_property_detail_link
        ):
            ai_response = "\n\n".join(
                [
                    "Dạ, em tách rõ từng sản phẩm để anh/chị dễ so sánh:",
                    format_public_property_suggestions(retrieved[:3]),
                    "**Anh/chị muốn em lọc tiếp theo khu vực, khoảng ngân sách hay loại hình nào ạ?**",
                ]
            )
            has_property_detail_link = True
        if not has_property_detail_link:
            mentioned_properties = [
                prop
                for prop in retrieved
                if str(prop.get("title") or "").lower() in ai_response.lower()
            ][:3]
            if mentioned_properties:
                ai_response = "\n\n".join(
                    [
                        ai_response,
                        "**Xem chi tiết:**",
                        *[
                            f"- [{prop.get('title')}]({get_property_path(prop)})"
                            for prop in mentioned_properties
                        ],
                    ]
                )
        save_chat_message(db, user_id=public_user_id, role="model", message=ai_response)
        return success(ai_response)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Public listing chat AI failed, using property fallback: %s", exc)
        suggested_properties = (
            [recently_mentioned] if recently_mentioned else retrieved[:3]
        )
        suggestions = format_public_property_suggestions(suggested_properties)
        if recently_mentioned:
            fallback_response = "\n\n".join(
                [
                    "Dạ, em gửi anh/chị thông tin rõ hơn về sản phẩm vừa hỏi:",
                    format_public_property_suggestions([recently_mentioned]),
                    "**Anh/chị muốn em gửi thêm hình ảnh thực tế hay sắp xếp lịch xem ạ?**",
                ]
            )
        else:
            fallback_response = "\n\n".join(
                [
                    "Dạ chào anh/chị ạ. Hiện kết nối tư vấn đang hơi chậm, em gửi trước một số sản phẩm đang sẵn hàng để anh/chị dễ so sánh:",
                    suggestions,
                    "**Để em lọc sát hơn, anh/chị đang ưu tiên tiêu chí nào nhất?**\n- Khu vực mong muốn\n- Khoảng ngân sách\n- Loại hình hoặc tiện ích cần có",
                ]
            )
        try:
            save_chat_message(db, user_id=public_user_id, role="model", message=fallback_response)
        except Exception:  # noqa: BLE001
            logger.exception("Could not save fallback chat message")
        return success(fallback_response)


@router.get("/api/ai/status")
def ai_status(db: Session = Depends(get_db)):
    settings = get_app_settings(db)
    providers = get_ai_provider_status(settings)
    briefing = " | ".join(
        f"{item['provider']}: {item['message']}" for item in providers
    )
    return {"status": "success", "data": providers, "briefing": briefing}


@router.post("/api/ai/chat")
def ai_chat(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("chatbot.use")
    message = body.get("message")
    if not message or not str(message).strip():
        raise_error(400, "Tin nhắn không được trống")
    message_text = str(message)
    recent_records = get_chat_history_by_user(db, ctx.user.id, 6)
    recent_records.reverse()
    recent_history = "\n".join(
        f"{'User' if item['role'] == 'user' else 'Assistant'}: {str(item['message'] or '')[:600]}"
        for item in recent_records
    )
    rag_knowledge = retrieve_rag_knowledge(message_text, 4)
    save_chat_message(
        db,
        user_id=ctx.user.id,
        company_id=ctx.user.company_id,
        role="user",
        message=message_text,
    )
    system_prompt = (
        f"Bạn là trợ lý AI nội bộ của {get_site_branding()['site_name']} ({get_site_branding()['site_domain']}). "
        "Trả lời bằng tiếng Việt ngắn gọn, chính xác, chỉ dựa trên RAG_KNOWLEDGE và dữ liệu được cung cấp; "
        "không tự bịa giá, pháp lý, vị trí hoặc cam kết giao dịch."
    )
    prompt = "\n".join(
        [
            f"RAG_KNOWLEDGE:\n{rag_knowledge['formatted_context'] or 'Chưa có tài liệu phù hợp.'}",
            "",
            f"CHAT_HISTORY:\n{recent_history or 'Chưa có lịch sử trò chuyện.'}",
            "",
            f"USER_QUESTION:\n{message_text}",
        ]
    )
    try:
        response_text = generate_text(
            db,
            system_prompt,
            prompt,
            temperature=0.3,
            max_output_tokens=1200,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Internal assistant AI failed, using RAG fallback: %s", exc)
        if rag_knowledge["chunks"]:
            top_chunk = rag_knowledge["chunks"][0]
            response_text = (
                f"Theo tài liệu ({top_chunk['section_title']}):\n\n"
                f"{str(top_chunk['content'])[:1000]}"
            )
        else:
            response_text = (
                "Hiện em chưa kết nối được AI và chưa có tài liệu phù hợp cho câu hỏi này. "
                "Anh/chị vui lòng thử lại sau hoặc liên hệ quản trị viên."
            )
    save_chat_message(
        db,
        user_id=ctx.user.id,
        company_id=ctx.user.company_id,
        role="model",
        message=response_text,
    )
    return success(response_text)


@router.get("/api/chat/history")
def chat_history(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("chatbot.use")
    _require_platform_root_team(ctx)
    scope_filter = request.query_params.get("scope")
    query = db.query(ChatMessage)
    if scope_filter == "mine":
        query = query.filter(ChatMessage.user_id == ctx.user.id)
    elif ctx.scope_all or ctx.scope_for("chatbot.use") == "all":
        pass
    elif scope_filter == "team" or ctx.user.role == "company" or ctx.resolved.company_wide:
        query = query.filter(ChatMessage.company_id == ctx.user.company_id)
    else:
        query = query.filter(ChatMessage.user_id == ctx.user.id)
    rows = query.order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc()).all()
    return success([serialize_chat_message(row) for row in rows])


def _delete_session_response(session_user_id: str, ctx: AuthContext, db: Session):
    ctx.require_scope("chatbot.use")
    _require_platform_root_team(ctx)
    session_user_id = unquote(str(session_user_id or "")).strip()
    if not session_user_id:
        raise_error(400, "Thiếu mã phiên trò chuyện.")
    _assert_can_manage_chat_session(ctx, db, session_user_id)
    deleted_count = delete_chat_history_by_user(db, session_user_id)
    guest_deleted = False
    if session_user_id.startswith("public-"):
        guest_deleted = delete_public_chat_guest(db, session_user_id[len("public-") :]) > 0
    return success(
        {
            "sessionUserId": session_user_id,
            "deletedMessages": deleted_count,
            "guestDeleted": guest_deleted,
        }
    )


@router.delete("/api/chat/sessions/{session_user_id}")
def delete_chat_session(
    session_user_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return _delete_session_response(session_user_id, ctx, db)


@router.post("/api/chat/sessions/{session_user_id}/delete")
def delete_chat_session_post(
    session_user_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return _delete_session_response(session_user_id, ctx, db)


def _require_guest_management(ctx: AuthContext) -> None:
    ctx.require_scope("website_chat")
    _require_platform_root_team(ctx)


@router.get("/api/chat/guests")
def chat_guests(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_guest_management(ctx)
    if not _can_manage_website_chat(ctx):
        raise_error(403, "Bạn không có quyền xem danh sách khách chat.")
    return success(get_public_chat_guests(db))


@router.get("/api/chat/guests/{session_id}/history")
def chat_guest_history(
    session_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_guest_management(ctx)
    if not _can_manage_website_chat(ctx):
        raise_error(403, "Bạn không có quyền xem lịch sử khách chat.")
    safe_session = sanitize_session_id(session_id)
    history = get_chat_history_by_user(db, f"public-{safe_session}", 200)
    history.reverse()
    return success(history)


@router.put("/api/chat/guests/{session_id}/ai")
def chat_guest_ai(
    session_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_guest_management(ctx)
    if not _can_manage_website_chat(ctx):
        raise_error(403, "Bạn không có quyền đổi trạng thái AI.")
    safe_session = sanitize_session_id(session_id)
    guest = update_public_chat_guest_ai(db, safe_session, bool(body.get("ai_enabled")))
    if not guest:
        raise_error(404, "Không tìm thấy khách chat.")
    return success(guest)


@router.post("/api/chat/guests/{session_id}/messages")
def chat_guest_message(
    session_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_guest_management(ctx)
    if not _can_manage_website_chat(ctx):
        raise_error(403, "Bạn không có quyền gửi tin cho khách.")
    safe_session = sanitize_session_id(session_id)
    guest = get_public_chat_guest(db, safe_session)
    message = str(body.get("message") or "").strip()
    if not guest:
        raise_error(404, "Không tìm thấy khách chat.")
    if not message:
        raise_error(400, "Tin nhắn không được trống.")
    update_public_chat_guest_ai(db, safe_session, False)
    saved = save_chat_message(
        db,
        user_id=f"public-{safe_session}",
        company_id=ctx.user.company_id,
        role="model",
        message=message,
    )
    return success(saved)
