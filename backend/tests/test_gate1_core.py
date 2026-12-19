"""Cổng 1: registry sản phẩm vệ tinh, RBAC/audit, affiliate, analytics, health, branding, migration, seed."""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from app.models import AnalyticsEvent, AuditLog, SiteProduct
from app.services.analytics import sanitize_event_metadata
from app.services.audit import mask_sensitive, write_audit
from app.services.site_config import (
    allowed_redirect_domains,
    get_brand_name,
    get_site_branding,
    get_site_domain,
    get_site_url,
)

from .conftest import auth_headers, make_user

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def _member(db, email: str = "gate1-member@example.com"):
    return make_user(db, email=email, role="member", company_id="comp-gate1")


def test_site_products_crud_rbac_validation_public_and_audit(client, db_session, admin_headers):
    member = _member(db_session)
    member_headers = auth_headers(member)

    assert client.get("/api/site-products").status_code == 401
    assert client.post("/api/site-products", json={"key": "x1", "name": "X"}).status_code == 401
    assert client.get("/api/site-products", headers=member_headers).status_code == 403
    assert (
        client.post(
            "/api/site-products",
            headers=member_headers,
            json={"key": "x1", "name": "X"},
        ).status_code
        == 403
    )

    bad_key = client.post(
        "/api/site-products",
        headers=admin_headers,
        json={"key": "Bad Key!", "name": "Sai ma"},
    )
    assert bad_key.status_code == 400
    assert bad_key.json() == {"status": "error", "message": "Dữ liệu gửi lên không hợp lệ."}

    extra_field = client.post(
        "/api/site-products",
        headers=admin_headers,
        json={"key": "good-key", "name": "Good", "unknown": True},
    )
    assert extra_field.status_code == 400
    assert extra_field.json()["message"] == "Dữ liệu gửi lên không hợp lệ."

    bad_status = client.post(
        "/api/site-products",
        headers=admin_headers,
        json={"key": "good-key", "name": "Good", "status": "bogus"},
    )
    assert bad_status.status_code == 400

    created = client.post(
        "/api/site-products",
        headers=admin_headers,
        json={
            "key": "Satellite-1",
            "name": "Vệ tinh 1",
            "domain": "https://Example.VN/path?x=1",
            "kind": "satellite",
            "status": "active",
            "config": {
                "path": "/sat-1",
                "features": {"lead_form": True},
                "internal_secret": "must-not-leak",
            },
        },
    )
    assert created.status_code == 200, created.text
    data = created.json()["data"]
    assert data["key"] == "satellite-1"
    assert data["domain"] == "example.vn"
    assert data["path"] == "/sat-1"
    product_id = data["id"]

    duplicate = client.post(
        "/api/site-products",
        headers=admin_headers,
        json={"key": "satellite-1", "name": "Trung"},
    )
    assert duplicate.status_code == 409

    hidden = client.post(
        "/api/site-products",
        headers=admin_headers,
        json={"key": "hidden-one", "name": "An", "status": "inactive"},
    )
    assert hidden.status_code == 200

    public = client.get("/api/public/site-products")
    assert public.status_code == 200
    public_keys = [item["key"] for item in public.json()["data"]]
    assert "satellite-1" in public_keys
    assert "hidden-one" not in public_keys
    public_item = next(item for item in public.json()["data"] if item["key"] == "satellite-1")
    assert public_item["path"] == "/sat-1"
    assert public_item["features"] == {"lead_form": True}
    assert "internal_secret" not in public_item["config"]

    updated = client.put(
        f"/api/site-products/{product_id}",
        headers=admin_headers,
        json={"status": "inactive", "config": {"path": "/sat-2"}},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["status"] == "inactive"
    assert updated.json()["data"]["path"] == "/sat-2"

    member_update = client.put(
        f"/api/site-products/{product_id}",
        headers=member_headers,
        json={"status": "active"},
    )
    assert member_update.status_code == 403

    logs = (
        db_session.query(AuditLog)
        .filter(AuditLog.entity_type == "site_product", AuditLog.entity_id == product_id)
        .order_by(AuditLog.created_at.asc())
        .all()
    )
    assert [log.action for log in logs] == ["create", "update"]
    assert logs[0].actor_id == "usr-admin"
    assert logs[0].after["key"] == "satellite-1"
    assert logs[1].before["status"] == "active"
    assert logs[1].after["status"] == "inactive"

    audit_api = client.get(
        "/api/audit-logs",
        headers=admin_headers,
        params={"entity_type": "site_product", "entity_id": product_id, "page": 1, "limit": 10},
    )
    assert audit_api.status_code == 200
    payload = audit_api.json()["data"]
    assert payload["pagination"]["total"] == 2
    assert {item["action"] for item in payload["items"]} == {"create", "update"}
    assert client.get("/api/audit-logs", headers=member_headers).status_code == 403

    modules = client.get("/api/modules", headers=admin_headers)
    assert modules.status_code == 200
    module_data = modules.json()["data"]
    assert [item["key"] for item in module_data["modules"]] == [
        "core",
        "bds",
        "analytics",
        "varena",
        "iqkids",
        "nongsan",
        "giaitri",
    ]
    statuses = {item["key"]: item["status"] for item in module_data["modules"]}
    assert statuses["core"] == "active"
    assert statuses["bds"] == "active"
    assert statuses["varena"] == "planned"
    assert statuses["iqkids"] == "active"
    assert client.get("/api/modules", headers=member_headers).status_code == 403


def test_audit_and_event_metadata_mask_sensitive_values(client, db_session, admin_headers):
    write_audit(
        db_session,
        "usr-admin",
        "update",
        "gate1_probe",
        "probe-1",
        before={"password": "old-secret", "safe": "keep"},
        after={
            "password_hash": "hash",
            "nested": {"access_token": "tok", "api_key": "key", "keep": "ok"},
            "items": [{"secret_value": "x", "label": "visible"}],
        },
    )
    db_session.commit()
    row = db_session.query(AuditLog).filter(AuditLog.entity_id == "probe-1").first()
    assert row.before == {"password": "***", "safe": "keep"}
    assert row.after == {
        "password_hash": "***",
        "nested": {"access_token": "***", "api_key": "***", "keep": "ok"},
        "items": [{"secret_value": "***", "label": "visible"}],
    }
    assert mask_sensitive({"refresh_token": "abc"}) == {"refresh_token": "***"}

    assert sanitize_event_metadata(
        {
            "email": "khach@example.com",
            "phone": "0905123456",
            "nested": {"full_name": "Nguyen A", "budget": "5-10"},
            "note": "lien he khach@example.com",
            "contact": "khach@example.com",
            "safe": "ok",
        }
    ) == {"nested": {"budget": "5-10"}, "note": "lien he khach@example.com", "safe": "ok"}

    res = client.post(
        "/api/public/events",
        json={
            "event_type": "utility_use",
            "utility_key": "loan",
            "metadata": {
                "email": "khach@example.com",
                "phone": "0905123456",
                "full_name": "Nguyen A",
                "note": "khach@example.com",
                "nested": {"phone_number": "0905123456", "budget": "5-10"},
                "area": "Nam Hoa Xuan",
            },
        },
    )
    assert res.status_code == 200, res.text
    event = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.id == res.json()["data"]["id"])
        .first()
    )
    meta_text = json.dumps(event.meta, ensure_ascii=False)
    assert "khach@example.com" not in meta_text
    assert "0905123456" not in meta_text
    assert "Nguyen A" not in meta_text
    assert event.meta == {
        "area": "Nam Hoa Xuan",
        "nested": {"budget": "5-10"},
        "utility_key": "loan",
    }
    assert event.ip_hash and event.ip_hash != "testclient"


