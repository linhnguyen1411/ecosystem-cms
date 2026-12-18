"""HLCP/1 server-side Python client.

Important events (signup, lead_submit, club_create, match_record,
tournament_create, order_submit, affiliate_click) are sent from satellite
backends with service key + HMAC signature. The client never logs the secret
or event payload and swallows delivery errors so business flows do not fail.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import random as _random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

HLCP_PROTOCOL = "hlcp/1"
SERVICE_KEYS = frozenset(
    {"houseandlife", "bds", "varena", "iqkids", "nongsan", "giaitri"}
)

EVENT_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
METADATA_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_PATTERN = re.compile(r"^(?:\+?84|0)(?:[ .-]?\d){8,10}$")
PLACEMENT_CODE_PATTERN = re.compile(
    r"^(houseandlife|bds|varena|iqkids|nongsan|giaitri):[a-z0-9-]{2,40}$"
)

ATTRIBUTION_FIELDS = ("source", "medium", "campaign", "content", "term")
DEVICE_FIELDS = ("class", "browser_family", "os_family")
PAGE_FIELDS = ("path", "host", "title", "referrer_host")
OBJECT_FIELDS = ("type", "id")

logger = logging.getLogger("hlcp")


def build_signature(
    secret: str, timestamp: str, method: str, path: str, body: bytes
) -> str:
    digest = hashlib.sha256(body or b"").hexdigest()
    message = f"{timestamp}.{method.upper()}.{path}.{digest}"
    signature = hmac.new(
        secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"v1={signature}"


def _is_pii(value: str) -> bool:
    stripped = value.strip()
    if not stripped:
        return False
    return bool(EMAIL_PATTERN.fullmatch(stripped) or PHONE_PATTERN.fullmatch(stripped))


def _clean_metadata(metadata: Any, service_key: str) -> dict[str, Any]:
    if not isinstance(metadata, dict):
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in metadata.items():
        if len(cleaned) >= 40:
            break
        if not isinstance(key, str) or not METADATA_KEY_PATTERN.match(key):
            continue
        if value is None or isinstance(value, (bool, int, float)):
            cleaned[key] = value
        elif isinstance(value, str):
            text = value.strip()[:500]
            if _is_pii(text):
                continue
            cleaned[key] = text
    placement = cleaned.get("placement_code")
    if isinstance(placement, str):
        if not PLACEMENT_CODE_PATTERN.match(placement) or not placement.startswith(
            f"{service_key}:"
        ):
            cleaned.pop("placement_code", None)
    return cleaned


def _clean_subset(raw: Any, fields: Iterable[str], max_length: int) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    cleaned: dict[str, Any] = {}
    for field in fields:
        if field not in raw:
            continue
        value = raw[field]
        if isinstance(value, str):
            text = value.strip()[:max_length]
            if text:
                cleaned[field] = text
        elif value is None:
            cleaned[field] = None
    return cleaned


class HlcpClient:
    def __init__(
        self,
        service_key: str,
        secret: str,
        base_url: str,
        environment: str = "production",
        endpoint: str | None = None,
        timeout: float = 3.0,
        max_retries: int = 3,
        transport: Callable[..., Any] | None = None,
        retry_delays: Iterable[float] | None = None,
        now: Callable[[], Any] | None = None,
        nonce_factory: Callable[[], str] | None = None,
        random_fn: Callable[[], float] | None = None,
        enabled: bool = True,
    ) -> None:
        self.service_key = str(service_key or "").strip()
        self._secret = str(secret or "").strip()
        base = str(base_url or "").strip().rstrip("/")
        self.base_url = base
        self.environment = str(environment or "production").strip() or "production"
        if endpoint:
            self.endpoint = str(endpoint).strip()
        elif base:
            self.endpoint = f"{base}/api/v1/analytics/events"
        else:
            self.endpoint = ""
        self.timeout = float(timeout) if timeout and float(timeout) > 0 else 3.0
        self.max_retries = max(0, int(max_retries))
        self._transport = transport
        if retry_delays is None:
            self._retry_delays = [2.0, 4.0, 8.0]
        else:
            self._retry_delays = [max(0.0, float(delay)) for delay in retry_delays]
        self._now = now
        self._nonce_factory = nonce_factory or (lambda: uuid.uuid4().hex)
        self._random = random_fn or _random.random
        self._pending: list[dict[str, Any]] = []
        self.enabled = bool(
            enabled
            and self.service_key in SERVICE_KEYS
            and bool(self._secret)
            and bool(self.endpoint)
        )

    def __repr__(self) -> str:
        return (
            f"HlcpClient(service_key={self.service_key!r}, endpoint={self.endpoint!r}, "
            f"environment={self.environment!r}, enabled={self.enabled!r})"
        )

    def _utc_now(self) -> datetime:
        if self._now is not None:
            value = self._now()
            if isinstance(value, datetime):
                return (
                    value.astimezone(timezone.utc)
                    if value.tzinfo
                    else value.replace(tzinfo=timezone.utc)
                )
            if isinstance(value, (int, float)):
                return datetime.fromtimestamp(value, tz=timezone.utc)
            if isinstance(value, str) and value.strip():
                text = value.strip()
                normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
                try:
                    parsed = datetime.fromisoformat(normalized)
                except ValueError:
                    parsed = None
                if parsed is not None:
                    if parsed.tzinfo is None:
                        return parsed.replace(tzinfo=timezone.utc)
                    return parsed.astimezone(timezone.utc)
        return datetime.now(timezone.utc)

    def _timestamp(self) -> str:
        return self._utc_now().isoformat(timespec="milliseconds").replace(
            "+00:00", "Z"
        )

    def track(
        self,
        event_name: str,
        event_source: str = "server",
        object: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        page: dict[str, Any] | None = None,
        attribution: dict[str, Any] | None = None,
        session_id: str | None = None,
        anonymous_id: str | None = None,
        device: dict[str, Any] | None = None,
        occurred_at: str | None = None,
    ) -> str | None:
        try:
            if not self.enabled:
                return None
            name = str(event_name or "").strip()
            if not EVENT_NAME_PATTERN.match(name):
                return None
            source = str(event_source or "server").strip() or "server"
            if source not in ("browser", "server"):
                return None
            event: dict[str, Any] = {
                "protocol": HLCP_PROTOCOL,
                "event_id": str(uuid.uuid4()),
                "service_key": self.service_key,
                "environment": self.environment,
                "event_name": name,
                "event_source": source,
                "occurred_at": str(occurred_at or self._timestamp()),
            }
            if isinstance(session_id, str) and session_id.strip():
                event["session_id"] = session_id.strip()[:128]
            if isinstance(anonymous_id, str) and anonymous_id.strip():
                event["anonymous_id"] = anonymous_id.strip()[:128]
            cleaned_object = _clean_subset(object, OBJECT_FIELDS, 128)
            if cleaned_object:
                event["object"] = cleaned_object
            cleaned_page = _clean_subset(page, PAGE_FIELDS, 300)
            if isinstance(page, dict) and isinstance(page.get("path"), str):
                path = page["path"].strip()[:500]
                if path:
                    cleaned_page["path"] = path
            if cleaned_page.get("path"):
                event["page"] = cleaned_page
            cleaned_attribution = _clean_subset(attribution, ATTRIBUTION_FIELDS, 200)
            if cleaned_attribution:
                event["attribution"] = cleaned_attribution
            cleaned_device = _clean_subset(device, DEVICE_FIELDS, 64)
            if cleaned_device:
                event["device"] = cleaned_device
            cleaned_metadata = _clean_metadata(metadata, self.service_key)
            if cleaned_metadata:
                event["metadata"] = cleaned_metadata
            self._pending.append(event)
            return event["event_id"]
        except Exception:
            logger.warning("hlcp track failed; event discarded")
            return None

    def pending_count(self) -> int:
        return len(self._pending)

    def flush(self) -> dict[str, int]:
        summary = {"sent": 0, "failed": 0, "dropped": 0}
        try:
            if not self.enabled or not self._pending:
                return summary
            if self.endpoint.rstrip("/").endswith("/batch"):
                self._flush_batches(summary)
            else:
                self._flush_singles(summary)
        except Exception:
            logger.warning(
                "hlcp flush failed pending=%s", len(self._pending)
            )
        return summary

    def _flush_singles(self, summary: dict[str, int]) -> None:
        while self._pending:
            event = self._pending[0]
            body = json.dumps(
                event, ensure_ascii=False, separators=(",", ":")
            ).encode("utf-8")
            outcome, status = self._deliver(body)
            if outcome == "sent":
                self._pending.pop(0)
                summary["sent"] += 1
                continue
            if outcome == "rejected":
                self._pending.pop(0)
                summary["dropped"] += 1
                logger.warning(
                    "hlcp event rejected event_id=%s status=%s",
                    event.get("event_id"),
                    status,
                )
                continue
            summary["failed"] += 1
            logger.warning(
                "hlcp delivery failed status=%s pending=%s",
                status,
                len(self._pending),
            )
            break

    def _flush_batches(self, summary: dict[str, int]) -> None:
        while self._pending:
            batch = self._pending[:50]
            body = json.dumps(
                {"protocol": HLCP_PROTOCOL, "events": batch},
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
            outcome, status = self._deliver(body)
            if outcome == "sent":
                del self._pending[: len(batch)]
                summary["sent"] += len(batch)
                continue
            if outcome == "rejected":
                del self._pending[: len(batch)]
                summary["dropped"] += len(batch)
                logger.warning(
                    "hlcp batch rejected events=%s status=%s", len(batch), status
                )
                continue
            summary["failed"] += len(batch)
            logger.warning(
                "hlcp batch delivery failed status=%s pending=%s",
                status,
                len(self._pending),
            )
            break

    def _deliver(self, body: bytes) -> tuple[str, int]:
        retries = self.max_retries
        last_status = 0
        for attempt in range(retries + 1):
            status = self._send_once(body)
            last_status = status
            if 200 <= status < 300:
                return "sent", status
            retryable = status == 0 or status == 429 or status >= 500
            if not retryable:
                return "rejected", status
            if attempt >= retries:
                return "retryable", status
            if self._retry_delays:
                index = min(attempt, len(self._retry_delays) - 1)
                base = self._retry_delays[index]
            else:
                base = 0.0
            jitter = self._random() * 0.25 if base > 0 else 0.0
            delay = base + jitter
            if delay > 0:
                time.sleep(delay)
        return "retryable", last_status

    def _send_once(self, body: bytes) -> int:
        timestamp = self._timestamp()
        nonce = str(self._nonce_factory())
        path = urllib.parse.urlparse(self.endpoint).path or "/"
        signature = build_signature(
            self._secret, timestamp, "POST", path, body
        )
        headers = {
            "Content-Type": "application/json",
            "X-HLCP-Service-Key": self.service_key,
            "X-HLCP-Timestamp": timestamp,
            "X-HLCP-Nonce": nonce,
            "X-HLCP-Signature": signature,
        }
        if self._transport is not None:
            try:
                result = self._transport(
                    "POST", self.endpoint, headers, body, self.timeout
                )
            except Exception:
                return 0
            return self._status_of(result)
        request = urllib.request.Request(
            self.endpoint, data=body, headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                status = getattr(response, "status", None)
                if status is None:
                    status = response.getcode()
                try:
                    response.read()
                except Exception:
                    pass
                return int(status or 0)
        except urllib.error.HTTPError as exc:
            try:
                exc.read()
            except Exception:
                pass
            try:
                exc.close()
            except Exception:
                pass
            return int(exc.code or 0)
        except Exception:
            return 0

    @staticmethod
    def _status_of(result: Any) -> int:
        if isinstance(result, bool):
            return 202 if result else 0
        if isinstance(result, int):
            return result
        if isinstance(result, (tuple, list)) and result:
            try:
                return int(result[0])
            except Exception:
                return 0
        status = getattr(result, "status_code", None)
        if status is None:
            status = getattr(result, "status", None)
        if status is None and isinstance(result, dict):
            status = result.get("status_code", result.get("status"))
        try:
            return int(status or 0)
        except Exception:
            return 0
