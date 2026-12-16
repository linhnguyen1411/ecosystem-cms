"""Đối chiếu chỉ đọc nguồn BĐS (HTTP GET) với CMS hiện tại.

Chạy:
    BDS_SOURCE_URL=https://<nguon-bds> BDS_SOURCE_TOKEN=<token> \
        python -m scripts.reconcile_bds_source --report /ngoai-repo/reconcile-bds.json

Quy tắc:
- Chỉ gọi HTTP GET tới nguồn BĐS, không ghi/sửa/xoá dữ liệu nguồn.
- Chỉ đọc database CMS (SELECT), không ghi migration/dữ liệu.
- Báo cáo không in token, chuỗi kết nối, SĐT/email/tên khách.
- Exit 0 khi không blocker, ngược lại 1.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import build_engine, normalize_database_url  # noqa: E402
from app.services.bds_source import get_source_config, reconcile_with_source  # noqa: E402


def run_reconcile(
    db,
    *,
    source_url: str | None = None,
    token: str | None = None,
    timeout: float | None = None,
    days: int = 30,
    sample_limit: int = 20,
) -> dict:
    config = get_source_config(
        base_url=source_url,
        token=token,
        timeout=timeout,
    )
    return reconcile_with_source(db, config=config, days=days, sample_limit=sample_limit)


def _write_report(path: str | None, report: dict) -> None:
    if not path:
        return
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Đối chiếu chỉ đọc nguồn BĐS HTTP với CMS (không ghi dữ liệu)."
    )
    parser.add_argument("--source-url", default=None, help="Base URL nguồn BĐS (mặc định BDS_SOURCE_URL)")
    parser.add_argument("--token", default=None, help="Bearer token nguồn BĐS (mặc định BDS_SOURCE_TOKEN)")
    parser.add_argument("--timeout", type=float, default=None, help="Timeout giây (mặc định BDS_SOURCE_TIMEOUT)")
    parser.add_argument("--target-url", default="", help="DATABASE_URL của CMS (chỉ đọc)")
    parser.add_argument("--days", type=int, default=30, help="Số ngày cho báo cáo analytics")
    parser.add_argument("--sample-limit", type=int, default=20, help="Số mẫu ID tối đa mỗi mục")
    parser.add_argument("--report", default="", help="Ghi báo cáo JSON ra file ngoài repo")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    target_url = args.target_url
    if not target_url:
        try:
            from app.config import get_settings

            target_url = get_settings().database_url
        except Exception:
            target_url = ""
    if not target_url:
        error = {"status": "error", "message": "Thiếu DATABASE_URL cho CMS."}
        _write_report(args.report or None, error)
        print(json.dumps(error, ensure_ascii=False))
        return 1
    engine = build_engine(normalize_database_url(target_url))
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    db = Session()
    try:
        report = run_reconcile(
            db,
            source_url=args.source_url,
            token=args.token,
            timeout=args.timeout,
            days=max(1, min(365, int(args.days or 30))),
            sample_limit=max(1, min(100, int(args.sample_limit or 20))),
        )
        _write_report(args.report or None, report)
    except Exception as exc:  # noqa: BLE001
        message = re.sub(r"(?i)bearer\s+\S+", "Bearer ***", str(exc))
        message = re.sub(r"postgresql(?:\+\w+)?://\S+", "postgresql://***", message)
        error = {"status": "error", "message": message}
        _write_report(args.report or None, error)
        print(json.dumps(error, ensure_ascii=False))
        return 1
    finally:
        try:
            db.rollback()
        except Exception:
            pass
        db.close()
        engine.dispose()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
