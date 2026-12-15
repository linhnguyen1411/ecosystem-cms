import base64
import html
import math
import re
import secrets
import unicodedata
from pathlib import Path

from ..config import get_settings
from .common import slugify_value

EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
PHONE_RE = re.compile(r"(?:\+?84|0)(?:\s*\d){8,10}")
BAD_COVER_RE = re.compile(r"google\.com/search|example\.com|^#$", re.I)
STRIP_SECTIONS = (
    re.compile(r"^##\s*CTA\s*$", re.I | re.M),
    re.compile(r"^##\s*Bài viết liên quan\s*$", re.I | re.M),
    re.compile(r"^##\s*Liên hệ\s*$", re.I | re.M),
)


def slugify_tag(value: str) -> str:
    text = _strip_accents(str(value or ""))
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def _strip_accents(value: str) -> str:
    value = value.lower().replace("đ", "d")
    normalized = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def slugify_title(title: str) -> str:
    return slugify_tag(title)


def count_words(text: str) -> int:
    cleaned = re.sub(r"[#*_\[\]()]", " ", str(text or ""))
    return len([word for word in re.split(r"\s+", cleaned) if word])


def estimate_reading_time(word_count: int) -> int:
    return max(1, math.ceil(word_count / 200))


def strip_markdown(markdown: str) -> str:
    text = str(markdown or "")
    text = re.sub(r"^---[\s\S]*?---\n?", "", text, count=1, flags=re.M)
    text = re.sub(r"```[\s\S]*?```", " ", text)
    text = re.sub(r"`[^`]+`", " ", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.M)
    text = re.sub(r"[*_~]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _safe_url(url: str) -> str:
    value = str(url or "").strip()
    if not value:
        return ""
    lowered = value.lower()
    if lowered.startswith(("/", "http://", "https://", "mailto:", "tel:", "#")):
        return value
    return ""


def _render_inline(text: str) -> str:
    placeholders: list[str] = []

    def stash(fragment: str) -> str:
        placeholders.append(fragment)
        return f"\x00{len(placeholders) - 1}\x00"

    escaped = html.escape(text, quote=False)

    def code_repl(match: re.Match) -> str:
        return stash(f"<code>{match.group(1)}</code>")

    escaped = re.sub(r"`([^`]+)`", code_repl, escaped)

    def image_repl(match: re.Match) -> str:
        alt = match.group(1)
        src = _safe_url(match.group(2))
        if not src:
            return alt
        return stash(f'<img src="{html.escape(src, quote=True)}" alt="{html.escape(alt, quote=True)}" />')

    escaped = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", image_repl, escaped)

    def link_repl(match: re.Match) -> str:
        label = match.group(1)
        href = _safe_url(match.group(2))
        if not href:
            return label
        return stash(f'<a href="{html.escape(href, quote=True)}">{label}</a>')

    escaped = re.sub(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)", link_repl, escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"__([^_]+)__", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", escaped)
    escaped = re.sub(r"(?<!_)_([^_\n]+)_(?!_)", r"<em>\1</em>", escaped)
    for index, fragment in enumerate(placeholders):
        escaped = escaped.replace(f"\x00{index}\x00", fragment)
    return escaped


def markdown_to_html(markdown: str) -> str:
    lines = str(markdown or "").replace("\r\n", "\n").split("\n")
    out: list[str] = []
    i = 0
    paragraph: list[str] = []

    def flush_paragraph() -> None:
        if not paragraph:
            return
        out.append(f"<p>{'<br />'.join(_render_inline(line) for line in paragraph)}</p>")
        paragraph.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if stripped.startswith("```"):
            flush_paragraph()
            code_lines = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            out.append(f"<pre><code>{html.escape(chr(10).join(code_lines), quote=False)}</code></pre>")
            continue
        if not stripped:
            flush_paragraph()
            i += 1
            continue
        heading = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading:
            flush_paragraph()
            level = len(heading.group(1))
            out.append(f"<h{level}>{_render_inline(heading.group(2).strip())}</h{level}>")
            i += 1
            continue
        if re.match(r"^(?:-{3,}|\*{3,}|_{3,})$", stripped):
            flush_paragraph()
            out.append("<hr />")
            i += 1
            continue
        if stripped.startswith(">"):
            flush_paragraph()
            quote_lines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip()[1:].strip())
                i += 1
            out.append(f"<blockquote><p>{'<br />'.join(_render_inline(q) for q in quote_lines)}</p></blockquote>")
            continue
        unordered = re.match(r"^\s*[-*+]\s+(.+)$", line)
        ordered = re.match(r"^\s*\d+\.\s+(.+)$", line)
        if unordered or ordered:
            flush_paragraph()
            tag = "ul" if unordered else "ol"
            pattern = r"^\s*[-*+]\s+(.+)$" if unordered else r"^\s*\d+\.\s+(.+)$"
            items = []
            while i < len(lines):
                item_match = re.match(pattern, lines[i])
                if not item_match:
                    break
                items.append(f"<li>{_render_inline(item_match.group(1).strip())}</li>")
                i += 1
            out.append(f"<{tag}>{''.join(items)}</{tag}>")
            continue
        paragraph.append(stripped)
        i += 1

    flush_paragraph()
    return "\n".join(out)


