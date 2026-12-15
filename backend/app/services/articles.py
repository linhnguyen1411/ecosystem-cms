from datetime import datetime
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..models import (
    Article,
    ArticleCategory,
    ArticleFaq,
    ArticleInternalLink,
    ArticleRevision,
    ArticleSeoAudit,
    ArticleTag,
    ArticleTagLink,
    User,
    utcnow,
)
from ..responses import raise_error
from .blog_content import (
    build_post_cta,
    category_slug_for_article_type,
    count_words,
    detect_article_type,
    estimate_reading_time,
    markdown_to_html,
    parse_markdown_import,
    parse_prompt_markdown,
    run_duplicate_check,
    run_seo_audit,
    slugify_tag,
    slugify_title,
    suggest_category_and_tags,
    suggest_internal_links,
    suggest_related_posts_from_published,
)
from .common import iso_or_none, parse_iso_datetime, slugify_agent_profile

ALLOWED_STATUSES = {"draft", "review", "published", "archived"}
UNSET = object()


class _AuthorCache:
    def __init__(self, db: Session):
        self.db = db

    def name_for(self, author_id: str | None) -> str | None:
        if not author_id:
            return None
        user = self.db.query(User).filter(User.id == author_id).first()
        if user and user.name:
            return user.name
        sample = (
            self.db.query(Article)
            .filter(Article.author_id == author_id, Article.author_name.isnot(None))
            .first()
        )
        if sample and sample.author_name:
            return sample.author_name
        return None


def _author_dict(author_id: str | None, author_name: str | None, cache: _AuthorCache | None = None) -> dict | None:
    if not author_id and not author_name:
        return None
    name = author_name or (cache.name_for(author_id) if cache else None) or author_id or ""
    slug = slugify_agent_profile(name or author_id or "author")
    return {"id": author_id or slug, "name": name, "slug": slug}


def _category_nested(category: ArticleCategory | None) -> dict | None:
    if not category:
        return None
    return {
        "id": category.id,
        "name": category.name,
        "slug": category.slug,
        "hubPath": category.hub_path,
        "legacyHubPath": category.legacy_hub_path,
    }


def serialize_category(category: ArticleCategory, post_count: int | None = None) -> dict:
    payload = {
        "id": category.id,
        "name": category.name,
        "slug": category.slug,
        "description": category.description,
        "hubPath": category.hub_path,
        "legacyHubPath": category.legacy_hub_path,
        "sortOrder": category.sort_order,
        "isActive": bool(category.is_active),
        "createdAt": iso_or_none(category.created_at),
        "updatedAt": iso_or_none(category.updated_at),
    }
    if post_count is not None:
        payload["postCount"] = post_count
    return payload


def serialize_tag(tag: ArticleTag) -> dict:
    return {
        "id": tag.id,
        "name": tag.name,
        "slug": tag.slug,
        "createdAt": iso_or_none(tag.created_at),
    }


def serialize_post(db: Session, article: Article, author_cache: _AuthorCache | None = None) -> dict:
    cache = author_cache or _AuthorCache(db)
    markdown = article.content_markdown or article.content or ""
    category = None
    if article.category_id:
        category = db.query(ArticleCategory).filter(ArticleCategory.id == article.category_id).first()
    tag_rows = (
        db.query(ArticleTag)
        .join(ArticleTagLink, ArticleTagLink.tag_id == ArticleTag.id)
        .filter(ArticleTagLink.article_id == article.id)
        .all()
    )
    faqs = (
        db.query(ArticleFaq)
        .filter(ArticleFaq.article_id == article.id)
        .order_by(ArticleFaq.sort_order.asc(), ArticleFaq.id.asc())
        .all()
    )
    links = (
        db.query(ArticleInternalLink)
        .filter(ArticleInternalLink.article_id == article.id)
        .order_by(ArticleInternalLink.sort_order.asc(), ArticleInternalLink.id.asc())
        .all()
    )
    return {
        "id": article.id,
        "title": article.title,
        "slug": article.slug,
        "excerpt": article.excerpt or "",
        "content": markdown,
        "contentMarkdown": markdown,
        "contentHtml": article.content_html,
        "metaTitle": article.meta_title or "",
        "metaDescription": article.meta_description or "",
        "canonicalUrl": article.canonical_url,
        "coverImage": article.cover_image,
        "status": article.status,
        "categoryId": article.category_id,
        "authorId": article.author_id,
        "publishedAt": iso_or_none(article.published_at),
        "readingTime": article.reading_time,
        "wordCount": article.word_count,
        "seoScore": article.seo_score,
        "contentQualityScore": article.content_quality_score,
        "sourceType": article.source_type,
        "primaryKeyword": article.primary_keyword,
        "secondaryKeywords": article.secondary_keywords if isinstance(article.secondary_keywords, list) else [],
        "targetIntent": article.target_intent,
        "cluster": article.cluster,
        "articleType": article.article_type,
        "isPillar": bool(article.is_pillar),
        "isIndexable": bool(article.is_indexable),
        "relatedSuggestions": article.related_suggestions if isinstance(article.related_suggestions, list) else [],
        "relatedPostIds": article.related_post_ids if isinstance(article.related_post_ids, list) else [],
        "createdAt": iso_or_none(article.created_at),
        "updatedAt": iso_or_none(article.updated_at),
        "category": _category_nested(category),
        "author": _author_dict(article.author_id, article.author_name, cache),
        "tags": [serialize_tag(tag) for tag in tag_rows],
        "faqs": [
            {
                "id": faq.id,
                "question": faq.question,
                "answer": faq.answer,
                "sortOrder": faq.sort_order,
            }
            for faq in faqs
        ],
        "internalLinks": [
            {
                "id": link.id,
                "label": link.label,
                "href": link.href,
                "sortOrder": link.sort_order,
                "isAuto": bool(link.is_auto),
            }
            for link in links
        ],
    }


