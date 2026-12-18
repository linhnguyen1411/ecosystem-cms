"""Ranh giới mô-đun của modular monolith.

Chỉ `core`, `bds`, `analytics` đang hoạt động thật ở giai đoạn 1.
`varena`, `iqkids`, `nongsan`, `giaitri` là ranh giới dự phòng (chưa có route/schema).
"""

from importlib import import_module

MODULE_KEYS = ("core", "bds", "analytics", "varena", "iqkids", "nongsan", "giaitri")


def list_modules() -> list[dict]:
    modules = []
    for key in MODULE_KEYS:
        module = import_module(f"app.modules.{key}")
        modules.append(dict(module.MODULE))
    return modules


def get_module(key: str) -> dict | None:
    for item in list_modules():
        if item["key"] == key:
            return item
    return None
