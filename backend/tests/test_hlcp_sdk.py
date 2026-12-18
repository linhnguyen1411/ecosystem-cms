"""Test SDK dùng chung: Python client (unit + tích hợp CMS qua TestClient) và JS/TS SDK (Node)."""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
PY_SDK_DIR = REPO_ROOT / "shared" / "hlcp-python"
JS_SDK_DIR = REPO_ROOT / "shared" / "hlcp-sdk"
if str(PY_SDK_DIR) not in sys.path:
    sys.path.insert(0, str(PY_SDK_DIR))

from hlcp import HlcpClient, build_signature  # noqa: E402

from app import rate_limit  # noqa: E402
from app.models import AnalyticsEvent  # noqa: E402
from app.services.hlcp_schema import validate_against_schema  # noqa: E402

from .conftest import auth_headers, make_user  # noqa: E402

SECRET = "unit-test-hmac-secret-value"
VARENA_SECRET = "test-varena-hmac-secret"


@pytest.fixture(autouse=True)
def _hlcp_env(monkeypatch):
    monkeypatch.setenv("HLCP_VARENA_HMAC_SECRET", VARENA_SECRET)
    rate_limit.reset_rate_limits()
    yield
    rate_limit.reset_rate_limits()


class _Recorder:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append(
            {
                "method": method,
                "url": url,
                "headers": dict(headers),
                "body": body,
                "timeout": timeout,
            }
        )
        response = self.responses.pop(0) if self.responses else 202
        if isinstance(response, Exception):
            raise response
        return response


def _client(transport, **overrides) -> HlcpClient:
    options = {
        "service_key": "varena",
        "secret": SECRET,
        "base_url": "https://houseandlife.vn",
        "transport": transport,
        "retry_delays": [0, 0, 0],
    }
    options.update(overrides)
    return HlcpClient(**options)


def test_python_sdk_noop_when_disabled_or_misconfigured():
    transport = _Recorder([])
    clients = [
        _client(transport, enabled=False),
        _client(transport, service_key="farm"),
        _client(transport, secret=""),
        _client(transport, base_url=""),
        _client(transport, base_url="", endpoint=""),
    ]
    for sdk in clients:
        assert sdk.enabled is False
        assert sdk.track("signup", object={"type": "user", "id": "user-1"}) is None
        assert sdk.pending_count() == 0
        assert sdk.flush() == {"sent": 0, "failed": 0, "dropped": 0}
    assert transport.calls == []


def test_python_sdk_repr_hides_secret():
    sdk = _client(_Recorder([]))
    text = repr(sdk)
    assert SECRET not in text
    assert "service_key='varena'" in text
    assert "enabled=True" in text


def test_python_sdk_signed_event_schema_and_pii_filter():
    transport = _Recorder([202])
    sdk = _client(
        transport,
        now=lambda: "2026-12-17T10:00:00Z",
        nonce_factory=lambda: "nonce-abcdefgh",
        environment="production",
    )
    event_id = sdk.track(
        "signup",
        event_source="server",
        object={"type": "user", "id": "user-example-0002"},
        metadata={
            "role": "player",
            "signup_channel": "web_form",
            "contact_email": "person@example.test",
            "contact_phone": "0905000001",
            "placement_code": "bds:home",
            "Bad Key": "x",
        },
        attribution={"source": "google", "medium": "cpc", "referrer": "ignored"},
    )
    assert event_id
    assert sdk.pending_count() == 1
    result = sdk.flush()
    assert result == {"sent": 1, "failed": 0, "dropped": 0}
    assert sdk.pending_count() == 0
    assert len(transport.calls) == 1

    call = transport.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == "https://houseandlife.vn/api/v1/analytics/events"
    assert call["timeout"] == 3.0
    event = json.loads(call["body"].decode("utf-8"))
    assert event["event_id"] == event_id
    assert event["protocol"] == "hlcp/1"
    assert event["service_key"] == "varena"
    assert event["event_source"] == "server"
    assert event["occurred_at"] == "2026-12-17T10:00:00.000Z"
    assert event["object"] == {"type": "user", "id": "user-example-0002"}
    assert event["metadata"] == {
        "role": "player",
        "signup_channel": "web_form",
    }
    assert event["attribution"] == {"source": "google", "medium": "cpc"}
    assert validate_against_schema("analytics-event.schema.json", event) == []

    headers = call["headers"]
    assert headers["X-HLCP-Service-Key"] == "varena"
    assert headers["X-HLCP-Timestamp"] == "2026-12-17T10:00:00.000Z"
    assert headers["X-HLCP-Nonce"] == "nonce-abcdefgh"
    expected = build_signature(
        SECRET,
        headers["X-HLCP-Timestamp"],
        "POST",
        "/api/v1/analytics/events",
        call["body"],
    )
    assert headers["X-HLCP-Signature"] == expected
    assert headers["X-HLCP-Signature"].startswith("v1=")


def test_python_sdk_batch_endpoint_sends_one_request():
    transport = _Recorder([202])
    sdk = _client(
        transport,
        endpoint="https://houseandlife.vn/api/v1/analytics/events/batch",
    )
    first = sdk.track(
        "page_view",
        event_source="browser",
        page={"path": "/bang-xep-hang", "host": "varena.example.test"},
    )
    second = sdk.track(
        "signup",
        object={"type": "user", "id": "user-example-0003"},
        metadata={"role": "player"},
    )
    assert first and second
    result = sdk.flush()
    assert result == {"sent": 2, "failed": 0, "dropped": 0}
    assert len(transport.calls) == 1
    call = transport.calls[0]
    assert urlparse(call["url"]).path == "/api/v1/analytics/events/batch"
    payload = json.loads(call["body"].decode("utf-8"))
    assert payload["protocol"] == "hlcp/1"
    assert [item["event_id"] for item in payload["events"]] == [first, second]
    assert validate_against_schema("analytics-event-batch.schema.json", payload) == []
    expected = build_signature(
        SECRET,
        call["headers"]["X-HLCP-Timestamp"],
        "POST",
        "/api/v1/analytics/events/batch",
        call["body"],
    )
    assert call["headers"]["X-HLCP-Signature"] == expected


