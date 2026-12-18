"""Baseline CMS multi-schema (core/bds/analytics).

PostgreSQL: chạy lại đúng các file DDL legacy 0001_init.sql, 0002_chat.sql, 0003_ai.sql
(đã có trong repo, idempotent) để giữ tương thích deployment hiện tại.
SQLite (test/dev nhanh): tạo bảng từ SQLAlchemy metadata.
"""

from __future__ import annotations

from pathlib import Path

from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

MIGRATIONS_DIR = Path(__file__).resolve().parents[1]
PG_SQL_FILES = ("0001_init.sql", "0002_chat.sql", "0003_ai.sql")
SCHEMAS = ("analytics", "bds", "core", "giaitri", "iqkids", "nongsan", "varena")


def _split_statements(sql: str) -> list[str]:
    statements: list[str] = []
    current: list[str] = []
    for line in sql.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        current.append(line)
        if stripped.endswith(";"):
            statement = "\n".join(current).strip().rstrip(";").strip()
            if statement:
                statements.append(statement)
            current = []
    leftover = "\n".join(current).strip()
    if leftover:
        statements.append(leftover)
    return statements


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for filename in PG_SQL_FILES:
            sql_text = (MIGRATIONS_DIR / filename).read_text(encoding="utf-8")
            for statement in _split_statements(sql_text):
                op.execute(statement)
        for schema in ("varena", "iqkids", "nongsan", "giaitri"):
            op.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    else:
        from app.models import Base

        Base.metadata.create_all(bind)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for schema in SCHEMAS:
            op.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
    else:
        from app.models import Base

        Base.metadata.drop_all(bind)
