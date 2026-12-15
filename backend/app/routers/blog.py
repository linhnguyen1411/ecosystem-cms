from fastapi import APIRouter, BackgroundTasks, Body, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import raise_error, success
from ..services import articles, blog_ai
from ..services.blog_content import save_image_from_data_url
from ..services.articles import UNSET

router = APIRouter()


def require_blog_admin(ctx: AuthContext = Depends(get_current_auth)) -> AuthContext:
    ctx.require_scope("seo_blog.admin")
    return ctx


def _first_present(body: dict, *keys):
    for key in keys:
        if key in body and body[key] not in (None, ""):
            return body[key]
    for key in keys:
        if key in body:
            return body[key]
    return UNSET


def _first_truthy(body: dict, *keys):
    for key in keys:
        if key in body and body[key] not in (None, ""):
            return body[key]
    return UNSET


def _optional_nullable_string(body: dict, *keys):
    for key in keys:
        if key in body:
            value = body[key]
            if value is None:
                return None
            text = str(value).strip()
            return text or None
    return UNSET


def map_post_body(body: dict) -> dict:
    raw = body or {}
    payload: dict = {}
    for key, aliases in (
        ("title", ("title",)),
        ("slug", ("slug",)),
        ("excerpt", ("excerpt",)),
        ("meta_title", ("metaTitle", "meta_title")),
        ("meta_description", ("metaDescription", "meta_description")),
        ("status", ("status",)),
    ):
        value = _first_truthy(raw, *aliases)
        if value is not UNSET:
            payload[key] = value

    markdown = UNSET
    for key in ("contentMarkdown", "content"):
        if key in raw and raw[key] not in (None, ""):
            markdown = raw[key]
            break
    if markdown is UNSET:
        if "contentMarkdown" in raw:
            markdown = raw["contentMarkdown"]
        elif "content" in raw:
            markdown = raw["content"]
    if markdown is not UNSET:
        payload["content_markdown"] = markdown
    if raw.get("contentHtml"):
        payload["content_html"] = raw["contentHtml"]

    canonical = _optional_nullable_string(raw, "canonicalUrl", "canonical_url")
    if canonical is not UNSET:
        payload["canonical_url"] = canonical
    cover = _optional_nullable_string(raw, "coverImage", "cover_image")
    if cover is not UNSET:
        payload["cover_image"] = cover

    for key, aliases in (
        ("category_id", ("categoryId", "category_id")),
        ("author_id", ("authorId", "author_id")),
        ("published_at", ("publishedAt", "published_at")),
        ("source_type", ("sourceType", "source_type")),
        ("primary_keyword", ("primaryKeyword", "primary_keyword")),
        ("target_intent", ("targetIntent", "target_intent")),
        ("article_type", ("articleType", "article_type")),
    ):
        value = _first_truthy(raw, *aliases)
        if value is not UNSET and value is not None:
            payload[key] = value

    if "cluster" in raw and raw["cluster"] is not None:
        payload["cluster"] = raw["cluster"]
    if "primaryKeyword" in raw and raw["primaryKeyword"] is None and "primary_keyword" not in raw:
        payload["primary_keyword"] = None
    if "targetIntent" in raw and raw["targetIntent"] is None:
        payload["target_intent"] = None
    if "articleType" in raw and raw["articleType"] is None:
        payload["article_type"] = None
    if "cluster" in raw and raw["cluster"] is None:
        payload["cluster"] = None

    for key, aliases in (
        ("tag_ids", ("tagIds", "tag_ids")),
        ("faqs", ("faqs",)),
        ("internal_links", ("internalLinks", "internal_links")),
        ("related_suggestions", ("relatedSuggestions", "related_suggestions")),
        ("related_post_ids", ("relatedPostIds", "related_post_ids")),
        ("secondary_keywords", ("secondaryKeywords", "secondary_keywords")),
    ):
        for alias in aliases:
            if alias in raw:
                payload[key] = raw[alias]
                break

    for key, camel, snake in (
        ("is_pillar", "isPillar", "is_pillar"),
        ("is_indexable", "isIndexable", "is_indexable"),
    ):
        if camel in raw:
            if raw[camel] is not None:
                payload[key] = raw[camel]
        elif snake in raw and raw[snake] is not None:
            payload[key] = raw[snake]

    if "skipRevision" in raw:
        payload["skip_revision"] = bool(raw["skipRevision"])
    elif "skip_revision" in raw:
        payload["skip_revision"] = bool(raw["skip_revision"])
    return payload


# ---------------------------------------------------------------------------
# Public blog API
# ---------------------------------------------------------------------------


