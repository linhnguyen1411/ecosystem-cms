"""RAG knowledge loading/retrieval, ported from server/modules/chat/ragKnowledgeService.ts."""

from __future__ import annotations

import os
import re
import time
import unicodedata
from pathlib import Path

_CACHE_TTL_SECONDS = 60
_cached_chunks: list[dict] | None = None
_last_loaded = 0.0


def normalize_vietnamese(text: str) -> str:
    value = str(text or "").lower()
    value = unicodedata.normalize("NFD", value)
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    value = value.replace("đ", "d")
    value = re.sub(r"[^a-z0-9\s]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def tokenize(text: str) -> list[str]:
    normalized = normalize_vietnamese(text)
    words = [w for w in re.split(r"\s+", normalized) if len(w) >= 2]
    stop_words = {
        "la", "va", "cua", "cho", "voi", "trong", "duoc", "cac", "nhung", "co", "khi",
        "de", "ve", "tren", "tai", "mot", "nay", "do", "tu", "theo", "nhu", "thi",
    }
    filtered = [w for w in words if w not in stop_words]

    ngrams: list[str] = []
    for i in range(len(words) - 1):
        pair = f"{words[i]} {words[i + 1]}"
        if (
            "dang tin" in pair
            or "ma gioi thieu" in pair
            or "referral" in pair
            or "bat dong san" in pair
            or "gio hang" in pair
            or "phan quyen" in pair
            or "duyet thanh vien" in pair
            or "pending" in pair
            or "team lead" in pair
            or "super admin" in pair
            or "desktop tool" in pair
            or "tai tool" in pair
            or "chinh chu" in pair
            or "moi gioi" in pair
            or "nam hoa xuan" in pair
            or "so hong" in pair
            or "so do" in pair
            or "hdmb" in pair
            or "dat coc" in pair
            or "hop dong" in pair
            or "hack" in pair
            or "tan cong" in pair
            or "lay danh sach" in pair
            or "lo hong" in pair
            or "bao mat" in pair
            or "an ninh" in pair
            or "vay tien" in pair
            or "the tin dung" in pair
            or "tin dung" in pair
            or "chuyen khoan" in pair
            or "chu nha" in pair
            or "so dien thoai" in pair
            or "du lieu dong" in pair
            or "thoi gian thuc" in pair
            or "bien dong" in pair
            or "son tra" in pair
            or "duoi 3 ty" in pair
        ):
            ngrams.append(pair)
    return list(dict.fromkeys([*ngrams, *filtered]))


def _chunk_markdown_content(rag_dir: Path, file_path: Path, raw_content: str) -> list[dict]:
    relative_name = file_path.relative_to(rag_dir).as_posix()
    lines = re.split(r"\r?\n", raw_content)
    chunks: list[dict] = []
    current_heading = file_path.stem
    current_lines: list[str] = []
    chunk_index = 0

    def flush_chunk() -> None:
        nonlocal chunk_index, current_lines
        text = "\n".join(current_lines).strip()
        if len(text) > 50:
            chunks.append(
                {
                    "id": f"{relative_name}#{chunk_index}",
                    "source_file": relative_name,
                    "section_title": current_heading,
                    "content": text,
                    "normalized_tokens": tokenize(f"{current_heading}\n{text}"),
                }
            )
            chunk_index += 1
        current_lines = []

    for line in lines:
        if re.match(r"^#{1,3}\s+", line):
            flush_chunk()
            current_heading = re.sub(r"^#{1,3}\s+", "", line).strip()
            current_lines.append(line)
        else:
            current_lines.append(line)
            if len(current_lines) >= 60:
                flush_chunk()
    flush_chunk()
    return chunks


def _scan_markdown_files(directory: Path) -> list[Path]:
    if not directory.exists():
        return []
    files: list[Path] = []
    for root, dirs, filenames in os.walk(directory):
        dirs[:] = sorted(d for d in dirs if d != "tests" and not d.startswith("."))
        for name in sorted(filenames):
            if name.startswith(".") or not name.endswith(".md"):
                continue
            files.append(Path(root) / name)
    return files


def _resolve_rag_dir() -> Path:
    cwd_dir = Path.cwd() / "docs" / "rag"
    if cwd_dir.exists():
        return cwd_dir
    repo_dir = Path(__file__).resolve().parents[3] / "docs" / "rag"
    if repo_dir.exists():
        return repo_dir
    backend_dir = Path(__file__).resolve().parents[2] / "docs" / "rag"
    return backend_dir


def load_rag_knowledge_base(force_reload: bool = False) -> list[dict]:
    global _cached_chunks, _last_loaded
    now = time.time()
    if _cached_chunks is not None and not force_reload and now - _last_loaded < _CACHE_TTL_SECONDS:
        return _cached_chunks

    rag_dir = _resolve_rag_dir()
    chunks: list[dict] = []
    for file_path in _scan_markdown_files(rag_dir):
        try:
            content = file_path.read_text(encoding="utf-8")
            chunks.extend(_chunk_markdown_content(rag_dir, file_path, content))
        except OSError:
            continue
    _cached_chunks = chunks
    _last_loaded = now
    return chunks


def retrieve_rag_knowledge(query: str, max_chunks: int = 4) -> dict:
    chunks = load_rag_knowledge_base()
    if not chunks:
        return {"chunks": [], "formatted_context": ""}
    query_tokens = tokenize(query)
    normalized_query = normalize_vietnamese(query)
    if not query_tokens and not normalized_query:
        return {"chunks": [], "formatted_context": ""}

    scored: list[tuple[int, dict]] = []
    for chunk in chunks:
        score = 0
        normalized_heading = normalize_vietnamese(chunk["section_title"])
        if normalized_query and normalized_query in normalized_heading:
            score += 15

        is_security_query = any(
            keyword in normalized_query
            for keyword in (
                "hack",
                "tan cong",
                "lo hong",
                "xam nhap",
                "danh sach khach hang",
                "lay het danh sach",
            )
        )
        if is_security_query and (
            "08-escalation" in chunk["source_file"]
            or "06-limitations" in chunk["source_file"]
            or "bao mat" in normalized_heading
            or "an ninh" in normalized_heading
        ):
            score += 30

        if "gio hang" in normalized_query and (
            "cho toi xem" in normalized_query or len(normalized_query) < 25
        ):
            if "00-product-overview" in chunk["source_file"] or "user-guide" in chunk["source_file"]:
                score += 15

        chunk_tokens = chunk["normalized_tokens"]
        for token in query_tokens:
            if " " in token and token in normalized_heading:
                score += 8
            elif " " in token and token in chunk_tokens:
                score += 5
            elif token in normalized_heading:
                score += 4
            elif token in chunk_tokens:
                score += 1
        scored.append((score, chunk))

    scored.sort(key=lambda item: item[0], reverse=True)
    top_chunks = [chunk for score, chunk in scored if score > 2][:max_chunks]
    formatted_context = "\n\n".join(
        f"--- NGUỒN TRI THỨC [{chunk['source_file']} > {chunk['section_title']}] ---\n{chunk['content']}"
        for chunk in top_chunks
    )
    return {"chunks": top_chunks, "formatted_context": formatted_context}
