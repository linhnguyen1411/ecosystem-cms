from datetime import datetime, timezone
from decimal import Decimal

from scripts import reconcile_legacy
from scripts.reconcile_legacy import (
    check_property_urls,
    collect_verdict,
    compare_keys,
    diff_fields,
    normalize_compare_value,
    parse_args,
    reconcile_records,
)


def test_normalize_compare_value_handles_decimal_datetime_and_json():
    assert normalize_compare_value(Decimal("5.8500")) == "5.85"
    assert normalize_compare_value(Decimal("100")) == "100"
    assert (
        normalize_compare_value(datetime(2026, 5, 1, 3, 0, tzinfo=timezone.utc))
        == "2026-05-01T03:00:00"
    )
    assert normalize_compare_value(
        {"b": [Decimal("1.20")], "a": {"nested": None}}
    ) == {"a": {"nested": None}, "b": ["1.2"]}


def test_diff_fields_only_compares_keys_present_in_expected():
    expected = {"id": "p1", "price": Decimal("5.85"), "areas": ["A", "B"]}
    actual = {"id": "p1", "price": Decimal("5.850"), "areas": ["A", "B"], "extra": 1}
    assert diff_fields(expected, actual, ["id", "price", "areas", "extra"]) == []
    actual["price"] = Decimal("6.0")
    actual["areas"] = ["B", "A"]
    assert diff_fields(expected, actual, ["id", "price", "areas"]) == ["price", "areas"]


def test_compare_keys_reports_missing_extra_and_sample_limit():
    result = compare_keys(["a", "b", "c", "d"], ["c", "d", "e"], sample_limit=1)
    assert result["source"] == 4
    assert result["target"] == 3
    assert result["missing_count"] == 2
    assert result["missing"] == ["a"]
    assert result["extra_count"] == 1
    assert result["extra"] == ["e"]


def test_reconcile_records_matches_and_reports_mismatches_without_values():
    expected = [
        {"id": "c1", "name": "A", "budget_max": Decimal("3.8"), "areas": ["X", "Y"]},
        {"id": "c2", "name": "B", "budget_max": Decimal("4.0"), "areas": []},
        {"id": "c3", "name": "C", "budget_max": None, "areas": []},
    ]
    actual = [
        {"id": "c1", "name": "A", "budget_max": Decimal("3.800"), "areas": ["X", "Y"]},
        {"id": "c2", "name": "B", "budget_max": Decimal("5.0"), "areas": []},
        {"id": "c4", "name": "D", "budget_max": None, "areas": []},
    ]
    result = reconcile_records(
        expected,
        actual,
        ["name", "budget_max", "areas"],
        sample_limit=5,
    )
    assert result["source"] == 3
    assert result["target"] == 3
    assert result["missing_count"] == 1
    assert result["missing"] == ["c3"]
    assert result["extra_count"] == 1
    assert result["extra"] == ["c4"]
    assert result["mismatch_count"] == 1
    assert result["field_mismatches"] == {"budget_max": 1}
    assert result["samples"] == [{"key": "c2", "fields": ["budget_max"]}]
    assert "5.0" not in str(result)
    assert "3.8" not in str(result)


def test_reconcile_records_supports_composite_keys():
    expected = [
        {"team_id": "t1", "user_id": "u1"},
        {"team_id": "t1", "user_id": "u2"},
    ]
    actual = [{"team_id": "t1", "user_id": "u1"}, {"team_id": "t2", "user_id": "u3"}]
    result = reconcile_records(
        expected,
        actual,
        key=("team_id", "user_id"),
    )
    assert result["missing"] == ["t1|u2"]
    assert result["extra"] == ["t2|u3"]
    assert result["mismatch_count"] == 0