@router.get("/api/public/blog/posts")
def public_blog_posts(request: Request, db: Session = Depends(get_db)):
    category_slug = str(request.query_params.get("category") or "").strip() or None
    tag_slug = str(request.query_params.get("tag") or "").strip() or None
    raw_limit = request.query_params.get("limit")
    limit = None
    if raw_limit:
        try:
            parsed = int(raw_limit)
            if parsed > 0:
                limit = parsed
        except ValueError:
            limit = None
    posts = articles.list_posts(
        db,
        status="published",
        category_slug=category_slug,
        tag_slug=tag_slug,
        limit=limit,
    )
    return success([articles.serialize_post_public(post) for post in posts])


@router.get("/api/public/blog/posts/{slug}")
def public_blog_post(slug: str, db: Session = Depends(get_db)):
    post = articles.get_post_by_slug(db, slug, public_only=True)
    if not post:
        raise_error(404, "Không tìm thấy bài viết")
    return success(post)


@router.get("/api/public/blog/categories")
def public_blog_categories(db: Session = Depends(get_db)):
    return success(articles.list_categories_with_count(db, public_only=True))


# ---------------------------------------------------------------------------
# Admin blog API
# ---------------------------------------------------------------------------


@router.post("/api/blog/upload-cover")
def upload_cover(body: dict = Body(default={}), _ctx: AuthContext = Depends(require_blog_admin)):
    image = str(body.get("image") or "").strip()
    if not image:
        raise_error(400, "Thiếu dữ liệu ảnh.")
    slug = str(body.get("slug") or body.get("postId") or "").strip() or None
    try:
        url = save_image_from_data_url(image, "blog-covers", slug)
    except ValueError as exc:
        raise_error(400, str(exc) or "Upload ảnh thất bại.")
    return success({"url": url})


@router.post("/api/blog/upload-content-image")
def upload_content_image(body: dict = Body(default={}), _ctx: AuthContext = Depends(require_blog_admin)):
    image = str(body.get("image") or "").strip()
    if not image:
        raise_error(400, "Thiếu dữ liệu ảnh.")
    slug = str(body.get("slug") or "").strip() or "content"
    try:
        url = save_image_from_data_url(image, "content-images", slug)
    except ValueError as exc:
        raise_error(400, str(exc) or "Upload ảnh thất bại.")
    return success({"url": url})