def _parse_quoted(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def _parse_frontmatter_value(raw: str):
    text = raw.strip()
    if not text:
        return ""
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [_parse_quoted(part) for part in inner.split(",") if part.strip()]
    return _parse_quoted(text)


def parse_frontmatter(raw: str) -> tuple[dict, str]:
    text = str(raw or "").replace("\r\n", "\n")
    if not text.startswith("---"):
        return {}, text
    lines = text.split("\n")
    if lines[0].strip() != "---":
        return {}, text
    closing = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            closing = idx
            break
    if closing is None:
        return {}, text
    meta: dict = {}
    current_key: str | None = None
    for line in lines[1:closing]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        bullet = re.match(r"^-\s+(.+)$", stripped)
        if bullet and current_key:
            existing = meta.get(current_key)
            if not isinstance(existing, list):
                existing = []
            existing.append(_parse_quoted(bullet.group(1)))
            meta[current_key] = existing
            continue
        kv = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*):\s*(.*)$", stripped)
        if kv:
            key = kv.group(1)
            value = kv.group(2)
            if value.strip() == "":
                meta[key] = ""
                current_key = key
            else:
                meta[key] = _parse_frontmatter_value(value)
                current_key = None
            continue
    body = "\n".join(lines[closing + 1 :]).strip()
    return meta, body


def _extract_faqs_from_markdown(markdown: str) -> tuple[str, list[dict]]:
    match = re.search(r"^##\s*FAQ\s*$", markdown, re.I | re.M)
    if not match:
        return markdown, []
    body = markdown[: match.start()].strip()
    faq_section = markdown[match.end() :].strip()
    faqs: list[dict] = []
    blocks = re.split(r"\n(?=###\s)", faq_section)
    for index, block in enumerate(blocks):
        lines = block.strip().split("\n")
        heading = re.sub(r"^###\s*", "", lines[0], count=1).strip()
        answer = "\n".join(lines[1:]).strip()
        if heading and answer:
            faqs.append({"question": heading, "answer": answer, "sortOrder": index})
    return body, faqs


def _parse_tag_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        return [part.strip() for part in re.split(r"[,;|]", value) if part.strip()]
    return []


def parse_markdown_import(raw: str) -> dict:
    meta, body_raw = parse_frontmatter(raw)
    body, faqs = _extract_faqs_from_markdown(body_raw.strip())
    title = str(meta.get("title") or "").strip()
    slug = str(meta.get("slug") or "").strip() or (slugify_title(title) if title else "")
    excerpt = str(meta.get("excerpt") or "").strip() or strip_markdown(body)[:220]
    meta_title = str(meta.get("metaTitle") or meta.get("meta_title") or title).strip()
    meta_description = str(meta.get("metaDescription") or meta.get("meta_description") or excerpt).strip()
    word_count = count_words(body)
    return {
        "frontmatter": meta,
        "contentMarkdown": body,
        "contentHtml": markdown_to_html(body),
        "title": title,
        "slug": slug,
        "excerpt": excerpt,
        "metaTitle": meta_title,
        "metaDescription": meta_description,
        "primaryKeyword": str(meta.get("primaryKeyword") or meta.get("primary_keyword") or "").strip(),
        "targetIntent": str(meta.get("targetIntent") or meta.get("target_intent") or "").strip(),
        "coverImage": str(meta.get("coverImage") or meta.get("cover_image") or "").strip() or None,
        "status": str(meta.get("status") or "draft").strip(),
        "categorySlug": str(meta.get("category") or meta.get("categorySlug") or "").strip(),
        "tagNames": _parse_tag_list(meta.get("tags")),
        "faqs": faqs,
        "wordCount": word_count,
        "readingTime": estimate_reading_time(word_count),
    }


def is_bad_cover_image(value: str | None) -> bool:
    if not value or not str(value).strip():
        return True
    text = str(value).strip()
    if BAD_COVER_RE.search(text):
        return True
    if text == "#":
        return True
    if re.match(r"^\[.+\]\(.+\)$", text):
        return True
    return False


def sanitize_cover_image(value: str | None) -> str | None:
    if is_bad_cover_image(value):
        return None
    return str(value).strip()


def _strip_section(markdown: str, pattern: re.Pattern) -> str:
    match = pattern.search(markdown)
    if not match:
        return markdown
    return markdown[: match.start()].rstrip()


def extract_faqs_from_body(markdown: str) -> tuple[str, list[dict]]:
    match = re.search(r"^##\s*FAQ\s*$", markdown, re.I | re.M)
    if not match:
        return markdown, []
    before = markdown[: match.start()].rstrip()
    section = markdown[match.end() :]
    faqs: list[dict] = []
    for block in re.split(r"\n(?=###\s)", section):
        lines = block.strip().split("\n")
        question = re.sub(r"^###\s*", "", lines[0], count=1).strip()
        answer = "\n".join(lines[1:]).strip()
        if question and answer and not re.match(r"^##\s", question):
            faqs.append({"question": question, "answer": answer})
    return before, faqs