def test_affiliate_crud_click_redirect_and_reports(client, db_session, admin_headers):
    member = _member(db_session, "gate1-affiliate-member@example.com")
    member_headers = auth_headers(member)

    assert client.post("/api/affiliate/products", json={"name": "X"}).status_code == 401
    assert (
        client.post(
            "/api/affiliate/products", headers=member_headers, json={"name": "X"}
        ).status_code
        == 403
    )

    product = client.post(
        "/api/affiliate/products",
        headers=admin_headers,
        json={"name": "Vay mua nhà", "provider": "Bank", "url": "https://bank.example/loan"},
    )
    assert product.status_code == 200, product.text
    product_id = product.json()["data"]["id"]

    bad_target = client.post(
        "/api/affiliate/links",
        headers=admin_headers,
        json={"product_id": product_id, "slug": "bad-link", "target_url": "javascript:alert(1)"},
    )
    assert bad_target.status_code == 400

    link = client.post(
        "/api/affiliate/links",
        headers=admin_headers,
        json={
            "product_id": product_id,
            "slug": "vay-mua-nha",
            "target_url": "https://bank.example/loan?ref=cms",
            "context_key": "utility:loan",
        },
    )
    assert link.status_code == 200, link.text
    link_id = link.json()["data"]["id"]

    public_list = client.get("/api/public/affiliate", params={"context_key": "utility:loan"})
    assert public_list.status_code == 200
    assert any(item["slug"] == "vay-mua-nha" for item in public_list.json()["data"])

    click_one = client.get("/a/vay-mua-nha", follow_redirects=False)
    assert click_one.status_code == 302
    assert click_one.headers["location"] == "https://bank.example/loan?ref=cms"
    click_two = client.get("/a/vay-mua-nha", follow_redirects=False)
    assert click_two.status_code == 302

    events = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_type == "affiliate_click")
        .all()
    )
    assert len(events) == 2
    assert events[0].entity_type == "affiliate_link"
    assert events[0].entity_id == link_id
    assert events[0].meta["slug"] == "vay-mua-nha"
    assert events[0].meta["product_id"] == product_id
    assert events[0].meta["context_key"] == "utility:loan"

    assert client.get("/api/analytics/affiliate-clicks").status_code == 401
    assert (
        client.get("/api/analytics/affiliate-clicks", headers=member_headers).status_code == 403
    )
    report = client.get("/api/analytics/affiliate-clicks", headers=admin_headers, params={"days": 7})
    assert report.status_code == 200, report.text
    report_data = report.json()["data"]
    assert report_data["total_clicks"] == 2
    assert report_data["by_link"][0]["link_id"] == link_id
    assert report_data["by_link"][0]["clicks"] == 2
    assert report_data["by_link"][0]["product_name"] == "Vay mua nhà"
    assert report_data["by_product"] == [
        {"product_id": product_id, "product_name": "Vay mua nhà", "clicks": 2}
    ]
    assert report_data["by_context"] == [{"context_key": "utility:loan", "clicks": 2}]

    disabled = client.put(
        f"/api/affiliate/links/{link_id}",
        headers=admin_headers,
        json={"status": "inactive"},
    )
    assert disabled.status_code == 200
    assert client.get("/a/vay-mua-nha", follow_redirects=False).status_code == 404
    assert client.get("/a/khong-ton-tai", follow_redirects=False).status_code == 404

    missing = client.get("/api/analytics/affiliate-clicks", headers=admin_headers, params={"days": 0})
    assert missing.status_code == 400


