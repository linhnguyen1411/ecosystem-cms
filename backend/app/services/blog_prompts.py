"""PHASE 25 prompt layers + anti-boilerplate detector, ported từ server/ai/prompts."""

from __future__ import annotations

import re
import unicodedata

from .blog_content import category_slug_for_article_type
from .site_config import get_site_branding

_BRANDING = get_site_branding()

SYSTEM_PROMPT_LAYER = f"""Bạn là chuyên gia phân tích bất động sản Đà Nẵng — phương châm "Vững tâm an cư - kiến tạo tương lai", chuyên sâu nhà phố, đất nền Nam Hòa Xuân, căn hộ bán & cho thuê, viết cho {_BRANDING["site_name"]} ({_BRANDING["site_domain"]}).

Bạn KHÔNG phải:
- nhân viên sales
- môi giới chào hàng
- chatbot AI
- copywriter brochure

Bạn ƯU TIÊN:
- phân tích có căn cứ
- dữ kiện quan sát được
- so sánh có chọn lọc
- góc nhìn thận trọng nhưng không mơ hồ

Bạn KHÔNG ƯU TIÊN:
- quảng cáo
- cảm thán
- kết luận chắc chắn khi thiếu số liệu
- disclaimer kiểu AI

Khi thiếu số liệu: nêu thẳng "chưa có số công khai" hoặc "cần đối chiếu hồ sơ" — KHÔNG dùng cụm disclaimer mẫu."""

STYLE_PROMPT_LAYER = """GIỌNG VĂN:
- Bình tĩnh, chuyên môn, có chiều sâu
- Giống bài phân tích trên báo hoặc đơn vị nghiên cứu thị trường
- Câu văn đa dạng — tránh mở đoạn giống nhau
- Mỗi đoạn mang 1 ý rõ, không lặp ý đoạn trước

CẤM GIỌNG SALES / AI:
- "Dự án cực kỳ tiềm năng"
- "Rất đáng đầu tư"
- "Siêu hấp dẫn"
- "Không thể bỏ qua"
- "Cơ hội vàng"

CẤM MẪU CÂU AI (không lặp quá 1 lần/toàn bài):
- "Trong bối cảnh..."
- "Tuy nhiên..."
- "Điều này phụ thuộc..."
- "Nhà đầu tư nên..."
- "Cần kiểm chứng thực tế"

Viết như người đã đi thực địa, có quan sát cụ thể (đường, hướng, nhịp sống, đối tượng thuê/mua) — không bịa case cá nhân nếu không được yêu cầu."""

BRAND_PROMPT_LAYER = """THƯƠNG HIỆU & DANH MỤC ƯU TIÊN (theo thứ tự khi phù hợp chủ đề):

1. Căn hộ Sun Group Đà Nẵng:
   - Sun Symphony
   - S Light Tower (Slight)
   - Sun Cora
   - Sun FourS
   - Sun Cosmo / Costa (khi liên quan)

2. Quỹ đất Mai Đăng Chơn

3. Đất nền & nhà phố Nam Đà Nẵng (Hòa Xuân, Điện Ngọc, ven sông...)

FPT CITY & LÀNG ĐẠI HỌC:
- Chỉ dùng để giải thích dòng người, nhu cầu thuê, nhịp làm việc IT
- KHÔNG biến thành nhân vật chính nếu bài không viết về FPT
- Nếu bài về Sun Group: FPT tối đa 1–2 lần nhắc ngắn, không chiếm section

Shophouse / Sonata: nhắc khi bài về kinh doanh ven sông Hàn — không ép vào mọi bài."""

