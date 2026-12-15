"""AI viết bài: sinh draft, assist actions và lưu lịch sử AI drafts."""

from __future__ import annotations

import re
import time
from typing import Any

from sqlalchemy.orm import Session

from ..models import ArticleCategory, BlogAiDraft, iso, utcnow
from . import articles
from .blog_content import (
    category_slug_for_article_type,
    detect_article_type,
    parse_markdown_import,
    run_duplicate_check,
    run_seo_audit,
)
from .blog_prompts import (
    assemble_assist_system_prompt,
    assemble_blog_system_prompt,
    assemble_blog_user_prompt,
    build_validator_rewrite_prompt,
    detect_banned_headings,
    validate_generated_content,
)

EDITORIAL_SYSTEM_PREFIX = (
    "Viết tiếng Việt. Chỉ trả về nội dung được yêu cầu — không giải thích thêm, không chain-of-thought.\n\n"
    "Không tự bịa số liệu, giá, pháp lý. Không cam kết lợi nhuận.\n\n"
)


def generate_text(db: Session, system: str, prompt: str, **kwargs) -> str:
    from . import ai

    return ai.generate_text(db, system, prompt, **kwargs)


def _editorial_system(system: str) -> str:
    return EDITORIAL_SYSTEM_PREFIX + system


def strip_markdown_fences(text: str) -> str:
    out = str(text or "").strip()
    if out.startswith("```"):
        out = re.sub(r"^```(?:markdown|md|yaml)?\s*\n?", "", out, count=1, flags=re.IGNORECASE)
        out = re.sub(r"\n?```\s*$", "", out, flags=re.IGNORECASE).strip()
    return out


def validate_and_polish_content(
    db: Session,
    markdown: str,
    keyword: str,
    *,
    max_passes: int = 2,
) -> dict:
    current = markdown
    validation = validate_generated_content(current, keyword)
    for _ in range(max_passes):
        if validation["passed"]:
            break
        system = _editorial_system(assemble_blog_system_prompt())
        prompt = build_validator_rewrite_prompt(current, validation["violations"])
        current = strip_markdown_fences(
            generate_text(
                db,
                system,
                prompt,
                temperature=0.35,
                max_output_tokens=8192,
                timeout_ms=180000,
            )
        )
        validation = validate_generated_content(current, keyword)
    return {"markdown": current, "validation": validation}


def generate_ai_draft_markdown(db: Session, input_data: dict) -> dict:
    data = dict(input_data or {})
    keyword = str(data.get("keyword") or "")
    goal = str(data.get("goal") or "")
    article_type = data.get("articleType") or detect_article_type(f"{keyword} {goal}")
    system_prompt = _editorial_system(assemble_blog_system_prompt())
    user_prompt = assemble_blog_user_prompt({**data, "articleType": article_type})

    markdown = strip_markdown_fences(
        generate_text(
            db,
            system_prompt,
            user_prompt,
            temperature=0.42,
            max_output_tokens=8192,
            timeout_ms=180000,
        )
    )

    heading_violations = detect_banned_headings(markdown)
    if heading_violations and not data.get("bannedViolations"):
        return generate_ai_draft_markdown(
            db,
            {
                **data,
                "articleType": article_type,
                "bannedViolations": [item["message"] for item in heading_violations],
            },
        )

    polished = validate_and_polish_content(db, markdown, keyword)
    markdown = polished["markdown"]
    content_validation = validate_generated_content(markdown, keyword)
    heading_violations = detect_banned_headings(markdown)

    if not content_validation["passed"] and not data.get("validationViolations"):
        return generate_ai_draft_markdown(
            db,
            {
                **data,
                "articleType": article_type,
                "validationViolations": content_validation["violations"],
            },
        )

    return {
        "markdown": markdown,
        "articleType": article_type,
        "bannedCheck": {
            "passed": len(heading_violations) == 0,
            "violations": [item["message"] for item in heading_violations],
        },
        "contentValidation": {
            "passed": content_validation["passed"],
            "violations": content_validation["violations"],
        },
    }