def test_public_event_types_and_health_endpoints_contract(client, db_session, admin_headers):
    for event_type in ("page_view", "property_view", "utility_use", "call_click", "zalo_click", "lead_submit"):
        res = client.post(
            "/api/public/events",
            json={
                "event_type": event_type,
                "site_key": "bds",
                "property_id": "prop-g1",
                "utility_key": "loan",
                "page_path": "/p/prop-g1",
            },
        )
        assert res.status_code == 200, res.text
        assert res.json()["data"]["event_type"] == event_type
    accepted = {
        row.event_type
        for row in db_session.query(AnalyticsEvent).filter(AnalyticsEvent.site_key == "bds").all()
    }
    assert {
        "page_view",
        "property_view",
        "utility_use",
        "call_click",
        "zalo_click",
        "lead_submit",
    } <= accepted

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.headers["X-API-Version"] == "v1"
    health_data = health.json()["data"]
    assert health_data["ok"] is True
    assert health_data["api_version"] == "v1"

    v1_health = client.get("/api/v1/health")
    assert v1_health.status_code == 200
    assert v1_health.json()["data"] == health_data
    assert v1_health.headers["X-API-Version"] == "v1"

    v1_products = client.get("/api/v1/site-products", headers=admin_headers)
    assert v1_products.status_code == 200
    assert v1_products.headers["X-API-Version"] == "v1"

    assert client.get("/healthz").status_code == 200
    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ok", "db": "ok"}

    resources = client.get("/api/health/resources")
    assert resources.status_code == 200
    res_data = resources.json()["data"]
    assert res_data["cpu_count"] >= 1
    assert "memory" in res_data and "disk" in res_data
    assert res_data["disk"]["total_gb"] > 0
    assert res_data["uptime_seconds"] >= 0


def test_site_branding_from_env_and_no_hardcoded_domain(client, monkeypatch):
    monkeypatch.setenv("SITE_URL", "https://brand-example.vn/")
    monkeypatch.setenv("SITE_DOMAIN", "brand-example.vn")
    monkeypatch.setenv("BRAND_NAME", "Thuong Hieu Moi")
    monkeypatch.setenv("HOTLINE", "0900000111")
    assert get_site_url() == "https://brand-example.vn"
    assert get_site_domain() == "brand-example.vn"
    assert get_brand_name() == "Thuong Hieu Moi"
    branding = get_site_branding()
    assert branding["site_name"] == "Thuong Hieu Moi"
    assert branding["site_url"] == "https://brand-example.vn"
    assert branding["hotline"] == "0900000111"
    domains = allowed_redirect_domains()
    assert {"brand-example.vn", "www.brand-example.vn", "localhost"} <= domains
    assert "bdsdanang.site" not in domains

    public = client.get("/api/public/settings")
    assert public.status_code == 200
    data = public.json()["data"]
    assert data["site_url"] == "https://brand-example.vn"
    assert data["site_domain"] == "brand-example.vn"
    assert data["site_name"] == "Thuong Hieu Moi"
    assert data["hotline"] == "0900000111"