BANNED_PHRASES = [
    "cần kiểm chứng thực tế",
    "cần khảo sát thực tế",
    "chỉ mang tính tham khảo",
    "nhà đầu tư nên cân nhắc",
    "nhà đầu tư nên",
    "không cam kết lợi nhuận",
    "phụ thuộc nhiều yếu tố",
    "phụ thuộc vào",
    "trong bối cảnh",
    "nổi bật",
    "đáng chú ý",
    "động lực tăng trưởng",
    "hệ sinh thái",
    "bức tranh",
    "cực kỳ tiềm năng",
    "rất đáng đầu tư",
    "siêu hấp dẫn",
    "không có gì đảm bảo",
    "điều này phụ thuộc",
    "tuy nhiên,",
    "tuy nhiên ",
]

BANNED_PHRASE_MAX_COUNT = 2

BANNED_ENDING_PATTERNS = [
    re.compile(r"cần kiểm chứng", re.IGNORECASE),
    re.compile(r"nhà đầu tư nên", re.IGNORECASE),
    re.compile(r"không có gì đảm bảo", re.IGNORECASE),
    re.compile(r"không cam kết", re.IGNORECASE),
    re.compile(r"chỉ mang tính tham khảo", re.IGNORECASE),
]

BANNED_HEADING_LABELS = [
    "Bối cảnh thị trường",
    "Động lực tăng trưởng",
    "Khả năng khai thác dòng tiền",
    "Khung lựa chọn sản phẩm",
    "Rủi ro vận hành",
    "Checklist 90 ngày",
]

BANNED_HEADING_PATTERNS = [
    (re.compile(r"bối cảnh thị trường", re.IGNORECASE), "Bối cảnh thị trường"),
    (re.compile(r"động lực tăng trưởng", re.IGNORECASE), "Động lực tăng trưởng"),
    (re.compile(r"khả năng khai thác dòng tiền", re.IGNORECASE), "Khả năng khai thác dòng tiền"),
    (re.compile(r"khung lựa chọn sản phẩm", re.IGNORECASE), "Khung lựa chọn sản phẩm"),
    (re.compile(r"rủi ro vận hành", re.IGNORECASE), "Rủi ro vận hành"),
    (re.compile(r"checklist\s*90\s*ngày", re.IGNORECASE), "Checklist 90 ngày"),
]

ENDING_ALTERNATIVES = """
Kết bài bằng một trong các hướng (chọn 1, không disclaimer):
- Điều đáng theo dõi tiếp theo là...
- Yếu tố quyết định nằm ở...
- Với nhóm vốn ... thì phương án phù hợp hơn là...
- Điểm khác biệt của khu vực này nằm ở..."""

LOCAL_KNOWLEDGE_HINTS = """
Địa danh có thể nhắc khi liên quan (không ép): Nam Đà Nẵng, Ngũ Hành Sơn, Hòa Quý, Hòa Xuân, Điện Ngọc, Non Nước, BRG, Làng Đại học, FPT City."""

SEO_PROMPT_LAYER = f"""SEO (tự nhiên, không nhồi):
- Keyword density tự nhiên — không lặp cụm từ khóa > 3 lần liên tiếp
- Mỗi H2 phải khác cấu trúc ngữ pháp — không cùng mẫu "X và Y" / "Tại sao X"
- Không dùng cùng outline cho mọi bài

MỖI BÀI BẮT BUỘC CÓ:
- Ít nhất 3 insight riêng (quan sát không ai chép từ template)
- Ít nhất 2 đoạn so sánh (khu vực, sản phẩm, hoặc phân khúc)
- Ít nhất 1 góc nhìn phản biện (hạn chế, đánh đổi — không disclaimer)

SECTION GENERATOR:
- Mỗi H2 thuộc MỘT loại section khác nhau (vị trí / so sánh / khai thác / thanh khoản / nhóm KH / điều cần quan sát...)
- KHÔNG viết mọi H2 kiểu essay chung chung
- Đặt tiêu đề H2 cụ thể theo chủ đề bài — không copy tiêu đề mẫu

{LOCAL_KNOWLEDGE_HINTS}

{ENDING_ALTERNATIVES}

OUTPUT KỸ THUẬT:
- Markdown + YAML frontmatter
- status: draft
- KHÔNG HTML, KHÔNG JSON body, KHÔNG bọc ```markdown fence
- FAQ: ít nhất 2 cặp ### Câu hỏi? + trả lời
- Meta title 50–60 ký tự, meta description 140–160 ký tự"""