@router.post("/api/blog/parse-markdown")
def parse_markdown(body: dict = Body(default={}), db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    markdown = str(body.get("markdown") or "").strip()
    if not markdown:
        raise_error(400, "Thiếu markdown")
    try:
        data = articles.parse_markdown_for_editor(db, markdown, body.get("categoryId") or body.get("category_id"))
    except ValueError as exc:
        raise_error(400, str(exc))
    return success(data)


@router.post("/api/blog/ai/preview-checks")
def preview_checks(body: dict = Body(default={}), db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    return success(articles.preview_checks(db, body or {}))


@router.post("/api/blog/ai/generate")
def ai_generate(body: dict = Body(default={}), db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    try:
        return success(blog_ai.generate_blog_draft(db, body or {}))
    except ValueError as exc:
        raise_error(400, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise_error(500, str(exc) or "AI tạo bài thất bại.")


@router.post("/api/blog/ai/assist")
def ai_assist(body: dict = Body(default={}), db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    data = body or {}
    action = str(data.get("action") or "").strip()
    if not action:
        raise_error(400, "Thiếu action")
    try:
        return success(blog_ai.run_ai_assist(db, action, data))
    except ValueError as exc:
        raise_error(400, str(exc))
    except Exception as exc:  # noqa: BLE001
        raise_error(500, str(exc) or "AI hỗ trợ thất bại.")


@router.get("/api/blog/ai-drafts")
def ai_drafts_list(db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    return success(blog_ai.list_drafts(db))


@router.get("/api/blog/ai-drafts/{draft_id}")
def ai_draft_detail(draft_id: str, db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    draft = blog_ai.get_draft_detail(db, draft_id)
    if not draft:
        raise_error(404, "Không tìm thấy AI draft")
    return success(draft)


def _run_ai_draft_job(bind, draft_id: str) -> None:
    job_session = sessionmaker(bind=bind, autoflush=False, expire_on_commit=False)()
    try:
        blog_ai.process_ai_draft(job_session, draft_id)
    finally:
        job_session.close()


@router.post("/api/blog/ai-drafts")
def ai_drafts_create(
    background_tasks: BackgroundTasks,
    body: dict = Body(default={}),
    db: Session = Depends(get_db),
    _ctx: AuthContext = Depends(require_blog_admin),
):
    data = body or {}
    if not str(data.get("keyword") or "").strip():
        raise_error(400, "Thiếu từ khóa & điểm nổi bật.")
    record = blog_ai.create_draft_record(db, data)
    background_tasks.add_task(_run_ai_draft_job, db.get_bind(), record["id"])
    return success({"id": record["id"], "status": record["status"]})


@router.get("/api/blog/posts")
def admin_list_posts(request: Request, db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    status = str(request.query_params.get("status") or "").strip() or None
    category_slug = str(request.query_params.get("category") or "").strip() or None
    return success(articles.list_posts(db, status=status, category_slug=category_slug))


@router.post("/api/blog/posts/suggest")
def admin_suggest_post(body: dict = Body(default={}), db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    return success(articles.suggest_for_post(db, body or {}))


@router.post("/api/blog/posts/import-markdown")
@router.post("/api/blog/import-markdown")
def admin_import_markdown(body: dict = Body(default={}), db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    markdown = body.get("markdown")
    author_id = body.get("authorId") or body.get("author_id")
    if not markdown or not author_id:
        raise_error(400, "Thiếu markdown hoặc authorId")
    try:
        post = articles.import_markdown_post(
            db,
            str(markdown),
            {"author_id": author_id, "category_id": body.get("categoryId") or body.get("category_id")},
        )
    except ValueError as exc:
        raise_error(400, str(exc))
    return success(post)


@router.post("/api/blog/posts")
def admin_create_post(body: dict = Body(default={}), db: Session = Depends(get_db), ctx: AuthContext = Depends(require_blog_admin)):
    post = articles.create_blog_post(db, map_post_body(body or {}), ctx.user.id)
    return success(post)


@router.get("/api/blog/posts/{post_id}")
def admin_get_post(post_id: str, db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    post = articles.get_post_by_id(db, post_id)
    if not post:
        raise_error(404, "Không tìm thấy bài viết")
    return success(post)


@router.put("/api/blog/posts/{post_id}")
def admin_update_post(post_id: str, body: dict = Body(default={}), db: Session = Depends(get_db), ctx: AuthContext = Depends(require_blog_admin)):
    post = articles.update_blog_post(db, post_id, map_post_body(body or {}), ctx.user.id)
    if not post:
        raise_error(404, "Không tìm thấy bài viết")
    return success(post)


@router.delete("/api/blog/posts/{post_id}")
def admin_delete_post(post_id: str, db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    if not articles.delete_blog_post(db, post_id):
        raise_error(404, "Không tìm thấy bài viết")
    return success()


@router.post("/api/blog/posts/{post_id}/audit")
def admin_audit_post(post_id: str, db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    audit = articles.audit_post_by_id(db, post_id)
    if not audit:
        raise_error(404, "Không tìm thấy bài viết")
    return success(audit)


@router.post("/api/blog/posts/{post_id}/duplicate-check")
def admin_duplicate_check(post_id: str, db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    result = articles.duplicate_check_post_by_id(db, post_id)
    if not result:
        raise_error(404, "Không tìm thấy bài viết")
    return success(result)


@router.post("/api/blog/posts/{post_id}/publish")
def admin_publish_post(post_id: str, body: dict = Body(default={}), db: Session = Depends(get_db), ctx: AuthContext = Depends(require_blog_admin)):
    force = bool((body or {}).get("force"))
    result = articles.publish_post(db, post_id, force=force, actor_id=ctx.user.id)
    if not result:
        raise_error(404, "Không tìm thấy bài viết")
    if not result.get("ok"):
        return JSONResponse(
            status_code=422,
            content={"status": "error", "message": result.get("message"), "data": result},
        )
    return success(result)


@router.get("/api/blog/posts/{post_id}/revisions")
def admin_post_revisions(post_id: str, db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    return success(articles.list_revisions(db, post_id))


@router.get("/api/blog/posts/{post_id}/seo-audits")
def admin_post_seo_audits(post_id: str, db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    return success(articles.list_seo_audits(db, post_id))


@router.get("/api/blog/categories")
def admin_categories(db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    return success(articles.list_categories_with_count(db, public_only=False))


@router.post("/api/blog/categories")
def admin_create_category(body: dict = Body(default={}), db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    return success(articles.create_category(db, body or {}))


@router.put("/api/blog/categories/{category_id}")
def admin_update_category(category_id: str, body: dict = Body(default={}), db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    return success(articles.update_category(db, category_id, body or {}))


@router.get("/api/blog/tags")
def admin_tags(db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    return success(articles.list_tags(db))


@router.post("/api/blog/tags")
def admin_create_tag(body: dict = Body(default={}), db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    return success(articles.create_tag(db, body.get("name") if body else ""))


@router.get("/api/blog/authors")
def admin_authors(db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_blog_admin)):
    return success(articles.list_authors(db))
