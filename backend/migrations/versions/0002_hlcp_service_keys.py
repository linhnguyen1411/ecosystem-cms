"""Đổi service key farm → nongsan, game → giaitri (hlcp/1).

Không giữ alias: dữ liệu CMS cũ được đổi thẳng mã. Migration chưa chạy trên
production cho tới khi có duyệt deploy riêng.
"""

from __future__ import annotations

import json

from alembic import op
from sqlalchemy import text

revision = "0002_hlcp_service_keys"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

RENAMES = {"farm": "nongsan", "game": "giaitri"}
REVERSE = {value: key for key, value in RENAMES.items()}
SCHEMA_TABLES = (
    ("analytics", "events", "site_key"),
    ("analytics", "daily_metrics", "site_key"),
    ("analytics", "house_and_life_registrations", "service_key"),
    ("bds", "properties", "site_key"),
    ("bds", "crm_customers", "site_key"),
    ("bds", "leads", "site_key"),
    ("bds", "article_categories", "site_key"),
    ("bds", "articles", "site_key"),
)
SETTINGS_KEYS = ("service_content_plan_v2", "deal_vault_v1", "service_health_v1")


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


def _rewrite_prefix(value: str, mapping: dict) -> str:
    for old, new in mapping.items():
        if value == old:
            return new
        if value.startswith(f"{old}:"):
            return f"{new}:{value.split(':', 1)[1]}"
    return value


def _rewrite_content_plan(data: dict, mapping: dict) -> dict:
    items = data.get("items")
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict) and str(item.get("service_key") or "") in mapping:
                item["service_key"] = mapping[item["service_key"]]
    return data


def _rewrite_deal_vault(data: dict, mapping: dict) -> dict:
    deals = data.get("deals")
    if isinstance(deals, dict):
        for deal in deals.values():
            if isinstance(deal, dict) and str(deal.get("service_key") or "") in mapping:
                deal["service_key"] = mapping[deal["service_key"]]
    carts = data.get("carts")
    if isinstance(carts, dict):
        for cart in carts.values():
            if isinstance(cart, dict) and str(cart.get("service_key") or "") in mapping:
                cart["service_key"] = mapping[cart["service_key"]]
    assignments = data.get("assignments")
    if isinstance(assignments, list):
        for row in assignments:
            if not isinstance(row, dict):
                continue
            if str(row.get("service_key") or "") in mapping:
                row["service_key"] = mapping[row["service_key"]]
            if row.get("placement_code"):
                row["placement_code"] = _rewrite_prefix(str(row["placement_code"]), mapping)
    return data


def _rewrite_health(data: dict, mapping: dict) -> dict:
    by_service = data.get("by_service")
    if isinstance(by_service, dict):
        rewritten = {}
        for key, value in by_service.items():
            rewritten[mapping.get(key, key)] = value
        data["by_service"] = rewritten
    return data


def _rewrite_settings(bind, dialect: str, mapping: dict) -> None:
    if not _table_exists(bind, dialect, "core", "settings"):
        return
    table = _table_name(dialect, "core", "settings")
    rows = bind.execute(
        text(f"SELECT key, data FROM {table} WHERE key IN ('service_content_plan_v2', 'deal_vault_v1', 'service_health_v1')")
    ).fetchall()
    writers = {
        "service_content_plan_v2": _rewrite_content_plan,
        "deal_vault_v1": _rewrite_deal_vault,
        "service_health_v1": _rewrite_health,
    }
    for key, raw in rows:
        data = raw
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except ValueError:
                continue
        if not isinstance(data, dict):
            continue
        updated = writers[key](dict(data), mapping)
        payload = json.dumps(updated, ensure_ascii=False)
        cast = "CAST(:data AS jsonb)" if dialect == "postgresql" else ":data"
        bind.execute(
            text(f"UPDATE {table} SET data = {cast} WHERE key = :key"),
            {"data": payload, "key": key},
        )


def _rewrite_columns(bind, dialect: str, mapping: dict) -> None:
    for schema, table, column in SCHEMA_TABLES:
        if not _table_exists(bind, dialect, schema, table):
            continue
        qualified = _table_name(dialect, schema, table)
        for old, new in mapping.items():
            bind.execute(
                text(f"UPDATE {qualified} SET {column} = :new WHERE {column} = :old"),
                {"new": new, "old": old},
            )


def _rewrite_site_products(bind, dialect: str, mapping: dict) -> None:
    if not _table_exists(bind, dialect, "core", "site_products"):
        return
    table = _table_name(dialect, "core", "site_products")
    if "farm" in mapping:
        bind.execute(
            text(
                f"UPDATE {table} SET key = 'nongsan', name = 'Nông Sản Xanh' "
                "WHERE key = 'farm'"
            )
        )
        bind.execute(
            text(
                f"UPDATE {table} SET config = json_set(config, '$.path', '/nongsan') "
                "WHERE key = 'nongsan' AND json_extract(config, '$.path') = '/farm'"
                if dialect == "sqlite"
                else f"UPDATE {table} SET config = jsonb_set(config, '{{path}}', '\"/nongsan\"') "
                "WHERE key = 'nongsan' AND config->>'path' = '/farm'"
            )
        )
    else:
        bind.execute(
            text(
                f"UPDATE {table} SET key = 'farm', name = 'Farm-to-table' "
                "WHERE key = 'nongsan'"
            )
        )


def _rewrite_event_metadata(bind, dialect: str, mapping: dict) -> None:
    if dialect == "sqlite" or not _table_exists(bind, dialect, "analytics", "events"):
        return
    for old, new in mapping.items():
        bind.execute(
            text(
                "UPDATE analytics.events "
                "SET metadata = jsonb_set(metadata, '{service_key}', to_jsonb(CAST(:new AS text))) "
                "WHERE metadata->>'service_key' = :old"
            ),
            {"new": new, "old": old},
        )


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    if dialect == "postgresql":
        op.execute("CREATE SCHEMA IF NOT EXISTS nongsan")
        op.execute("CREATE SCHEMA IF NOT EXISTS giaitri")
        op.execute(
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name = 'farm')
                   AND NOT EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name = 'nongsan') THEN
                    ALTER SCHEMA farm RENAME TO nongsan;
                END IF;
            END $$;
            """
        )
    _rewrite_site_products(bind, dialect, RENAMES)
    _rewrite_columns(bind, dialect, RENAMES)
    _rewrite_settings(bind, dialect, RENAMES)
    _rewrite_event_metadata(bind, dialect, RENAMES)


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    _rewrite_site_products(bind, dialect, REVERSE)
    _rewrite_columns(bind, dialect, REVERSE)
    _rewrite_settings(bind, dialect, REVERSE)
    _rewrite_event_metadata(bind, dialect, REVERSE)
    if dialect == "postgresql":
        op.execute(
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name = 'nongsan')
                   AND NOT EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name = 'farm') THEN
                    ALTER SCHEMA nongsan RENAME TO farm;
                END IF;
            END $$;
            """
        )