def clean_markdown_body(markdown: str) -> dict:
    warnings: list[str] = []
    body = str(markdown or "").replace("\r\n", "\n").strip()

    body, faqs = extract_faqs_from_body(body)
    body = body.strip()

    for pattern in STRIP_SECTIONS:
        if pattern.search(body):
            body = _strip_section(body, pattern)
            warnings.append("Đã xóa mục CTA/Bài viết liên quan do AI tạo trong body.")

    if re.search(r"google\.com/search|example\.com", body, re.I):
        body = re.sub(r"\[([^\]]+)\]\([^)]*google\.com/search[^)]*\)", r"\1", body, flags=re.I)
        body = re.sub(r"\[([^\]]+)\]\([^)]*example\.com[^)]*\)", r"\1", body, flags=re.I)
        body = re.sub(r"https?://[^\s)]*google\.com/search[^\s)]*", "", body, flags=re.I)
        body = re.sub(r"https?://[^\s)]*example\.com[^\s)]*", "", body, flags=re.I)
        warnings.append("Đã xóa link google.com/search hoặc example.com.")

    if re.search(r"\[([^\]]+)\]\(#\)", body):
        body = re.sub(r"\[([^\]]+)\]\(#\)", r"\1", body)
        warnings.append('Đã xóa link "#" giả.')

    if PHONE_RE.search(body):
        body = PHONE_RE.sub("", body)
        warnings.append("Đã xóa số điện thoại trong body.")

    heading_emoji = re.search(
        r"^#{1,3}\s+.*[\U0001F300-\U0001FAFF\u2600-\u27BF]", body, re.M
    )
    if heading_emoji:
        cleaned_lines = []
        for line in body.split("\n"):
            match = re.match(r"^(#{1,3}\s+)(.*)$", line)
            if match:
                text = EMOJI_RE.sub("", match.group(2)).strip()
                cleaned_lines.append(f"{match.group(1)}{text}")
            else:
                cleaned_lines.append(line)
        body = "\n".join(cleaned_lines)
        warnings.append("Đã xóa emoji trong heading.")

    return {
        "body": body.strip(),
        "faqs": faqs,
        "warnings": list(dict.fromkeys(warnings)),
    }


def _parse_key_value_header(raw: str) -> dict | None:
    lines = raw.replace("\r\n", "\n").split("\n")
    meta: dict[str, str] = {}
    tag_names: list[str] = []
    related_suggestions: list[str] = []
    i = 0
    list_mode: str | None = None

    while i < len(lines):
        trimmed = lines[i].strip()
        if not trimmed:
            i += 1
            continue
        if re.match(r"^#\s+", trimmed) and (meta or tag_names):
            break
        if re.match(r"^---\s*$", trimmed):
            break

        if list_mode:
            bullet = re.match(r"^[*\-•]\s+(.+)$", trimmed)
            if bullet:
                if list_mode == "tags":
                    tag_names.append(bullet.group(1).strip())
                else:
                    related_suggestions.append(bullet.group(1).strip())
                i += 1
                continue
            if not trimmed.startswith("*") and not trimmed.startswith("-"):
                list_mode = None
            else:
                i += 1
                continue

        if re.match(r"^tags:\s*$", trimmed, re.I):
            list_mode = "tags"
            i += 1
            continue
        if re.match(r"^relatedsuggestions:\s*$", trimmed, re.I):
            list_mode = "related"
            i += 1
            continue

        kv = re.match(r"^([a-zA-Z][a-zA-Z0-9]*):\s*(.*)$", trimmed)
        if kv:
            meta[kv.group(1).lower()] = kv.group(2).strip()
            i += 1
            continue
        break

    if not meta.get("title") and not any(re.match(r"^#\s+", line.strip()) for line in lines):
        return None

    body_start = i
    while body_start < len(lines) and not lines[body_start].strip():
        body_start += 1
    content_markdown = "\n".join(lines[body_start:]).strip()
    heading_match = re.search(r"^#\s+(.+)$", content_markdown, re.M)
    title = meta.get("title") or (heading_match.group(1).strip() if heading_match else "")
    if not title and not content_markdown:
        return None

    cleaned = clean_markdown_body(content_markdown)
    content_markdown = cleaned["body"]
    faqs = cleaned["faqs"]
    excerpt = meta.get("excerpt") or ""
    slug = meta.get("slug") or slugify_title(title)
    meta_title = meta.get("metatitle") or meta.get("title") or title
    meta_description = meta.get("metadescription") or meta.get("excerpt") or excerpt

    return {
        "title": title,
        "slug": slug,
        "excerpt": excerpt,
        "metaTitle": meta_title,
        "metaDescription": meta_description or excerpt[:160],
        "primaryKeyword": meta.get("primarykeyword") or "",
        "coverImage": sanitize_cover_image(meta.get("coverimage")),
        "tagNames": tag_names,
        "relatedSuggestions": related_suggestions,
        "contentMarkdown": content_markdown,
        "faqs": faqs,
        "cleanWarnings": cleaned["warnings"],
    }


def parse_prompt_markdown(raw: str) -> dict:
    trimmed = str(raw or "").strip()
    if not trimmed:
        raise ValueError("Markdown trống.")
    if trimmed.startswith("---"):
        legacy = parse_markdown_import(trimmed)
        cleaned = clean_markdown_body(legacy["contentMarkdown"])
        return {
            "title": legacy["title"],
            "slug": legacy["slug"],
            "excerpt": legacy["excerpt"],
            "metaTitle": legacy["metaTitle"],
            "metaDescription": legacy["metaDescription"],
            "primaryKeyword": legacy["primaryKeyword"],
            "coverImage": sanitize_cover_image(legacy["coverImage"]),
            "tagNames": legacy["tagNames"],
            "relatedSuggestions": [],
            "contentMarkdown": cleaned["body"],
            "faqs": cleaned["faqs"] or [
                {"question": faq["question"], "answer": faq["answer"]} for faq in legacy["faqs"]
            ],
            "cleanWarnings": cleaned["warnings"],
        }
    parsed = _parse_key_value_header(trimmed)
    if parsed:
        return parsed
    raise ValueError(
        "Không đọc được format Markdown. Cần block meta (title:, slug:...) hoặc YAML frontmatter."
    )


SUN_GROUP_TERMS = re.compile(
    r"sun symphony|sun s light|sun slight|sun cosmo|sun cora|sun fours|sun ponte|sun spana",
    re.I,
)
MAI_DANG_CHON = re.compile(r"mai đăng chơn|mai dang chon", re.I)
LAND_HOUSE = re.compile(
    r"hòa xuân|hoa xuan|nam hòa xuân|điện ngọc|dien ngoc|đất nền|dat nen|nhà phố|nha pho",
    re.I,
)


