#!/usr/bin/env bash
# Khôi phục dump CMS vào một database ĐÍCH. Bắt buộc xác nhận CONFIRM_RESTORE=yes.
# Dùng: CONFIRM_RESTORE=yes ./backend/scripts/restore_db.sh <TARGET_DATABASE_URL> <dump_file>
set -euo pipefail

TARGET_URL="${1:?Thiếu TARGET_DATABASE_URL}"
DUMP_FILE="${2:?Thiếu dump file}"
if [ ! -f "$DUMP_FILE" ]; then
  echo "Không tìm thấy dump file: $DUMP_FILE" >&2
  exit 1
fi
if [ "${CONFIRM_RESTORE:-}" != "yes" ]; then
  echo "Từ chối: đặt CONFIRM_RESTORE=yes để khôi phục (sẽ ghi đè bảng hiện có)." >&2
  exit 1
fi
PG_URL="${TARGET_URL/postgresql+psycopg:///postgresql://}"
PG_URL="${PG_URL/postgresql+psycopg2:///postgresql://}"

pg_restore --clean --if-exists --no-owner --no-acl --exit-on-error -d "$PG_URL" "$DUMP_FILE"
echo "Restore OK vào database đích."
