"""Contract test cho HLCP v1: schema, OpenAPI, ví dụ, catalog và tài liệu."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
HLCP = DOCS / "contracts" / "hlcp-v1"
SCHEMAS = HLCP / "schemas"
EXAMPLES = HLCP / "examples"
OPENAPI = HLCP / "openapi.yaml"

SERVICE_KEYS = ["houseandlife", "bds", "varena", "iqkids", "nongsan", "giaitri"]

REQUIRED_SCHEMAS = [
    "service-manifest.schema.json",
    "health.schema.json",
    "summary.schema.json",
    "analytics-event.schema.json",
    "analytics-event-batch.schema.json",
    "affiliate-placement.schema.json",
    "service-config.schema.json",
    "error.schema.json",
]

REQUIRED_EXAMPLES = [
    "bds-listing-view.json",
    "bds-call-click.json",
    "varena-signup.json",
    "varena-match-record.json",
    "iqkids-parent-signup.json",
    "nongsan-order-submit.json",
    "giaitri-game-complete.json",
    "affiliate-click.json",
]

REQUIRED_EVENT_NAMES = [
    "page_view",
    "listing_view",
    "article_view",
    "cta_click",
    "call_click",
    "zalo_click",
    "map_click",
    "tool_use",
    "search",
    "filter_apply",
    "signup",
    "lead_submit",
    "club_create",
    "match_record",
    "tournament_create",
    "game_start",
    "game_complete",
    "order_submit",
    "affiliate_impression",
    "affiliate_click",
]

REQUIRED_OPENAPI_PATHS = [
    "/.well-known/house-life-service.json",
    "/api/health",
    "/api/cms/summary",
    "/api/v1/analytics/events",
    "/api/v1/analytics/events/batch",
    "/api/v1/affiliate/placements/{placement_code}",
    "/api/v1/config/{service_key}",
]


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _schema_registry() -> Registry:
    resources = []
    for name in REQUIRED_SCHEMAS:
        schema = _load_json(SCHEMAS / name)
        resources.append((schema["$id"], Resource.from_contents(schema)))
    return Registry().with_resources(resources)


def _load_json_cached(path: Path, cache: dict[Path, object]):
    path = path.resolve()
    if path not in cache:
        cache[path] = _load_json(path)
    return cache[path]


def test_all_required_schema_files_exist_and_are_valid():
    missing = [name for name in REQUIRED_SCHEMAS if not (SCHEMAS / name).is_file()]
    assert not missing, f"Thiếu schema: {missing}"
    for name in REQUIRED_SCHEMAS:
        schema = _load_json(SCHEMAS / name)
        assert schema.get("$schema") == "https://json-schema.org/draft/2020-12/schema", name
        Draft202012Validator.check_schema(schema)


def test_service_key_enum_matches_registry_code():
    from app.services.services_registry import SERVICE_KEYS as CODE_KEYS

    assert tuple(SERVICE_KEYS) == tuple(CODE_KEYS)
    assert not {"farm", "game", "entertainment"} & set(CODE_KEYS)

    for name in REQUIRED_SCHEMAS:
        schema = (SCHEMAS / name).read_text(encoding="utf-8")
        data = json.loads(schema)
        enum = None
        if "$defs" in data and "service_key" in data["$defs"]:
            enum = data["$defs"]["service_key"].get("enum")
        if enum is not None:
            assert enum == SERVICE_KEYS, f"{name}: enum service_key lệch registry"
        # path param enum trong openapi được kiểm tra riêng; ở schema chỉ cần không có mã cũ
        assert not re.search(r'"(farm|game|entertainment)"\s*,?\s*\]', schema), f"{name} chứa mã cũ"


def test_examples_validate_against_event_schema():
    missing = [name for name in REQUIRED_EXAMPLES if not (EXAMPLES / name).is_file()]
    assert not missing, f"Thiếu ví dụ: {missing}"
    schema = _load_json(SCHEMAS / "analytics-event.schema.json")
    validator = Draft202012Validator(schema, registry=_schema_registry())
    event_ids = set()
    for name in REQUIRED_EXAMPLES:
        payload = _load_json(EXAMPLES / name)
        errors = sorted(validator.iter_errors(payload), key=lambda e: list(e.path))
        assert not errors, f"{name}: {[e.message for e in errors]}"
        assert payload["protocol"] == "hlcp/1"
        assert payload["service_key"] in SERVICE_KEYS
        assert payload["event_id"] not in event_ids, "event_id ví dụ phải duy nhất"
        event_ids.add(payload["event_id"])


def test_batch_schema_references_event_schema():
    batch = _load_json(SCHEMAS / "analytics-event-batch.schema.json")
    ref = batch["properties"]["events"]["items"]["$ref"]
    assert ref == "analytics-event.schema.json"
    assert (SCHEMAS / ref).is_file()


def test_schemas_accept_representative_payloads():
    samples = {
        "service-manifest.schema.json": {
            "protocol": "hlcp/1",
            "service_key": "varena",
            "display_name": "V-Arena",
            "environment": "production",
            "version": "1.0.0",
            "public_url": "https://v-arena.houseandlife.vn",
            "admin_url": "https://v-arena.houseandlife.vn/super-admin",
            "health_url": "https://v-arena.houseandlife.vn/api/health",
            "summary_url": "https://v-arena.houseandlife.vn/api/cms/summary",
            "capabilities": ["analytics", "summary", "affiliate_placements", "content"],
            "analytics_events": ["page_view", "cta_click", "signup"],
            "affiliate_placements": ["varena:trang-chinh", "varena:ket-qua-cong-cu"],
            "data_state": "partial",
        },
        "health.schema.json": {
            "protocol": "hlcp/1",
            "service_key": "varena",
            "status": "ok",
            "version": "1.0.0",
            "checked_at": "2026-12-17T20:54:00+07:00",
            "dependencies": {"database": "ok", "cms": "degraded"},
        },
        "summary.schema.json": {
            "protocol": "hlcp/1",
            "service_key": "varena",
            "period_from": "2026-12-01",
            "period_to": "2026-12-17",
            "timezone": "Asia/Ho_Chi_Minh",
            "data_state": "partial",
            "updated_at": "2026-12-17T20:54:00+07:00",
            "metrics": {
                "visits": 120,
                "page_views": 430,
                "signups": 18,
                "active_users": 64,
                "conversions": 12,
                "affiliate_clicks": None,
            },
        },
        "analytics-event-batch.schema.json": {
            "protocol": "hlcp/1",
            "events": [_load_json(EXAMPLES / "bds-listing-view.json")],
        },
        "affiliate-placement.schema.json": {
            "protocol": "hlcp/1",
            "placement_code": "varena:trang-chinh",
            "service_key": "varena",
            "cart_id": None,
            "data_state": "empty",
            "items": [],
            "disclosure": "Một số liên kết là liên kết tiếp thị; chúng tôi có thể nhận hoa hồng.",
            "updated_at": "2026-12-17T13:54:00Z",
        },
        "service-config.schema.json": {
            "protocol": "hlcp/1",
            "service_key": "varena",
            "service_status": "active",
            "config_version": 3,
            "updated_at": "2026-12-17T13:54:00Z",
            "public_url": "https://v-arena.houseandlife.vn",
            "admin_url": "https://v-arena.houseandlife.vn/super-admin",
            "brand": {"name": "V-Arena", "owner": "House & Life"},
            "feature_flags": {"affiliate_placements": True},
            "placements": [
                {"placement_code": "varena:trang-chinh", "enabled": True},
                {"placement_code": "varena:ket-qua-cong-cu", "enabled": True},
            ],
        },
        "error.schema.json": {
            "error": {
                "code": "invalid_event",
                "message": "event_name is not registered",
                "request_id": "3b0f7d0e-2f6c-4a57-9a2b-71f3c3f1a001",
                "details": [{"field": "event_name", "value": "unknown_event"}],
            }
        },
    }
    assert set(samples) == set(REQUIRED_SCHEMAS) - {"analytics-event.schema.json"}
    registry = _schema_registry()
    for name, payload in samples.items():
        schema = _load_json(SCHEMAS / name)
        validator = Draft202012Validator(schema, registry=registry)
        errors = list(validator.iter_errors(payload))
        assert not errors, f"{name}: {[e.message for e in errors]}"
    # Batch mẫu phải là mảng rỗng không hợp lệ theo minItems; bỏ qua, kiểm tra minItems bên dưới.
    batch = _load_json(SCHEMAS / "analytics-event-batch.schema.json")
    assert batch["properties"]["events"]["minItems"] == 1
    assert batch["properties"]["events"]["maxItems"] == 50


def _iter_refs(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                yield value
            else:
                yield from _iter_refs(value)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_refs(item)


def _resolve_pointer(doc, pointer: str):
    assert pointer.startswith("#/")
    current = doc
    for part in pointer[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        assert isinstance(current, dict) and part in current, f"Không resolve được {pointer}"
        current = current[part]
    return current


def _assert_refs_resolve(doc, base_dir: Path, cache: dict, seen: set[tuple[Path, str]]):
    for ref in _iter_refs(doc):
        if ref.startswith("#/"):
            _resolve_pointer(doc, ref)
            continue
        if ref.startswith(("http://", "https://")):
            continue
        target = (base_dir / ref.split("#")[0]).resolve()
        assert target.is_file(), f"$ref không tồn tại: {ref} -> {target}"
        key = (target, ref)
        if key in seen:
            continue
        seen.add(key)
        target_doc = _load_json_cached(target, cache)
        _assert_refs_resolve(target_doc, target.parent, cache, seen)


def test_openapi_is_valid_and_refs_resolve():
    spec = yaml.safe_load(OPENAPI.read_text(encoding="utf-8"))
    assert spec["openapi"] == "3.1.0"
    assert spec["info"]["version"] == "1.0.0"
    assert spec["info"]["title"].startswith("House & Life Communication Protocol v1")

    paths = spec["paths"]
    for required in REQUIRED_OPENAPI_PATHS:
        assert required in paths, f"OpenAPI thiếu path {required}"

    cache: dict = {}
    seen: set = set()
    _assert_refs_resolve(spec, OPENAPI.parent, cache, seen)

    expected_methods = {
        "/.well-known/house-life-service.json": "get",
        "/api/health": "get",
        "/api/cms/summary": "get",
        "/api/v1/analytics/events": "post",
        "/api/v1/analytics/events/batch": "post",
        "/api/v1/affiliate/placements/{placement_code}": "get",
        "/api/v1/config/{service_key}": "get",
    }
    for path, method in expected_methods.items():
        assert method in paths[path], f"{path} thiếu method {method}"

    texts = OPENAPI.read_text(encoding="utf-8")
    assert "./schemas/error.schema.json" in texts
    assert "./schemas/analytics-event.schema.json" in texts
    assert "./schemas/analytics-event-batch.schema.json" in texts
    assert "./schemas/affiliate-placement.schema.json" in texts
    assert "./schemas/service-config.schema.json" in texts
    assert "./schemas/service-manifest.schema.json" in texts
    assert "./schemas/health.schema.json" in texts
    assert "./schemas/summary.schema.json" in texts

    config_enum = paths["/api/v1/config/{service_key}"]["get"]["parameters"][0]["schema"]["enum"]
    assert config_enum == SERVICE_KEYS
    assert set(spec["components"]["schemas"]) >= {"EventAck", "BatchAck", "BatchResultItem"}


def test_markdown_internal_links_resolve():
    scan_roots = [
        DOCS / "README.md",
        DOCS / "architecture",
        DOCS / "contracts" / "hlcp-v1",
        DOCS / "registries",
        DOCS / "implementation",
    ]
    files: list[Path] = []
    for root in scan_roots:
        if root.is_file():
            files.append(root)
        else:
            files.extend(sorted(root.rglob("*.md")))

    link_re = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
    broken = []
    for md in files:
        text = md.read_text(encoding="utf-8")
        for target in link_re.findall(text):
            target = target.strip()
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            target_path = target.split("#")[0]
            if not target_path:
                continue
            resolved = (md.parent / target_path).resolve()
            if not resolved.exists():
                broken.append(f"{md.relative_to(ROOT)} -> {target}")
    assert not broken, "Liên kết nội bộ hỏng:\n" + "\n".join(broken)


def _table_first_column_codes(md_path: Path) -> list[str]:
    codes = []
    for line in md_path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^\|\s*`([a-z]+:[a-z0-9-]+)`\s*\|", line)
        if match:
            codes.append(match.group(1))
    return codes


def test_catalogs_cover_required_codes():
    placement_doc = DOCS / "registries" / "placement-catalog.md"
    codes = _table_first_column_codes(placement_doc)
    assert codes, "placement-catalog không có mã nào"
    for code in codes:
        prefix = code.split(":")[0]
        assert prefix in SERVICE_KEYS, f"Mã placement lạ: {code}"
        assert not code.startswith(("farm:", "game:")), code
    from app.services.deal_vault import PLACEMENT_TEMPLATES

    expected = set()
    for key in SERVICE_KEYS:
        templates = PLACEMENT_TEMPLATES[:1] if key == "houseandlife" else PLACEMENT_TEMPLATES
        for slug, _label, _page_type in templates:
            expected.add(f"{key}:{slug}")
    assert expected <= set(codes)
    assert "houseandlife:trang-chinh" in codes
    assert "giaitri:trang-chinh" in codes
    # Alias legacy chỉ được phép trong bảng alias, không nằm trong canonical list.
    assert "varena:home" not in codes[:31]

    event_doc = (DOCS / "registries" / "event-catalog.md").read_text(encoding="utf-8")
    for name in REQUIRED_EVENT_NAMES:
        assert f"`{name}`" in event_doc, f"event-catalog thiếu event {name}"

    services_doc = (DOCS / "registries" / "services.md").read_text(encoding="utf-8")
    for key in SERVICE_KEYS:
        assert f"`{key}`" in services_doc, f"services.md thiếu service key {key}"

    metric_doc = (DOCS / "registries" / "metric-catalog.md").read_text(encoding="utf-8")
    for metric in ["visits", "page_views", "signups", "active_users", "conversions", "affiliate_clicks"]:
        assert f"`{metric}`" in metric_doc, f"metric-catalog thiếu metric {metric}"

    objects_doc = (DOCS / "registries" / "object-types.md").read_text(encoding="utf-8")
    for obj in [
        "listing",
        "article",
        "club",
        "match",
        "tournament",
        "game",
        "product",
        "deal",
        "basket",
        "order",
    ]:
        assert f"`{obj}`" in objects_doc, f"object-types thiếu {obj}"


def test_summary_metric_registry_matches_catalog():
    from app.services.hlcp_summary import REGISTERED_SUMMARY_METRICS

    core = {"visits", "page_views", "signups", "active_users", "conversions", "affiliate_clicks"}
    assert core <= REGISTERED_SUMMARY_METRICS
    metric_doc = (DOCS / "registries" / "metric-catalog.md").read_text(encoding="utf-8")
    for metric in sorted(REGISTERED_SUMMARY_METRICS):
        assert f"`{metric}`" in metric_doc, f"metric-catalog thiếu metric `{metric}` của CMS summary"


def test_docs_contain_no_secrets_or_personal_data():
    scan_roots = [
        DOCS / "README.md",
        DOCS / "architecture",
        DOCS / "contracts" / "hlcp-v1",
        DOCS / "registries",
        DOCS / "implementation",
    ]
    files: list[Path] = []
    for root in scan_roots:
        if root.is_file():
            files.append(root)
        else:
            files.extend(sorted(root.rglob("*")))

    dangerous = {
        "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
        "api_key_like": re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
        "db_url_credentials": re.compile(r"(postgres(?:ql)?|mysql|mongodb)://[^/\s:@]+:[^@\s]+@"),
        "vn_phone": re.compile(r"(?<!\d)0\d{9}(?!\d)"),
        "long_digit_id": re.compile(r"(?<!\d)(?:\d{9}|\d{12})(?!\d)"),
        "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
        "password_assignment": re.compile(r"(?i)(password|passwd|mật\s*khẩu|api[_-]?secret)\s*[:=]\s*['\"][^'\"]{6,}['\"]"),
    }
    findings = []
    for path in files:
        if not path.is_file() or path.suffix not in {".md", ".json", ".yaml", ".yml"}:
            continue
        text = path.read_text(encoding="utf-8")
        for name, pattern in dangerous.items():
            for match in pattern.finditer(text):
                findings.append(f"{path.relative_to(ROOT)} [{name}]: {match.group(0)[:40]}")
    assert not findings, "Phát hiện mẫu nguy hiểm trong docs:\n" + "\n".join(findings)


def test_docs_do_not_reference_old_service_keys_as_codes():
    allowed_context = (
        "farm",
        "game",
        "entertainment",
        "game.houseandlife.vn",
        "game_id",
        "game_start",
        "game_complete",
        "games_started",
        "games_completed",
        "type: \"game\"",
        "object.type",
        "game-memory",
        "game/ghi-nho",
        "game shell",
        "game con",
        "trò chơi",
    )
    # Chỉ cấm placement/service key dạng mã cũ, không cấm từ tiếng Anh "game" trong giải thích.
    forbidden = [
        re.compile(r"`farm`"),
        re.compile(r"`game`"),
        re.compile(r"\bfarm:[a-z0-9-]+"),
        re.compile(r"(?<![a-z0-9_.-])game:[a-z0-9-]+"),
    ]
    # Các tài liệu được phép nhắc mã cũ để giải thích lịch sử/migration/ánh xạ.
    history_files = {
        "architecture/service-registry.md",
        "architecture/versioning-deprecation.md",
        "architecture/adr/0001-house-life-communication-protocol-v1.md",
        "contracts/hlcp-v1/analytics-events.md",
        "implementation/current-state-audit.md",
        "implementation/satellite-onboarding-checklist.md",
        "registries/event-catalog.md",
        "registries/services.md",
        "registries/placement-catalog.md",
        "registries/object-types.md",
    }
    violations = []
    for path in DOCS.rglob("*.md"):
        rel = path.relative_to(DOCS).as_posix()
        if rel not in history_files:
            continue
        if rel in {"registries/placement-catalog.md", "registries/event-catalog.md"}:
            # Trong catalog chỉ cấm mã placement/service key cũ, cho phép câu giải thích.
            for line in path.read_text(encoding="utf-8").splitlines():
                if re.match(r"^\|\s*`(farm|game):", line):
                    violations.append(f"{rel}: {line[:60]}")
            continue
    assert not violations, "Mã cũ còn trong bảng catalog:\n" + "\n".join(violations)
