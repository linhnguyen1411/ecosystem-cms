"""CMS gọi summary hlcp/1 của vệ tinh: HMAC, cache/last-good stale, đối chiếu hai nguồn."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

from app.services import hlcp_summary
from app.services.hlcp_auth import build_signature

SECRET = "summary-test-secret-not-real"


def _configure_public_url(client, admin_headers, key: str, url: str) -> None:
    res = client.put(
        f"/api/service-cms/services/{key}",
        json={"public_url": url},
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text


def _post_event(client, **payload):
    res = client.post("/api/public/events", json=payload)
    assert res.status_code == 200, res.text
    return res.json()["data"]


def _summary_payload(
    service_key: str,
    period_from: str,
    period_to: str,
    *,
    data_state: str = "real",
    metrics: dict | None = None,
) -> dict:
    base_metrics = {
        "visits": 5,
        "page_views": 7,
        "signups": None,
        "active_users": None,
        "conversions": 2,
        "affiliate_clicks": 0,
    }
    if metrics:
        base_metrics.update(metrics)
    return {
        "protocol": "hlcp/1",
        "service_key": service_key,
        "period_from": period_from,
        "period_to": period_to,
        "timezone": "Asia/Ho_Chi_Minh",
        "data_state": data_state,
        "updated_at": "2026-12-17T10:00:00+07:00",
        "metrics": base_metrics,
    }


def test_dashboard_summary_not_configured_and_not_connected(client, db_session, admin_headers):
    dash = client.get("/api/service-cms/services/bds/dashboard", headers=admin_headers)
    assert dash.status_code == 200, dash.text
    summary = dash.json()["data"]["hlcp"]["summary"]
    assert summary["status"] == "not_connected"
    assert summary["metrics"] is None
    assert summary["stale"] is False
    assert dash.json()["data"]["data_status"] == "not_connected"

    _configure_public_url(client, admin_headers, "bds", "https://bds.example.test")
    no_secret = client.get("/api/service-cms/services/bds/dashboard", headers=admin_headers)
    assert no_secret.status_code == 200, no_secret.text
    summary = no_secret.json()["data"]["hlcp"]["summary"]
    assert summary["status"] == "not_configured"
    assert summary["error"] == "hmac_secret_missing"
    assert summary["metrics"] is None
    assert summary["endpoint"] == "https://bds.example.test/api/cms/summary"


def test_summary_hmac_cache_last_good_stale_and_reconciliation(
    client, db_session, admin_headers, monkeypatch
):
    _configure_public_url(client, admin_headers, "bds", "https://bds.example.test")
    monkeypatch.setenv("HLCP_BDS_HMAC_SECRET", SECRET)
    _post_event(
        client,
        event_type="page_view",
        site_key="bds",
        page_path="/nam-hoa-xuan",
        session_id="sess-real-1",
        utm_source="google",
        metadata={"listing_id": "listing-1"},
    )

    calls: list[dict] = []
    responses: list[tuple[int, object]] = []

    def fake_get(url, headers, timeout):
        calls.append({"url": url, "headers": dict(headers), "timeout": timeout})
        status, body = responses.pop(0)
        if callable(body):
            query = parse_qs(urlparse(url).query)
            body = json.dumps(body(query["from"][0], query["to"][0])).encode("utf-8")
        return status, body

    monkeypatch.setattr(hlcp_summary, "_default_http_get", fake_get)
    responses.append(
        (
            200,
            lambda period_from, period_to: _summary_payload(
                "bds",
                period_from,
                period_to,
                metrics={"leads_submitted": 2},
            ),
        )
    )
    path = "/api/service-cms/services/bds/dashboard?days=7"
    first = client.get(path, headers=admin_headers)
    assert first.status_code == 200, first.text
    data = first.json()["data"]
    assert len(calls) == 1
    call = calls[0]
    parsed = urlparse(call["url"])
    assert parsed.path == "/api/cms/summary"
    query = parse_qs(parsed.query)
    assert set(query) == {"from", "to"}
    assert call["timeout"] == 5.0
    headers = {key.lower(): value for key, value in call["headers"].items()}
    assert headers["x-hlcp-service-key"] == "houseandlife"
    assert headers["x-hlcp-timestamp"].endswith("Z")
    assert len(headers["x-hlcp-nonce"]) >= 8
    expected = build_signature(
        SECRET, headers["x-hlcp-timestamp"], "GET", "/api/cms/summary", b""
    )
    assert headers["x-hlcp-signature"] == expected

    assert data["totals"]["views"] == 1
    assert data["totals"]["visitors"] == 1
    summary = data["hlcp"]["summary"]
    assert summary["status"] == "ok"
    assert summary["stale"] is False
    assert summary["cached"] is False
    assert summary["data_state"] == "real"
    assert summary["metrics"]["page_views"] == 7
    assert summary["metrics"]["leads_submitted"] == 2
    assert summary["metrics"]["signups"] is None
    assert summary["period_from"] == query["from"][0]
    assert summary["period_to"] == query["to"][0]
    assert summary["fetched_at"]
    assert data["data_status"] == "real"

    rows = {row["metric"]: row for row in data["reconciliation"]["rows"]}
    assert data["reconciliation"]["has_discrepancy"] is True
    assert rows["visits"]["cms_events"]["value"] == 1
    assert rows["visits"]["satellite_summary"]["value"] == 5
    assert rows["visits"]["match"] is False
    assert rows["visits"]["delta"] == 4
    assert rows["page_views"]["cms_events"]["value"] == 1
    assert rows["page_views"]["satellite_summary"]["value"] == 7
    assert rows["affiliate_clicks"]["match"] is True
    assert data["sources"]["cms_events"]["views"] == 1
    assert data["sources"]["satellite_summary"]["metrics"]["page_views"] == 7
    assert "stale" in data["data_note"] or "summary" in data["data_note"].lower()
    assert SECRET not in first.text

    # Trong TTL cache: không gọi lại vệ tinh.
    second = client.get(path, headers=admin_headers)
    assert second.status_code == 200, second.text
    assert len(calls) == 1
    assert second.json()["data"]["hlcp"]["summary"]["cached"] is True

    # Hết TTL, vệ tinh lỗi 503: giữ bản gần nhất, đánh dấu stale, không xóa metrics.
    monkeypatch.setattr(hlcp_summary, "SUMMARY_CACHE_TTL_SECONDS", 0)
    responses.append((503, b"{}"))
    third = client.get(path, headers=admin_headers)
    assert third.status_code == 200, third.text
    assert len(calls) == 2
    tdata = third.json()["data"]
    tsummary = tdata["hlcp"]["summary"]
    assert tsummary["status"] == "stale"
    assert tsummary["stale"] is True
    assert tsummary["error"] == "http_503"
    assert tsummary["metrics"]["page_views"] == 7
    assert tsummary["last_good_at"]
    assert "stale" in tdata["data_note"]
    assert "bản gần nhất" in tdata["data_note"]
    assert {row["metric"]: row for row in tdata["reconciliation"]["rows"]}[
        "page_views"
    ]["satellite_summary"]["value"] == 7

    # Lỗi timeout cũng không làm sập dashboard.
    monkeypatch.setattr(hlcp_summary, "SUMMARY_CACHE_TTL_SECONDS", 0)

    def timeout_get(url, headers, timeout):
        calls.append({"url": url, "headers": dict(headers), "timeout": timeout})
        raise TimeoutError("timed out")

    monkeypatch.setattr(hlcp_summary, "_default_http_get", timeout_get)
    fourth = client.get(path, headers=admin_headers)
    assert fourth.status_code == 200, fourth.text
    fsummary = fourth.json()["data"]["hlcp"]["summary"]
    assert fsummary["status"] == "stale"
    assert fsummary["stale"] is True
    assert fsummary["metrics"]["page_views"] == 7


def test_summary_invalid_payloads_and_partial_connection(
    client, db_session, admin_headers, monkeypatch
):
    _configure_public_url(client, admin_headers, "varena", "https://varena.example.test")
    monkeypatch.setenv("HLCP_VARENA_HMAC_SECRET", SECRET)
    responses: list[tuple[int, bytes]] = []

    def fake_get(url, headers, timeout):
        return responses.pop(0)

    monkeypatch.setattr(hlcp_summary, "_default_http_get", fake_get)
    path = "/api/service-cms/services/varena/dashboard?from=2026-12-01&to=2026-12-07"

    # Chưa có sự kiện CMS, summary vệ tinh partial => dashboard partial (không còn not_connected).
    responses.append(
        (
            200,
            json.dumps(
                _summary_payload(
                    "varena",
                    "2026-12-01",
                    "2026-12-07",
                    data_state="partial",
                    metrics={
                        "signups": 3,
                        "active_users": 4,
                        "conversions": 1,
                        "clubs_created": 3,
                        "matches_recorded": 1,
                    },
                )
            ).encode("utf-8"),
        )
    )
    res = client.get(path, headers=admin_headers)
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["data_status"] == "partial"
    assert data["hlcp"]["summary"]["status"] == "ok"
    assert data["hlcp"]["summary"]["data_state"] == "partial"
    assert data["hlcp"]["summary"]["metrics"]["clubs_created"] == 3
    assert data["sources"]["cms_events"]["real_events"] == 0

    overview = client.get(
        "/api/service-cms/overview?from=2026-12-01&to=2026-12-07",
        headers=admin_headers,
    )
    assert overview.status_code == 200, overview.text
    cards = {card["key"]: card for card in overview.json()["data"]["services"]}
    assert cards["varena"]["connected"] is True
    assert cards["varena"]["data_status"] == "partial"

    # Payload sai service_key => invalid, không dùng số liệu, giữ bản tốt gần nhất nếu có.
    monkeypatch.setattr(hlcp_summary, "SUMMARY_CACHE_TTL_SECONDS", 0)
    responses.append(
        (
            200,
            json.dumps(
                _summary_payload("bds", "2026-12-01", "2026-12-07")
            ).encode("utf-8"),
        )
    )
    bad = client.get(path, headers=admin_headers)
    assert bad.status_code == 200, bad.text
    bsummary = bad.json()["data"]["hlcp"]["summary"]
    assert bsummary["status"] == "stale"
    assert bsummary["error"] == "service_key_mismatch"
    assert bsummary["metrics"]["clubs_created"] == 3

    # Kỳ lệch => period_mismatch.
    responses.append(
        (
            200,
            json.dumps(
                _summary_payload("varena", "2026-11-01", "2026-11-07")
            ).encode("utf-8"),
        )
    )
    mismatch = client.get(path, headers=admin_headers)
    assert mismatch.status_code == 200, mismatch.text
    msummary = mismatch.json()["data"]["hlcp"]["summary"]
    assert msummary["status"] == "stale"
    assert msummary["error"] == "period_mismatch"
    assert msummary["period_from"] == "2026-12-01"

    # Metric ngoài catalog => không chấp nhận.
    responses.append(
        (
            200,
            json.dumps(
                _summary_payload(
                    "varena", "2026-12-01", "2026-12-07", metrics={"unknown_metric": 1}
                )
            ).encode("utf-8"),
        )
    )
    unknown = client.get(path, headers=admin_headers)
    assert unknown.status_code == 200, unknown.text
    usummary = unknown.json()["data"]["hlcp"]["summary"]
    assert usummary["status"] == "stale"
    assert usummary["error"] == "metric_not_in_catalog"

    # Dịch vụ chưa từng có bản tốt + payload invalid => invalid, metrics None.
    _configure_public_url(client, admin_headers, "nongsan", "https://nongsan.example.test")
    monkeypatch.setenv("HLCP_NONGSAN_HMAC_SECRET", SECRET)
    monkeypatch.setattr(hlcp_summary, "SUMMARY_CACHE_TTL_SECONDS", 0)
    responses.append((200, b'{"protocol":"other"}'))
    invalid = client.get(
        "/api/service-cms/services/nongsan/dashboard?from=2026-12-01&to=2026-12-07",
        headers=admin_headers,
    )
    assert invalid.status_code == 200, invalid.text
    isummary = invalid.json()["data"]["hlcp"]["summary"]
    assert isummary["status"] == "invalid"
    assert isummary["metrics"] is None
    assert isummary["error"] == "invalid_summary_payload"