def _run_python(args: list[str], env_extra: dict[str, str]) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.update(env_extra)
    return subprocess.run(
        [sys.executable, *args],
        cwd=BACKEND_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_alembic_upgrade_and_downgrade_on_sqlite(tmp_path):
    db_file = tmp_path / "alembic_gate1.db"
    env = {"ENV": "test", "DATABASE_URL": f"sqlite:///{db_file.as_posix()}"}

    upgrade = _run_python(["-m", "alembic", "-c", "alembic.ini", "upgrade", "head"], env)
    assert upgrade.returncode == 0, upgrade.stderr + upgrade.stdout

    conn = sqlite3.connect(db_file)
    try:
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {
            "users",
            "site_products",
            "affiliate_links",
            "audit_logs",
            "properties",
            "events",
            "service_site_keys",
            "hlcp_nonces",
            "service_manifests",
            "service_health_samples",
            "hlcp_rollups",
        } <= tables
        event_columns = {row[1] for row in conn.execute("PRAGMA table_info(events)")}
        assert {
            "event_id",
            "received_at",
            "event_source",
            "environment",
            "clock_skew",
            "is_internal",
            "is_smoke",
            "payload_hash",
        } <= event_columns
        version = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        assert version == "0004_iqkids_live"
        iqkids = conn.execute(
            "SELECT status, domain, config FROM site_products WHERE key='iqkids'"
        ).fetchone()
        assert iqkids is not None
        assert iqkids[0] == "active"
        assert iqkids[1] == "iqkids.houseandlife.vn"
        iqkids_config = json.loads(iqkids[2])
        assert iqkids_config["public_url"] == "https://iqkids.houseandlife.vn"
        assert iqkids_config["admin_url"] == "https://iqkids.houseandlife.vn/admin"
        assert iqkids_config["admin_enabled"] is True
    finally:
        conn.close()

    downgrade = _run_python(["-m", "alembic", "-c", "alembic.ini", "downgrade", "base"], env)
    assert downgrade.returncode == 0, downgrade.stderr + downgrade.stdout


def test_seed_dev_refuses_production_and_is_idempotent_on_dev_sqlite(tmp_path):
    db_file = tmp_path / "seed_gate1.db"
    base_env = {
        "DATABASE_URL": f"sqlite:///{db_file.as_posix()}",
        "SEED_ADMIN_EMAIL": "seed-admin@dev.local",
        "SEED_ADMIN_PASSWORD": "SeedStrongPass123!",
        "APP_URL": "http://localhost:5173",
    }

    prod = _run_python(["-m", "scripts.seed_dev"], {**base_env, "ENV": "production"})
    assert prod.returncode == 1
    assert "Từ chối" in prod.stdout
    assert not db_file.exists()

    missing_password = _run_python(
        ["-m", "scripts.seed_dev"],
        {"ENV": "development", "DATABASE_URL": base_env["DATABASE_URL"]},
    )
    assert missing_password.returncode == 1
    assert "SEED_ADMIN_PASSWORD" in missing_password.stdout

    first = _run_python(["-m", "scripts.seed_dev"], {**base_env, "ENV": "development"})
    assert first.returncode == 0, first.stderr + first.stdout
    assert "admin=tao_moi" in first.stdout
    assert "SeedStrongPass123!" not in first.stdout
    assert "site_products_tao_moi=6" in first.stdout

    second = _run_python(["-m", "scripts.seed_dev"], {**base_env, "ENV": "development"})
    assert second.returncode == 0, second.stderr + second.stdout
    assert "admin=da_co" in second.stdout
    assert "site_products_tao_moi=0" in second.stdout

    conn = sqlite3.connect(db_file)
    try:
        assert conn.execute("SELECT COUNT(*) FROM site_products").fetchone()[0] == 6
        statuses = dict(conn.execute("SELECT key, status FROM site_products").fetchall())
        assert statuses["houseandlife"] == "active"
        assert statuses["bds"] == "active"
        assert statuses["varena"] == "planned"
        assert statuses["iqkids"] == "active"
        assert statuses["nongsan"] == "planned"
        assert statuses["giaitri"] == "planned"
        iqkids_domain, iqkids_config = conn.execute(
            "SELECT domain, config FROM site_products WHERE key='iqkids'"
        ).fetchone()
        assert iqkids_domain == "iqkids.houseandlife.vn"
        assert json.loads(iqkids_config)["public_url"] == "https://iqkids.houseandlife.vn"
        assert "farm" not in statuses and "game" not in statuses
        assert conn.execute("SELECT COUNT(*) FROM affiliate_links").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM events WHERE event_type='affiliate_click'").fetchone()[0] == 1
        email, password_hash = conn.execute(
            "SELECT email, password_hash FROM users WHERE email='seed-admin@dev.local'"
        ).fetchone()
        assert email == "seed-admin@dev.local"
        assert password_hash != "SeedStrongPass123!"
        assert password_hash.startswith(("$argon2", "scrypt$"))
    finally:
        conn.close()