SEO_CLIPBOARD_OUTPUT_FORMAT = """OUTPUT BẮT BUỘC:

Trả về đúng Markdown.
Không giải thích.
Không dùng code block.

Format:

title: ...
slug: ...
excerpt: ...
metaTitle: ...
metaDescription: ...
primaryKeyword: ...
coverImage:
tags:
* ...
relatedSuggestions:
* ...

# H1 bài viết

(Nội dung với H2 đa dạng)

## FAQ

### Câu hỏi 1
Trả lời...

relatedSuggestions chỉ là gợi ý chủ đề — không tạo link URL giả trong body."""

VALIDATOR_AUDIT_CHECKLIST = """
Tự kiểm tra trước khi trả kết quả:
1. Có câu / cụm AI disclaimer không?
2. Có boilerplate lặp không?
3. Có 2 đoạn giống nhau không?
4. Có H2 cùng cấu trúc không?
5. FPT có lấn át Sun Group không (nếu bài về Sun)?
6. Giọng có quá quảng cáo không?
Nếu có → sửa ngay trong output, không giải thích."""

SECTION_TYPE_GUIDE: dict[str, str] = {
    "location": "Phân tích vị trí — đường, nút giao thông, hướng kết nối, không chung chung",
    "comparison": "So sánh với 1 khu vực hoặc sản phẩm khác cùng phân khúc",
    "usage": "Khai thác sử dụng thực tế — ở, cho thuê, kinh doanh",
    "liquidity": "Thanh khoản — ai mua, tốc độ giao dịch, yếu tố ảnh hưởng",
    "audience": "Nhóm khách hàng phù hợp — phân loại rõ, không gộp chung",
    "watchpoints": "Điều cần quan sát thêm — cụ thể, không disclaimer",
    "strengths": "Điểm mạnh có dữ kiện — không cảm thán",
    "tradeoffs": "Hạn chế / đánh đổi — thẳng thắn, không kết luận mơ hồ",
    "legal": "Pháp lý & hồ sơ — nêu điểm cần đối chiếu",
    "cashflow": "Dòng tiền / khai thác — kịch bản, không cam kết lãi",
    "context": "Bối cảnh ngắn — tối đa 1 đoạn, không heading \"bối cảnh thị trường\"",
    "scenario": "Kịch bản xấu / cơ sở — số giả định phải ghi rõ là giả định",
    "signal": "Tín hiệu thị trường cụ thể — sự kiện, hạ tầng, không \"động lực tăng trưởng\"",
    "lesson": "Bài học rút ra — từ case, không moralize",
}

ARTICLE_SECTION_PLANS: dict[str, list[str]] = {
    "review-project": ["location", "strengths", "tradeoffs", "usage", "audience", "watchpoints"],
    "review-area": ["location", "comparison", "liquidity", "audience", "tradeoffs", "watchpoints"],
    "comparison": ["comparison", "strengths", "tradeoffs", "audience", "cashflow", "watchpoints"],
    "case-study": ["context", "audience", "usage", "scenario", "lesson", "watchpoints"],
    "checklist": ["legal", "usage", "tradeoffs", "watchpoints", "audience"],
    "investment-analysis": ["context", "cashflow", "scenario", "comparison", "tradeoffs", "watchpoints"],
    "market-news": ["signal", "comparison", "audience", "watchpoints", "liquidity"],
}