def build_post_cta(
    title: str,
    primary_keyword: str | None = None,
    tags: list[str] | None = None,
    category_name: str | None = None,
    content_text: str | None = None,
) -> dict:
    parts = [title, primary_keyword, category_name, *(tags or []), content_text]
    haystack = " ".join(str(part) for part in parts if part).lower()
    if SUN_GROUP_TERMS.search(haystack):
        return {
            "title": "Nhận bảng hàng và chính sách mới nhất",
            "description": "Để lại thông tin để nhận bảng giá, chính sách thanh toán, giỏ hàng chuyển nhượng và tư vấn lựa chọn căn phù hợp.",
            "buttonText": "Nhận bảng hàng",
            "leadIntent": "sun_group_price_request",
        }
    if MAI_DANG_CHON.search(haystack):
        return {
            "title": "Nhận thông tin quỹ đất Mai Đăng Chơn",
            "description": "Để lại thông tin để nhận vị trí, pháp lý, phương án khai thác và danh sách tài sản đang có.",
            "buttonText": "Nhận thông tin quỹ đất",
            "leadIntent": "mai_dang_chon_inquiry",
        }
    if LAND_HOUSE.search(haystack):
        return {
            "title": "Xem giỏ hàng đất nền - nhà phố phù hợp",
            "description": "Để lại thông tin để nhận danh sách tài sản ký gửi đã lọc theo khu vực, ngân sách và pháp lý.",
            "buttonText": "Xem giỏ hàng phù hợp",
            "leadIntent": "land_house_inventory",
        }
    return {
        "title": "Nhận tư vấn và thông tin phù hợp",
        "description": "Để lại thông tin để được tư vấn sản phẩm, chính sách và cơ hội phù hợp với nhu cầu.",
        "buttonText": "Liên hệ thêm thông tin",
        "leadIntent": "general_consultation",
    }


def _count_headings(markdown: str, level: int) -> int:
    return len(re.findall(rf"^#{{{level}}}\s+.+$", markdown, re.M))


def _count_links(markdown: str, internal: bool) -> int:
    links = re.findall(r"\[([^\]]+)\]\(([^)]+)\)", markdown)
    count = 0
    for _, href in links:
        value = href.strip()
        if internal and value.startswith("/"):
            count += 1
        elif not internal and re.match(r"^https?://", value, re.I):
            count += 1
    return count


def _js_round(value: float) -> int:
    return int(math.floor(value + 0.5))


def _round2(value: float) -> float:
    return math.floor(value * 100 + 0.5) / 100


