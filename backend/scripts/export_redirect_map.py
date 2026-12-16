"""Xuất bản đồ redirect path (301) do ứng dụng xử lý — không chứa tên miền.

Dùng:
    python -m scripts.export_redirect_map --out ../deploy/redirects/path-redirects.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def build_payload() -> dict:
    from app.routers.seo import ALL_REDIRECTS, HARDCODED_REDIRECTS, PILLAR_REDIRECTS

    entries = []
    for source, target in sorted(ALL_REDIRECTS.items()):
        group = "hardcoded" if HARDCODED_REDIRECTS.get(source) == target else "pillar"
        entries.append(
            {
                "from": source,
                "to": target,
                "status": 301,
                "group": group,
            }
        )
    return {
        "schema": "cms-path-redirects-v1",
        "source": "backend/app/routers/seo.py",
        "notes": (
            "Path-only map handled by the FastAPI app before rendering. "
            "Domain migration and nginx changes require separate written approval."
        ),
        "entries": entries,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Export app-handled 301 redirect map as JSON.")
    parser.add_argument("--out", required=True, help="Output JSON path (prefer outside repo unless documenting).")
    args = parser.parse_args()

    payload = build_payload()
    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Exported {len(payload['entries'])} redirect entries to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