def test_python_sdk_retries_5xx_and_network_then_success():
    transport = _Recorder([500, OSError("network down"), 202])
    sdk = _client(transport)
    sdk.track("signup", object={"type": "user", "id": "user-example-0004"})
    result = sdk.flush()
    assert result == {"sent": 1, "failed": 0, "dropped": 0}
    assert len(transport.calls) == 3
    assert sdk.pending_count() == 0
    nonces = [call["headers"]["X-HLCP-Nonce"] for call in transport.calls]
    assert len(set(nonces)) == 3


def test_python_sdk_does_not_retry_4xx():
    transport = _Recorder([400])
    sdk = _client(transport)
    sdk.track(
        "signup",
        object={"type": "user", "id": "user-example-0005"},
        metadata={"contact_email": "hidden.person@example.test"},
    )
    result = sdk.flush()
    assert result == {"sent": 0, "failed": 0, "dropped": 1}
    assert len(transport.calls) == 1
    assert sdk.pending_count() == 0


def test_python_sdk_exhausted_retries_keep_event_for_next_flush(caplog):
    transport = _Recorder([503, 503])
    sdk = _client(transport, max_retries=1, retry_delays=[0])
    sdk.track(
        "signup",
        object={"type": "user", "id": "user-example-0006"},
        metadata={"contact_email": "hidden.person@example.test"},
    )
    with caplog.at_level(logging.WARNING, logger="hlcp"):
        first = sdk.flush()
    assert first == {"sent": 0, "failed": 1, "dropped": 0}
    assert sdk.pending_count() == 1
    assert len(transport.calls) == 2

    transport.responses.append(202)
    second = sdk.flush()
    assert second == {"sent": 1, "failed": 0, "dropped": 0}
    assert sdk.pending_count() == 0

    for call in transport.calls:
        assert SECRET not in json.dumps(call["headers"])
    assert SECRET not in caplog.text
    assert "hidden.person@example.test" not in caplog.text
    assert "user-example-0006" not in caplog.text


def test_python_sdk_never_raises_on_transport_errors():
    class Broken:
        def __call__(self, *args, **kwargs):
            raise RuntimeError("boom")

    sdk = _client(Broken(), max_retries=0)
    sdk.track("signup", object={"type": "user", "id": "user-example-0007"})
    result = sdk.flush()
    assert result == {"sent": 0, "failed": 1, "dropped": 0}
    assert sdk.pending_count() == 1
    assert sdk.track("Bad Name") is None
    assert sdk.track("signup", event_source="cli") is None


def test_python_sdk_integrates_with_cms_hmac_ingestion(client, db_session):
    def transport(method, url, headers, body, timeout):
        return client.post(
            urlparse(url).path,
            headers=headers,
            content=body,
        )

    sdk = HlcpClient(
        service_key="varena",
        secret=VARENA_SECRET,
        base_url="https://houseandlife.vn",
        transport=transport,
    )
    event_id = sdk.track(
        "signup",
        event_source="server",
        object={"type": "user", "id": "user-example-0008"},
        metadata={"role": "player", "signup_channel": "web_form"},
    )
    assert event_id
    result = sdk.flush()
    assert result == {"sent": 1, "failed": 0, "dropped": 0}

    row = (
        db_session.query(AnalyticsEvent)
        .filter(AnalyticsEvent.event_id == event_id)
        .first()
    )
    assert row is not None
    assert row.site_key == "varena"
    assert row.event_type == "signup"
    assert row.event_source == "server"
    assert row.environment == "production"
    assert row.entity_type == "user"
    assert row.entity_id == "user-example-0008"
    assert row.payload_hash
    assert (row.meta or {}).get("role") == "player"
    assert sdk.pending_count() == 0


NODE = shutil.which("node")
requires_node = pytest.mark.skipif(NODE is None, reason="node is not installed")


@requires_node
def test_js_sdk_node_test_suite_passes():
    result = subprocess.run(
        [NODE, "--test", "test/sdk.test.mjs"],
        cwd=JS_SDK_DIR,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr


@requires_node
def test_js_sdk_emitted_batch_matches_hlcp_schema():
    result = subprocess.run(
        [NODE, "test/emit-payload.mjs"],
        cwd=JS_SDK_DIR,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert validate_against_schema("analytics-event-batch.schema.json", payload) == []
    events = payload["events"]
    assert [event["event_name"] for event in events] == ["page_view", "cta_click"]
    for event in events:
        assert event["protocol"] == "hlcp/1"
        assert event["service_key"] == "bds"
        assert event["event_source"] == "browser"
        assert event["environment"] == "production"
        assert event["attribution"] == {
            "source": "google",
            "medium": "organic",
            "campaign": "launch",
        }
        assert validate_against_schema("analytics-event.schema.json", event) == []
    page_view, cta_click = events
    assert page_view["page"]["path"] == "/nam-hoa-xuan"
    assert cta_click["object"] == {"type": "tool", "id": "club-finder"}
    assert cta_click["metadata"] == {"cta_position": "hero"}
    assert page_view["session_id"] == cta_click["session_id"]
    assert page_view["anonymous_id"] == cta_click["anonymous_id"]
