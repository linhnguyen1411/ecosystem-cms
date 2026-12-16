#!/usr/bin/env bash
# Sao lưu PostgreSQL CMS (custom format). Không in chuỗi kết nối.
# Dùng: DATABASE_URL=postgresql://... ./backend/scripts/backup_db.sh [out_dir]
set -euo pipefail

DB_URL="${DATABASE_URL:?Thiếu DATABASE_URL}"
PG_URL="${DB_URL/postgresql+psycopg:///postgresql://}"
PG_URL="${PG_URL/postgresql+psycopg2:///postgresql://}"
OUT_DIR="${1:-./backups}"
mkdir -p "$OUT_DIR"

STAMP="$(date +%Y%m%d-%H%M%S)"
OUT_FILE="$OUT_DIR/cms-$STAMP.dump"

pg_dump --format=custom --no-owner --no-acl --file="$OUT_FILE" "$PG_URL"
pg_restore --list "$OUT_FILE" >/dev/null
SIZE="$(du -h "$OUT_FILE" | cut -f1)"
echo "Backup OK: $OUT_FILE ($SIZE)"