def serialize_post_public(post: dict) -> dict:
    trimmed = dict(post)
    for key in ("content", "contentMarkdown", "contentHtml"):
        trimmed.pop(key, None)
    return trimmed


def _sort_posts(posts: list[Article]) -> list[Article]:
    def key(article: Article):
        published = article.published_at or article.updated_at or article.created_at
        updated = article.updated_at or article.created_at
        return (published, updated, article.id)

    return sorted(posts, key=key, reverse=True)


def list_posts(
    db: Session,
    *,
    status: str | None = None,
    category_slug: str | None = None,
    tag_slug: str | None = None,
    limit: int | None = None,
    public_only: bool = False,
    author_cache: _AuthorCache | None = None,
) -> list[dict]:
    query = db.query(Article)
    if public_only:
        status = "published"
    if status:
        query = query.filter(Article.status == status)
    if category_slug:
        category = db.query(ArticleCategory).filter(ArticleCategory.slug == category_slug).first()
        if not category:
            return []
        query = query.filter(Article.category_id == category.id)
    if tag_slug:
        tag = db.query(ArticleTag).filter(ArticleTag.slug == tag_slug).first()
        if not tag:
            return []
        query = query.join(ArticleTagLink, ArticleTagLink.article_id == Article.id).filter(
            ArticleTagLink.tag_id == tag.id
        )
    rows = _sort_posts(query.all())
    if public_only:
        rows = [row for row in rows if row.is_indexable is not False]
    if limit is not None and limit > 0:
        rows = rows[:limit]
    cache = author_cache or _AuthorCache(db)
    return [serialize_post(db, row, cache) for row in rows]


def get_post_by_id(db: Session, post_id: str, author_cache: _AuthorCache | None = None) -> dict | None:
    article = db.query(Article).filter(Article.id == post_id).first()
    if not article:
        return None
    return serialize_post(db, article, author_cache)


def get_post_by_slug(
    db: Session, slug: str, *, public_only: bool = False, author_cache: _AuthorCache | None = None
) -> dict | None:
    article = db.query(Article).filter(Article.slug == slug).first()
    if not article:
        return None
    if public_only and (article.status != "published" or not article.is_indexable):
        return None
    return serialize_post(db, article, author_cache)


def _existing_tag_ids(db: Session, tag_ids: list[str]) -> list[str]:
    ids = list(dict.fromkeys(str(item) for item in tag_ids if item))
    if not ids:
        return []
    rows = db.query(ArticleTag.id).filter(ArticleTag.id.in_(ids)).all()
    found = {row[0] for row in rows}
    return [tag_id for tag_id in ids if tag_id in found]


def _replace_tag_links(db: Session, article_id: str, tag_ids: list[str]) -> None:
    db.query(ArticleTagLink).filter(ArticleTagLink.article_id == article_id).delete(
        synchronize_session=False
    )
    for tag_id in _existing_tag_ids(db, tag_ids):
        existing = (
            db.query(ArticleTagLink)
            .filter(ArticleTagLink.article_id == article_id, ArticleTagLink.tag_id == tag_id)
            .first()
        )
        if not existing:
            db.add(ArticleTagLink(article_id=article_id, tag_id=tag_id))


def _faq_sort_value(faq: dict, index: int) -> int:
    value = faq.get("sortOrder", faq.get("sort_order", index))
    try:
        return int(value)
    except (TypeError, ValueError):
        return index


def _replace_faqs(db: Session, article_id: str, faqs: list[dict], *, suffix: str = "") -> None:
    db.query(ArticleFaq).filter(ArticleFaq.article_id == article_id).delete(synchronize_session=False)
    for index, faq in enumerate(faqs):
        if not isinstance(faq, dict):
            continue
        question = str(faq.get("question") or "").strip()
        answer = str(faq.get("answer") or "").strip()
        if not question and not answer:
            continue
        db.add(
            ArticleFaq(
                id=f"{article_id}-faq-{index + 1}{suffix}",
                article_id=article_id,
                question=question,
                answer=answer,
                sort_order=_faq_sort_value(faq, index),
            )
        )