def run_seo_audit(
    *,
    title: str,
    slug: str,
    excerpt: str,
    content_markdown: str,
    meta_title: str,
    meta_description: str,
    canonical_url: str | None = None,
    primary_keyword: str | None = None,
    faq_count: int = 0,
    cta_generated: bool = False,
    related_post_count: int = 0,
    tag_count: int = 0,
    target_intent: str | None = None,
) -> dict:
    checks: list[dict] = []
    warnings: list[str] = []
    errors: list[str] = []

    title_value = str(title or "")
    meta_title_value = str(meta_title or "")
    meta_description_value = str(meta_description or "")
    content = str(content_markdown or "")
    meta_title_len = len(meta_title_value)
    meta_desc_len = len(meta_description_value)
    word_count = count_words(content)
    h2_count = _count_headings(content, 2)
    internal_links = _count_links(content, True)
    external_links = _count_links(content, False)
    h1 = title_value

    def add(check: dict) -> None:
        checks.append(check)
        if not check["passed"]:
            if check["severity"] == "error":
                errors.append(check["message"])
            else:
                warnings.append(check["message"])

    add(
        {
            "id": "meta-title-length",
            "label": "Meta title",
            "passed": 30 <= meta_title_len <= 65,
            "severity": "error" if meta_title_len < 20 or meta_title_len > 70 else "warning",
            "message": f"Meta title {meta_title_len} ký tự (khuyến nghị 30–65)",
            "value": meta_title_len,
        }
    )
    add(
        {
            "id": "meta-description-length",
            "label": "Meta description",
            "passed": 120 <= meta_desc_len <= 165,
            "severity": "error" if meta_desc_len < 80 or meta_desc_len > 180 else "warning",
            "message": f"Meta description {meta_desc_len} ký tự (khuyến nghị 120–165)",
            "value": meta_desc_len,
        }
    )
    add(
        {
            "id": "slug",
            "label": "Slug",
            "passed": bool(slug and re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", slug)),
            "severity": "error",
            "message": "Slug hợp lệ" if slug else "Thiếu slug",
            "value": slug,
        }
    )
    add(
        {
            "id": "h1",
            "label": "H1 (title)",
            "passed": bool(h1 and len(h1) >= 10),
            "severity": "error",
            "message": "Có tiêu đề H1" if h1 else "Thiếu tiêu đề",
        }
    )
    add(
        {
            "id": "h2-count",
            "label": "H2 count",
            "passed": h2_count >= 3,
            "severity": "error" if h2_count < 2 else "warning",
            "message": f"{h2_count} tiêu đề H2 (khuyến nghị ≥ 3)",
            "value": h2_count,
        }
    )
    add(
        {
            "id": "word-count",
            "label": "Word count",
            "passed": word_count >= 700,
            "severity": "error" if word_count < 500 else "warning",
            "message": f"{word_count} từ (khuyến nghị ≥ 700)",
            "value": word_count,
        }
    )
    add(
        {
            "id": "internal-links",
            "label": "Internal links",
            "passed": internal_links >= 2,
            "severity": "warning",
            "message": f"{internal_links} liên kết nội bộ (khuyến nghị ≥ 2)",
            "value": internal_links,
        }
    )
    add(
        {
            "id": "faq",
            "label": "FAQ",
            "passed": faq_count >= 2,
            "severity": "warning",
            "message": f"{faq_count} câu FAQ (khuyến nghị ≥ 2)",
            "value": faq_count,
        }
    )
    add(
        {
            "id": "cta",
            "label": "CTA (CMS)",
            "passed": True,
            "severity": "info",
            "message": (
                f"CTA tự sinh theo bài — intent: {target_intent} (không nằm trong content)"
                if target_intent
                else "CTA tự sinh theo bài khi publish (không parse từ markdown)"
            ),
        }
    )
    add(
        {
            "id": "tags",
            "label": "Tags",
            "passed": (tag_count or 0) >= 1,
            "severity": "warning",
            "message": f"{tag_count or 0} tag (khuyến nghị ≥ 1)",
            "value": tag_count or 0,
        }
    )
    add(
        {
            "id": "related-posts",
            "label": "Related posts",
            "passed": (related_post_count or 0) >= 1,
            "severity": "warning",
            "message": f"{related_post_count or 0} bài liên quan đã chọn (khuyến nghị 3–6)",
            "value": related_post_count or 0,
        }
    )
    add(
        {
            "id": "canonical",
            "label": "Canonical",
            "passed": True,
            "severity": "info",
            "message": "Canonical đã đặt" if canonical_url else "Canonical mặc định theo slug",
        }
    )

    if primary_keyword:
        plain = strip_markdown(content).lower()
        keyword = str(primary_keyword).lower()
        count = plain.count(keyword) if keyword else 0
        density = (count / word_count) * 100 if word_count > 0 else 0
        add(
            {
                "id": "keyword-stuffing",
                "label": "Keyword density",
                "passed": density <= 2.5,
                "severity": "error" if density > 3.5 else "warning",
                "message": f"Từ khóa chính xuất hiện ~{density:.1f}% (khuyến nghị ≤ 2.5%)",
                "value": density,
            }
        )

    passed_errors = not any(check["severity"] == "error" and not check["passed"] for check in checks)
    score = _js_round((sum(1 for check in checks if check["passed"]) / len(checks)) * 100) if checks else 0
    return {
        "passed": passed_errors,
        "score": score,
        "checks": checks,
        "warnings": warnings,
        "errors": errors,
        "h1": h1,
        "h2Count": h2_count,
        "internalLinksCount": internal_links,
        "externalLinksCount": external_links,
        "faqCount": faq_count,
        "wordCount": word_count,
    }


DOMAIN_STOPWORDS = {
    "nha", "dau", "tu", "danang", "nang", "bat", "dong", "san", "theo", "trong", "voi", "cho",
    "cac", "khi", "nen", "hay", "mot", "cua", "khong", "duoc", "neu", "tai", "thi", "truong",
    "hop", "hon", "muc", "gia", "tri", "von", "rui", "ro", "tham", "dinh", "phap", "ly", "khu",
    "vuc", "nam", "can", "ho", "dat", "nen", "dong", "tien", "thue", "dau", "tu", "2026", "nhu",
    "qua", "cung", "neu", "chi", "lam", "sao", "co", "the", "nhu", "cau", "thuc", "te", "truoc",
    "sau", "nam", "thang", "ngay", "tuy", "nhung", "vi", "boi", "vi", "vay", "nen", "rat", "cao",
    "thap", "hon", "tot", "nhat", "phu", "hop", "muc", "tieu", "ky", "vong", "loi", "nhuan",
    "fpt", "city", "mai", "dang", "chon", "sun", "group", "symphony", "cosmo", "ha", "noi",
}


def _tokenize(text: str) -> set[str]:
    lowered = _strip_accents(str(text or ""))
    cleaned = re.sub(r"[^a-z0-9\s]", " ", lowered)
    return {word for word in cleaned.split() if len(word) > 2 and word not in DOMAIN_STOPWORDS}


def jaccard_similarity(a: str, b: str) -> float:
    if not str(a or "").strip() or not str(b or "").strip():
        return 0
    set_a = _tokenize(a)
    set_b = _tokenize(b)
    if not set_a or not set_b:
        return 0
    intersection = len(set_a & set_b)
    union = len(set_a) + len(set_b) - intersection
    return 0 if union == 0 else intersection / union


def _extract_audit_paragraphs(content: str) -> list[str]:
    result = []
    for line in re.split(r"\n+", content):
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "-", ">")):
            continue
        plain = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", stripped)
        if len(plain) >= 80:
            result.append(plain)
    return result


def max_paragraph_similarity(body_a: str, body_b: str) -> float:
    paras_a = _extract_audit_paragraphs(body_a)
    paras_b = _extract_audit_paragraphs(body_b)
    best = 0.0
    for a in paras_a:
        for b in paras_b:
            best = max(best, jaccard_similarity(a, b))
    return best


def _extract_h2_outline(markdown: str) -> list[str]:
    return [match.group(1).strip().lower() for match in re.finditer(r"^##\s+(.+)$", markdown, re.M)]


def _outline_overlap(a: list[str], b: list[str]) -> float:
    if not a or not b:
        return 0
    set_b = set(b)
    overlap = len([item for item in a if item in set_b])
    return overlap / max(len(a), len(b))