def _assist_generate(db: Session, system: str, prompt: str) -> str:
    return generate_text(
        db,
        system,
        prompt,
        temperature=0.4,
        timeout_ms=90000,
    )


def run_ai_assist(db: Session, action: str, payload: dict | None) -> Any:
    payload = payload or {}
    title = str(payload.get("title") or "")
    content = str(payload.get("content") or "")
    keyword = str(payload.get("primaryKeyword") or "")
    system = _editorial_system(assemble_assist_system_prompt())

    if action == "continue":
        return _assist_generate(
            db,
            system,
            f"""Tiếp tục viết bài markdown (2–4 đoạn hoặc 1 section H2 mới) cho bài đang soạn.
Tiêu đề: {title}
Từ khóa: {keyword}
Nội dung hiện tại (cuối bài):
{content[-3000:]}

Viết phần tiếp theo, khớp giọng văn phân tích chuyên môn, không lặp ý đã có, không disclaimer AI.""",
        )

    if action == "rewrite":
        return _assist_generate(
            db,
            system,
            f"""Viết lại đoạn sau — giọng chuyên gia BĐS Nam Đà Nẵng, không sales, không disclaimer:
Tiêu đề bài: {title}
Đoạn cần viết lại:
{payload.get('selection') or ''}""",
        )

    if action == "faq":
        raw = _assist_generate(
            db,
            system,
            f"""Tạo 3 cặp FAQ cho bài BĐS (markdown format):
### Câu hỏi?
Trả lời ngắn gọn, không disclaimer.

Tiêu đề bài: {title}
Từ khóa: {keyword}
Tóm tắt nội dung:
{content[:2000]}""",
        )
        faqs: list[dict] = []
        for block in re.split(r"\n(?=###\s)", raw):
            lines = block.strip().split("\n")
            question = re.sub(r"^###\s*", "", lines[0], count=1).strip() if lines else ""
            answer = "\n".join(lines[1:]).strip()
            if question and answer:
                faqs.append({"question": question, "answer": answer})
        return faqs or [
            {
                "question": "Có nên đầu tư ngay không?",
                "answer": "Cần thẩm định mục tiêu và dòng tiền trước khi quyết định.",
            }
        ]

    if action == "internal-links":
        raw = _assist_generate(
            db,
            system,
            f"""Gợi ý 3 internal link markdown phù hợp bài này. Mỗi dòng format: [Nhãn](/duong-dan)
Chỉ dùng path có sẵn: /du-an, /bat-dong-san, /tai-lieu-dau-tu, /tin-tuc, /nam-da-nang
Tiêu đề: {title}
Nội dung: {content[:1500]}""",
        )
        links = [
            {"label": match.group(1), "href": match.group(2)}
            for match in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", raw)
        ]
        return links[:4]

    if action == "meta-title":
        text = _assist_generate(
            db,
            system,
            f"""Viết meta title SEO 50–60 ký tự cho bài:
Tiêu đề: {title}
Từ khóa: {keyword}
Chỉ trả về 1 dòng meta title, không dấu ngoặc kép.""",
        )
        return text.split("\n")[0].strip()[:65]

    if action == "meta-description":
        excerpt = str(payload.get("excerpt") or content[:300])
        text = _assist_generate(
            db,
            system,
            f"""Viết meta description SEO 140–160 ký tự:
Tiêu đề: {title}
Tóm tắt: {excerpt}
Chỉ trả về 1 đoạn, không dấu ngoặc kép.""",
        )
        return text.split("\n")[0].strip()[:165]

    raise ValueError("Action không hợp lệ")