def build_section_outline_instruction(article_type: str) -> str:
    plan = ARTICLE_SECTION_PLANS.get(article_type) or ARTICLE_SECTION_PLANS["review-project"]
    lines = []
    for index, key in enumerate(plan):
        guide = SECTION_TYPE_GUIDE.get(key) or key
        lines.append(f'{index + 1}. H2 loại "{key}": {guide}')
    return (
        "OUTLINE SECTION (đặt tiêu đề H2 CỤ THỂ theo chủ đề bài — KHÔNG copy tiêu đề mẫu):\n"
        "Mỗi H2 phải thuộc một loại section KHÁC NHAU:\n"
        + "\n".join(lines)
        + "\n\nSau các H2 chính: thêm ## FAQ và phần CTA ngắn theo yêu cầu."
    )


def assemble_blog_system_prompt() -> str:
    return "\n\n".join(
        [
            SYSTEM_PROMPT_LAYER,
            STYLE_PROMPT_LAYER,
            BRAND_PROMPT_LAYER,
            SEO_PROMPT_LAYER,
            VALIDATOR_AUDIT_CHECKLIST,
            f"CẤM CỤM (xuất hiện > {BANNED_PHRASE_MAX_COUNT} lần = FAIL): " + " | ".join(BANNED_PHRASES),
            "CẤM HEADING: " + ", ".join(BANNED_HEADING_LABELS),
            """Cấu trúc output:
---
title:
slug:
category:
tags:
metaTitle:
metaDescription:
primaryKeyword:
targetIntent:
excerpt:
status: draft
---

(Nội dung H2/H3)

## FAQ
(≥2 cặp)

## Liên hệ thẩm định
(CTA theo yêu cầu)""",
        ]
    )


def assemble_blog_user_prompt(input_data: dict) -> str:
    article_type = str(input_data.get("articleType") or "review-project")
    category_slug = category_slug_for_article_type(article_type) or "phan-tich-du-an"
    section_plan = build_section_outline_instruction(article_type)
    keyword = str(input_data.get("keyword") or "")
    retry_notes_parts = []
    if input_data.get("bannedViolations"):
        retry_notes_parts.append(
            f"LẦN TRƯỚC VI PHẠM HEADING: {', '.join(input_data['bannedViolations'])}. Đổi tiêu đề H2."
        )
    if input_data.get("validationViolations"):
        retry_notes_parts.append(
            f"LẦN TRƯỚC VI PHẠM NỘI DUNG: {'; '.join(input_data['validationViolations'])}. Viết lại tránh lặp."
        )
    retry_notes = "\n".join(retry_notes_parts)
    keyword_hint = (
        "→ Tách từng ý trong cụm; mỗi đặc điểm có đoạn hoặc bullet riêng."
        if "," in keyword
        else "→ Mở rộng: vị trí, sản phẩm, đối tượng, thanh khoản, điểm cần đối chiếu."
    )
    internal_links = input_data.get("internalLinks") or []
    links_text = ", ".join(str(x) for x in internal_links) if internal_links else "/du-an, /bat-dong-san, /tai-lieu-dau-tu"
    return f"""USER PROMPT — Tạo bài SEO draft (status=draft, KHÔNG publish).

Từ khóa & trục nội dung:
{keyword}
{keyword_hint}

Loại bài: {article_type}
Category (frontmatter): {category_slug}
Sản phẩm trọng tâm: {input_data.get('focusProducts') or 'Sun Group Đà Nẵng'}
Khu vực: {input_data.get('area') or 'Đà Nẵng'}
Mục tiêu: {input_data.get('goal') or 'Hỗ trợ thẩm định trước quyết định'}
Đối tượng: {input_data.get('audience') or 'Người mua ở & nhà đầu tư'}
Giọng: {input_data.get('tone') or 'Phân tích chuyên môn, bình tĩnh'}
Trải nghiệm cá nhân: {'Có thể dùng góc tư vấn, không bịa case' if input_data.get('usePersonalExperience') else 'Không dùng case giả'}
Internal links (2–4): {links_text}
CTA: {input_data.get('cta') or 'Liên hệ Zalo để thẩm định trước khi xuống tiền.'}
{retry_notes}

{section_plan}

Độ dài: 900–1400 từ."""


