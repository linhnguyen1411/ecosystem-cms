"""Kịch bản tự động hoá mô phỏng cục bộ — không gửi/đăng gì ra nền tảng ngoài.

Trạng thái được lưu ở `core.settings` key `automations` để giữ nguyên giữa các lần
khởi động lại; `run-demo` chỉ cập nhật số lần chạy và nhật ký mô phỏng.
"""

from __future__ import annotations

import copy

from sqlalchemy.orm import Session

from ..models import AppSetting, utcnow
from .common import iso_or_none

DEFAULT_AUTOMATIONS = [
    {
        "id": "auto-listing-moderation",
        "name": "Tin mới gửi duyệt → nhắc quản trị viên",
        "trigger_event": "property_submitted",
        "action_description": (
            "Ghi nhận tin sale gửi duyệt và tạo thông báo nội bộ cho quản trị viên. "
            "Chỉ mô phỏng trong CMS, không tự đăng ra nền tảng ngoài."
        ),
        "status": "inactive",
        "run_count": 0,
        "logs": [],
    },
    {
        "id": "auto-lead-followup",
        "name": "Khách để lại thông tin → nhắc sale phụ trách",
        "trigger_event": "lead_created",
        "action_description": (
            "Chấm điểm lead mới và tạo thông báo nội bộ cho sale được giao. "
            "Không tự gửi tin nhắn ra ngoài khi chưa có cấu hình kênh."
        ),
        "status": "inactive",
        "run_count": 0,
        "logs": [],
    },
    {
        "id": "auto-share-template-review",
        "name": "Mẫu nội dung Fanpage/Group chờ duyệt → nhắc duyệt",
        "trigger_event": "share_template_submitted",
        "action_description": (
            "Nhắc người có quyền property.distribute duyệt mẫu nội dung. "
            "Hệ thống không tự động đăng bài lên Fanpage/Group."
        ),
        "status": "inactive",
        "run_count": 0,
        "logs": [],
    },
]


def _row(db: Session) -> AppSetting | None:
    return db.query(AppSetting).filter(AppSetting.key == "automations").first()


def _normalize(task: dict, base: dict | None = None) -> dict:
    merged = dict(base or {})
    merged.update(task)
    merged.setdefault("status", "inactive")
    merged.setdefault("run_count", 0)
    merged.setdefault("logs", [])
    return {
        "id": str(merged.get("id") or ""),
        "name": str(merged.get("name") or ""),
        "trigger_event": str(merged.get("trigger_event") or ""),
        "action_description": str(merged.get("action_description") or ""),
        "status": "active" if merged.get("status") == "active" else "inactive",
        "last_run": merged.get("last_run"),
        "run_count": int(merged.get("run_count") or 0),
        "logs": [str(line) for line in (merged.get("logs") or [])][:20],
    }


def list_automations(db: Session) -> list[dict]:
    row = _row(db)
    stored = row.data.get("items") if row and isinstance(row.data, dict) else None
    if not isinstance(stored, list):
        return copy.deepcopy(DEFAULT_AUTOMATIONS)
    defaults = {item["id"]: item for item in DEFAULT_AUTOMATIONS}
    seen: set[str] = set()
    result: list[dict] = []
    for item in stored:
        if not isinstance(item, dict):
            continue
        task = _normalize(item, defaults.get(str(item.get("id") or "")))
        if task["id"] and task["id"] not in seen:
            result.append(task)
            seen.add(task["id"])
    for default in DEFAULT_AUTOMATIONS:
        if default["id"] not in seen:
            result.append(copy.deepcopy(default))
    return result


def _save(db: Session, tasks: list[dict]) -> list[dict]:
    row = _row(db)
    payload = {"items": tasks}
    if row:
        row.data = payload
        row.updated_at = utcnow()
    else:
        db.add(AppSetting(key="automations", data=payload, updated_at=utcnow()))
    db.commit()
    return tasks


def toggle_automation(db: Session, task_id: str) -> dict:
    tasks = list_automations(db)
    target = next((item for item in tasks if item["id"] == task_id), None)
    if not target:
        raise KeyError(task_id)
    target["status"] = "inactive" if target["status"] == "active" else "active"
    now = iso_or_none(utcnow())
    target["logs"] = [
        f"{now} - Trạng thái hoạt động chuyển sang: {target['status'].upper()}",
        *target["logs"],
    ][:20]
    _save(db, tasks)
    return target


def run_demo(db: Session, actor_id: str | None = None) -> list[dict]:
    tasks = list_automations(db)
    now = iso_or_none(utcnow())
    for task in tasks:
        if task["status"] != "active":
            continue
        task["last_run"] = now
        task["run_count"] = int(task.get("run_count") or 0) + 1
        actor = f" bởi {actor_id}" if actor_id else ""
        task["logs"] = [
            f"{now} - Chạy thử mô phỏng thủ công{actor}; không gửi/đăng ra nền tảng ngoài.",
            *task["logs"],
        ][:20]
    _save(db, tasks)
    return tasks
