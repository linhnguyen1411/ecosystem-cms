"""Bài viết vệ tinh: nạp, kiểm tra chất lượng liên kết, render và sitemap/robots theo miền dịch vụ."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from datetime import date
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from sqlalchemy.orm import Session

from ..responses import raise_error
from .services_registry import get_service

SATELLITE_DIR = Path(__file__).resolve().parents[3] / "content" / "satellite"
SATELLITE_SERVICES = ("varena", "iqkids", "nongsan")
APPROVAL_STATUSES = {"pending", "approved", "rejected"}
APPROVAL_NOTE_DEFAULT = "Nháp chờ duyệt chính xác từng chữ; chưa xuất bản."
ALLOWED_BDS_PATHS = (
    "/tien-ich/tinh-lai-vay",
    "/tien-ich/tinh-chi-phi-sang-ten",
    "/nam-hoa-xuan",
    "/nam-hoa-xuan/dat-nen",
    "/nam-hoa-xuan/nha-pho",
)
SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{2,119}$")
HIDDEN_STYLE_PATTERN = re.compile(
    r"(display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?:px|em|rem)?\b|aria-hidden\s*=\s*[\"']true[\"'])",
    re.IGNORECASE,
)


class _AnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: list[dict] = []
        self._current: dict | None = None

    def handle_starttag(self, tag, attrs):
        if tag.lower() != "a":
            return
        attr_map = {str(k).lower(): (v or "") for k, v in attrs}
        self._current = {"href": attr_map.get("href", ""), "rel": attr_map.get("rel", ""), "text": ""}

    def handle_data(self, data):
        if self._current is not None:
            self._current["text"] += data

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._current is not None:
            self._current["text"] = re.sub(r"\s+", " ", self._current["text"]).strip()
            self.anchors.append(self._current)
            self._current = None


def _anchor_list(html: str) -> list[dict]:
    parser = _AnchorParser()
    parser.feed(html or "")
    return parser.anchors


def _plain_text(html: str) -> str:
    text = re.sub(r"<script[\s\S]*?</script>", " ", html or "", flags=re.IGNORECASE)
    text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", unescape(text)).strip()


def _shingles(text: str, size: int = 5) -> set[tuple[str, ...]]:
    words = re.findall(r"[a-zA-ZÀ-ỹ0-9]+", text.lower())
    if len(words) < size:
        return {tuple(words)}
    return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / max(1, len(a | b))


def load_satellite_files() -> tuple[list[dict], list[dict]]:
    articles: list[dict] = []
    load_errors: list[dict] = []
    if not SATELLITE_DIR.exists():
        return articles, [{"file": str(SATELLITE_DIR), "errors": ["Thư mục bài vệ tinh chưa tồn tại."]}]
    for path in sorted(SATELLITE_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            load_errors.append({"file": path.name, "errors": [f"JSON không hợp lệ: {exc.__class__.__name__}"]})
            continue
        if not isinstance(data, dict):
            load_errors.append({"file": path.name, "errors": ["Nội dung bài phải là JSON object."]})
            continue
        data = dict(data)
        data["_file"] = path.name
        articles.append(data)
    return articles, load_errors


def _parse_date(value) -> date | None:
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def validate_article(article: dict, *, others: list[dict] | None = None) -> list[str]:
    errors: list[str] = []
    service_key = str(article.get("service_key") or "").strip()
    if service_key not in SATELLITE_SERVICES:
        errors.append("service_key phải là một trong varena, iqkids, nongsan.")
    slug = str(article.get("slug") or "").strip()
    if not SLUG_PATTERN.match(slug):
        errors.append("slug không hợp lệ.")
    approval_status = str(article.get("approval_status") or "pending").strip().lower()
    if approval_status not in APPROVAL_STATUSES:
        errors.append("approval_status phải là pending, approved hoặc rejected.")
    for field in ("title", "meta_title", "meta_description", "excerpt", "author", "body_html", "canonical_path"):
        if not str(article.get(field) or "").strip():
            errors.append(f"Thiếu trường {field}.")
    meta_title = str(article.get("meta_title") or "")
    if meta_title and not (10 <= len(meta_title) <= 75):
        errors.append("meta_title nên từ 10 đến 75 ký tự.")
    meta_description = str(article.get("meta_description") or "")
    if meta_description and not (50 <= len(meta_description) <= 170):
        errors.append("meta_description nên từ 50 đến 170 ký tự.")
    canonical = str(article.get("canonical_path") or "")
    if canonical:
        if "://" in canonical or not canonical.startswith("/"):
            errors.append("canonical_path phải là đường dẫn tương đối bắt đầu bằng /.")
        if slug and not canonical.rstrip("/").endswith(f"/{slug}"):
            errors.append("canonical_path phải kết thúc bằng slug bài viết.")
    robots = str(article.get("robots") or "").lower()
    robot_tokens = {part.strip() for part in robots.split(",") if part.strip()}
    if approval_status == "approved":
        if "index" not in robot_tokens or "follow" not in robot_tokens:
            errors.append("Bài đã duyệt phải có robots index,follow.")
        if article.get("sitemap") is not True:
            errors.append("Bài đã duyệt phải có sitemap=true.")
    else:
        if "noindex" not in robot_tokens:
            errors.append("Bài nháp/chưa duyệt phải để robots noindex,nofollow.")
        if article.get("sitemap") is True:
            errors.append("Bài nháp/chưa duyệt không được đưa vào sitemap (sitemap=false).")
    published = _parse_date(article.get("published_at"))
    updated = _parse_date(article.get("updated_at"))
    if not published or not updated:
        errors.append("published_at/updated_at phải là ngày ISO YYYY-MM-DD.")
    elif updated < published:
        errors.append("updated_at không được sớm hơn published_at.")
    sources = article.get("sources")
    if not isinstance(sources, list) or not sources:
        errors.append("Cần ít nhất một nguồn/ghi chú nguồn số liệu.")
    body = str(article.get("body_html") or "")
    plain = _plain_text(body)
    words = plain.split()
    if len(plain) < 800 or len(words) < 150:
        errors.append("Thân bài quá mỏng (cần tối thiểu 800 ký tự / 150 từ); không tạo bài chỉ để đặt link.")
    if HIDDEN_STYLE_PATTERN.search(body):
        errors.append("Thân bài chứa dấu hiệu link ẩn hoặc bị che.")
    if re.search(r"<footer|class=[\"'][^\"']*sidebar", body, re.IGNORECASE):
        errors.append("Không đặt link sitewide ở footer/sidebar trong bài.")
    anchors = _anchor_list(body)
    body_pairs = [(a["href"], a["text"]) for a in anchors]

    internal_links = article.get("internal_links") or []
    if not isinstance(internal_links, list) or not internal_links:
        errors.append("Cần ít nhất một liên kết nội bộ trong dịch vụ.")
        internal_links = []
    internal_confirmed = 0
    internal_seen: set[str] = set()
    for item in internal_links:
        href = str((item or {}).get("href") or "").strip()
        anchor = str((item or {}).get("anchor") or "").strip()
        if not href.startswith("/") or href.startswith("//"):
            errors.append(f"Liên kết nội bộ phải là tương đối: {href or '(trống)'}.")
            continue
        if urlparse(href).path.rstrip("/") in {p.rstrip("/") for p in ALLOWED_BDS_PATHS}:
            errors.append(f"Liên kết nội bộ không được trỏ sang BĐS: {href}.")
        if href in internal_seen:
            errors.append(f"Liên kết nội bộ bị lặp: {href}.")
        internal_seen.add(href)
        if not anchor:
            errors.append(f"Thiếu anchor cho liên kết nội bộ {href}.")
        if (href, anchor) in body_pairs:
            internal_confirmed += 1
        else:
            errors.append(f"Liên kết nội bộ khai báo không khớp thẻ <a> trong bài: {href}.")

    bds_links = article.get("bds_links") or []
    if not isinstance(bds_links, list):
        bds_links = []
    if len(bds_links) > 3:
        errors.append("Mỗi bài tối đa 3 liên kết ngữ cảnh về BĐS (chỉ thêm khi thực sự liên quan).")
    bds_seen_href: set[str] = set()
    bds_anchors: set[str] = set()
    bds_confirmed = 0
    bds_first_index = None
    first_internal_index = None
    for idx, a in enumerate(body_pairs):
        href, text = a
        if href in internal_seen and first_internal_index is None:
            first_internal_index = idx
        path_only = urlparse(href).path
        if path_only in ALLOWED_BDS_PATHS and bds_first_index is None:
            bds_first_index = idx
    for item in bds_links:
        item = item or {}
        href = str(item.get("href") or "").strip()
        anchor = str(item.get("anchor") or "").strip()
        context = str(item.get("context") or "").strip()
        parsed = urlparse(href)
        path = parsed.path.rstrip("/") or "/"
        if not href.startswith("/") or parsed.scheme or parsed.netloc:
            errors.append(f"Liên kết BĐS phải là đường dẫn tương đối: {href or '(trống)'}.")
            continue
        if path not in ALLOWED_BDS_PATHS:
            errors.append(f"Liên kết BĐS trỏ tới trang đích không được phép: {path}.")
        if href in bds_seen_href:
            errors.append(f"Liên kết BĐS bị lặp: {href}.")
        bds_seen_href.add(href)
        if not anchor:
            errors.append("Thiếu anchor cho liên kết BĐS.")
        elif anchor in bds_anchors:
            errors.append(f"Anchor BĐS bị lặp trong bài: {anchor}.")
        bds_anchors.add(anchor)
        if len(anchor) > 90:
            errors.append("Anchor quá dài, không tự nhiên.")
        if anchor and anchor.split() and all(len(w) > 0 for w in anchor.split()) and len(anchor.split()) < 2:
            errors.append(f"Anchor một từ dễ bị coi là nhồi từ khóa: {anchor}.")
        if not context:
            errors.append("Thiếu đoạn ngữ cảnh (context) giải thích vì sao liên kết phù hợp.")
        qs = parse_qs(parsed.query)
        if (qs.get("utm_source") or [""])[0] != service_key:
            errors.append("Link BĐS phải có utm_source đúng mã dịch vụ.")
        if (qs.get("utm_medium") or [""])[0] != "satellite":
            errors.append("Link BĐS phải có utm_medium=satellite.")
        if not (qs.get("utm_campaign") or [""])[0]:
            errors.append("Link BĐS phải có utm_campaign.")
        if (qs.get("utm_content") or [""])[0] != slug:
            errors.append("Link BĐS phải có utm_content bằng slug bài viết.")
        if (href, anchor) in body_pairs:
            bds_confirmed += 1
        else:
            errors.append(f"Liên kết BĐS khai báo không khớp thẻ <a> trong bài: {href}.")

    affiliate_links = article.get("affiliate_links") or []
    affiliate_confirmed = 0
    for item in affiliate_links:
        item = item or {}
        href = str(item.get("href") or "").strip()
        anchor = str(item.get("anchor") or "").strip()
        rel = str(item.get("rel") or "").lower().split()
        parsed = urlparse(href)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            errors.append("Link affiliate phải là URL http/https đầy đủ.")
            continue
        if "sponsored" not in rel or "nofollow" not in rel:
            errors.append("Link affiliate phải có rel chứa sponsored và nofollow.")
        if not anchor:
            errors.append("Link affiliate cần anchor rõ ràng.")
        match = next((a for a in anchors if a["href"] == href and a["text"] == anchor), None)
        if match:
            affiliate_confirmed += 1
        else:
            errors.append(f"Link affiliate khai báo không khớp thẻ <a> trong bài: {href}.")

    allowed_pairs = set()
    for item in internal_links:
        allowed_pairs.add((str((item or {}).get("href") or "").strip(), str((item or {}).get("anchor") or "").strip()))
    for item in bds_links:
        allowed_pairs.add((str((item or {}).get("href") or "").strip(), str((item or {}).get("anchor") or "").strip()))
    for item in affiliate_links:
        href = str((item or {}).get("href") or "").strip()
        anchor = str((item or {}).get("anchor") or "").strip()
        allowed_pairs.add((href, anchor))
    for anchor_item in anchors:
        pair = (anchor_item["href"], anchor_item["text"])
        if pair not in allowed_pairs:
            errors.append(f"Có thẻ <a> không khai báo trong bài: {anchor_item['href']}.")

    if internal_confirmed and bds_confirmed and first_internal_index is not None and bds_first_index is not None:
        if first_internal_index > bds_first_index:
            errors.append("Liên kết nội bộ trong dịch vụ nên xuất hiện trước liên kết ra BĐS.")

    if others:
        mine = _shingles(plain)
        for other in others:
            if other is article:
                continue
            if str(other.get("_file") or "") == str(article.get("_file") or "") and article.get("_file"):
                continue
            other_text = _plain_text(str(other.get("body_html") or ""))
            if not other_text:
                continue
            ratio = _jaccard(mine, _shingles(other_text))
            if ratio > 0.3:
                errors.append(
                    f"Nội dung trùng lặp quá cao với bài {other.get('slug') or other.get('_file')} ({ratio:.0%})."
                )
            if slug and str(other.get("slug") or "") == slug and service_key == str(other.get("service_key") or ""):
                errors.append("Slug bị trùng trong cùng dịch vụ.")
    return errors


def validated_articles() -> dict:
    articles, load_errors = load_satellite_files()
    report: list[dict] = []
    valid: list[dict] = []
    entries = list(load_errors)
    for article in articles:
        errors = validate_article(article, others=articles)
        entry = {
            "file": article.get("_file"),
            "service_key": article.get("service_key"),
            "slug": article.get("slug"),
            "title": article.get("title"),
            "valid": not errors,
            "errors": errors,
        }
        report.append(entry)
        if not errors:
            valid.append(article)
        else:
            entries.append(entry)
    return {"articles": valid, "report": report, "errors": entries}


def _is_approved(article: dict) -> bool:
    return str(article.get("approval_status") or "pending").strip().lower() == "approved"


def _approved_articles() -> list[dict]:
    return [a for a in validated_articles()["articles"] if _is_approved(a)]


def _service_or_404(db: Session, service_key: str) -> dict:
    service = get_service(db, service_key)
    if not service or service["key"] not in SATELLITE_SERVICES:
        raise_error(404, "Không tìm thấy dịch vụ vệ tinh.")
    return service


def _domain_base(service: dict) -> str:
    domain = str(service.get("domain") or "").strip().lower()
    return f"https://{domain}" if domain else ""


def _bds_public_base(db: Session) -> str:
    bds = get_service(db, "bds")
    if not bds:
        return ""
    return _domain_base(bds)


def _rewrite_body(body_html: str, *, bds_base: str, slug: str) -> str:
    def repl(match: re.Match) -> str:
        href = match.group(1)
        path = urlparse(href).path.rstrip("/") or "/"
        if not bds_base or path not in ALLOWED_BDS_PATHS:
            return match.group(0)
        return match.group(0).replace(f'href="{href}"', f'href="{bds_base}{href}"', 1)

    return re.sub(r'<a\s[^>]*href="([^"]+)"[^>]*>', repl, body_html or "")


def render_article(article: dict, service: dict, *, bds_base: str = "") -> dict:
    data = deepcopy(article)
    data.pop("_file", None)
    base = _domain_base(service)
    canonical_path = str(data.get("canonical_path") or "")
    data["canonical_url"] = f"{base}{canonical_path}" if base else canonical_path
    data["domain"] = service.get("domain") or ""
    data["domain_configured"] = bool(base)
    bds_links = []
    for item in data.get("bds_links") or []:
        entry = deepcopy(item)
        href = str(entry.get("href") or "")
        if bds_base and href.startswith("/"):
            entry["href"] = f"{bds_base}{href}"
        entry["link_type"] = "editorial_contextual"
        bds_links.append(entry)
    data["bds_links"] = bds_links
    for item in data.get("affiliate_links") or []:
        rel = str(item.get("rel") or "").lower().split()
        if "sponsored" not in rel:
            rel.append("sponsored")
        if "nofollow" not in rel:
            rel.append("nofollow")
        if "noopener" not in rel:
            rel.append("noopener")
        item["rel"] = " ".join(rel)
        item["link_type"] = "affiliate"
    data["body_html"] = _rewrite_body(str(data.get("body_html") or ""), bds_base=bds_base, slug=str(data.get("slug") or ""))
    data["links_summary"] = {
        "internal": len(data.get("internal_links") or []),
        "bds_editorial": len(data.get("bds_links") or []),
        "affiliate": len(data.get("affiliate_links") or []),
    }
    return data


def list_public_articles(db: Session, service_key: str | None = None) -> list[dict]:
    result = _approved_articles()
    output: list[dict] = []
    for article in result:
        key = str(article.get("service_key") or "")
        if service_key and key != service_key:
            continue
        service = get_service(db, key)
        if not service:
            continue
        bds_base = _bds_public_base(db)
        rendered = render_article(article, service, bds_base=bds_base)
        output.append(
            {
                "service_key": key,
                "slug": rendered["slug"],
                "title": rendered["title"],
                "meta_title": rendered["meta_title"],
                "meta_description": rendered["meta_description"],
                "excerpt": rendered["excerpt"],
                "canonical_url": rendered["canonical_url"],
                "published_at": rendered["published_at"],
                "updated_at": rendered["updated_at"],
                "author": rendered["author"],
                "robots": rendered["robots"],
                "links_summary": rendered["links_summary"],
            }
        )
    return output


def get_public_article(db: Session, service_key: str, slug: str) -> dict:
    service = _service_or_404(db, service_key)
    articles = _approved_articles()
    article = next(
        (a for a in articles if a.get("service_key") == service_key and a.get("slug") == slug),
        None,
    )
    if not article:
        raise_error(404, "Không tìm thấy bài viết.")
    rendered = render_article(article, service, bds_base=_bds_public_base(db))
    rendered["service"] = {"key": service["key"], "name": service["name"], "domain": service.get("domain") or ""}
    return rendered


def _xml_escape(value: str) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def sitemap_xml(db: Session, service_key: str) -> str:
    service = _service_or_404(db, service_key)
    base = _domain_base(service)
    if not base:
        raise_error(400, "Chưa cấu hình tên miền cho dịch vụ này; chưa thể tạo sitemap tuyệt đối.")
    articles = [
        a for a in _approved_articles()
        if a.get("service_key") == service_key and a.get("sitemap") is True
    ]
    urls = []
    for article in sorted(articles, key=lambda a: str(a.get("updated_at") or ""), reverse=True):
        loc = f"{base}{article['canonical_path']}"
        lastmod = str(article.get("updated_at") or "")[:10]
        urls.append(
            "  <url>\n"
            f"    <loc>{_xml_escape(loc)}</loc>\n"
            f"    <lastmod>{_xml_escape(lastmod)}</lastmod>\n"
            "    <changefreq>weekly</changefreq>\n"
            "    <priority>0.6</priority>\n"
            "  </url>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )


def robots_txt(db: Session, service_key: str) -> str:
    service = _service_or_404(db, service_key)
    base = _domain_base(service)
    lines = ["User-agent: *", "Allow: /"]
    if base:
        lines.append(f"Sitemap: {base}/sitemap.xml")
    else:
        lines.append("# Chưa cấu hình tên miền dịch vụ; chưa xuất dòng Sitemap tuyệt đối.")
    lines.append("")
    return "\n".join(lines)