def test_check_property_urls_detects_uncovered_slug_and_missing_redirects():
    plan = {
        "slugs": {"p1": "lo-a", "p2": "lo-b-2", "p3": "lo-c"},
        "redirects": [
            {"from_path": "/lo-b", "to_path": "/lo-b-2", "reason": "legacy-slug-conflict"},
        ],
        "duplicates": [{"id": "p2", "slug": "lo-b"}],
    }
    target_slugs = {"p1": "lo-a", "p2": "lo-b-2", "p3": "lo-c-moi"}
    target_redirects = {"/lo-c": "/lo-c-moi"}

    with_redirect = check_property_urls(plan, target_slugs, target_redirects)
    assert with_redirect["slug_mismatch_count"] == 1
    assert with_redirect["uncovered_slug_mismatch_count"] == 0
    assert with_redirect["slug_mismatches"][0]["covered_by_redirect"] is True
    assert with_redirect["missing_redirect_count"] == 1
    assert with_redirect["missing_redirects"][0]["from_path"] == "/lo-b"

    no_redirect = check_property_urls(plan, target_slugs, {"/lo-b": "/lo-b-2"})
    assert no_redirect["uncovered_slug_mismatch_count"] == 1
    assert no_redirect["missing_redirect_count"] == 0


def test_check_property_urls_flags_missing_target_slug():
    plan = {"slugs": {"p1": "lo-a"}, "redirects": [], "duplicates": []}
    result = check_property_urls(plan, {"p1": None}, {})
    assert result["slug_mismatch_count"] == 1
    assert result["uncovered_slug_mismatch_count"] == 1
    assert result["slug_mismatches"][0]["actual"] is None


def test_collect_verdict_blocks_missing_mismatch_and_urls_but_not_extra():
    tables = {
        "bds.properties": {
            "missing_count": 1,
            "mismatch_count": 2,
            "extra_count": 0,
        },
        "core.users": {
            "missing_count": 0,
            "mismatch_count": 0,
            "extra_count": 3,
        },
    }
    urls = {
        "slug_mismatch_count": 2,
        "uncovered_slug_mismatch_count": 1,
        "missing_redirect_count": 1,
    }
    verdict = collect_verdict(tables, urls)
    assert verdict["ok"] is False
    assert any("bds.properties: thiếu 1" in item for item in verdict["blockers"])
    assert any("bds.properties: 2 bản ghi lệch trường" in item for item in verdict["blockers"])
    assert any("urls: 1 slug lệch chưa có redirect 301" in item for item in verdict["blockers"])
    assert any("urls: thiếu 1 redirect 301" in item for item in verdict["blockers"])
    assert any("core.users: có thêm 3" in item for item in verdict["warnings"])
    assert any("1 slug lệch đã có redirect 301 che" in item for item in verdict["warnings"])

    clean = collect_verdict(
        {"bds.properties": {"missing_count": 0, "mismatch_count": 0, "extra_count": 0}},
        {"slug_mismatch_count": 0, "uncovered_slug_mismatch_count": 0, "missing_redirect_count": 0},
    )
    assert clean == {"ok": True, "blockers": [], "warnings": []}


def test_parse_args_defaults_and_overrides(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@h/db")
    monkeypatch.delenv("LEGACY_DATABASE_URL", raising=False)
    args = parse_args(["--sample-limit", "5", "--report", "out.json"])
    assert args.source_url == "postgresql://u:p@h/db"
    assert args.target_url == "postgresql://u:p@h/db"
    assert args.legacy_schema == "public"
    assert args.sample_limit == 5
    assert args.report == "out.json"

    monkeypatch.setenv("LEGACY_DATABASE_URL", "postgresql://legacy:p@old/db")
    overridden = parse_args(["--legacy-schema", "legacy"])
    assert overridden.source_url == "postgresql://legacy:p@old/db"
    assert overridden.legacy_schema == "legacy"


def test_main_redacts_database_url_on_error(monkeypatch, capsys):
    def boom(*args, **kwargs):
        raise RuntimeError("connect failed postgresql://user:secret@host/db")

    monkeypatch.setattr(reconcile_legacy, "run_reconcile", boom)
    code = reconcile_legacy.main(
        ["--source-url", "postgresql://user:secret@host/db", "--target-url", "postgresql://user:secret@host/db"]
    )
    assert code == 1
    output = capsys.readouterr().out
    assert "postgresql://***" in output
    assert "user:secret" not in output
