"""Nền tảng ingestion hlcp/1: cột HLCP trên analytics.events, khóa site công khai, nonce, manifest, health, rollup.

Không chạy migration này trên production khi chưa có duyệt deploy riêng.
Không backfill/sinh event_id cho dữ liệu cũ: cột mới để NULL cho bản ghi legacy.
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision = "0003_hlcp_ingestion"
down_revision = "0002_hlcp_service_keys"
branch_labels = None
depends_on = None

SERVICE_KEYS = ("houseandlife", "bds", "varena", "iqkids", "nongsan", "giaitri")

EVENT_COLUMNS = (
    ("event_id", "VARCHAR(64)"),
    ("received_at", "TIMESTAMP"),
    ("event_source", "VARCHAR(16)"),
    ("environment", "VARCHAR(16)"),
    ("clock_skew", "BOOLEAN"),
    ("is_internal", "BOOLEAN"),
    ("is_smoke", "BOOLEAN"),
    ("payload_hash", "VARCHAR(64)"),
)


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


def _column_exists(bind, dialect: str, schema: str, table: str, column: str) -> bool:
    if dialect == "sqlite":
        rows = bind.execute(text(f"PRAGMA table_info({table})")).fetchall()
        return any(str(row[1]) == column for row in rows)
    row = bind.execute(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema=:schema AND table_name=:table AND column_name=:column"
        ),
        {"schema": schema, "table": table, "column": column},
    ).first()
    return row is not None


def _index_exists(bind, dialect: str, schema: str, index_name: str) -> bool:
    if dialect == "sqlite":
        row = bind.execute(
            text("SELECT name FROM sqlite_master WHERE type='index' AND name=:name"),
            {"name": index_name},
        ).first()
        return row is not None
    row = bind.execute(
        text(
            "SELECT 1 FROM pg_indexes WHERE schemaname=:schema AND indexname=:name"
        ),
        {"schema": schema, "name": index_name},
    ).first()
    return row is not None


def _add_event_columns(bind, dialect: str) -> None:
    if not _table_exists(bind, dialect, "analytics", "events"):
        return
    table = _table_name(dialect, "analytics", "events")
    for column, sql_type in EVENT_COLUMNS:
        if _column_exists(bind, dialect, "analytics", "events", column):
            continue
        if dialect == "postgresql":
            op.execute(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {column} {sql_type}")
        else:
            bind.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}"))


def _create_event_indexes(bind, dialect: str) -> None:
    table = _table_name(dialect, "analytics", "events")
    if not _table_exists(bind, dialect, "analytics", "events"):
        return
    if not _index_exists(bind, dialect, "analytics", "uq_analytics_events_site_event_id"):
        bind.execute(
            text(
                "CREATE UNIQUE INDEX uq_analytics_events_site_event_id "
                f"ON {table} (site_key, event_id)"
            )
        )
    if not _index_exists(bind, dialect, "analytics", "ix_analytics_events_received"):
        bind.execute(
            text(f"CREATE INDEX ix_analytics_events_received ON {table} (received_at)")
        )
    if not _index_exists(bind, dialect, "analytics", "ix_analytics_events_env"):
        bind.execute(
            text(f"CREATE INDEX ix_analytics_events_env ON {table} (environment)")
        )


def _create_tables(bind, dialect: str) -> None:
    if dialect == "postgresql":
        statements = (
            """
            CREATE TABLE IF NOT EXISTS analytics.service_site_keys (
                id VARCHAR PRIMARY KEY,
                service_key VARCHAR NOT NULL,
                public_key VARCHAR NOT NULL UNIQUE,
                allowed_origins JSONB NOT NULL DEFAULT '[]'::jsonb,
                status VARCHAR NOT NULL DEFAULT 'active',
                created_at TIMESTAMP NOT NULL DEFAULT now(),
                updated_at TIMESTAMP NOT NULL DEFAULT now()
            )
            """,
            "CREATE INDEX IF NOT EXISTS ix_analytics_service_site_keys_service "
            "ON analytics.service_site_keys (service_key)",
            """
            CREATE TABLE IF NOT EXISTS analytics.hlcp_nonces (
                id BIGSERIAL PRIMARY KEY,
                service_key VARCHAR NOT NULL,
                nonce VARCHAR(128) NOT NULL,
                used_at TIMESTAMP NOT NULL DEFAULT now(),
                expires_at TIMESTAMP NOT NULL,
                CONSTRAINT uq_analytics_hlcp_nonces UNIQUE (service_key, nonce)
            )
            """,
            "CREATE INDEX IF NOT EXISTS ix_analytics_hlcp_nonces_expires "
            "ON analytics.hlcp_nonces (expires_at)",
            """
            CREATE TABLE IF NOT EXISTS analytics.service_manifests (
                id BIGSERIAL PRIMARY KEY,
                service_key VARCHAR NOT NULL UNIQUE,
                status VARCHAR NOT NULL DEFAULT 'unreachable',
                reason VARCHAR,
                payload JSONB,
                effective_data_state VARCHAR,
                warnings JSONB,
                fetched_at TIMESTAMP,
                last_valid_at TIMESTAMP,
                updated_at TIMESTAMP NOT NULL DEFAULT now()
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS analytics.service_health_samples (
                id BIGSERIAL PRIMARY KEY,
                service_key VARCHAR NOT NULL,
                status VARCHAR NOT NULL,
                http_status INTEGER,
                latency_ms NUMERIC(10, 2),
                payload JSONB,
                error VARCHAR,
                checked_at TIMESTAMP NOT NULL DEFAULT now(),
                created_at TIMESTAMP NOT NULL DEFAULT now()
            )
            """,
            "CREATE INDEX IF NOT EXISTS ix_analytics_service_health_service_checked "
            "ON analytics.service_health_samples (service_key, checked_at)",
            """
            CREATE TABLE IF NOT EXISTS analytics.hlcp_rollups (
                id BIGSERIAL PRIMARY KEY,
                service_key VARCHAR NOT NULL,
                granularity VARCHAR(8) NOT NULL,
                bucket_start TIMESTAMP NOT NULL,
                metric VARCHAR(64) NOT NULL,
                value BIGINT NOT NULL DEFAULT 0,
                updated_at TIMESTAMP NOT NULL DEFAULT now(),
                CONSTRAINT uq_analytics_hlcp_rollups
                    UNIQUE (service_key, granularity, bucket_start, metric)
            )
            """,
            "CREATE INDEX IF NOT EXISTS ix_analytics_hlcp_rollups_lookup "
            "ON analytics.hlcp_rollups (service_key, granularity, bucket_start)",
        )
        for statement in statements:
            op.execute(statement)
        return

    statements = (
        """
        CREATE TABLE IF NOT EXISTS service_site_keys (
            id VARCHAR PRIMARY KEY,
            service_key VARCHAR NOT NULL,
            public_key VARCHAR NOT NULL UNIQUE,
            allowed_origins JSON NOT NULL DEFAULT '[]',
            status VARCHAR NOT NULL DEFAULT 'active',
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_analytics_service_site_keys_service "
        "ON service_site_keys (service_key)",
        """
        CREATE TABLE IF NOT EXISTS hlcp_nonces (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_key VARCHAR NOT NULL,
            nonce VARCHAR(128) NOT NULL,
            used_at DATETIME NOT NULL,
            expires_at DATETIME NOT NULL,
            CONSTRAINT uq_analytics_hlcp_nonces UNIQUE (service_key, nonce)
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_analytics_hlcp_nonces_expires "
        "ON hlcp_nonces (expires_at)",
        """
        CREATE TABLE IF NOT EXISTS service_manifests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_key VARCHAR NOT NULL UNIQUE,
            status VARCHAR NOT NULL DEFAULT 'unreachable',
            reason VARCHAR,
            payload JSON,
            effective_data_state VARCHAR,
            warnings JSON,
            fetched_at DATETIME,
            last_valid_at DATETIME,
            updated_at DATETIME NOT NULL
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS service_health_samples (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_key VARCHAR NOT NULL,
            status VARCHAR NOT NULL,
            http_status INTEGER,
            latency_ms NUMERIC(10, 2),
            payload JSON,
            error VARCHAR,
            checked_at DATETIME NOT NULL,
            created_at DATETIME NOT NULL
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_analytics_service_health_service_checked "
        "ON service_health_samples (service_key, checked_at)",
        """
        CREATE TABLE IF NOT EXISTS hlcp_rollups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            service_key VARCHAR NOT NULL,
            granularity VARCHAR(8) NOT NULL,
            bucket_start DATETIME NOT NULL,
            metric VARCHAR(64) NOT NULL,
            value BIGINT NOT NULL DEFAULT 0,
            updated_at DATETIME NOT NULL,
            CONSTRAINT uq_analytics_hlcp_rollups
                UNIQUE (service_key, granularity, bucket_start, metric)
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_analytics_hlcp_rollups_lookup "
        "ON hlcp_rollups (service_key, granularity, bucket_start)",
    )
    for statement in statements:
        bind.execute(text(statement))


def _seed_site_keys(bind, dialect: str) -> None:
    if not _table_exists(bind, dialect, "analytics", "service_site_keys"):
        return
    table = _table_name(dialect, "analytics", "service_site_keys")
    for service_key in SERVICE_KEYS:
        params = {
            "id": f"ssk_{service_key}",
            "service_key": service_key,
            "public_key": f"hlcp_{service_key}_public",
        }
        if dialect == "postgresql":
            bind.execute(
                text(
                    f"INSERT INTO {table} (id, service_key, public_key, allowed_origins, status) "
                    "VALUES (:id, :service_key, :public_key, '[]'::jsonb, 'active') "
                    "ON CONFLICT (public_key) DO NOTHING"
                ),
                params,
            )
        else:
            bind.execute(
                text(
                    f"INSERT OR IGNORE INTO {table} "
                    "(id, service_key, public_key, allowed_origins, status, created_at, updated_at) "
                    "VALUES (:id, :service_key, :public_key, '[]', 'active', "
                    "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                ),
                params,
            )


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    _add_event_columns(bind, dialect)
    _create_event_indexes(bind, dialect)
    _create_tables(bind, dialect)
    _seed_site_keys(bind, dialect)


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name
    if dialect == "postgresql":
        for table in (
            "analytics.hlcp_rollups",
            "analytics.service_health_samples",
            "analytics.service_manifests",
            "analytics.hlcp_nonces",
            "analytics.service_site_keys",
        ):
            op.execute(f"DROP TABLE IF EXISTS {table}")
        op.execute("DROP INDEX IF EXISTS analytics.uq_analytics_events_site_event_id")
        op.execute("DROP INDEX IF EXISTS analytics.ix_analytics_events_received")
        op.execute("DROP INDEX IF EXISTS analytics.ix_analytics_events_env")
        for column, _sql_type in EVENT_COLUMNS:
            op.execute(
                f"ALTER TABLE analytics.events DROP COLUMN IF EXISTS {column}"
            )
        return

    for table in (
        "hlcp_rollups",
        "service_health_samples",
        "service_manifests",
        "hlcp_nonces",
        "service_site_keys",
    ):
        bind.execute(text(f"DROP TABLE IF EXISTS {table}"))
    for index in (
        "uq_analytics_events_site_event_id",
        "ix_analytics_events_received",
        "ix_analytics_events_env",
    ):
        bind.execute(text(f"DROP INDEX IF EXISTS {index}"))
    if _table_exists(bind, dialect, "analytics", "events"):
        for column, _sql_type in EVENT_COLUMNS:
            if not _column_exists(bind, dialect, "analytics", "events", column):
                continue
            try:
                bind.execute(text(f"ALTER TABLE events DROP COLUMN {column}"))
            except Exception:  # pragma: no cover - SQLite quá cũ không hỗ trợ DROP COLUMN
                pass