def _replace_internal_links(db: Session, article_id: str, links: list[dict], *, suffix: str = "") -> None:
    db.query(ArticleInternalLink).filter(ArticleInternalLink.article_id == article_id).delete(
        synchronize_session=False
    )
    for index, link in enumerate(links):
        if not isinstance(link, dict):
            continue
        label = str(link.get("label") or "").strip()
        href = str(link.get("href") or "").strip()
        if not label or not href:
            continue
        sort_value = link.get("sortOrder", link.get("sort_order", index))
        try:
            sort_order = int(sort_value)
        except (TypeError, ValueError):
            sort_order = index
        db.add(
            ArticleInternalLink(
                id=f"{article_id}-link-{index + 1}{suffix}",
                article_id=article_id,
                label=label,
                href=href,
                sort_order=sort_order,
                is_auto=bool(link.get("isAuto", link.get("is_auto", False))),
            )
        )


def save_revision(db: Session, article_id: str, snapshot: dict, note: str | None, created_by: str | None) -> ArticleRevision:
    now = utcnow()
    revision = ArticleRevision(
        id=f"rev-{article_id}-{int(now.timestamp() * 1000)}",
        article_id=article_id,
        snapshot=snapshot,
        note=note,
        created_by=created_by,
        created_at=now,
    )
    db.add(revision)
    return revision


def sync_tags_by_names(db: Session, names: list[str], *, commit: bool = True) -> list[str]:
    ids: list[str] = []
    for name in names:
        cleaned = str(name or "").strip()
        slug = slugify_tag(cleaned)
        if not cleaned or not slug:
            continue
        tag_id = f"tag-{slug}"
        existing = db.query(ArticleTag).filter(ArticleTag.slug == slug).first()
        if existing:
            existing.name = cleaned
            ids.append(existing.id)
        else:
            db.add(ArticleTag(id=tag_id, name=cleaned, slug=slug, created_at=utcnow()))
            ids.append(tag_id)
    if commit:
        db.commit()
    return list(dict.fromkeys(ids))


def audit_serialized_post(post: dict) -> dict:
    cta = build_post_cta(
        post.get("title") or "",
        primary_keyword=post.get("primaryKeyword"),
        tags=[tag["name"] for tag in post.get("tags") or []],
        category_name=(post.get("category") or {}).get("name"),
        content_text=post.get("contentMarkdown") or post.get("content") or "",
    )
    return run_seo_audit(
        title=post.get("title") or "",
        slug=post.get("slug") or "",
        excerpt=post.get("excerpt") or "",
        content_markdown=post.get("contentMarkdown") or post.get("content") or "",
        meta_title=post.get("metaTitle") or "",
        meta_description=post.get("metaDescription") or "",
        canonical_url=post.get("canonicalUrl"),
        primary_keyword=post.get("primaryKeyword"),
        faq_count=len(post.get("faqs") or []),
        cta_generated=bool(cta.get("leadIntent")),
        related_post_count=len(post.get("relatedPostIds") or []),
        tag_count=len(post.get("tags") or []),
        target_intent=post.get("targetIntent") or cta.get("leadIntent"),
    )


def persist_seo_audit(db: Session, article_id: str, audit: dict) -> None:
    now = utcnow()
    db.add(
        ArticleSeoAudit(
            id=f"audit-{article_id}-{int(now.timestamp() * 1000)}-{now.microsecond % 1000}",
            article_id=article_id,
            passed=bool(audit.get("passed")),
            score=int(audit.get("score") or 0),
            results=audit.get("checks") or [],
            warnings=audit.get("warnings") or [],
            errors=audit.get("errors") or [],
            created_at=now,
        )
    )
    article = db.query(Article).filter(Article.id == article_id).first()
    if article:
        article.seo_score = int(audit.get("score") or 0)
        article.content_quality_score = int(audit.get("score") or 0)
        article.updated_at = utcnow()
    db.commit()


def _normalize_status(value: Any, *, fallback: str = "draft") -> str:
    text = str(value or "").strip().lower()
    if text not in ALLOWED_STATUSES:
        raise_error(400, "Trạng thái bài viết không hợp lệ.")
    return text or fallback


def _resolve_author_name(db: Session, author_id: str | None) -> str | None:
    if not author_id:
        return None
    user = db.query(User).filter(User.id == author_id).first()
    if user and user.name:
        return user.name
    sample = (
        db.query(Article)
        .filter(Article.author_id == author_id, Article.author_name.isnot(None))
        .first()
    )
    if sample and sample.author_name:
        return sample.author_name
    return None


