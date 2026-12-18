"""Kiểm tra payload hlcp/1 bằng JSON Schema chuẩn + catalog event/metadata.

JSON Schema trong `docs/contracts/hlcp-v1/schemas/` là nguồn sự thật máy kiểm tra;
module này chỉ bổ sung các quy tắc catalog (event_name, metadata allowlist, nguồn
browser/server, PII) mà schema không diễn đạt được.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from ..hlcp_errors import HlcpError
from .services_registry import SERVICE_KEYS

SCHEMA_DIR = (
    Path(__file__).resolve().parents[3] / "docs" / "contracts" / "hlcp-v1" / "schemas"
)

MAX_EVENT_BYTES = 8 * 1024
MAX_BATCH_BYTES = 256 * 1024
MAX_BATCH_EVENTS = 50
CLOCK_SKEW_SECONDS = 300

UUID_V4_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
PLACEMENT_CODE_PATTERN = re.compile(
    r"^(houseandlife|bds|varena|iqkids|nongsan|giaitri):[a-z0-9-]{2,40}$"
)
EMAIL_PATTERN = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
PHONE_PATTERN = re.compile(r"(?:\+?84|0)(?:\d[ .-]?){8,10}")
TIMEZONE_SUFFIX_PATTERN = re.compile(r"(?:Z|[+-]\d{2}:\d{2})$")

ALL_SERVICES = frozenset(SERVICE_KEYS)

EVENT_CATALOG: dict[str, dict] = {
    "page_view": {
        "services": ALL_SERVICES,
        "source": "browser",
        "required": (),
        "optional": (),
    },
    "listing_view": {
        "services": frozenset({"bds"}),
        "source": "browser",
        "required": (),
        "optional": ("price_vnd", "property_type", "area_m2"),
    },
    "article_view": {
        "services": frozenset({"houseandlife", "bds", "iqkids", "nongsan", "giaitri"}),
        "source": "browser",
        "required": (),
        "optional": ("category",),
    },
    "tool_view": {
        "services": frozenset({"bds", "varena", "nongsan", "giaitri", "iqkids"}),
        "source": "browser",
        "required": (),
        "optional": ("tool_name",),
    },
    "cta_click": {
        "services": ALL_SERVICES,
        "source": "browser",
        "required": ("cta_position",),
        "optional": ("cta_label", "target_kind"),
    },
    "cta_impression": {
        "services": ALL_SERVICES,
        "source": "browser",
        "required": ("cta_position",),
        "optional": ("cta_label",),
    },
    "exit_intent_impression": {
        "services": frozenset({"bds"}),
        "source": "browser",
        "required": (),
        "optional": ("variant",),
    },
    "call_click": {
        "services": frozenset({"bds", "varena", "nongsan"}),
        "source": "browser",
        "required": (),
        "optional": ("action_position",),
    },
    "zalo_click": {
        "services": frozenset({"bds", "houseandlife"}),
        "source": "browser",
        "required": (),
        "optional": ("action_position",),
    },
    "map_click": {
        "services": frozenset({"bds", "nongsan"}),
        "source": "browser",
        "required": (),
        "optional": ("action_position",),
    },
    "tool_use": {
        "services": frozenset({"bds", "varena", "nongsan", "giaitri"}),
        "source": "browser",
        "required": ("tool_name",),
        "optional": ("result_kind",),
    },
    "search": {
        "services": frozenset({"bds", "nongsan", "giaitri"}),
        "source": "browser",
        "required": (),
        "optional": ("query_length", "result_count", "category"),
    },
    "filter_apply": {
        "services": frozenset({"bds", "nongsan", "giaitri"}),
        "source": "browser",
        "required": ("filter_key",),
        "optional": ("filter_value_kind",),
    },
    "signup": {
        "services": ALL_SERVICES,
        "source": "server",
        "required": ("signup_channel",),
        "optional": ("role", "audience", "age_band"),
    },
    "lead_submit": {
        "services": frozenset({"bds", "houseandlife"}),
        "source": "server",
        "required": ("lead_type", "form_location"),
        "optional": ("need_group",),
    },
    "club_create": {
        "services": frozenset({"varena"}),
        "source": "server",
        "required": ("sport",),
        "optional": ("visibility",),
    },
    "match_record": {
        "services": frozenset({"varena"}),
        "source": "server",
        "required": ("club_id", "sport", "result_side"),
        "optional": ("format",),
    },
    "tournament_create": {
        "services": frozenset({"varena"}),
        "source": "server",
        "required": ("sport",),
        "optional": ("format", "participant_target"),
    },
    "game_start": {
        "services": frozenset({"giaitri"}),
        "source": "browser",
        "required": ("game_id",),
        "optional": ("level",),
    },
    "game_complete": {
        "services": frozenset({"giaitri"}),
        "source": "browser",
        "required": ("game_id", "completed"),
        "optional": ("duration_seconds", "level", "score_band"),
    },
    "order_submit": {
        "services": frozenset({"nongsan"}),
        "source": "server",
        "required": ("item_count", "order_value_vnd", "payment_method"),
        "optional": ("delivery_region",),
    },
    "affiliate_impression": {
        "services": ALL_SERVICES,
        "source": "browser",
        "required": ("placement_code",),
        "optional": ("cart_id", "position"),
    },
    "affiliate_click": {
        "services": ALL_SERVICES,
        "source": "server",
        "required": ("placement_code",),
        "optional": ("cart_id", "product_id", "source"),
    },
}

SERVER_ONLY_EVENTS = frozenset(
    name for name, meta in EVENT_CATALOG.items() if meta["source"] == "server"
)

OBJECT_TYPES = frozenset(
    {
        "page",
        "listing",
        "article",
        "tool",
        "club",
        "match",
        "tournament",
        "game",
        "product",
        "deal",
        "basket",
        "order",
        "lead",
        "user",
        "account",
    }
)


@lru_cache(maxsize=None)
def _validator(name: str) -> Draft202012Validator:
    resources = []
    for path in sorted(SCHEMA_DIR.glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        schema_id = schema.get("$id")
        if schema_id:
            resources.append((schema_id, Resource.from_contents(schema)))
    registry = Registry().with_resources(resources)
    schema = json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))
    return Draft202012Validator(schema, registry=registry)


@lru_cache(maxsize=None)
def _event_validator() -> Draft202012Validator:
    return _validator("analytics-event.schema.json")


def validate_against_schema(name: str, payload: dict) -> list[dict]:
    """Trả danh sách lỗi schema đã lọc (không chứa giá trị đầu vào)."""
    validator = _validator(name)
    details: list[dict] = []
    errors = sorted(
        validator.iter_errors(payload),
        key=lambda err: [str(part) for part in err.absolute_path],
    )
    for error in errors:
        details.append(_schema_detail(error))
        if len(details) >= 50:
            break
    return details


def _schema_reason(error) -> str:
    kind = str(error.validator)
    if kind == "required":
        return "is required"
    if kind == "additionalProperties":
        return "contains unexpected property"
    if kind == "enum":
        return "must be one of allowed values"
    if kind == "const":
        return "must equal required value"
    if kind == "pattern":
        return "does not match required pattern"
    if kind == "type":
        return "invalid type"
    if kind == "minLength":
        return "is too short"
    if kind == "maxLength":
        return "is too long"
    if kind == "minItems":
        return "must not be empty"
    if kind == "maxItems":
        return "has too many items"
    if kind == "maxProperties":
        return "has too many properties"
    if kind == "minimum":
        return "is below minimum"
    if kind == "uniqueItems":
        return "must not contain duplicates"
    if kind == "propertyNames":
        return "contains invalid property name"
    if kind == "format":
        return "invalid format"
    return "failed schema validation"


def _schema_detail(error) -> dict:
    path = [str(part) for part in error.absolute_path]
    kind = str(error.validator)
    if kind == "required":
        required = error.validator_value if isinstance(error.validator_value, list) else []
        instance = error.instance if isinstance(error.instance, dict) else {}
        missing = [str(name) for name in required if str(name) not in instance]
        field = ".".join(path + ([missing[0]] if missing else [])) or "payload"
        return {"field": field, "reason": "is required"}
    if kind == "additionalProperties":
        return {
            "field": ".".join(path) or "payload",
            "reason": "contains unexpected property",
        }
    field = ".".join(path) or "payload"
    reason = _schema_reason(error)
    if kind == "enum":
        allowed = error.validator_value if isinstance(error.validator_value, list) else []
        if allowed and all(isinstance(item, str) and len(item) <= 32 for item in allowed):
            reason = "must be one of: " + ", ".join(allowed)
    return {"field": field[:120], "reason": reason[:160]}


def check_protocol(payload) -> None:
    if not isinstance(payload, dict):
        raise HlcpError(400, "invalid_request", "request body must be a JSON object")
    if "protocol" not in payload:
        raise HlcpError(400, "invalid_request", "protocol is required")
    if payload.get("protocol") != "hlcp/1":
        raise HlcpError(400, "version_unsupported", "unsupported protocol version")


def check_event_auth_scope(auth_mode: str, auth_service_key: str, payload) -> None:
    if not isinstance(payload, dict):
        return
    event_service = payload.get("service_key")
    if isinstance(event_service, str) and event_service != auth_service_key:
        raise HlcpError(403, "forbidden", "credential does not match event service_key")
    if auth_mode == "public":
        if payload.get("event_source") == "server":
            raise HlcpError(
                403, "forbidden", "server events require service key and HMAC signature"
            )
        event_name = payload.get("event_name")
        if isinstance(event_name, str) and event_name in SERVER_ONLY_EVENTS:
            raise HlcpError(
                403, "forbidden", "server events require service key and HMAC signature"
            )


def parse_occurred_at(value) -> datetime:
    text = str(value or "").strip()
    if not text or not TIMEZONE_SUFFIX_PATTERN.search(text):
        raise HlcpError(
            422,
            "invalid_event",
            "occurred_at must be ISO-8601 with timezone",
            details=[{"field": "occurred_at", "reason": "must include timezone"}],
        )
    normalized = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        raise HlcpError(
            422,
            "invalid_event",
            "occurred_at must be ISO-8601 with timezone",
            details=[{"field": "occurred_at", "reason": "invalid date-time"}],
        )
    if parsed.tzinfo is None:
        raise HlcpError(
            422,
            "invalid_event",
            "occurred_at must be ISO-8601 with timezone",
            details=[{"field": "occurred_at", "reason": "must include timezone"}],
        )
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)


def _is_pii_string(value) -> bool:
    if not isinstance(value, str):
        return False
    stripped = value.strip()
    if not stripped:
        return False
    return bool(EMAIL_PATTERN.fullmatch(stripped) or PHONE_PATTERN.fullmatch(stripped))


def payload_hash(payload: dict) -> str:
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _clean_metadata(metadata: dict, entry: dict, service_key: str) -> dict:
    required = tuple(entry.get("required") or ())
    allowed = set(required) | set(entry.get("optional") or ())
    if any(key not in allowed for key in metadata):
        raise HlcpError(
            422,
            "invalid_event",
            "metadata contains unregistered keys",
            details=[{"field": "metadata", "reason": "contains unregistered keys"}],
        )
    cleaned: dict = {}
    for key, value in metadata.items():
        if isinstance(value, str):
            stripped = value.strip()
            if _is_pii_string(stripped):
                continue
            cleaned[key] = stripped[:500]
        else:
            cleaned[key] = value
    missing = [
        key
        for key in required
        if key not in cleaned
        or cleaned[key] is None
        or (isinstance(cleaned[key], str) and not cleaned[key].strip())
    ]
    if missing:
        raise HlcpError(
            422,
            "invalid_event",
            "required metadata is missing",
            details=[
                {"field": f"metadata.{key}", "reason": "is required"} for key in missing[:20]
            ],
        )
    if "placement_code" in cleaned:
        code = cleaned.get("placement_code")
        if (
            not isinstance(code, str)
            or not PLACEMENT_CODE_PATTERN.match(code)
            or not code.startswith(f"{service_key}:")
        ):
            raise HlcpError(
                422,
                "invalid_event",
                "placement_code is invalid for this service",
                details=[
                    {"field": "metadata.placement_code", "reason": "invalid placement code"}
                ],
            )
    return cleaned


def validate_event(payload, *, auth_mode: str, auth_service_key: str) -> dict:
    check_event_auth_scope(auth_mode, auth_service_key, payload)
    check_protocol(payload)
    details = validate_against_schema("analytics-event.schema.json", payload)
    if details:
        raise HlcpError(
            422, "invalid_event", "event payload failed schema validation", details=details
        )

    event_name = payload["event_name"]
    service_key = payload["service_key"]
    entry = EVENT_CATALOG.get(event_name)
    if entry is None:
        raise HlcpError(
            422,
            "unregistered_event",
            "event_name is not registered",
            details=[{"field": "event_name", "reason": "not registered in event catalog"}],
        )
    if service_key not in entry["services"]:
        raise HlcpError(
            422,
            "unregistered_event",
            "event_name is not registered for this service",
            details=[
                {"field": "event_name", "reason": "not registered for service_key"}
            ],
        )
    if payload.get("event_source") != entry["source"]:
        if auth_mode == "public":
            raise HlcpError(
                403, "forbidden", "server events require service key and HMAC signature"
            )
        raise HlcpError(
            422,
            "invalid_event",
            "event_source does not match event catalog",
            details=[
                {
                    "field": "event_source",
                    "reason": "does not match registered event source",
                }
            ],
        )

    occurred_at = parse_occurred_at(payload.get("occurred_at"))

    obj = payload.get("object") or {}
    object_type = obj.get("type")
    if object_type is not None and object_type not in OBJECT_TYPES:
        raise HlcpError(
            422,
            "invalid_event",
            "object.type is not registered",
            details=[{"field": "object.type", "reason": "not registered in object catalog"}],
        )
    object_id = obj.get("id")
    if isinstance(object_id, str) and (
        EMAIL_PATTERN.search(object_id) or PHONE_PATTERN.fullmatch(object_id.strip())
    ):
        raise HlcpError(
            422,
            "invalid_event",
            "object.id must not contain personal data",
            details=[{"field": "object.id", "reason": "must not contain personal data"}],
        )

    page = payload.get("page") or {}
    for field in ("path", "referrer_host"):
        value = page.get(field)
        if isinstance(value, str) and EMAIL_PATTERN.search(value):
            raise HlcpError(
                422,
                "invalid_event",
                "page must not contain personal data",
                details=[{"field": f"page.{field}", "reason": "must not contain personal data"}],
            )

    metadata = _clean_metadata(
        payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {},
        entry,
        service_key,
    )

    return {
        "event_id": payload["event_id"],
        "service_key": service_key,
        "environment": payload["environment"],
        "event_name": event_name,
        "event_source": payload["event_source"],
        "occurred_at": occurred_at,
        "occurred_at_raw": payload["occurred_at"],
        "anonymous_id": payload.get("anonymous_id"),
        "session_id": payload.get("session_id"),
        "page": page,
        "object": obj,
        "attribution": payload.get("attribution") or {},
        "device": payload.get("device") or {},
        "metadata": metadata,
        "payload_hash": payload_hash(payload),
    }


def validate_batch_envelope(payload, *, auth_mode: str, auth_service_key: str) -> list[dict]:
    check_protocol(payload)
    extras = [
        key for key in payload.keys() if key not in ("protocol", "events")
    ]
    if extras:
        raise HlcpError(
            400,
            "invalid_request",
            "batch contains unexpected top-level fields",
            details=[{"field": "payload", "reason": "contains unexpected property"}],
        )
    events = payload.get("events")
    if not isinstance(events, list) or not events:
        raise HlcpError(
            400, "invalid_request", "events must be a non-empty array"
        )
    if len(events) > MAX_BATCH_EVENTS:
        raise HlcpError(413, "payload_too_large", "batch exceeds 50 events")
    for item in events:
        if not isinstance(item, dict):
            raise HlcpError(
                400, "invalid_request", "every event must be a JSON object"
            )
        event_id = item.get("event_id")
        if not isinstance(event_id, str) or not UUID_V4_PATTERN.match(event_id):
            raise HlcpError(
                400,
                "invalid_request",
                "every event must include a valid event_id",
                details=[{"field": "event_id", "reason": "must be a UUID v4"}],
            )
    for item in events:
        check_event_auth_scope(auth_mode, auth_service_key, item)
    return events