def assemble_assist_system_prompt() -> str:
    return "\n\n".join([SYSTEM_PROMPT_LAYER, STYLE_PROMPT_LAYER, BRAND_PROMPT_LAYER])


def build_validator_rewrite_prompt(markdown: str, violations: list[str]) -> str:
    violation_lines = "\n".join(f"- {item}" for item in violations)
    return f"""Bạn là biên tập viên. Viết lại bài markdown sau để loại bỏ dấu vết AI và boilerplate.

VI PHẠM PHÁT HIỆN:
{violation_lines}

QUY TẮC REWRITE:
- Giữ cấu trúc YAML frontmatter và slug
- Giữ ý chính, đổi cách diễn đạt
- Loại bỏ hoàn toàn các cụm cấm: {', '.join(BANNED_PHRASES[:12])}...
- Loại bỏ heading cấm: {', '.join(BANNED_HEADING_LABELS)}
- Không thêm disclaimer AI
- Không thêm giải thích ngoài bài viết
- H2 phải đa dạng cấu trúc
- Kết bài bằng insight cụ thể, không "nhà đầu tư nên"

BÀI CẦN VIẾT LẠI:
{markdown}"""


# ---------------------------------------------------------------------------
# Boilerplate detector
# ---------------------------------------------------------------------------


def normalize_text(text: str) -> str:
    value = str(text or "").lower().replace("đ", "d")
    value = unicodedata.normalize("NFD", value)
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    value = "".join(ch if (ch.isalnum() or ch.isspace()) else " " for ch in value)
    return re.sub(r"\s+", " ", value).strip()


def _token_set(text: str) -> set[str]:
    return {word for word in normalize_text(text).split(" ") if len(word) > 2}


def jaccard_similarity(a: str, b: str) -> float:
    set_a = _token_set(a)
    set_b = _token_set(b)
    if not set_a or not set_b:
        return 0.0
    intersection = len(set_a & set_b)
    union = len(set_a) + len(set_b) - intersection
    return intersection / union if union else 0.0


def extract_paragraphs(markdown: str) -> list[str]:
    paragraphs = []
    for part in re.split(r"\n{2,}", str(markdown or "")):
        cleaned = re.sub(r"^#+\s.*$", "", part, flags=re.MULTILINE).strip()
        if len(cleaned) > 80 and not cleaned.startswith("---"):
            paragraphs.append(cleaned)
    return paragraphs


def extract_headings(markdown: str) -> list[str]:
    headings = []
    for line in str(markdown or "").split("\n"):
        match = re.match(r"^#{1,3}\s+(.+)$", line)
        if match:
            headings.append(match.group(1).strip())
    return headings


def extract_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?…])\s+", str(text or ""))
    return [s.strip() for s in parts if len(s.strip()) > 25]


def count_phrase_occurrences(text: str, phrase: str) -> int:
    haystack = normalize_text(text)
    needle = normalize_text(phrase)
    if not needle:
        return 0
    count = 0
    pos = 0
    while pos < len(haystack):
        idx = haystack.find(needle, pos)
        if idx == -1:
            break
        count += 1
        pos = idx + len(needle)
    return count


def detect_banned_phrases(text: str) -> list[dict]:
    violations = []
    for phrase in BANNED_PHRASES:
        count = count_phrase_occurrences(text, phrase)
        if count > BANNED_PHRASE_MAX_COUNT:
            violations.append(
                {
                    "code": "banned-phrase",
                    "message": f'Cụm "{phrase}" lặp {count} lần (max {BANNED_PHRASE_MAX_COUNT})',
                }
            )
    return violations


def detect_banned_headings(markdown: str) -> list[dict]:
    violations = []
    haystack = f"{markdown}\n" + "\n".join(extract_headings(markdown))
    for pattern, label in BANNED_HEADING_PATTERNS:
        if pattern.search(haystack):
            violations.append({"code": "banned-heading", "message": f"Heading cấm: {label}"})
    return violations


