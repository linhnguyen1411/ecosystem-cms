"""Nội dung tài liệu đầu tư tĩnh (lead magnet) — cùng nguồn với frontend `src/leadGen`."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA_FILE = Path(__file__).with_name("lead_magnet_content.json")


@lru_cache(maxsize=1)
def _load() -> dict:
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def list_magnets() -> list[dict]:
    return list(_load().get("magnets") or [])


def get_magnet(slug: str) -> dict | None:
    return next((item for item in list_magnets() if item.get("slug") == slug), None)


def get_content(slug: str) -> dict | None:
    content = (_load().get("contents") or {}).get(slug)
    if not isinstance(content, dict):
        return None
    return content


def _content_type(content: dict | None) -> str:
    kind = str((content or {}).get("type") or "")
    if kind == "investment-playbook":
        return "opportunity-framework"
    if kind == "investment-report":
        return "report"
    return kind or "report"


def _item_count(content: dict | None) -> int:
    if not isinstance(content, dict):
        return 0
    if content.get("type") == "investment-playbook":
        return sum(len(chapter.get("subsections") or []) for chapter in content.get("chapters") or [])
    if content.get("type") == "investment-report":
        return sum(len(chapter.get("blocks") or []) for chapter in content.get("chapters") or [])
    if content.get("type") == "opportunity-framework":
        return len(content.get("groups") or [])
    if content.get("type") == "report":
        return len(content.get("sections") or [])
    if content.get("type") == "map":
        return len(content.get("zones") or [])
    return 0


def list_content_meta() -> list[dict]:
    rows = []
    for magnet in list_magnets():
        content = get_content(str(magnet.get("slug") or ""))
        rows.append(
            {
                "slug": magnet.get("slug"),
                "title": magnet.get("title"),
                "contentType": _content_type(content),
                "source": (content or {}).get("source") or "static-framework",
                "itemCount": _item_count(content),
            }
        )
    return rows