def create_blog_post(db: Session, payload: dict, actor_id: str | None = None) -> dict:
    title = str(payload.get("title") or "").strip()
    if not title:
        raise_error(400, "Thiếu tiêu đề bài viết.")
    slug = str(payload.get("slug") or "").strip() or slugify_title(title)
    if not slug:
        raise_error(400, "Thiếu slug bài viết.")
    post_id = f"blog-{slug}"
    existing = db.query(Article).filter(or_(Article.id == post_id, Article.slug == slug)).first()
    if existing:
        raise_error(409, "Slug hoặc ID bài viết đã tồn tại — hãy đổi slug hoặc mở bài cũ để sửa.")

    markdown = str(payload.get("content_markdown") or payload.get("content") or "")
    html = str(payload.get("content_html") or markdown_to_html(markdown))
    word_count = count_words(markdown)
    reading_time = estimate_reading_time(word_count)
    status_raw = payload.get("status")
    status = _normalize_status(status_raw) if status_raw not in (None, "") else "draft"

    published_at = None
    if status == "published":
        parsed_published = parse_iso_datetime(payload.get("published_at"))
        published_at = parsed_published or utcnow()

    canonical_url = payload.get("canonical_url")
    cover_image = payload.get("cover_image")
    category_id = payload.get("category_id") or None
    author_id = payload.get("author_id") or None
    author_name = _resolve_author_name(db, author_id)

    article = Article(
        id=post_id,
        site_key="bds",
        kind="blog",
        title=title,
        slug=slug,
        excerpt=str(payload.get("excerpt") or ""),
        content=markdown,
        content_markdown=markdown,
        content_html=html,
        meta_title=str(payload.get("meta_title") or ""),
        meta_description=str(payload.get("meta_description") or ""),
        canonical_url=str(canonical_url).strip() if canonical_url else None,
        cover_image=str(cover_image).strip() if cover_image else None,
        status=status,
        category_id=category_id,
        author_id=author_id,
        author_name=author_name,
        published_at=published_at,
        reading_time=reading_time,
        word_count=word_count,
        source_type=str(payload.get("source_type") or "manual"),
        primary_keyword=payload.get("primary_keyword") or None,
        secondary_keywords=payload.get("secondary_keywords") if isinstance(payload.get("secondary_keywords"), list) else [],
        target_intent=payload.get("target_intent") or None,
        cluster=payload.get("cluster") or None,
        article_type=payload.get("article_type") or None,
        is_pillar=bool(payload.get("is_pillar")) if payload.get("is_pillar") is not None else False,
        is_indexable=bool(payload.get("is_indexable")) if payload.get("is_indexable") is not None else True,
        related_suggestions=payload.get("related_suggestions") if isinstance(payload.get("related_suggestions"), list) else [],
        related_post_ids=payload.get("related_post_ids") if isinstance(payload.get("related_post_ids"), list) else [],
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(article)
    db.flush()

    tag_ids = payload.get("tag_ids")
    if isinstance(tag_ids, list) and tag_ids:
        _replace_tag_links(db, post_id, tag_ids)
    faqs = payload.get("faqs")
    if isinstance(faqs, list) and faqs:
        _replace_faqs(db, post_id, faqs)
    internal_links = payload.get("internal_links")
    if isinstance(internal_links, list) and internal_links:
        _replace_internal_links(db, post_id, internal_links)
    db.commit()

    post = serialize_post(db, article)
    audit = audit_serialized_post(post)
    persist_seo_audit(db, post_id, audit)
    db.refresh(article)
    return serialize_post(db, article)


def update_blog_post(db: Session, post_id: str, payload: dict, actor_id: str | None = None) -> dict | None:
    article = db.query(Article).filter(Article.id == post_id).first()
    if not article:
        return None

    if not payload.get("skip_revision"):
        save_revision(db, post_id, serialize_post(db, article), "auto-save", actor_id)

    next_status = article.status
    if payload.get("status") is not None:
        next_status = _normalize_status(payload.get("status"))

    published_at = article.published_at
    raw_published_at = payload.get("published_at")
    has_published_at_input = raw_published_at not in (None, "")
    if next_status == "draft":
        published_at = None
    elif has_published_at_input:
        parsed_published = parse_iso_datetime(raw_published_at)
        if parsed_published:
            published_at = parsed_published
        elif next_status == "published" and not published_at:
            published_at = utcnow()
    elif next_status == "published" and not published_at:
        published_at = utcnow()

    markdown = str(payload.get("content_markdown") or article.content_markdown or article.content or "")
    html = str(payload.get("content_html") or markdown_to_html(markdown))
    word_count = count_words(markdown)
    reading_time = estimate_reading_time(word_count)

    new_slug = payload.get("slug")
    if new_slug is not None:
        new_slug = str(new_slug).strip() or article.slug
        if new_slug != article.slug:
            conflict = db.query(Article).filter(Article.slug == new_slug, Article.id != post_id).first()
            if conflict:
                raise_error(409, "Slug đã được bài khác sử dụng — hãy đổi slug.")
            article.slug = new_slug

    article.title = payload["title"] if payload.get("title") is not None else article.title
    article.excerpt = payload["excerpt"] if payload.get("excerpt") is not None else article.excerpt
    article.content = markdown
    article.content_markdown = markdown
    article.content_html = html
    article.meta_title = payload["meta_title"] if payload.get("meta_title") is not None else article.meta_title
    article.meta_description = (
        payload["meta_description"] if payload.get("meta_description") is not None else article.meta_description
    )
    article.status = next_status
    article.published_at = published_at
    article.reading_time = reading_time
    article.word_count = word_count

    if "canonical_url" in payload:
        value = payload.get("canonical_url")
        article.canonical_url = str(value).strip() if value else None
    if "cover_image" in payload:
        value = payload.get("cover_image")
        article.cover_image = str(value).strip() if value else None
    if payload.get("category_id") is not None:
        article.category_id = payload.get("category_id")
    if payload.get("author_id") is not None:
        new_author_id = payload.get("author_id")
        if new_author_id != article.author_id:
            article.author_id = new_author_id
            article.author_name = _resolve_author_name(db, new_author_id)
    if payload.get("source_type") is not None:
        article.source_type = payload.get("source_type")
    if "primary_keyword" in payload:
        article.primary_keyword = payload.get("primary_keyword")
    if payload.get("secondary_keywords") is not None:
        article.secondary_keywords = payload.get("secondary_keywords")
    if "target_intent" in payload:
        article.target_intent = payload.get("target_intent")
    if "cluster" in payload:
        article.cluster = payload.get("cluster")
    if "article_type" in payload:
        article.article_type = payload.get("article_type")
    if payload.get("is_pillar") is not None:
        article.is_pillar = bool(payload.get("is_pillar"))
    if payload.get("is_indexable") is not None:
        article.is_indexable = bool(payload.get("is_indexable"))
    if payload.get("related_suggestions") is not None:
        article.related_suggestions = payload.get("related_suggestions")
    if payload.get("related_post_ids") is not None:
        article.related_post_ids = payload.get("related_post_ids")
    article.updated_at = utcnow()
    db.flush()

    if payload.get("tag_ids") is not None:
        _replace_tag_links(db, post_id, payload.get("tag_ids") or [])
    if payload.get("faqs") is not None:
        suffix = f"-{int(utcnow().timestamp() * 1000) % 100000}"
        _replace_faqs(db, post_id, payload.get("faqs") or [], suffix=suffix)
    if payload.get("internal_links") is not None:
        suffix = f"-{int(utcnow().timestamp() * 1000) % 100000}"
        _replace_internal_links(db, post_id, payload.get("internal_links") or [], suffix=suffix)
    db.commit()

    post = get_post_by_id(db, post_id)
    if post:
        audit = audit_serialized_post(post)
        persist_seo_audit(db, post_id, audit)
        db.expire_all()
        post = get_post_by_id(db, post_id)
    return post


def delete_blog_post(db: Session, post_id: str) -> bool:
    article = db.query(Article).filter(Article.id == post_id).first()
    if not article:
        return False
    for model in (ArticleTagLink, ArticleFaq, ArticleInternalLink, ArticleRevision, ArticleSeoAudit):
        db.query(model).filter(model.article_id == post_id).delete(synchronize_session=False)
    db.delete(article)
    db.commit()
    return True


def import_markdown_post(
    db: Session,
    raw: str,
    defaults: dict,
) -> dict:
    parsed = parse_markdown_import(raw)
    if not parsed.get("title"):
        raise ValueError("Thiếu title trong frontmatter hoặc nội dung")
    frontmatter = parsed.get("frontmatter") or {}
    article_type = (
        defaults.get("article_type")
        or str(frontmatter.get("articleType") or frontmatter.get("article_type") or "").strip()
        or detect_article_type(f"{parsed['title']} {parsed.get('primaryKeyword') or ''}", parsed["contentMarkdown"])
        or None
    )
    suggestions = suggest_category_and_tags(
        parsed["title"], parsed.get("primaryKeyword") or None, parsed["contentMarkdown"]
    )
    category_id = defaults.get("category_id") or None
    if not category_id and parsed.get("categorySlug"):
        category = (
            db.query(ArticleCategory)
            .filter(
                or_(
                    ArticleCategory.slug == parsed["categorySlug"],
                    ArticleCategory.legacy_hub_path == f"/{parsed['categorySlug']}",
                )
            )
            .first()
        )
        category_id = category.id if category else None
    if not category_id and article_type:
        mapped_slug = category_slug_for_article_type(article_type)
        if mapped_slug:
            category = db.query(ArticleCategory).filter(ArticleCategory.slug == mapped_slug).first()
            category_id = category.id if category else None
    if not category_id and suggestions["categories"]:
        slug = suggestions["categories"][0]["categorySlug"]
        category = db.query(ArticleCategory).filter(ArticleCategory.slug == slug).first()
        category_id = category.id if category else None
    if not category_id:
        fallback = db.query(ArticleCategory).order_by(ArticleCategory.sort_order.asc()).first()
        category_id = fallback.id if fallback else None
    if not category_id:
        raise ValueError("Chưa có chuyên mục — hãy tạo chuyên mục trước.")

    tag_names = parsed.get("tagNames") or [tag["name"] for tag in suggestions["tags"]]
    tag_ids = sync_tags_by_names(db, tag_names)
    status = parsed.get("status") if parsed.get("status") in ALLOWED_STATUSES else "draft"

    payload = {
        "title": parsed["title"],
        "slug": parsed["slug"],
        "excerpt": parsed["excerpt"],
        "content": parsed["contentMarkdown"],
        "content_markdown": parsed["contentMarkdown"],
        "content_html": parsed["contentHtml"],
        "meta_title": parsed["metaTitle"],
        "meta_description": parsed["metaDescription"],
        "cover_image": parsed.get("coverImage"),
        "status": status,
        "category_id": category_id,
        "author_id": defaults.get("author_id"),
        "tag_ids": tag_ids,
        "faqs": parsed.get("faqs") or [],
        "source_type": "imported",
        "primary_keyword": parsed.get("primaryKeyword") or None,
        "target_intent": parsed.get("targetIntent") or None,
        "article_type": article_type or None,
    }
    return create_blog_post(db, payload)


def audit_post_by_id(db: Session, post_id: str) -> dict | None:
    post = get_post_by_id(db, post_id)
    if not post:
        return None
    audit = audit_serialized_post(post)
    persist_seo_audit(db, post_id, audit)
    return audit


def _published_for_duplicate(db: Session) -> tuple[list[dict], list[dict]]:
    rows = (
        db.query(Article)
        .filter(Article.status == "published")
        .all()
    )
    rows = _sort_posts(rows)
    cache = _AuthorCache(db)
    serialized = [serialize_post(db, row, cache) for row in rows]
    plain = [
        {
            "id": post["id"],
            "slug": post["slug"],
            "title": post["title"],
            "metaTitle": post["metaTitle"],
            "metaDescription": post["metaDescription"],
            "content": post.get("contentMarkdown") or post.get("content") or "",
        }
        for post in serialized
    ]
    return serialized, plain


def duplicate_check_post_by_id(db: Session, post_id: str) -> dict | None:
    post = get_post_by_id(db, post_id)
    if not post:
        return None
    _, published = _published_for_duplicate(db)
    return run_duplicate_check(
        {
            "id": post["id"],
            "slug": post["slug"],
            "title": post["title"],
            "metaTitle": post["metaTitle"],
            "metaDescription": post["metaDescription"],
            "contentMarkdown": post.get("contentMarkdown") or post.get("content") or "",
        },
        published,
    )


def publish_post(db: Session, post_id: str, force: bool = False, actor_id: str | None = None) -> dict | None:
    post_exists = db.query(Article).filter(Article.id == post_id).first()
    if not post_exists:
        return None
    duplicate = duplicate_check_post_by_id(db, post_id)
    audit = audit_post_by_id(db, post_id)
    if not force and duplicate and not duplicate.get("passed"):
        return {
            "ok": False,
            "duplicate": duplicate,
            "audit": audit,
            "message": "Nội dung trùng bài đã publish — chỉnh lại hoặc dùng Force publish.",
        }
    post = update_blog_post(db, post_id, {"status": "published", "skip_revision": True}, actor_id)
    return {"ok": True, "post": post, "duplicate": duplicate, "audit": audit}


def suggest_for_post(db: Session, data: dict) -> dict:
    title = str(data.get("title") or "")
    content = str(data.get("content") or "")
    primary_keyword = data.get("primaryKeyword") or data.get("primary_keyword")
    category_slug = data.get("categorySlug") or data.get("category_slug")
    exclude_post_id = data.get("excludePostId") or data.get("exclude_post_id")
    suggestions = suggest_category_and_tags(title, primary_keyword, content)
    published = list_posts(db, status="published", limit=50)
    related = [
        {
            "title": post["title"],
            "slug": post["slug"],
            "categorySlug": (post.get("category") or {}).get("slug"),
        }
        for post in published
        if post["id"] != exclude_post_id
    ]
    links = suggest_internal_links(
        title=title,
        content=content,
        category_slug=category_slug,
        related_posts=related,
    )
    return {**suggestions, "internalLinks": links}


def list_categories_with_count(db: Session, public_only: bool = False) -> list[dict]:
    categories = (
        db.query(ArticleCategory)
        .filter(ArticleCategory.is_active.is_(True))
        .order_by(ArticleCategory.sort_order.asc(), ArticleCategory.name.asc())
        .all()
    )
    count_query = db.query(Article.category_id, func.count(Article.id))
    if public_only:
        count_query = count_query.filter(Article.status == "published", Article.is_indexable.is_(True))
    counts = {row[0]: int(row[1]) for row in count_query.group_by(Article.category_id).all()}
    result = [serialize_category(category, counts.get(category.id, 0)) for category in categories]
    if public_only:
        result = [item for item in result if item["postCount"] > 0]
    return result


def create_category(db: Session, data: dict) -> dict:
    name = str(data.get("name") or "").strip()
    if not name:
        raise_error(400, "Thiếu tên chuyên mục.")
    slug = str(data.get("slug") or "").strip() or slugify_tag(name)
    if not slug:
        raise_error(400, "Thiếu slug chuyên mục.")
    existing = db.query(ArticleCategory).filter(or_(ArticleCategory.id == f"cat-{slug}", ArticleCategory.slug == slug)).first()
    if existing:
        raise_error(409, "Slug chuyên mục đã tồn tại.")
    category = ArticleCategory(
        id=f"cat-{slug}",
        site_key="bds",
        name=name,
        slug=slug,
        description=str(data.get("description") or "").strip() or None,
        hub_path=str(data.get("hubPath") or data.get("hub_path") or f"/tin-tuc/chuyen-muc/{slug}"),
        legacy_hub_path=str(data.get("legacyHubPath") or data.get("legacy_hub_path") or "").strip() or None,
        sort_order=int(data.get("sortOrder", data.get("sort_order", 99)) or 0),
        is_active=True,
        created_at=utcnow(),
        updated_at=utcnow(),
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return serialize_category(category, 0)


def update_category(db: Session, category_id: str, data: dict) -> dict:
    category = db.query(ArticleCategory).filter(ArticleCategory.id == category_id).first()
    if not category:
        raise_error(404, "Không tìm thấy chuyên mục.")
    raw = data or {}
    if "name" in raw and raw["name"] is not None:
        category.name = str(raw["name"]).strip() or category.name
    if ("slug" in raw and raw["slug"] is not None) or ("slug" in raw):
        new_slug = str(raw.get("slug") or "").strip()
        if new_slug and new_slug != category.slug:
            conflict = db.query(ArticleCategory).filter(
                ArticleCategory.slug == new_slug, ArticleCategory.id != category_id
            ).first()
            if conflict:
                raise_error(409, "Slug chuyên mục đã tồn tại.")
            category.slug = new_slug
    if "description" in raw:
        value = raw.get("description")
        category.description = str(value).strip() if value else None
    for camel, snake, attr in (
        ("hubPath", "hub_path", "hub_path"),
        ("legacyHubPath", "legacy_hub_path", "legacy_hub_path"),
    ):
        if camel in raw or snake in raw:
            value = raw.get(camel, raw.get(snake))
            if value is not None:
                text = str(value).strip()
                if attr == "hub_path":
                    category.hub_path = text
                else:
                    category.legacy_hub_path = text or None
    if "sortOrder" in raw or "sort_order" in raw:
        value = raw.get("sortOrder", raw.get("sort_order"))
        try:
            category.sort_order = int(value)
        except (TypeError, ValueError):
            pass
    if "isActive" in raw or "is_active" in raw:
        value = raw.get("isActive", raw.get("is_active"))
        if value is not None:
            category.is_active = bool(value)
    category.updated_at = utcnow()
    db.commit()
    db.refresh(category)
    post_count = db.query(func.count(Article.id)).filter(Article.category_id == category.id).scalar() or 0
    return serialize_category(category, int(post_count))


def list_tags(db: Session) -> list[dict]:
    tags = db.query(ArticleTag).order_by(ArticleTag.name.asc()).all()
    return [serialize_tag(tag) for tag in tags]


def create_tag(db: Session, name: str) -> dict:
    cleaned = str(name or "").strip()
    if not cleaned:
        raise_error(400, "Thiếu tên tag.")
    slug = slugify_tag(cleaned)
    if not slug:
        raise_error(400, "Tên tag không hợp lệ.")
    tag = db.query(ArticleTag).filter(ArticleTag.slug == slug).first()
    if tag:
        tag.name = cleaned
    else:
        tag = ArticleTag(id=f"tag-{slug}", name=cleaned, slug=slug, created_at=utcnow())
        db.add(tag)
    db.commit()
    db.refresh(tag)
    return serialize_tag(tag)


def list_authors(db: Session) -> list[dict]:
    authors: dict[str, dict] = {}
    articles = (
        db.query(Article.author_id, Article.author_name)
        .filter(Article.author_id.isnot(None))
        .all()
    )
    for author_id, author_name in articles:
        if not author_id or author_id in authors:
            continue
        name = author_name or author_id
        authors[author_id] = {
            "id": author_id,
            "name": name,
            "slug": slugify_agent_profile(name),
            "bio": None,
            "avatarUrl": None,
        }
    users = (
        db.query(User)
        .filter(User.status == "active", User.role.in_(("owner", "super_admin", "company", "team_lead")))
        .all()
    )
    for user in users:
        if user.id in authors:
            continue
        authors[user.id] = {
            "id": user.id,
            "name": user.name or user.email,
            "slug": user.public_slug or slugify_agent_profile(user.name or user.email),
            "bio": user.bio,
            "avatarUrl": user.avatar_url,
        }
    return sorted(authors.values(), key=lambda item: item["name"].lower())


def parse_markdown_for_editor(db: Session, raw: str, category_id: str | None = None) -> dict:
    parsed = parse_prompt_markdown(raw)
    for name in parsed.get("tagNames") or []:
        create_tag(db, name)
    all_tags = list_tags(db)
    tag_ids = [
        tag["id"]
        for tag in all_tags
        if any(
            name.lower() == tag["name"].lower() or name.lower() == tag["slug"].replace("-", " ")
            for name in parsed.get("tagNames") or []
        )
    ]
    published, published_plain = _published_for_duplicate(db)
    cta = build_post_cta(
        parsed["title"],
        primary_keyword=parsed.get("primaryKeyword"),
        tags=parsed.get("tagNames") or [],
        content_text=parsed["contentMarkdown"],
    )
    suggested_related = suggest_related_posts_from_published(
        published,
        {
            "categoryId": category_id,
            "tagIds": tag_ids,
            "tagNames": parsed.get("tagNames") or [],
            "primaryKeyword": parsed.get("primaryKeyword"),
            "relatedSuggestions": parsed.get("relatedSuggestions") or [],
        },
    )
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
        target_intent=cta.get("leadIntent"),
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
        "primaryKeyword": parsed.get("primaryKeyword"),
        "coverImage": parsed.get("coverImage"),
        "tagNames": parsed.get("tagNames") or [],
        "tagIds": tag_ids,
        "markdown": parsed["contentMarkdown"],
        "faqs": parsed.get("faqs") or [],
        "relatedSuggestions": parsed.get("relatedSuggestions") or [],
        "suggestedRelated": suggested_related,
        "cta": cta,
        "cleanWarnings": parsed.get("cleanWarnings") or [],
        "audit": audit,
        "duplicate": duplicate,
    }


def preview_checks(db: Session, body: dict) -> dict:
    markdown = str(body.get("content") or body.get("contentMarkdown") or "")
    faqs = body.get("faqs") if isinstance(body.get("faqs"), list) else []
    audit = run_seo_audit(
        title=str(body.get("title") or ""),
        slug=str(body.get("slug") or ""),
        excerpt=str(body.get("excerpt") or ""),
        content_markdown=markdown,
        meta_title=str(body.get("metaTitle") or ""),
        meta_description=str(body.get("metaDescription") or ""),
        primary_keyword=body.get("primaryKeyword"),
        faq_count=len(faqs),
    )
    _, published_plain = _published_for_duplicate(db)
    duplicate = run_duplicate_check(
        {
            "id": body.get("excludePostId"),
            "slug": body.get("slug"),
            "title": body.get("title"),
            "metaTitle": body.get("metaTitle"),
            "metaDescription": body.get("metaDescription"),
            "contentMarkdown": markdown,
        },
        published_plain,
    )
    return {"audit": audit, "duplicate": duplicate}


def list_revisions(db: Session, post_id: str) -> list[dict]:
    rows = (
        db.query(ArticleRevision)
        .filter(ArticleRevision.article_id == post_id)
        .order_by(ArticleRevision.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": row.id,
            "postId": row.article_id,
            "snapshot": row.snapshot,
            "note": row.note,
            "createdBy": row.created_by,
            "createdAt": iso_or_none(row.created_at),
        }
        for row in rows
    ]


def list_seo_audits(db: Session, post_id: str) -> list[dict]:
    rows = (
        db.query(ArticleSeoAudit)
        .filter(ArticleSeoAudit.article_id == post_id)
        .order_by(ArticleSeoAudit.created_at.desc())
        .limit(10)
        .all()
    )
    return [
        {
            "id": row.id,
            "postId": row.article_id,
            "passed": bool(row.passed),
            "score": row.score,
            "results": row.results or [],
            "warnings": row.warnings or [],
            "errors": row.errors or [],
            "createdAt": iso_or_none(row.created_at),
        }
        for row in rows
    ]