def generate_blog_draft(db: Session, input_data: dict) -> dict:
    data = dict(input_data or {})
    keyword = str(data.get("keyword") or "").strip()
    if not keyword:
        raise ValueError("Thiếu từ khóa & điểm nổi bật.")
    result = generate_ai_draft_markdown(db, data)
    markdown = result["markdown"]
    parsed = parse_markdown_import(markdown)
    category = None
    if parsed.get("categorySlug"):
        category = (
            db.query(ArticleCategory)
            .filter(ArticleCategory.slug == parsed["categorySlug"])
            .first()
        )
    if not category and result.get("articleType"):
        mapped_slug = category_slug_for_article_type(result["articleType"])
        if mapped_slug:
            category = db.query(ArticleCategory).filter(ArticleCategory.slug == mapped_slug).first()
    tag_ids = articles.sync_tags_by_names(db, parsed.get("tagNames") or [])
    _, published_plain = articles._published_for_duplicate(db)
    audit = run_seo_audit(
        title=parsed["title"],
        slug=parsed["slug"],
        excerpt=parsed["excerpt"],
        content_markdown=parsed["contentMarkdown"],
        meta_title=parsed["metaTitle"],
        meta_description=parsed["metaDescription"],
        primary_keyword=parsed.get("primaryKeyword"),
        faq_count=len(parsed.get("faqs") or []),
        cta_generated=True,
        related_post_count=0,
        tag_count=len(tag_ids),
    )
    duplicate = run_duplicate_check(
        {
            "slug": parsed["slug"],
            "title": parsed["title"],
            "metaTitle": parsed["metaTitle"],
            "metaDescription": parsed["metaDescription"],
            "contentMarkdown": parsed["contentMarkdown"],
        },
        published_plain,
    )
    return {
        "title": parsed["title"],
        "slug": parsed["slug"],
        "excerpt": parsed["excerpt"],
        "metaTitle": parsed["metaTitle"],
        "metaDescription": parsed["metaDescription"],
        "primaryKeyword": parsed["primaryKeyword"],
        "targetIntent": parsed.get("targetIntent") or None,
        "categoryId": category.id if category else None,
        "categorySlug": parsed.get("categorySlug") or None,
        "tagNames": parsed.get("tagNames") or [],
        "tagIds": tag_ids,
        "markdown": parsed["contentMarkdown"],
        "faqs": parsed.get("faqs") or [],
        "articleType": result["articleType"],
        "bannedCheck": result["bannedCheck"],
        "contentValidation": result["contentValidation"],
        "audit": audit,
        "duplicate": duplicate,
    }


# ---------------------------------------------------------------------------
# AI drafts store
# ---------------------------------------------------------------------------


def serialize_draft(row: BlogAiDraft, post: dict | None = None) -> dict:
    data = {
        "id": row.id,
        "postId": row.post_id,
        "status": row.status,
        "input": row.input or {},
        "outputMarkdown": row.output_markdown,
        "articleType": row.article_type,
        "errorMessage": row.error_message,
        "createdAt": iso(row.created_at),
        "updatedAt": iso(row.updated_at),
    }
    if post is not None:
        data["post"] = post
    return data