def _extract_duplicate_paragraphs(text: str) -> list[str]:
    paragraphs = []
    for part in re.split(r"\n\n+", text):
        cleaned = re.sub(r"\s+", " ", part).strip()
        if len(cleaned) >= 80:
            paragraphs.append(cleaned)
    return paragraphs


def run_duplicate_check(candidate: dict, published_posts: list[dict]) -> dict:
    blockers: list[str] = []
    warnings: list[str] = []
    candidate_id = candidate.get("id")
    candidate_slug = candidate.get("slug")
    others = [
        post
        for post in published_posts
        if post.get("id") != candidate_id and post.get("slug") != candidate_slug
    ]

    def norm(value) -> str:
        return str(value or "").strip().lower()

    duplicate_meta_title = [
        post["slug"] for post in others if norm(post.get("metaTitle")) == norm(candidate.get("metaTitle"))
    ]
    if duplicate_meta_title:
        blockers.append(f"Meta title trùng với: {', '.join(duplicate_meta_title)}")

    duplicate_meta_description = [
        post["slug"]
        for post in others
        if norm(post.get("metaDescription")) == norm(candidate.get("metaDescription"))
    ]
    if duplicate_meta_description:
        blockers.append(f"Meta description trùng với: {', '.join(duplicate_meta_description)}")

    duplicate_h1 = [
        post["slug"] for post in others if norm(post.get("title")) == norm(candidate.get("title"))
    ]
    if duplicate_h1:
        blockers.append(f"H1/title trùng với: {', '.join(duplicate_h1)}")

    candidate_content = str(candidate.get("contentMarkdown") or "")
    candidate_plain = strip_markdown(candidate_content)
    candidate_outline = _extract_h2_outline(candidate_content)
    similar_posts: list[dict] = []
    outline_overlap_list: list[dict] = []
    duplicate_paragraphs: list[dict] = []

    candidate_paras = _extract_duplicate_paragraphs(candidate_content)
    for post in others:
        post_content = str(post.get("content") or "")
        similarity = jaccard_similarity(candidate_plain, strip_markdown(post_content))
        para_similarity = max_paragraph_similarity(candidate_content, post_content)
        if similarity > 0.35 or para_similarity > 0.5:
            similar_posts.append(
                {
                    "slug": post.get("slug"),
                    "title": post.get("title"),
                    "similarity": _round2(similarity),
                    "paragraphSimilarity": _round2(para_similarity),
                }
            )
        overlap = _outline_overlap(candidate_outline, _extract_h2_outline(post_content))
        if overlap > 0.6:
            outline_overlap_list.append({"slug": post.get("slug"), "overlap": _round2(overlap)})
        other_paras = _extract_duplicate_paragraphs(post_content)
        for para in candidate_paras:
            for other_para in other_paras:
                if para[:80] == other_para[:80] and len(para) >= 80:
                    duplicate_paragraphs.append({"text": para[:100] + "…", "slug": post.get("slug")})

    if similar_posts:
        blockers.append(
            "Nội dung tương tự > 35%: "
            + ", ".join(f"{item['slug']} ({item['similarity']})" for item in similar_posts)
        )
    if outline_overlap_list:
        warnings.append(
            "Outline H2 trùng > 60%: "
            + ", ".join(f"{item['slug']} ({item['overlap']})" for item in outline_overlap_list)
        )
    if duplicate_paragraphs:
        blockers.append("Có đoạn văn trùng ≥ 80 ký tự với bài khác")

    details: dict = {
        "similarPosts": similar_posts,
        "duplicateParagraphs": duplicate_paragraphs[:10],
    }
    if duplicate_meta_title:
        details["duplicateMetaTitle"] = duplicate_meta_title
    if duplicate_meta_description:
        details["duplicateMetaDescription"] = duplicate_meta_description
    if duplicate_h1:
        details["duplicateH1"] = duplicate_h1
    if outline_overlap_list:
        details["outlineOverlap"] = outline_overlap_list
    return {
        "passed": len(blockers) == 0,
        "blockers": blockers,
        "warnings": warnings,
        "details": details,
    }


CATEGORY_RULES = [
    (
        re.compile(r"sun\s*symphony|sun\s*cosmo|sun\s*group|slite|slight|spana|cora|fours|sun\s*ponte", re.I),
        "can-ho-sun-group",
        "Căn hộ Sun Group",
        ["Sun Group", "căn hộ cao cấp", "ven sông Hàn"],
        0.9,
    ),
    (
        re.compile(r"mai\s*đăng\s*chơn|mai\s*dang\s*chon", re.I),
        "dat-nen-nha-pho",
        "Đất nền - Nhà phố",
        ["Mai Đăng Chơn", "Nam Đà Nẵng", "quỹ đất"],
        0.85,
    ),
    (
        re.compile(r"hòa\s*xuân|hoa\s*xuan|hòa\s*quý|hoa\s*quy|điện\s*ngọc|dien\s*ngoc", re.I),
        "review-khu-vuc",
        "Review khu vực",
        ["review khu vực", "Nam Đà Nẵng"],
        0.8,
    ),
    (
        re.compile(r"đất\s*nền|dat\s*nen|nhà\s*phố|nha\s*pho|shophouse", re.I),
        "dat-nen-nha-pho",
        "Đất nền - Nhà phố",
        ["đất nền", "nhà phố"],
        0.75,
    ),
    (
        re.compile(r"fpt\s*city", re.I),
        "phan-tich-du-an",
        "Phân tích dự án",
        ["FPT City", "bối cảnh thị trường"],
        0.6,
    ),
    (
        re.compile(r"pháp\s*lý|phap\s*ly|sổ\s*hồng|quy\s*hoạch", re.I),
        "phap-ly-bds",
        "Pháp lý BĐS",
        ["pháp lý", "sổ hồng"],
        0.85,
    ),
    (
        re.compile(r"checklist|kiểm\s*tra|can\s*kiem\s*tra", re.I),
        "kien-thuc-dau-tu",
        "Kiến thức đầu tư",
        ["checklist", "thẩm định"],
        0.7,
    ),
    (
        re.compile(r"so\s*sánh|so\s*sanh|vs\b", re.I),
        "phan-tich-du-an",
        "Phân tích dự án",
        ["so sánh"],
        0.75,
    ),
    (
        re.compile(
            r"case\s*study|một\s*khách|mot\s*khach|khách\s*hàng|khach\s*hang|câu\s*chuyện|cau\s*chuyen|thực\s*tế\s*từ",
            re.I,
        ),
        "case-study",
        "Case Study",
        ["case study"],
        0.8,
    ),
    (
        re.compile(r"giá\s*đất|gia\s*dat|thị\s*trường|thi\s*truong|2026", re.I),
        "tin-thi-truong",
        "Tin thị trường",
        ["tin thị trường"],
        0.65,
    ),
    (
        re.compile(r"nam\s*đà\s*nẵng|nam\s*da\s*nang", re.I),
        "review-khu-vuc",
        "Review khu vực",
        ["Nam Đà Nẵng"],
        0.7,
    ),
]


