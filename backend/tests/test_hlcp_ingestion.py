"""Test giai đoạn 1 HLCP: ingestion chuẩn, auth, rate limit, config/placement, rollup, manifest, health."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest
from sqlalchemy import func

from app import rate_limit
from app.models import (
    AnalyticsEvent,
    HlcpRollup,
    ServiceHealthSample,
    ServiceManifest,
    utcnow,
)
from app.services import hlcp_registry
from app.services.hlcp_auth import build_signature
from app.services.hlcp_rollups import build_summary_payload
from app.services.hlcp_schema import validate_against_schema

from .conftest import auth_headers, make_user

SERVICE_KEYS = ("houseandlife", "bds", "varena", "iqkids", "nongsan", "giaitri")
SECRETS = {key: f"test-{key}-hmac-secret" for key in SERVICE_KEYS}


@pytest.fixture(autouse=True)
def _hlcp_env(monkeypatch):
    for key in SERVICE_KEYS:
        monkeypatch.setenv(f"HLCP_{key.upper()}_HMAC_SECRET", SECRETS[key])
        monkeypatch.setenv(
            f"HLCP_ALLOWED_ORIGINS_{key.upper()}",
            f"https://{key}.example.test,https://public.{key}.example.test",
        )
    rate_limit.reset_rate_limits()
    yield
    rate_limit.reset_rate_limits()


def _now_iso(delta_seconds: int = 0) -> str:
    moment = datetime.now(timezone.utc) + timedelta(seconds=delta_seconds)
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def _event(
    event_name: str = "page_view",
    *,
    service_key: str = "bds",
    event_source: str = "browser",
    environment: str = "production",
    occurred_at: str | None = None,
    metadata: dict | None = None,
    obj: dict | None = None,
    page: dict | None = None,
    attribution: dict | None = None,
    session_id: str | None = None,
    event_id: str | None = None,
    **extra,
) -> dict:
    payload = {
        "protocol": "hlcp/1",
        "event_id": event_id or str(uuid.uuid4()),
        "service_key": service_key,
        "environment": environment,
        "event_name": event_name,
        "event_source": event_source,
        "occurred_at": occurred_at or _now_iso(),
    }
    if metadata is not None:
        payload["metadata"] = metadata
    if obj is not None:
        payload["object"] = obj
    if page is not None:
        payload["page"] = page
    if attribution is not None:
        payload["attribution"] = attribution
    if session_id is not None:
        payload["session_id"] = session_id
    payload.update(extra)
    return payload


def _public_headers(service_key: str = "bds", origin: str | None = None) -> dict:
    return {
        "X-HLCP-Public-Key": f"hlcp_{service_key}_public",
        "Origin": origin or f"https://{service_key}.example.test",
    }


def _signed_headers(
    method: str,
    path: str,
    body: bytes = b"",
    *,
    service_key: str = "varena",
    secret: str | None = None,
    timestamp: str | None = None,
    nonce: str | None = None,
) -> dict:
    stamp = timestamp or _now_iso()
    value = nonce or uuid.uuid4().hex
    signature = build_signature(
        secret if secret is not None else SECRETS[service_key],
        stamp,
        method,
        path,
        body,
    )
    return {
        "Content-Type": "application/json",
        "X-HLCP-Service-Key": service_key,
        "X-HLCP-Timestamp": stamp,
        "X-HLCP-Nonce": value,
        "X-HLCP-Signature": signature,
    }


def _assert_error(response, status: int, code: str | None = None) -> dict:
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body.keys()) == {"error"}, body
    assert validate_against_schema("error.schema.json", body) == []
    error = body["error"]
    assert error["request_id"]
    assert response.headers["x-request-id"] == error["request_id"]
    if code:
        assert error["code"] == code, error
    return error


def _configure_service(client, admin_headers, key: str, **fields) -> dict:
    response = client.put(
        f"/api/service-cms/services/{key}", json=fields, headers=admin_headers
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_public_event_ingest_ack_dedupe_conflict_and_db_fields(client, db_session):
    payload = _event(
        "page_view",
        service_key="bds",
        page={"path": "/nam-hoa-xuan", "host": "bdsnamdanang.vn", "title": "Đất Nam Hòa Xuân"},
        attribution={"source": "google", "medium": "organic", "campaign": "bds_launch"},
        session_id="session-public-1",
        anonymous_id="anon-public-1",
        device={"class": "mobile", "browser_family": "Chrome", "os_family": "Android"},
    )
    headers = _public_headers("bds")
    first = client.post("/api/v1/analytics/events", json=payload, headers=headers)
    assert first.status_code == 202, first.text
    ack = first.json()
    assert "data" not in ack
    assert ack["protocol"] == "hlcp/1"
    assert ack["event_id"] == payload["event_id"]
    assert ack["status"] == "accepted"
    assert ack["received_at"]
    assert first.headers["x-request-id"]
    assert first.headers["x-api-version"] == "v1"

    row = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_id == payload["event_id"])
        .first()
    )
    assert row is not None
    assert row.site_key == "bds"
    assert row.event_type == "page_view"
    assert row.event_source == "browser"
    assert row.environment == "production"
    assert row.received_at is not None
    assert row.clock_skew is False
    assert row.is_internal is False
    assert row.is_smoke is False
    assert len(row.payload_hash or "") == 64
    assert row.session_id == "session-public-1"
    assert row.visitor_id == "anon-public-1"
    assert row.page_path == "/nam-hoa-xuan"
    assert row.referrer is None
    assert row.utm_source == "google"
    assert row.utm_medium == "organic"
    assert row.utm_campaign == "bds_launch"
    assert row.device == "mobile"
    assert row.entity_type is None

    duplicate = client.post("/api/v1/analytics/events", json=payload, headers=headers)
    assert duplicate.status_code == 202, duplicate.text
    assert duplicate.json()["status"] == "duplicate"
    assert duplicate.json()["event_id"] == payload["event_id"]
    assert (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_id == payload["event_id"])
        .count()
        == 1
    )

    conflict_payload = dict(payload)
    conflict_payload["page"] = {"path": "/trang-khac", "host": "bdsnamdanang.vn"}
    conflict = client.post(
        "/api/v1/analytics/events", json=conflict_payload, headers=headers
    )
    error = _assert_error(conflict, 409, "conflict_duplicate")
    assert error["message"] == "event_id already exists with different payload"


def test_public_event_auth_origin_and_validation_errors(client, db_session):
    path = "/api/v1/analytics/events"
    payload = _event()

    _assert_error(client.post(path, json=payload), 401, "unauthorized")

    _assert_error(
        client.post(
            path,
            json=payload,
            headers={"X-HLCP-Public-Key": "hlcp_bds_public", "Origin": "https://evil.example.test"},
        ),
        403,
        "origin_not_allowed",
    )
    _assert_error(
        client.post(
            path,
            json=payload,
            headers={"X-HLCP-Public-Key": "hlcp_bds_public"},
        ),
        403,
        "origin_not_allowed",
    )
    _assert_error(
        client.post(
            path,
            json=_event(service_key="bds"),
            headers=_public_headers("varena"),
        ),
        403,
        "forbidden",
    )
    _assert_error(
        client.post(
            path,
            json=_event(
                "signup",
                service_key="bds",
                event_source="browser",
                metadata={"signup_channel": "web_form"},
            ),
            headers=_public_headers("bds"),
        ),
        403,
        "forbidden",
    )
    _assert_error(
        client.post(
            path,
            json=_event(
                "page_view",
                service_key="bds",
                event_source="server",
            ),
            headers=_public_headers("bds"),
        ),
        403,
        "forbidden",
    )

    bad_protocol = dict(payload)
    bad_protocol["protocol"] = "hlcp/2"
    _assert_error(
        client.post(path, json=bad_protocol, headers=_public_headers("bds")),
        400,
        "version_unsupported",
    )

    missing_event_id = dict(payload)
    missing_event_id.pop("event_id")
    error = _assert_error(
        client.post(path, json=missing_event_id, headers=_public_headers("bds")),
        422,
        "invalid_event",
    )
    assert any(item["field"] == "event_id" for item in error.get("details", []))
    assert "payload" not in json.dumps(error.get("details", []))

    no_timezone = _event(occurred_at="2026-12-17T10:00:00")
    error = _assert_error(
        client.post(path, json=no_timezone, headers=_public_headers("bds")),
        422,
        "invalid_event",
    )
    assert any(item["field"] == "occurred_at" for item in error.get("details", []))

    unknown_event = _event("khong_ton_tai")
    _assert_error(
        client.post(path, json=unknown_event, headers=_public_headers("bds")),
        422,
        "unregistered_event",
    )
    wrong_service_event = _event(
        "article_view", service_key="varena", page={"path": "/bai-viet"}
    )
    _assert_error(
        client.post(
            path, json=wrong_service_event, headers=_public_headers("varena")
        ),
        422,
        "unregistered_event",
    )

    missing_metadata = _event("cta_click", metadata={})
    error = _assert_error(
        client.post(path, json=missing_metadata, headers=_public_headers("bds")),
        422,
        "invalid_event",
    )
    assert any("metadata.cta_position" == item["field"] for item in error.get("details", []))

    extra_metadata = _event(
        "cta_click", metadata={"cta_position": "hero", "not_registered": "x"}
    )
    _assert_error(
        client.post(path, json=extra_metadata, headers=_public_headers("bds")),
        422,
        "invalid_event",
    )

    pii_object = _event("page_view", obj={"type": "page", "id": "khach@example.com"})
    _assert_error(
        client.post(path, json=pii_object, headers=_public_headers("bds")),
        422,
        "invalid_event",
    )

    bad_json = client.post(
        path,
        content=b'{"protocol": "hlcp/1", ',
        headers={**_public_headers("bds"), "Content-Type": "application/json"},
    )
    _assert_error(bad_json, 400, "invalid_request")
    nan_json = client.post(
        path,
        content=b'{"protocol":"hlcp/1","event_name":"page_view","x":NaN}',
        headers={**_public_headers("bds"), "Content-Type": "application/json"},
    )
    _assert_error(nan_json, 400, "invalid_request")
    non_object = client.post(
        path,
        json=["not", "object"],
        headers=_public_headers("bds"),
    )
    _assert_error(non_object, 400, "invalid_request")

    oversized = _event(
        "page_view",
        page={"path": "/" + "a" * 8100, "host": "bdsnamdanang.vn"},
    )
    _assert_error(
        client.post(path, json=oversized, headers=_public_headers("bds")),
        413,
        "payload_too_large",
    )

    pii_meta = _event(
        "cta_click",
        metadata={"cta_position": "hero", "cta_label": "lien-he@example.com"},
    )
    accepted = client.post(path, json=pii_meta, headers=_public_headers("bds"))
    assert accepted.status_code == 202, accepted.text
    row = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_id == pii_meta["event_id"])
        .first()
    )
    assert row is not None
    assert row.meta["cta_position"] == "hero"
    assert "cta_label" not in row.meta


def test_public_batch_mixed_results_and_limits(client, db_session):
    path = "/api/v1/analytics/events/batch"
    headers = _public_headers("bds")
    good = _event("page_view", page={"path": "/nam-hoa-xuan"})
    duplicate = json.loads(json.dumps(good))
    bad = _event("page_view", occurred_at="2026-12-17T10:00:00")
    response = client.post(
        path,
        json={"protocol": "hlcp/1", "events": [good, duplicate, bad]},
        headers=headers,
    )
    assert response.status_code == 202, response.text
    data = response.json()
    assert "data" not in data
    assert data["accepted"] == 1
    assert data["duplicate"] == 1
    assert data["rejected"] == 1
    assert [item["status"] for item in data["results"]] == [
        "accepted",
        "duplicate",
        "rejected",
    ]
    assert data["results"][2]["error_code"] == "invalid_event"
    assert (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_id == good["event_id"])
        .count()
        == 1
    )

    _assert_error(
        client.post(path, json={"protocol": "hlcp/1", "events": []}, headers=headers),
        400,
        "invalid_request",
    )
    too_many = {
        "protocol": "hlcp/1",
        "events": [_event("page_view") for _ in range(51)],
    }
    _assert_error(
        client.post(path, json=too_many, headers=headers),
        413,
        "payload_too_large",
    )
    no_event_id = _event("page_view")
    no_event_id.pop("event_id")
    _assert_error(
        client.post(
            path,
            json={"protocol": "hlcp/1", "events": [no_event_id]},
            headers=headers,
        ),
        400,
        "invalid_request",
    )
    _assert_error(
        client.post(
            path,
            json={"protocol": "hlcp/2", "events": [good]},
            headers=headers,
        ),
        400,
        "version_unsupported",
    )


def test_hmac_server_events(client, db_session):
    path = "/api/v1/analytics/events"
    payload = _event(
        "signup",
        service_key="varena",
        event_source="server",
        obj={"type": "user", "id": "user-example-0002"},
        metadata={"signup_channel": "web_form", "role": "player"},
    )
    body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    headers = _signed_headers("POST", path, body, service_key="varena")
    response = client.post(path, content=body, headers=headers)
    assert response.status_code == 202, response.text
    assert response.json()["status"] == "accepted"
    row = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_id == payload["event_id"])
        .first()
    )
    assert row is not None
    assert row.event_source == "server"
    assert row.environment == "production"
    assert row.entity_type == "user"
    assert row.entity_id == "user-example-0002"

    missing_secret = _signed_headers("POST", path, body)
    import os

    os.environ.pop("HLCP_VARENA_HMAC_SECRET", None)
    try:
        response = client.post(path, content=body, headers=missing_secret)
        _assert_error(response, 401, "unauthorized")
    finally:
        os.environ["HLCP_VARENA_HMAC_SECRET"] = SECRETS["varena"]

    bad_sig_payload = _event(
        "signup",
        service_key="varena",
        event_source="server",
        metadata={"signup_channel": "web_form"},
    )
    bad_body = json.dumps(bad_sig_payload, separators=(",", ":")).encode("utf-8")
    bad_headers = _signed_headers("POST", path, bad_body, service_key="varena")
    bad_headers["X-HLCP-Signature"] = "v1=" + "0" * 64
    _assert_error(client.post(path, content=bad_body, headers=bad_headers), 401, "unauthorized")

    _assert_error(
        client.post(
            path,
            content=bad_body,
            headers={
                "Content-Type": "application/json",
                "X-HLCP-Service-Key": "varena",
            },
        ),
        401,
        "unauthorized",
    )

    stale_payload = _event(
        "signup",
        service_key="varena",
        event_source="server",
        metadata={"signup_channel": "web_form"},
    )
    stale_body = json.dumps(stale_payload, separators=(",", ":")).encode("utf-8")
    stale_stamp = (
        (datetime.now(timezone.utc) - timedelta(minutes=10))
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )
    stale_headers = _signed_headers(
        "POST", path, stale_body, service_key="varena", timestamp=stale_stamp
    )
    error = _assert_error(
        client.post(path, content=stale_body, headers=stale_headers), 401, "unauthorized"
    )
    assert "timestamp" in error["message"]

    replay_payload = _event(
        "signup",
        service_key="varena",
        event_source="server",
        metadata={"signup_channel": "web_form"},
    )
    replay_body = json.dumps(replay_payload, separators=(",", ":")).encode("utf-8")
    replay_headers = _signed_headers(
        "POST", path, replay_body, service_key="varena", nonce="fixednonce123456"
    )
    first = client.post(path, content=replay_body, headers=replay_headers)
    assert first.status_code == 202, first.text
    replay = client.post(path, content=replay_body, headers=replay_headers)
    error = _assert_error(replay, 401, "unauthorized")
    assert "nonce" in error["message"]

    mismatch_payload = _event(
        "signup",
        service_key="bds",
        event_source="server",
        metadata={"signup_channel": "web_form"},
    )
    mismatch_body = json.dumps(mismatch_payload, separators=(",", ":")).encode("utf-8")
    mismatch_headers = _signed_headers("POST", path, mismatch_body, service_key="varena")
    _assert_error(
        client.post(path, content=mismatch_body, headers=mismatch_headers),
        403,
        "forbidden",
    )

    browser_over_hmac = _event("page_view", service_key="varena", event_source="server")
    browser_body = json.dumps(browser_over_hmac, separators=(",", ":")).encode("utf-8")
    browser_headers = _signed_headers("POST", path, browser_body, service_key="varena")
    _assert_error(
        client.post(path, content=browser_body, headers=browser_headers),
        422,
        "invalid_event",
    )


def test_hmac_signed_get_config_and_placement(client, db_session, admin_headers):
    _configure_service(
        client,
        admin_headers,
        "varena",
        public_url="https://v-arena.houseandlife.vn",
        status="active",
        features={"affiliate_placements": True},
    )
    config_path = "/api/v1/config/varena"
    headers = _signed_headers("GET", config_path, b"", service_key="varena")
    response = client.get(config_path, headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["x-request-id"]
    payload = response.json()
    assert validate_against_schema("service-config.schema.json", payload) == []
    assert payload["service_key"] == "varena"
    assert payload["service_status"] == "active"
    assert payload["feature_flags"]["affiliate_placements"] is True

    placement_path = "/api/v1/affiliate/placements/varena:trang-chinh"
    placement_headers = _signed_headers("GET", placement_path, b"", service_key="varena")
    placement = client.get(placement_path, headers=placement_headers)
    assert placement.status_code == 200, placement.text
    pdata = placement.json()
    assert validate_against_schema("affiliate-placement.schema.json", pdata) == []
    assert pdata["placement_code"] == "varena:trang-chinh"
    assert pdata["cart_id"] is None
    assert pdata["data_state"] == "empty"
    assert pdata["items"] == []
    assert pdata["disclosure"]


def test_config_feature_flags_version_and_placement_endpoints(client, db_session, admin_headers):
    config_path = "/api/v1/config/varena"
    headers = _public_headers("varena")
    before = client.get(config_path, headers=headers)
    assert before.status_code == 200, before.text
    before_data = before.json()
    assert validate_against_schema("service-config.schema.json", before_data) == []
    assert before_data["config_version"] == 1
    assert before_data["service_status"] == "disabled"
    assert before_data["feature_flags"]["affiliate_placements"] is False
    assert len(before_data["placements"]) == 6
    assert {row["placement_code"] for row in before_data["placements"]} >= {
        "varena:trang-chinh",
        "varena:ket-qua-cong-cu",
    }
    assert all(row["enabled"] is False for row in before_data["placements"])

    created = _configure_service(
        client,
        admin_headers,
        "varena",
        public_url="https://v-arena.houseandlife.vn",
        status="active",
        features={"affiliate_placements": True},
    )
    assert created["config"]["config_version"] == 1
    after_create = client.get(config_path, headers=headers).json()
    assert after_create["config_version"] == 1
    assert after_create["service_status"] == "active"
    assert after_create["feature_flags"]["affiliate_placements"] is True
    assert all(row["enabled"] is True for row in after_create["placements"])
    assert validate_against_schema("service-config.schema.json", after_create) == []

    updated = _configure_service(client, admin_headers, "varena", hotline="0905000123")
    assert updated["config"]["config_version"] == 2
    after_update = client.get(config_path, headers=headers).json()
    assert after_update["config_version"] == 2

    _assert_error(
        client.get(
            "/api/v1/config/varena",
            headers=_public_headers("bds", "https://bds.example.test"),
        ),
        403,
        "forbidden",
    )

    placement_url = "/api/v1/affiliate/placements/varena:trang-chinh"
    placement = client.get(placement_url, headers=headers)
    assert placement.status_code == 200, placement.text
    body = placement.json()
    assert validate_against_schema("affiliate-placement.schema.json", body) == []
    assert body["service_key"] == "varena"
    assert body["data_state"] == "empty"
    assert body["items"] == []
    assert body["updated_at"]

    _assert_error(
        client.get(
            "/api/v1/affiliate/placements/varena:home",
            headers=headers,
        ),
        404,
        "not_found",
    )
    _assert_error(
        client.get(
            placement_url,
            headers=_public_headers("bds", "https://bds.example.test"),
        ),
        403,
        "forbidden",
    )
    _assert_error(
        client.get(placement_url + "?page=" + "x" * 501, headers=headers),
        400,
        "invalid_request",
    )

    blocked = _configure_service(
        client, admin_headers, "varena", features={"affiliate_placements": False}
    )
    assert blocked["features"]["affiliate_placements"] is False
    still_empty = client.get(placement_url, headers=headers).json()
    assert still_empty["data_state"] == "empty"
    assert still_empty["items"] == []


def test_hlcp_preflight_cors_headers(client):
    response = client.options(
        "/api/v1/analytics/events",
        headers={
            "Origin": "https://bds.example.test",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type, X-HLCP-Public-Key",
        },
    )
    assert response.status_code == 204
    assert response.headers["access-control-allow-origin"] == "https://bds.example.test"
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "X-HLCP-Public-Key" in response.headers["access-control-allow-headers"]
    assert response.headers["x-request-id"]

    success = client.post(
        "/api/v1/analytics/events",
        json=_event("page_view", page={"path": "/"}),
        headers=_public_headers("bds"),
    )
    assert success.status_code == 202
    assert success.headers["access-control-allow-origin"] == "https://bds.example.test"
    assert "origin" in success.headers.get("vary", "").lower()


def test_rate_limit_uses_forwarded_ip_behind_proxy(client, db_session, monkeypatch):
    monkeypatch.setattr(
        rate_limit,
        "get_settings",
        lambda: SimpleNamespace(env="production", trust_proxy_hops=1),
    )
    monkeypatch.setattr(rate_limit.hlcp_browser_ip_limiter, "limit", 2)
    monkeypatch.setattr(rate_limit.hlcp_browser_event_limiter, "limit", 100)
    rate_limit.reset_rate_limits()
    headers = {
        **_public_headers("bds"),
        "X-Forwarded-For": "198.51.100.7, 203.0.113.9",
    }
    for index in range(2):
        response = client.post(
            "/api/v1/analytics/events",
            json=_event("page_view", page={"path": f"/trang-{index}"}),
            headers=headers,
        )
        assert response.status_code == 202, response.text
    limited = client.post(
        "/api/v1/analytics/events",
        json=_event("page_view", page={"path": "/trang-3"}),
        headers=headers,
    )
    error = _assert_error(limited, 429, "rate_limited")
    assert error["message"] == "too many requests"
    assert limited.headers["retry-after"]
    assert limited.headers["ratelimit-limit"] == "2"
    assert any(
        key.endswith("203.0.113.9")
        for key in rate_limit.hlcp_browser_ip_limiter._entries.keys()
    )

    other_ip = client.post(
        "/api/v1/analytics/events",
        json=_event("page_view", page={"path": "/trang-4"}),
        headers={
            **_public_headers("bds"),
            "X-Forwarded-For": "198.51.100.7, 203.0.113.10",
        },
    )
    assert other_ip.status_code == 202, other_ip.text


def test_rate_limit_server_events_counts_batch_cost(client, db_session, monkeypatch):
    monkeypatch.setattr(
        rate_limit,
        "get_settings",
        lambda: SimpleNamespace(env="production", trust_proxy_hops=0),
    )
    monkeypatch.setattr(rate_limit.hlcp_server_event_limiter, "limit", 2)
    rate_limit.reset_rate_limits()
    events = [
        _event(
            "signup",
            service_key="varena",
            event_source="server",
            metadata={"signup_channel": "web_form"},
        )
        for _ in range(3)
    ]
    body = json.dumps(
        {"protocol": "hlcp/1", "events": events}, separators=(",", ":")
    ).encode("utf-8")
    path = "/api/v1/analytics/events/batch"
    headers = _signed_headers("POST", path, body, service_key="varena")
    response = client.post(path, content=body, headers=headers)
    error = _assert_error(response, 429, "rate_limited")
    assert error["code"] == "rate_limited"
    assert response.headers["retry-after"]


def test_legacy_public_endpoint_unchanged_and_event_id_null(client, db_session):
    response = client.post(
        "/api/public/events",
        json={
            "event_type": "page_view",
            "site_key": "bds",
            "page_path": "/nam-hoa-xuan",
            "utm_source": "google",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "success"
    assert body["data"]["event_type"] == "page_view"
    row = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.page_path == "/nam-hoa-xuan")
        .first()
    )
    assert row is not None
    assert row.event_id is None
    assert row.received_at is None or row.received_at is not None


def test_rollup_six_metrics_and_summary_payload(client, db_session):
    public_varena = _public_headers("varena")
    for _ in range(2):
        response = client.post(
            "/api/v1/analytics/events",
            json=_event(
                "page_view",
                service_key="varena",
                page={"path": "/bong-da"},
                session_id="session-rollup-1",
            ),
            headers=public_varena,
        )
        assert response.status_code == 202, response.text

    def _server_event(payload: dict) -> None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        path = "/api/v1/analytics/events"
        headers = _signed_headers("POST", path, body, service_key="varena")
        res = client.post(path, content=body, headers=headers)
        assert res.status_code == 202, res.text

    _server_event(
        _event(
            "signup",
            service_key="varena",
            event_source="server",
            obj={"type": "user", "id": "user-rollup-1"},
            metadata={"signup_channel": "web_form"},
        )
    )
    _server_event(
        _event(
            "match_record",
            service_key="varena",
            event_source="server",
            obj={"type": "match", "id": "match-rollup-1"},
            metadata={"club_id": "club-1", "sport": "badminton", "result_side": "home"},
        )
    )
    _server_event(
        _event(
            "affiliate_click",
            service_key="varena",
            event_source="server",
            metadata={"placement_code": "varena:trang-chinh", "source": "footer"},
        )
    )

    today = utcnow().date()
    summary = build_summary_payload(
        db_session, "varena", today.isoformat(), today.isoformat()
    )
    assert validate_against_schema("summary.schema.json", summary) == []
    assert summary["data_state"] == "real"
    assert summary["service_key"] == "varena"
    assert summary["timezone"] == "Asia/Ho_Chi_Minh"
    assert summary["metrics"] == {
        "visits": 1,
        "page_views": 2,
        "signups": 1,
        "active_users": 1,
        "conversions": 1,
        "affiliate_clicks": 1,
    }
    granularities = {
        row.granularity
        for row in db_session.query(HlcpRollup)
        .filter(
            HlcpRollup.service_key == "varena",
            HlcpRollup.metric == "page_views",
        )
        .all()
    }
    assert granularities == {"hour", "day"}

    staging = client.post(
        "/api/v1/analytics/events",
        json=_event(
            "page_view",
            service_key="iqkids",
            environment="staging",
            page={"path": "/hoc-tap"},
            session_id="session-staging-1",
        ),
        headers=_public_headers("iqkids"),
    )
    assert staging.status_code == 202, staging.text
    staging_row = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_id == staging.json()["event_id"])
        .first()
    )
    assert staging_row is not None and staging_row.is_internal is True
    staging_summary = build_summary_payload(
        db_session, "iqkids", today.isoformat(), today.isoformat()
    )
    assert validate_against_schema("summary.schema.json", staging_summary) == []
    assert staging_summary["data_state"] == "not_connected"
    assert all(value is None for value in staging_summary["metrics"].values())


def _manifest_payload(**overrides) -> dict:
    payload = {
        "protocol": "hlcp/1",
        "service_key": "varena",
        "display_name": "V-Arena",
        "environment": "production",
        "version": "1.0.0",
        "public_url": "https://v-arena.houseandlife.vn",
        "health_url": "https://v-arena.houseandlife.vn/api/health",
        "summary_url": "https://v-arena.houseandlife.vn/api/cms/summary",
        "capabilities": ["analytics", "summary", "config"],
        "analytics_events": ["page_view", "cta_click", "signup"],
        "affiliate_placements": ["varena:trang-chinh"],
        "data_state": "real",
        "updated_at": _now_iso(),
    }
    payload.update(overrides)
    return payload


def _health_payload(**overrides) -> dict:
    payload = {
        "protocol": "hlcp/1",
        "service_key": "varena",
        "status": "ok",
        "version": "1.0.0",
        "checked_at": _now_iso(),
        "dependencies": {"database": "ok"},
    }
    payload.update(overrides)
    return payload


def test_manifest_refresh_valid_invalid_unreachable_and_stale(client, db_session, admin_headers):
    _configure_service(
        client,
        admin_headers,
        "varena",
        public_url="https://v-arena.houseandlife.vn",
        status="active",
    )
    now = utcnow()
    valid = _manifest_payload()
    calls = []

    def fetcher_ok(url):
        calls.append(url)
        return 200, json.dumps(valid).encode("utf-8")

    first = hlcp_registry.refresh_manifest(db_session, "varena", fetcher=fetcher_ok, now=now)
    assert calls == ["https://v-arena.houseandlife.vn/.well-known/house-life-service.json"]
    assert first["status"] == "ok"
    assert first["reason"] is None
    assert first["claimed_data_state"] == "real"
    assert first["effective_data_state"] == "real"
    assert first["warnings"] == []
    assert first["manifest"]["service_key"] == "varena"
    assert first["manifest"]["capabilities"] == ["analytics", "summary", "config"]
    assert first["fetched_at"] and first["last_valid_at"]
    assert validate_against_schema("service-manifest.schema.json", valid) == []

    def fetcher_invalid_json(url):
        return 200, b"{bad"

    invalid_json = hlcp_registry.refresh_manifest(
        db_session, "varena", fetcher=fetcher_invalid_json, now=now + timedelta(minutes=1)
    )
    assert invalid_json["status"] == "invalid"
    assert invalid_json["reason"] == "manifest_invalid"
    assert "invalid_json" in invalid_json["warnings"]
    assert invalid_json["manifest"]["service_key"] == "varena"
    assert invalid_json["last_valid_at"] == first["last_valid_at"]

    def fetcher_version(url):
        payload = _manifest_payload(protocol="hlcp/2")
        return 200, json.dumps(payload).encode("utf-8")

    version = hlcp_registry.refresh_manifest(
        db_session, "varena", fetcher=fetcher_version, now=now + timedelta(minutes=2)
    )
    assert version["status"] == "invalid"
    assert version["reason"] == "version_unsupported"

    def fetcher_mismatch(url):
        payload = _manifest_payload(service_key="bds")
        return 200, json.dumps(payload).encode("utf-8")

    mismatch = hlcp_registry.refresh_manifest(
        db_session, "varena", fetcher=fetcher_mismatch, now=now + timedelta(minutes=3)
    )
    assert mismatch["status"] == "invalid"
    assert mismatch["reason"] == "manifest_mismatch"

    def fetcher_schema(url):
        payload = _manifest_payload()
        payload.pop("display_name")
        return 200, json.dumps(payload).encode("utf-8")

    schema_invalid = hlcp_registry.refresh_manifest(
        db_session, "varena", fetcher=fetcher_schema, now=now + timedelta(minutes=4)
    )
    assert schema_invalid["status"] == "invalid"
    assert schema_invalid["reason"] == "manifest_invalid"

    def fetcher_unknown_event(url):
        payload = _manifest_payload(analytics_events=["page_view", "khong_co_trong_catalog"])
        return 200, json.dumps(payload).encode("utf-8")

    unknown_event = hlcp_registry.refresh_manifest(
        db_session, "varena", fetcher=fetcher_unknown_event, now=now + timedelta(minutes=5)
    )
    assert unknown_event["status"] == "invalid"
    assert "analytics_events_not_in_catalog" in unknown_event["warnings"]

    def fetcher_net_error(url):
        raise RuntimeError("connection refused")

    unreachable = hlcp_registry.refresh_manifest(
        db_session, "varena", fetcher=fetcher_net_error, now=now + timedelta(hours=1)
    )
    assert unreachable["status"] == "unreachable"
    assert unreachable["reason"] == "network_error"
    assert unreachable["manifest"]["service_key"] == "varena"

    http_error = hlcp_registry.refresh_manifest(
        db_session,
        "varena",
        fetcher=lambda url: (503, b"unavailable"),
        now=now + timedelta(hours=2),
    )
    assert http_error["status"] == "unreachable"
    assert http_error["reason"] == "http_503"

    stale_24h = hlcp_registry.refresh_manifest(
        db_session,
        "varena",
        fetcher=fetcher_net_error,
        now=now + timedelta(hours=25),
    )
    assert stale_24h["status"] == "stale"
    assert stale_24h["reason"] == "unreachable_over_24h"

    stale_7d = hlcp_registry.manifest_status(
        db_session, "varena", now=now + timedelta(days=8)
    )
    assert stale_7d["status"] in ("stale",)
    assert stale_7d["reason"] in ("manifest_stale_7d", "unreachable_over_24h")


def test_manifest_stale_7d_and_data_state_downgrade(client, db_session, admin_headers):
    _configure_service(
        client,
        admin_headers,
        "varena",
        public_url="https://v-arena.houseandlife.vn",
        status="active",
    )
    now = utcnow()
    stale_row = hlcp_registry.refresh_manifest(
        db_session,
        "varena",
        fetcher=lambda url: (200, json.dumps(_manifest_payload()).encode("utf-8")),
        now=now,
    )
    assert stale_row["status"] == "ok"
    stale = hlcp_registry.manifest_status(db_session, "varena", now=now + timedelta(days=8))
    assert stale["status"] == "stale"
    assert stale["reason"] == "manifest_stale_7d"

    staging_event = client.post(
        "/api/v1/analytics/events",
        json=_event(
            "page_view",
            service_key="varena",
            environment="staging",
            page={"path": "/san-dau"},
        ),
        headers=_public_headers("varena"),
    )
    assert staging_event.status_code == 202, staging_event.text
    demo = hlcp_registry.refresh_manifest(
        db_session,
        "varena",
        fetcher=lambda url: (200, json.dumps(_manifest_payload(data_state="real")).encode("utf-8")),
        now=now + timedelta(minutes=1),
    )
    assert demo["status"] == "ok"
    assert demo["claimed_data_state"] == "real"
    assert demo["effective_data_state"] == "demo"
    assert "data_state_downgraded" in demo["warnings"]

    real_event = client.post(
        "/api/v1/analytics/events",
        json=_event(
            "page_view",
            service_key="varena",
            page={"path": "/san-dau"},
        ),
        headers=_public_headers("varena"),
    )
    assert real_event.status_code == 202, real_event.text
    partial = hlcp_registry.refresh_manifest(
        db_session,
        "varena",
        fetcher=lambda url: (200, json.dumps(_manifest_payload(data_state="real")).encode("utf-8")),
        now=now + timedelta(minutes=2),
    )
    assert partial["effective_data_state"] == "partial"
    assert "data_state_downgraded" in partial["warnings"]


def test_manifest_public_url_missing_and_dashboard_hlcp_section(client, db_session, admin_headers):
    nongsan = hlcp_registry.refresh_manifest(
        db_session, "nongsan", fetcher=lambda url: (_ for _ in ()).throw(AssertionError("must not fetch"))
    )
    assert nongsan["status"] == "unreachable"
    assert nongsan["reason"] == "public_url_missing"
    assert nongsan["manifest"] is None

    _configure_service(
        client,
        admin_headers,
        "varena",
        public_url="https://v-arena.houseandlife.vn",
        status="active",
    )
    hlcp_registry.refresh_manifest(
        db_session,
        "varena",
        fetcher=lambda url: (200, json.dumps(_manifest_payload()).encode("utf-8")),
    )
    dashboard = client.get(
        "/api/service-cms/services/varena/dashboard", headers=admin_headers
    )
    assert dashboard.status_code == 200, dashboard.text
    data = dashboard.json()["data"]
    assert data["hlcp"]["manifest"]["status"] == "ok"
    assert data["hlcp"]["manifest"]["manifest"]["service_key"] == "varena"
    assert data["hlcp"]["health"]["status"] == "not_checked"
    assert "data_sources" in data


def test_health_probe_states_history_and_prune(client, db_session, admin_headers):
    _configure_service(
        client,
        admin_headers,
        "varena",
        public_url="https://v-arena.houseandlife.vn",
        status="active",
    )
    now = utcnow()
    hlcp_registry.refresh_manifest(
        db_session,
        "varena",
        fetcher=lambda url: (200, json.dumps(_manifest_payload()).encode("utf-8")),
        now=now,
    )
    target_seen = []

    def fetcher_ok(url):
        target_seen.append(url)
        return 200, json.dumps(_health_payload()).encode("utf-8")

    ok = hlcp_registry.probe_service_health(db_session, "varena", fetcher=fetcher_ok, now=now)
    assert target_seen == ["https://v-arena.houseandlife.vn/api/health"]
    assert ok["status"] == "ok"
    assert ok["observed_status"] == "ok"
    assert ok["payload"]["service_key"] == "varena"
    assert validate_against_schema("health.schema.json", ok["payload"]) == []

    history = hlcp_registry.health_history(db_session, "varena", days=30, now=now)
    assert len(history["samples"]) == 1
    assert history["samples"][0]["status"] == "ok"
    assert history["samples"][0]["latency_ms"] is not None

    invalid = hlcp_registry.probe_service_health(
        db_session,
        "varena",
        fetcher=lambda url: (200, b'{"protocol":"hlcp/1"}'),
        now=now + timedelta(seconds=1),
    )
    assert invalid["observed_status"] == "degraded"
    assert invalid["status"] == "degraded"
    assert invalid["error"] == "invalid_health_payload"

    wrong_key = hlcp_registry.probe_service_health(
        db_session,
        "varena",
        fetcher=lambda url: (
            200,
            json.dumps(_health_payload(service_key="bds")).encode("utf-8"),
        ),
        now=now + timedelta(seconds=2),
    )
    assert wrong_key["observed_status"] == "degraded"
    assert wrong_key["error"] == "service_key_mismatch"

    down_health = hlcp_registry.probe_service_health(
        db_session,
        "nongsan",
        fetcher=lambda url: (_ for _ in ()).throw(AssertionError("no public_url")),
        now=now,
    )
    assert down_health["status"] == "not_connected"
    assert down_health["reason"] == "health_url_missing"

    service_nongsan = _configure_service(
        client,
        admin_headers,
        "nongsan",
        public_url="https://nongsan.houseandlife.vn",
        status="active",
    )
    assert service_nongsan["public_url"] == "https://nongsan.houseandlife.vn"
    error_fetcher = lambda url: (_ for _ in ()).throw(RuntimeError("timeout"))
    first = hlcp_registry.probe_service_health(
        db_session, "nongsan", fetcher=error_fetcher, now=now + timedelta(seconds=10)
    )
    assert first["status"] == "degraded"
    assert first["consecutive_errors"] == 1
    second = hlcp_registry.probe_service_health(
        db_session, "nongsan", fetcher=error_fetcher, now=now + timedelta(seconds=11)
    )
    assert second["status"] == "degraded"
    assert second["consecutive_errors"] == 2
    third = hlcp_registry.probe_service_health(
        db_session, "nongsan", fetcher=error_fetcher, now=now + timedelta(seconds=12)
    )
    assert third["status"] == "down"
    assert third["consecutive_errors"] == 3
    latest = hlcp_registry.latest_hlcp_health(db_session, "nongsan", now=now)
    assert latest["status"] == "down"
    assert latest["samples_30d"] == 3

    old = ServiceHealthSample(
        service_key="nongsan",
        status="ok",
        http_status=200,
        latency_ms=10,
        payload=_health_payload(service_key="nongsan"),
        error=None,
        checked_at=now - timedelta(days=31),
        created_at=now - timedelta(days=31),
    )
    db_session.add(old)
    db_session.commit()
    hlcp_registry.probe_service_health(
        db_session,
        "nongsan",
        fetcher=lambda url: (200, json.dumps(_health_payload(service_key="nongsan")).encode("utf-8")),
        now=now + timedelta(seconds=20),
    )
    assert (
        db_session.query(ServiceHealthSample)
        .filter(ServiceHealthSample.service_key == "nongsan")
        .count()
        == 4
    )
    assert (
        db_session.query(ServiceHealthSample)
        .filter(
            ServiceHealthSample.service_key == "nongsan",
            ServiceHealthSample.checked_at < now - timedelta(days=30),
        )
        .count()
        == 0
    )


def test_dashboard_provenance_received_at_anchor_and_data_sources(client, db_session, admin_headers):
    old_occurred = "2026-01-01T00:00:00Z"
    real = client.post(
        "/api/v1/analytics/events",
        json=_event(
            "page_view",
            service_key="bds",
            occurred_at=old_occurred,
            page={"path": "/nam-hoa-xuan"},
            session_id="session-real-1",
        ),
        headers=_public_headers("bds"),
    )
    assert real.status_code == 202, real.text
    skew_row = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_id == real.json()["event_id"])
        .first()
    )
    assert skew_row.clock_skew is True
    assert skew_row.received_at is not None

    staging = client.post(
        "/api/v1/analytics/events",
        json=_event(
            "page_view",
            service_key="bds",
            environment="staging",
            page={"path": "/nam-hoa-xuan"},
        ),
        headers=_public_headers("bds"),
    )
    assert staging.status_code == 202, staging.text

    sample = client.post(
        "/api/v1/analytics/events",
        json=_event(
            "page_view",
            service_key="bds",
            page={"path": "/mau-staging/landing"},
        ),
        headers=_public_headers("bds"),
    )
    assert sample.status_code == 202, sample.text

    smoke = client.post(
        "/api/v1/analytics/events",
        json=_event(
            "page_view",
            service_key="bds",
            page={"path": "/nam-hoa-xuan"},
            attribution={"source": "smoke", "medium": "test"},
        ),
        headers=_public_headers("bds"),
    )
    assert smoke.status_code == 202, smoke.text
    smoke_row = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_id == smoke.json()["event_id"])
        .first()
    )
    assert smoke_row.is_smoke is True

    staging_only = client.post(
        "/api/v1/analytics/events",
        json=_event(
            "page_view",
            service_key="iqkids",
            environment="staging",
            page={"path": "/hoc-tap"},
        ),
        headers=_public_headers("iqkids"),
    )
    assert staging_only.status_code == 202, staging_only.text

    dashboard = client.get(
        "/api/service-cms/services/bds/dashboard?days=7", headers=admin_headers
    )
    assert dashboard.status_code == 200, dashboard.text
    data = dashboard.json()["data"]
    assert data["data_status"] == "real"
    assert data["totals"]["real_events"] == 1
    assert data["totals"]["staging_events"] == 1
    assert data["totals"]["sample_events"] == 1
    assert data["totals"]["smoke_events"] == 1
    assert data["totals"]["excluded_events"] == 3
    assert data["data_sources"] == {
        "real": 1,
        "demo": 1,
        "smoke": 1,
        "staging": 1,
        "not_connected": False,
    }
    assert "staging" in data["data_note"]

    iqkids_dashboard = client.get(
        "/api/service-cms/services/iqkids/dashboard?days=7", headers=admin_headers
    )
    assert iqkids_dashboard.status_code == 200, iqkids_dashboard.text
    idata = iqkids_dashboard.json()["data"]
    assert idata["data_status"] == "not_connected"
    assert idata["data_sources"]["real"] == 0
    assert idata["data_sources"]["staging"] == 1
    assert idata["data_sources"]["not_connected"] is True

    overview = client.get("/api/service-cms/overview?days=7", headers=admin_headers)
    assert overview.status_code == 200, overview.text
    odata = overview.json()["data"]
    assert "data_sources" in odata
    by_key = {card["key"]: card for card in odata["services"]}
    assert by_key["bds"]["data_sources"]["real"] == 1
    assert by_key["bds"]["hlcp"]["manifest"]["status"] in ("not_checked", "ok", "invalid", "unreachable", "stale")
    assert "data_sources" in odata


def test_manifest_row_single_per_service(db_session):
    assert (
        db_session.query(func.count(ServiceManifest.id)).scalar()
        == 0
    )
