"""Cổng 2: adapter chỉ đọc nguồn BĐS + đối chiếu CMS (mock HTTP, không gọi mạng thật)."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from sqlalchemy.orm import sessionmaker

from app.database import build_engine
from app.models import (
    AnalyticsEvent,
    Base,
    CrmCustomer,
    Lead,
    Property,
    PropertyImage,
    Redirect,
    User,
    utcnow,
)
from app.services.bds_source import (
    SourceConfig,
    compare_snapshots,
    fetch_source_snapshot,
    get_source_config,
    reconcile_with_source,
    source_status,
)
from scripts.reconcile_bds_source import run_reconcile

from .conftest import auth_headers, make_user

INITIAL_SOURCE_RECORDS = {
    "properties": [
        {
            "id": "p-match",
            "title": "Nhà phố A",
            "slug": "nha-pho-a",
            "status": "available",
            "price": 5.5,
            "area": 100,
            "area_m2": 100,
            "legal_status": "Sổ hồng",
            "property_type": "Nhà phố",
            "transaction_type": "Bán",
            "gallery_images": ["https://img.example/1.jpg", "https://img.example/2.jpg"],
            "cover_image": "https://img.example/1.jpg",
        },
        {
            "id": "p-extra-source",
            "title": "Tin chỉ có ở nguồn",
            "slug": "tin-nguon",
            "status": "available",
            "price": 3,
            "area": 80,
            "legal_status": "Sổ đỏ",
            "property_type": "Đất nền",
            "transaction_type": "Bán",
            "gallery_images": ["https://img.example/3.jpg"],
        },
    ],
    "customers": [
        {
            "id": "c-match",
            "name": "Khach Bi Mat",
            "phone": "0905123456",
            "email": "khach.secret@example.com",
            "status": "new",
            "demand_type": "buy",
            "source": "website",
            "assigned_sale_id": "",
            "notes": "ghi chu rieng tu",
        }
    ],
    "leads": [
        {
            "id": "l-match",
            "name": "Lead Bi Mat",
            "phone": "0905987654",
            "email": "lead.secret@example.com",
            "status": "new",
            "source": "website",
            "property_id": "p-match",
            "assigned_sale_id": "",
            "converted_customer_id": "",
        }
    ],
    "sales": [
        {
            "user_id": "sale-u1",
            "name": "Sale Bi Mat",
            "email": "sale.secret@example.com",
            "phone": "0905111222",
            "status": "approved",
            "phone_verified": True,
            "exchange_name": "San A",
        }
    ],
    "overview": {
        "status": "success",
        "data": {
            "totals": {
                "events": 4,
                "lead_records": 1,
                "crm_customers": 1,
                "call_clicks": 1,
                "zalo_clicks": 0,
                "utility_uses": 1,
            },
            "by_event_type": [
                {"event_type": "page_view", "count": 2},
                {"event_type": "call_click", "count": 1},
                {"event_type": "utility_use", "count": 1},
            ],
        },
    },
}


class MockSourceServer:
    def __init__(self, records=None):
        self.records = records if records is not None else INITIAL_SOURCE_RECORDS
        self.requests: list[dict] = []
        self.fail_paths: set[str] = set()
        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):  # noqa: A002
                return

            def _send(self, code: int, payload: dict):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):  # noqa: N802
                path = self.path.split("?", 1)[0]
                server_ref.requests.append(
                    {
                        "method": "GET",
                        "path": path,
                        "auth": self.headers.get("Authorization"),
                    }
                )
                if path in server_ref.fail_paths:
                    self._send(500, {"status": "error", "message": "noi bo"})
                    return
                if path == "/api/properties":
                    self._send(
                        200,
                        {"status": "success", "data": server_ref.records["properties"]},
                    )
                    return
                if path == "/api/public/properties":
                    public_rows = [
                        row for row in server_ref.records["properties"] if row.get("status") == "available"
                    ]
                    self._send(200, {"status": "success", "data": public_rows})
                    return
                if path == "/api/customers":
                    self._send(
                        200,
                        {"status": "success", "data": server_ref.records["customers"]},
                    )
                    return
                if path == "/api/investor-leads":
                    self._send(200, {"status": "success", "data": server_ref.records["leads"]})
                    return
                if path == "/api/sales":
                    self._send(200, {"status": "success", "data": server_ref.records["sales"]})
                    return
                if path == "/api/analytics/overview":
                    self._send(200, server_ref.records["overview"])
                    return
                self._send(404, {"status": "error", "message": "not found"})

            def do_POST(self):  # noqa: N802
                server_ref.requests.append({"method": "POST", "path": self.path})
                self._send(405, {"status": "error", "message": "method not allowed"})

            def do_PUT(self):  # noqa: N802
                server_ref.requests.append({"method": "PUT", "path": self.path})
                self._send(405, {"status": "error", "message": "method not allowed"})

            def do_DELETE(self):  # noqa: N802
                server_ref.requests.append({"method": "DELETE", "path": self.path})
                self._send(405, {"status": "error", "message": "method not allowed"})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)


def _property(db, **overrides):
    now = utcnow()
    data = {
        "id": "p-match",
        "site_key": "bds",
        "title": "Nhà phố A",
        "slug": "nha-pho-a",
        "property_type": "Nhà phố",
        "transaction_type": "Bán",
        "location": "Đà Nẵng",
        "legal_status": "Sổ hồng",
        "price": 5.5,
        "area_m2": 100,
        "status": "available",
        "meta": {},
        "selling_points": [],
        "slug_history": [],
        "created_at": now,
        "updated_at": now,
    }
    data.update(overrides)
    prop = Property(**data)
    db.add(prop)
    db.flush()
    return prop


def _seed_cms(db):
    prop = _property(db)
    db.add_all(
        [
            PropertyImage(id="img-1", property_id=prop.id, url="https://img.example/1.jpg", sort_order=0, is_cover=True),
            PropertyImage(id="img-2", property_id=prop.id, url="https://img.example/2.jpg", sort_order=1),
        ]
    )
    _property(
        db,
        id="p-cms-only",
        slug="tin-cms-only",
        title="Tin chỉ có trong CMS",
        price=4,
        area_m2=90,
        legal_status="Sổ đỏ",
        property_type="Đất nền",
    )
    db.add(
        CrmCustomer(
            id="c-match",
            name="Khach Bi Mat",
            phone="0905123456",
            phone_normalized="0905123456",
            email="khach.secret@example.com",
            status="new",
            demand_type="buy",
            source="website",
            preferred_areas=[],
            property_types=[],
        )
    )
    db.add(
        Lead(
            id="l-match",
            name="Lead Bi Mat",
            phone="0905987654",
            status="new",
            source="website",
            property_id="p-match",
            investor_score=10,
            assigned_member_ids=[],
        )
    )
    db.add(
        User(
            id="sale-u1",
            email="sale.cms@example.com",
            role="member",
            company_id="comp-test",
            version=0,
            data={"sale_profile": {"status": "approved", "exchange_name": "San A"}},
            token_version=1,
            status="active",
            name="Sale CMS",
            phone="0905111222",
            phone_verified_at=utcnow(),
            must_change_password=False,
        )
    )
    now = utcnow()
    for idx, event_type in enumerate(("page_view", "page_view", "call_click", "utility_use")):
        db.add(
            AnalyticsEvent(
                occurred_at=now,
                site_key="bds",
                session_id=f"s-{idx}",
                event_type=event_type,
                entity_type="property",
                entity_id="p-match",
                page_path="/",
            )
        )
    db.commit()
    return prop


def test_source_snapshot_readonly_reconcile_and_masked_report(db_session):
    _seed_cms(db_session)
    with MockSourceServer() as server:
        config = SourceConfig(base_url=server.url, token="secret-token-123", timeout=2.0, enabled=True)
        snapshot = fetch_source_snapshot(config)
        assert snapshot["status"] == "ok"
        assert snapshot["read_only"] is True
        assert snapshot["sections"]["properties"]["count"] == 2
        assert snapshot["sections"]["customers"]["count"] == 1
        assert snapshot["sections"]["leads"]["count"] == 1
        assert snapshot["sections"]["sales"]["count"] == 1
        assert snapshot["sections"]["reports"]["available"] is True
        assert server.requests
        assert all(req["method"] == "GET" for req in server.requests)
        assert all(req["auth"] == "Bearer secret-token-123" for req in server.requests)

        report = run_reconcile(
            db_session,
            source_url=server.url,
            token="secret-token-123",
            timeout=2.0,
        )
    assert report["mode"] == "read_only"
    assert report["read_only"] is True
    assert report["source"]["status"] == "ok"
    assert report["sections"]["properties"]["source"] == 2
    assert report["sections"]["properties"]["target"] == 2
    assert report["sections"]["properties"]["missing_count"] == 1
    assert report["sections"]["properties"]["missing"] == ["p-extra-source"]
    assert report["sections"]["properties"]["extra_count"] == 1
    assert report["sections"]["properties"]["mismatch_count"] == 0
    assert report["sections"]["customers"]["mismatch_count"] == 0
    assert report["sections"]["leads"]["mismatch_count"] == 0
    assert report["sections"]["sales"]["mismatch_count"] == 0
    assert report["sections"]["reports"]["mismatch_count"] == 0
    assert report["urls"]["slug_mismatch_count"] == 0
    assert report["ok"] is False
    assert any("properties" in blocker and "thiếu 1" in blocker for blocker in report["blockers"])

    serialized = json.dumps(report, ensure_ascii=False)
    for hidden in (
        "secret-token-123",
        "khach.secret@example.com",
        "lead.secret@example.com",
        "sale.secret@example.com",
        "0905123456",
        "0905987654",
        "Khach Bi Mat",
        "Lead Bi Mat",
        "Sale Bi Mat",
        "ghi chu rieng tu",
    ):
        assert hidden not in serialized


def test_reconcile_detects_field_mismatch_and_url_redirect(db_session):
    prop = _seed_cms(db_session)
    prop.price = 6.0
    prop.slug = "nha-pho-a-moi"
    prop.slug_history = ["nha-pho-a"]
    db_session.add(
        Property(
            id="p-extra-source",
            site_key="bds",
            title="Tin chỉ có ở nguồn",
            slug="tin-nguon",
            property_type="Đất nền",
            transaction_type="Bán",
            location="Đà Nẵng",
            legal_status="Sổ đỏ",
            price=3,
            area_m2=80,
            status="available",
            meta={},
            selling_points=[],
            slug_history=[],
            created_at=utcnow(),
            updated_at=utcnow(),
        )
    )
    db_session.add(
        PropertyImage(
            id="img-3",
            property_id="p-extra-source",
            url="https://img.example/3.jpg",
            sort_order=0,
            is_cover=True,
        )
    )
    db_session.query(CrmCustomer).filter(CrmCustomer.id == "c-match").update({"status": "contacted"})
    db_session.query(Lead).filter(Lead.id == "l-match").update({"status": "called"})
    db_session.commit()
    with MockSourceServer() as server:
        config = SourceConfig(base_url=server.url, token="tok", timeout=2.0, enabled=True)
        source_snapshot = fetch_source_snapshot(config)
        from app.services.bds_source import collect_cms_snapshot

        cms_snapshot = collect_cms_snapshot(db_session)
        report = compare_snapshots(source_snapshot, cms_snapshot)
    assert report["sections"]["properties"]["mismatch_count"] == 1
    assert report["sections"]["properties"]["field_mismatches"] == {"price": 1, "slug": 1}
    assert report["sections"]["customers"]["field_mismatches"] == {"status": 1}
    assert report["sections"]["leads"]["field_mismatches"] == {"status": 1}
    assert report["urls"]["slug_mismatch_count"] == 1
    assert report["urls"]["uncovered_slug_mismatch_count"] == 1
    assert report["ok"] is False

    db_session.add(
        Redirect(
            id="rd-1",
            from_path="/nha-pho-a",
            to_path="/nha-pho-a-moi",
            status_code=301,
            reason="test",
        )
    )
    db_session.commit()
    with MockSourceServer() as server:
        config = SourceConfig(base_url=server.url, token="tok", timeout=2.0, enabled=True)
        report2 = reconcile_with_source(db_session, config=config)
    assert report2["urls"]["slug_mismatch_count"] == 1
    assert report2["urls"]["uncovered_slug_mismatch_count"] == 0
    assert any("redirect 301" in warning for warning in report2["warnings"])
    assert report2["sections"]["properties"]["mismatch_count"] == 1


def test_source_disabled_and_source_error_are_isolated(client, db_session, admin_headers, monkeypatch):
    monkeypatch.delenv("BDS_SOURCE_URL", raising=False)
    monkeypatch.delenv("BDS_SOURCE_TOKEN", raising=False)
    assert source_status(get_source_config())["status"] == "disabled"

    member = make_user(db_session, email="gate2-member@example.com", role="member")
    member_headers = auth_headers(member)
    assert client.get("/api/integrations/bds-source/status").status_code == 401
    assert client.get("/api/integrations/bds-source/status", headers=member_headers).status_code == 403
    assert (
        client.get("/api/integrations/bds-source/reconcile", headers=member_headers).status_code
        == 403
    )
    status_res = client.get("/api/integrations/bds-source/status", headers=admin_headers)
    assert status_res.status_code == 200
    assert status_res.json()["data"]["status"] == "disabled"
    disabled_report = client.get("/api/integrations/bds-source/reconcile", headers=admin_headers)
    assert disabled_report.status_code == 200
    data = disabled_report.json()["data"]
    assert data["ok"] is False
    assert data["source"]["status"] == "disabled"
    assert any("chưa cấu hình" in blocker for blocker in data["blockers"])

    with MockSourceServer() as server:
        server.fail_paths = {
            "/api/properties",
            "/api/public/properties",
            "/api/customers",
            "/api/investor-leads",
            "/api/sales",
            "/api/analytics/overview",
        }
        monkeypatch.setenv("BDS_SOURCE_URL", server.url)
        monkeypatch.setenv("BDS_SOURCE_TOKEN", "tok-error-secret")
        monkeypatch.setenv("BDS_SOURCE_TIMEOUT", "1")
        error_report = client.get(
            "/api/integrations/bds-source/reconcile", headers=admin_headers
        )
        assert error_report.status_code == 200
        payload = error_report.json()["data"]
        assert payload["ok"] is False
        assert payload["source"]["status"] == "error"
        assert len(payload["source"]["errors"]) == 5
        assert "tok-error-secret" not in json.dumps(payload)
        assert "source.properties" in " ".join(payload["blockers"])
        # Nguồn lỗi không ảnh hưởng API khác của CMS.
        assert client.get("/api/public/properties").status_code == 200
        assert client.get("/api/health").status_code == 200


def test_source_public_fallback_when_admin_listing_forbidden(db_session):
    _seed_cms(db_session)
    with MockSourceServer() as server:
        server.fail_paths = {"/api/properties", "/api/customers", "/api/investor-leads", "/api/sales"}
        config = SourceConfig(base_url=server.url, token="", timeout=2.0, enabled=True)
        snapshot = fetch_source_snapshot(config)
    assert snapshot["status"] == "partial"
    assert snapshot["sections"]["properties"]["available"] is True
    assert any("công khai thay thế" in warning for warning in snapshot["warnings"])
    assert snapshot["sections"]["customers"]["available"] is False
    assert any(error["section"] == "customers" for error in snapshot["errors"])


def test_reconcile_cli_with_sqlite_target(tmp_path, monkeypatch):
    db_path = tmp_path / "cms-cli.db"
    engine = build_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = Session()
    try:
        _seed_cms(session)
    finally:
        session.close()
        engine.dispose()

    from scripts import reconcile_bds_source

    with MockSourceServer() as server:
        report_path = tmp_path / "reconcile.json"
        exit_code = reconcile_bds_source.main(
            [
                "--source-url",
                server.url,
                "--token",
                "cli-secret-token",
                "--target-url",
                f"sqlite:///{db_path.as_posix()}",
                "--report",
                str(report_path),
            ]
        )
    assert exit_code == 1  # nguồn có p-extra-source chưa có ở CMS
    saved = json.loads(Path(report_path).read_text(encoding="utf-8"))
    assert saved["read_only"] is True
    assert saved["sections"]["properties"]["missing"] == ["p-extra-source"]
    assert "cli-secret-token" not in report_path.read_text(encoding="utf-8")

    empty = tmp_path / "empty.json"
    with MockSourceServer() as server:
        exit_code_ok = reconcile_bds_source.main(
            [
                "--source-url",
                server.url,
                "--target-url",
                f"sqlite:///{(tmp_path / 'missing-file.db').as_posix()}",
                "--report",
                str(empty),
            ]
        )
    assert exit_code_ok == 1
    assert json.loads(empty.read_text(encoding="utf-8"))["status"] == "error"