def suggest_category_and_tags(title: str, primary_keyword: str | None, content: str) -> dict:
    haystack = f"{title} {primary_keyword or ''} {content}".lower()
    category_scores: dict[str, dict] = {}
    tag_scores: dict[str, dict] = {}
    for pattern, slug, name, tags, weight in CATEGORY_RULES:
        if not pattern.search(haystack):
            continue
        existing = category_scores.get(slug)
        if not existing or existing["confidence"] < weight:
            category_scores[slug] = {
                "categorySlug": slug,
                "categoryName": name,
                "confidence": weight,
                "reason": f"Phát hiện từ khóa liên quan {name}",
            }
        for tag in tags:
            tag_slug = slugify_tag(tag)
            previous = tag_scores.get(tag_slug)
            if not previous or previous["confidence"] < weight:
                tag_scores[tag_slug] = {"name": tag, "slug": tag_slug, "confidence": weight}
    if primary_keyword:
        tag_slug = slugify_tag(primary_keyword)
        if tag_slug:
            tag_scores[tag_slug] = {
                "name": primary_keyword,
                "slug": tag_slug,
                "confidence": 0.95,
            }
    categories = sorted(category_scores.values(), key=lambda item: item["confidence"], reverse=True)
    tags = sorted(tag_scores.values(), key=lambda item: item["confidence"], reverse=True)[:12]
    return {"categories": categories, "tags": tags}


ARTICLE_TYPE_CATEGORY_SLUG = {
    "case-study": "case-study",
    "checklist": "kien-thuc-dau-tu",
    "market-news": "tin-thi-truong",
    "review-area": "review-khu-vuc",
    "review-project": "phan-tich-du-an",
    "comparison": "phan-tich-du-an",
    "investment-analysis": "phan-tich-du-an",
}


def category_slug_for_article_type(article_type: str | None) -> str | None:
    if not article_type:
        return None
    return ARTICLE_TYPE_CATEGORY_SLUG.get(article_type)


def _detect_article_type_from_text(text: str) -> str:
    if re.search(r"so sánh|so sanh|\bvs\b", text, re.I):
        return "comparison"
    if re.search(r"checklist|kiểm tra|can kiem tra|danh sách kiểm tra", text, re.I):
        return "checklist"
    if re.search(
        r"case study|một khách|mot khach|khách hàng|khach hang|câu chuyện|cau chuyen|thực tế từ",
        text,
        re.I,
    ):
        return "case-study"
    if re.search(r"review khu|đánh giá khu|danh gia khu|khu vực", text, re.I):
        return "review-area"
    if re.search(r"tin thị trường|thi truong|giá đất|gia dat|2026", text, re.I):
        return "market-news"
    if re.search(r"phân tích đầu tư|phan tich dau tu|có nên|co nen|đáng (mua|đầu tư)", text, re.I):
        return "investment-analysis"
    if re.search(
        r"review dự án|review du an|review\s+\w|sun symphony|sun cosmo|sun cora|sun ponte|sun group|s[\s-]?light|slight|mai đăng chơn",
        text,
        re.I,
    ):
        return "review-project"
    return "investment-analysis"


def detect_article_type(title: str, content: str = "") -> str:
    from_title = _detect_article_type_from_text(title)
    if from_title != "investment-analysis":
        return from_title
    return _detect_article_type_from_text(f"{title} {content}")


LANDING_LINKS = [
    ("Đầu tư Nam Đà Nẵng", "/dau-tu-nam-da-nang", ["nam đà nẵng", "nam da nang"]),
    ("Căn hộ đầu tư Đà Nẵng", "/can-ho-dau-tu-da-nang", ["căn hộ", "sun group", "symphony", "cosmo"]),
    ("Đất nền Nam Đà Nẵng", "/dat-nen-nam-da-nang", ["đất nền", "mai đăng chơn", "hòa xuân"]),
    ("Danh mục BĐS", "/du-an", ["dự án", "sun group", "danh mục"]),
    ("BĐS Nam Đà Nẵng", "/du-an/nam-da-nang", ["nam đà nẵng", "mai đăng chơn"]),
    ("Tài liệu đầu tư", "/tai-lieu-dau-tu", ["báo cáo", "tài liệu", "dữ liệu"]),
    ("Dữ liệu thị trường", "/nha-dau-tu", ["dữ liệu", "thị trường", "bảng tin"]),
]


