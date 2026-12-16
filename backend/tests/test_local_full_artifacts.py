"""Kiểm tra artefact local: redirect map + template deploy không hard-code domain/secret."""

from __future__ import annotations

import json
from pathlib import Path

from app.routers.seo import ALL_REDIRECTS, HARDCODED_REDIRECTS, PILLAR_REDIRECTS
from scripts.export_redirect_map import build_payload

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_DIR = REPO_ROOT / "deploy"


def test_exported_redirect_map_matches_app_and_is_acyclic():
    payload = json.loads((DEPLOY_DIR / "redirects" / "path-redirects.json").read_text(encoding="utf-8"))
    assert payload == build_payload()

    entries = payload["entries"]
    by_from = {entry["from"]: entry["to"] for entry in entries}
    assert by_from == ALL_REDIRECTS
    assert len(entries) == len(HARDCODED_REDIRECTS) + len(PILLAR_REDIRECTS)
    assert all(entry["status"] == 301 for entry in entries)
    assert all(entry["from"].startswith("/") and entry["to"].startswith("/") for entry in entries)
    assert all(source != target for source, target in by_from.items())
    # Không có chuỗi redirect: đích không phải là nguồn của redirect khác.
    assert not (set(by_from.values()) & set(by_from))


def test_app_returns_301_for_all_redirect_paths(client):
    for source, target in ALL_REDIRECTS.items():
        res = client.get(source, follow_redirects=False)
        assert res.status_code == 301, (source, res.status_code)
        assert res.headers["location"] == target


def test_deploy_templates_use_placeholders_and_no_real_domain_or_secret():
    files = [path for path in DEPLOY_DIR.rglob("*") if path.is_file()]
    assert files
    forbidden = ("bdsdanang.site", "nhadatnamdanang.vn")
    for path in files:
        text = path.read_text(encoding="utf-8", errors="replace")
        for token in forbidden:
            assert token not in text, f"{token} hard-coded in {path.relative_to(REPO_ROOT)}"

    for rel in (
        "env/ecosystem-cms.env.example",
        "systemd/ecosystem-cms.service.template",
        "nginx/ecosystem-cms.conf.template",
        "nginx/old-domain-redirect.conf.template",
        "scripts/rollback_nginx.sh.template",
    ):
        text = (DEPLOY_DIR / rel).read_text(encoding="utf-8")
        assert "<" in text and ">" in text, f"{rel} missing placeholders"
