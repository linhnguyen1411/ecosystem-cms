"""Đánh dấu IQ Kids đã lên sóng trong registry dịch vụ của CMS.

Không chạy migration này trên production khi chưa có duyệt deploy riêng.
Idempotent: cập nhật dòng `core.site_products.key='iqkids'` nếu có, tạo mới nếu chưa có;
giữ nguyên hotline/notes/features đã cấu hình.
"""

from __future__ import annotations

import json

from alembic import op
from sqlalchemy import text

revision = "0004_iqkids_live"
down_revision = "0003_hlcp_ingestion"
branch_labels = None
depends_on = None

SERVICE_KEY = "iqkids"
SERVICE_NAME = "IQ Kids"
SERVICE_DOMAIN = "iqkids.houseandlife.vn"
PUBLIC_URL = "https://iqkids.houseandlife.vn"
ADMIN_URL = "https://iqkids.houseandlife.vn/admin"
ROW_ID = "site-iqkids"


def _table_name(dialect: str, schema: str, table: str) -> str:
    return table if dialect == "sqlite" else f"{schema}.{table}"


def _table_exists(bind, dialect: str, schema: str, table: str) -> bool:
    if dialect == "sqlite":
        row = bind.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name=:name"),
            {"name": table},
        ).first()
        return row is not None
    row = bind.execute(
        text(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema=:schema AND table_name=:table"
        ),
        {"schema": schema, "table": table},
    ).first()
    return row is not None


def _parse_config(raw) -> dict:
    data = raw
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError:
            data = {}
    if not isinstance(data, dict):
        return {}
    return dict(data)


def _live_config(raw) -> dict:
    config = _parse_config(raw)
    config["path"] = str(config.get("path") or "/iqkids")
    features = config.get("features")
    config["features"] = features if isinstance(features, dict) else {}
    config["public_url"] = PUBLIC_URL
    config["admin_url"] = ADMIN_URL
    config["admin_enabled"] = True
    config.setdefault("hotline", "")
    config.setdefault("notes", "")
    return config


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    if not _table_exists(bind, dialect, "core", "site_products"):
        return
    table = _table_name(dialect, "core", "site_products")
    cast = "CAST(:config AS jsonb)" if dialect == "postgresql" else ":config"
    row = bind.execute(
        text(f"SELECT id, name, config FROM {table} WHERE key = :key"),
        {"key": SERVICE_KEY},
    ).first()
    if row is None:
        config = _live_config({})
        bind.execute(
            text(
                f"INSERT INTO {table} "
                "(id, key, name, domain, kind, status, config, created_at, updated_at) "
                f"VALUES (:id, :key, :name, :domain, 'satellite', 'active', {cast}, "
                "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {
                "id": ROW_ID,
                "key": SERVICE_KEY,
                "name": SERVICE_NAME,
                "domain": SERVICE_DOMAIN,
                "config": json.dumps(config, ensure_ascii=False),
            },
        )
        return
    name = str(row[1] or "").strip() or SERVICE_NAME
    config = _live_config(row[2])
    bind.execute(
        text(
            f"UPDATE {table} SET name = :name, domain = :domain, kind = 'satellite', "
            f"status = 'active', config = {cast}, updated_at = CURRENT_TIMESTAMP "
            "WHERE key = :key"
        ),
        {
            "name": name,
            "domain": SERVICE_DOMAIN,
            "config": json.dumps(config, ensure_ascii=False),
            "key": SERVICE_KEY,
        },
    )


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    if not _table_exists(bind, dialect, "core", "site_products"):
        return
    table = _table_name(dialect, "core", "site_products")
    cast = "CAST(:config AS jsonb)" if dialect == "postgresql" else ":config"
    row = bind.execute(
        text(f"SELECT config FROM {table} WHERE key = :key"),
        {"key": SERVICE_KEY},
    ).first()
    if row is None:
        return
    config = _parse_config(row[0])
    config["public_url"] = ""
    config["admin_url"] = ""
    config["admin_enabled"] = False
    bind.execute(
        text(
            f"UPDATE {table} SET domain = '', status = 'planned', config = {cast}, "
            "updated_at = CURRENT_TIMESTAMP WHERE key = :key"
        ),
        {"config": json.dumps(config, ensure_ascii=False), "key": SERVICE_KEY},
    )