def create_draft_record(db: Session, input_data: dict) -> dict:
    now_millis = int(time.time() * 1000)
    draft_id = f"aidraft-{now_millis}"
    suffix = 1
    while db.query(BlogAiDraft).filter(BlogAiDraft.id == draft_id).first():
        suffix += 1
        draft_id = f"aidraft-{now_millis}-{suffix}"
    row = BlogAiDraft(
        id=draft_id,
        status="pending",
        input=dict(input_data or {}),
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_draft(row)


def update_draft_record(db: Session, draft_id: str, data: dict) -> BlogAiDraft | None:
    row = db.query(BlogAiDraft).filter(BlogAiDraft.id == draft_id).first()
    if not row:
        return None
    if "status" in data and data["status"] is not None:
        row.status = data["status"]
    if data.get("outputMarkdown") is not None:
        row.output_markdown = data.get("outputMarkdown")
    if data.get("articleType") is not None:
        row.article_type = data.get("articleType")
    if data.get("errorMessage") is not None:
        row.error_message = data.get("errorMessage")
    if "postId" in data and data["postId"] is not None:
        row.post_id = data.get("postId")
    result_meta = data.get("resultMeta")
    if result_meta is not None:
        current = dict(row.input or {})
        current["resultMeta"] = result_meta
        row.input = current
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return row


def _minimal_post(db: Session, post_id: str | None) -> dict | None:
    if not post_id:
        return None
    post = articles.get_post_by_id(db, post_id)
    if not post:
        return None
    return {
        "id": post["id"],
        "slug": post["slug"],
        "title": post["title"],
        "status": post["status"],
        "seoScore": post.get("seoScore"),
        "wordCount": post.get("wordCount"),
    }


def list_drafts(db: Session, limit: int = 30) -> list[dict]:
    rows = (
        db.query(BlogAiDraft)
        .order_by(BlogAiDraft.created_at.desc())
        .limit(limit)
        .all()
    )
    result = []
    for row in rows:
        post = _minimal_post(db, row.post_id)
        if post:
            post = {k: post[k] for k in ("id", "slug", "title", "status")}
        result.append(serialize_draft(row, post))
    return result


def get_draft_detail(db: Session, draft_id: str) -> dict | None:
    row = db.query(BlogAiDraft).filter(BlogAiDraft.id == draft_id).first()
    if not row:
        return None
    input_data = row.input or {}
    result_meta = input_data.get("resultMeta") if isinstance(input_data, dict) else {}
    result_meta = result_meta if isinstance(result_meta, dict) else {}
    post = articles.get_post_by_id(db, row.post_id) if row.post_id else None
    audit = result_meta.get("audit")
    duplicate = result_meta.get("duplicate")
    banned_check = result_meta.get("bannedCheck")
    if row.post_id and row.status == "completed" and not audit:
        audit = articles.audit_post_by_id(db, row.post_id)
        duplicate = articles.duplicate_check_post_by_id(db, row.post_id)
    data = serialize_draft(row)
    data["post"] = post
    data["audit"] = audit
    data["duplicate"] = duplicate
    data["bannedCheck"] = banned_check
    return data


def process_ai_draft(db: Session, draft_id: str) -> None:
    row = db.query(BlogAiDraft).filter(BlogAiDraft.id == draft_id).first()
    if not row:
        return
    input_data = dict(row.input or {})
    try:
        update_draft_record(db, draft_id, {"status": "generating"})
        result = generate_ai_draft_markdown(db, input_data)
        markdown = result["markdown"]
        article_type = result["articleType"]
        author_id = input_data.get("authorId")
        if not author_id:
            update_draft_record(
                db,
                draft_id,
                {
                    "status": "failed",
                    "errorMessage": "Thiếu authorId",
                    "outputMarkdown": markdown,
                    "articleType": article_type,
                    "resultMeta": {"bannedCheck": result["bannedCheck"]},
                },
            )
            return
        post = articles.import_markdown_post(
            db,
            markdown,
            {
                "author_id": author_id,
                "category_id": input_data.get("categoryId") or input_data.get("category_id"),
                "article_type": input_data.get("articleType") or article_type,
            },
        )
        post_id = post["id"]
        articles.update_blog_post(
            db,
            post_id,
            {
                "source_type": "ai_draft",
                "article_type": article_type,
                "status": "draft",
            },
            actor_id=author_id,
        )
        audit = articles.audit_post_by_id(db, post_id)
        duplicate = articles.duplicate_check_post_by_id(db, post_id)
        update_draft_record(
            db,
            draft_id,
            {
                "status": "completed",
                "outputMarkdown": markdown,
                "articleType": article_type,
                "postId": post_id,
                "resultMeta": {
                    "audit": audit,
                    "duplicate": duplicate,
                    "bannedCheck": result["bannedCheck"],
                },
            },
        )
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        update_draft_record(
            db,
            draft_id,
            {
                "status": "failed",
                "errorMessage": str(exc) or exc.__class__.__name__,
            },
        )