def suggest_internal_links(
    *,
    title: str,
    content: str,
    category_slug: str | None = None,
    related_posts: list[dict] | None = None,
    tag_slugs: list[str] | None = None,
) -> list[dict]:
    haystack = f"{title} {content}".lower()
    suggestions: list[dict] = []
    for label, href, keywords in LANDING_LINKS:
        hits = len([kw for kw in keywords if kw in haystack])
        if hits > 0:
            suggestions.append(
                {
                    "label": label,
                    "href": href,
                    "reason": "Landing page liên quan nội dung",
                    "score": hits * 10,
                }
            )
    for post in related_posts or []:
        overlap = len(
            [
                word
                for word in post.get("title", "").lower().split()
                if len(word) > 3 and word in haystack
            ]
        )
        if overlap >= 2 or post.get("categorySlug") == category_slug:
            suggestions.append(
                {
                    "label": post.get("title", ""),
                    "href": f"/tin-tuc/{post.get('slug', '')}",
                    "reason": "Bài cùng chuyên mục hoặc chủ đề",
                    "score": overlap * 5 + (8 if post.get("categorySlug") == category_slug else 0),
                }
            )
    seen: set[str] = set()
    filtered = []
    for suggestion in suggestions:
        if suggestion["href"] in seen:
            continue
        seen.add(suggestion["href"])
        filtered.append(suggestion)
    filtered.sort(key=lambda item: item["score"], reverse=True)
    return filtered[:12]


def score_related_posts(candidate: dict, input_data: dict) -> int:
    if input_data.get("excludePostId") and candidate.get("id") == input_data.get("excludePostId"):
        return -1
    score = 0
    if input_data.get("categoryId") and candidate.get("categoryId") == input_data.get("categoryId"):
        score += 40
    tag_id_set = set(input_data.get("tagIds") or [])
    tag_name_set = {str(name).lower() for name in (input_data.get("tagNames") or [])}
    for tag in candidate.get("tags") or []:
        if (tag.get("id") and tag.get("id") in tag_id_set) or str(tag.get("name", "")).lower() in tag_name_set:
            score += 15
    keyword = str(input_data.get("primaryKeyword") or "").lower()
    candidate_keyword = str(candidate.get("primaryKeyword") or "").lower()
    if keyword and candidate_keyword and (keyword in candidate_keyword or candidate_keyword in keyword):
        score += 25
    haystack = f"{candidate.get('title', '')} {candidate.get('slug', '')} {candidate.get('primaryKeyword') or ''}".lower()
    for suggestion in input_data.get("relatedSuggestions") or []:
        words = [word for word in str(suggestion).lower().split() if len(word) > 3]
        hits = len([word for word in words if word in haystack])
        score += hits * 8
    return score


def suggest_related_posts_from_published(published: list[dict], input_data: dict, limit: int = 8) -> list[dict]:
    scored = []
    for post in published:
        score = score_related_posts(post, input_data)
        if score > 0:
            scored.append((post, score))
    scored.sort(key=lambda item: item[1], reverse=True)
    return [
        {
            "id": post["id"],
            "slug": post["slug"],
            "title": post["title"],
            "categoryName": (post.get("category") or {}).get("name", ""),
            "score": score,
        }
        for post, score in scored[:limit]
    ]


MAX_IMAGE_BYTES = 5 * 1024 * 1024
DATA_URL_RE = re.compile(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", re.S)


def media_root_dir() -> Path:
    configured = str(get_settings().media_root or "").strip()
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[3] / "public"


def detect_image_type_by_magic_bytes(buffer: bytes) -> str:
    if len(buffer) < 12:
        raise ValueError("Dữ liệu ảnh quá ngắn hoặc không hợp lệ.")
    if buffer[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if buffer[:3] == b"\xff\xd8\xff":
        return "jpg"
    if buffer[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if buffer[:4] == b"RIFF" and buffer[8:12] == b"WEBP":
        return "webp"
    header = buffer[:100].decode("utf-8", errors="ignore").lower()
    if "<svg" in header or "<?xml" in header:
        raise ValueError("Định dạng SVG không được chấp nhận vì lý do an toàn bảo mật.")
    raise ValueError(
        "Định dạng ảnh không được hỗ trợ hoặc nội dung file không khớp header hợp lệ (chỉ hỗ trợ PNG, JPG, WebP, GIF)."
    )


def save_image_from_data_url(data_url: str, folder: str, basename: str | None = None) -> str:
    match = DATA_URL_RE.match(str(data_url or ""))
    if not match:
        raise ValueError("Ảnh không đúng định dạng base64 (data:image/...).")
    mime = match.group(1).lower()
    if "svg" in mime:
        raise ValueError("Định dạng SVG không được chấp nhận vì lý do an toàn bảo mật.")
    try:
        buffer = base64.b64decode(match.group(2))
    except Exception as exc:
        raise ValueError("Dữ liệu ảnh không hợp lệ.") from exc
    if len(buffer) == 0:
        raise ValueError("Dữ liệu ảnh rỗng.")
    if len(buffer) > MAX_IMAGE_BYTES:
        raise ValueError("Ảnh vượt quá 5MB sau khi upload.")
    extension = detect_image_type_by_magic_bytes(buffer)
    directory = media_root_dir() / folder
    directory.mkdir(parents=True, exist_ok=True)
    filename = f"{secrets.token_hex(16)}.{extension}"
    (directory / filename).write_bytes(buffer)
    return f"/{folder}/{filename}"