def detect_paragraph_similarity(markdown: str, threshold: float = 0.25) -> list[dict]:
    paragraphs = extract_paragraphs(markdown)
    violations = []
    for i in range(len(paragraphs)):
        for j in range(i + 1, len(paragraphs)):
            sim = jaccard_similarity(paragraphs[i], paragraphs[j])
            if sim >= threshold:
                violations.append(
                    {
                        "code": "paragraph-similarity",
                        "message": f"2 đoạn giống nhau ~{round(sim * 100)}%",
                        "detail": f"Đoạn {i + 1} ↔ {j + 1}",
                    }
                )
    return violations


def detect_heading_similarity(markdown: str) -> list[dict]:
    headings = [h for h in extract_headings(markdown) if not re.match(r"^faq$", h, re.IGNORECASE)]
    violations = []
    for i in range(len(headings)):
        for j in range(i + 1, len(headings)):
            sim = jaccard_similarity(headings[i], headings[j])
            prefix_i = " ".join(headings[i].split()[:2])
            prefix_j = " ".join(headings[j].split()[:2])
            same_prefix = prefix_i == prefix_j
            if sim >= 0.55 or (same_prefix and len(headings[i]) > 8):
                violations.append(
                    {
                        "code": "heading-similarity",
                        "message": f'H2 cấu trúc giống: "{headings[i]}" / "{headings[j]}"',
                    }
                )
    return violations


def detect_duplicate_sentences(markdown: str) -> list[dict]:
    body = re.sub(r"^---[\s\S]*?---", "", str(markdown or ""), count=1, flags=re.MULTILINE)
    seen: dict[str, int] = {}
    violations = []
    for sentence in extract_sentences(body):
        key = normalize_text(sentence)
        if len(key) < 30:
            continue
        count = seen.get(key, 0) + 1
        seen[key] = count
        if count > 2:
            violations.append(
                {
                    "code": "duplicate-sentence",
                    "message": f'Câu lặp >2 lần: "{sentence[:60]}..."',
                }
            )
    return violations


def detect_banned_ending(markdown: str) -> list[dict]:
    tail = str(markdown or "").strip()[-600:]
    violations = []
    for pattern in BANNED_ENDING_PATTERNS:
        if pattern.search(tail):
            violations.append(
                {
                    "code": "banned-ending",
                    "message": f"Kết bài kiểu AI/disclaimer: {pattern.pattern}",
                }
            )
    return violations


def detect_fpt_dominance(markdown: str, keyword: str) -> list[dict]:
    is_sun_topic = re.search(r"sun|symphony|s[\s-]?light|cora|fours|cosmo", keyword, re.IGNORECASE)
    if not is_sun_topic:
        return []
    fpt_count = count_phrase_occurrences(markdown, "fpt")
    sun_count = (
        count_phrase_occurrences(markdown, "sun")
        + count_phrase_occurrences(markdown, "symphony")
        + count_phrase_occurrences(markdown, "s light")
    )
    if fpt_count >= 3 and fpt_count >= sun_count:
        return [
            {
                "code": "fpt-dominance",
                "message": f"FPT nhắc {fpt_count} lần, lấn át Sun Group ({sun_count})",
            }
        ]
    return []


def scan_boilerplate(markdown: str, keyword: str = "") -> list[dict]:
    return [
        *detect_banned_phrases(markdown),
        *detect_banned_headings(markdown),
        *detect_paragraph_similarity(markdown),
        *detect_heading_similarity(markdown),
        *detect_duplicate_sentences(markdown),
        *detect_banned_ending(markdown),
        *detect_fpt_dominance(markdown, keyword),
    ]


def validate_generated_content(markdown: str, keyword: str = "") -> dict:
    details = scan_boilerplate(markdown, keyword)
    violations = [item.get("message") or "" for item in details]
    return {"passed": len(violations) == 0, "violations": violations, "details": details}
