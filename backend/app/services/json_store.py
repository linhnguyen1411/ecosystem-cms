"""Kho JSON nhỏ trong core.settings cho cấu hình CMS dịch vụ (không cần đổi schema)."""

from __future__ import annotations

from copy import deepcopy

from sqlalchemy.orm import Session

from ..models import AppSetting, utcnow


def get_json_setting(db: Session, key: str, default):
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if not row or not isinstance(row.data, dict):
        return deepcopy(default)
    return deepcopy(row.data)


def set_json_setting(db: Session, key: str, data: dict) -> None:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if row:
        row.data = deepcopy(data)
        row.updated_at = utcnow()
    else:
        db.add(AppSetting(key=key, data=deepcopy(data), updated_at=utcnow()))
