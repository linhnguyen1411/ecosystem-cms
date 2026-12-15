"""Đối chiếu chỉ đọc legacy schema public với schema mới core/bds.

Chạy:
    python -m scripts.reconcile_legacy --report reconcile-report.json

Quy tắc:
- CHỈ ĐỌC: mở kết nối ở chế độ read-only, không ghi/sửa/xoá bất kỳ bảng nào.
- Không in URL kết nối / mật khẩu / token / giá trị trường nhạy cảm; báo cáo chỉ nêu tên
  trường lệch và ID bản ghi.
- Trả mã thoát 0 khi không có blocker (đủ bản ghi, không lệch trường, URL/redirect cũ
  còn nguyên), ngược lại trả 1.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable, Sequence

import psycopg
from psycopg import sql as pgsql
from psycopg.rows import dict_row

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from scripts.import_legacy import (  # noqa: E402
    MAPPED_SOURCE_TABLES,
    build_property_slug_plan,
    deterministic_id,
    extract_property_images,
    fetch_rows,
    load_source_tables,
    map_article_row,
    map_customer_row,
    map_lead_event_row,
    map_lead_row,
    map_lead_tag_row,
    map_property_histories,
    map_property_row,
    map_user_row,
    normalize_database_url,
    now_naive,
    parse_bool,
    parse_dt,
    parse_json,
    property_image_rows,
    text_or_none,
    validate_target,
    write_report,
)

USERS_FIELDS = (
    "id",
    "email",
    "role",
    "status",
    "name",
    "phone",
    "company_id",
    "password_hash",
    "token_version",
    "must_change_password",
    "agent_tier",
    "show_public_profile",
    "public_slug",
)

PROPERTIES_FIELDS = (
    "id",
    "title",
    "property_type",
    "transaction_type",
    "area_name",
    "district",
    "ward",
    "street",
    "location",
    "project_name",
    "market_zone",
    "block",
    "lot",
    "area_m2",
    "dimensions",
    "direction",
    "road_width_m",
    "floors",
    "bedrooms",
    "bathrooms",
    "legal_status",
    "price",
    "price_unit",
    "price_per_m2",
    "status",
    "listing_source",
    "owner_user_id",
    "created_by_user_id",
    "assigned_sale_id",
    "company_id",
    "team_id",
    "description",
    "rich_description",
    "weak_points",
    "internal_notes",
    "selling_points",
    "contact_phone",
    "cover_image",
    "images_count",
    "view_count",
    "contact_count",
    "is_featured",
    "seo_title",
    "meta_description",
    "published_at",
    "approved_at",
    "approved_by",
    "expires_at",
    "last_updated_by",
    "legacy_id",
    "version",
    "assigned_member_ids",
    "metadata",
)

PROPERTY_IMAGE_FIELDS = ("id", "property_id", "url", "sort_order", "is_cover")
PRICE_HISTORY_FIELDS = ("property_id", "price", "changed_by", "note")
STATUS_HISTORY_FIELDS = ("property_id", "from_status", "to_status", "reason")

CUSTOMERS_FIELDS = (
    "id",
    "name",
    "phone",
    "phone_normalized",
    "email",
    "demand_type",
    "status",
    "source",
    "budget_min",
    "budget_max",
    "preferred_areas",
    "property_types",
    "notes",
    "ai_summary",
    "lead_score",
    "assigned_sale_id",
    "owner_user_id",
    "company_id",
    "team_id",
    "created_by_user_id",
    "assigned_member_ids",
    "legacy_id",
    "version",
)

LEADS_FIELDS = (
    "id",
    "name",
    "phone",
    "email",
    "city",
    "interest_type",
    "budget_range",
    "budget_min",
    "budget_max",
    "source",
    "channel",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "page_path",
    "property_id",
    "article_id",
    "utility_key",
    "affiliate_link_id",
    "magnet_slug",
    "short_link_slug",
    "investor_score",
    "status",
    "assigned_sale_id",
    "assigned_member_ids",
    "emails_sent",
    "note",
    "metadata",
    "call_count",
    "converted_customer_id",
    "legacy_id",
)

ARTICLE_FIELDS = (
    "id",
    "title",
    "slug",
    "status",
    "excerpt",
    "content",
    "content_markdown",
    "meta_title",
    "meta_description",
    "canonical_url",
    "cover_image",
    "category_id",
    "author_id",
    "author_name",
    "is_pillar",
    "is_indexable",
    "secondary_keywords",
    "primary_keyword",
    "cluster",
    "article_type",
    "legacy_id",
)

SHORT_LINK_FIELDS = (
    "id",
    "slug",
    "target_url",
    "title",
    "description",
    "entity_type",
    "entity_id",
    "campaign",
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "is_active",
)

MAIN_SOURCE_TABLES = (
    "companies",
    "users",
    "teams",
    "cms_records",
    "leads",
    "blog_posts",
    "short_links",
)


def _relative_to_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def normalize_compare_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, datetime):
        return _relative_to_utc(value).isoformat()
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, dict):
        return {
            str(key): normalize_compare_value(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (list, tuple)):
        return [normalize_compare_value(item) for item in value]
    return value


def diff_fields(expected: dict, actual: dict, fields: Sequence[str]) -> list[str]:
    differing: list[str] = []
    for field in fields:
        if field not in expected:
            continue
        if normalize_compare_value(expected.get(field)) != normalize_compare_value(actual.get(field)):
            differing.append(field)
    return differing


def _row_key(row: dict, key: str | Sequence[str] | Any) -> str:
    if callable(key):
        return str(key(row) or "")
    if isinstance(key, (tuple, list)):
        return "|".join(str(row.get(column) or "") for column in key)
    return str(row.get(key) or "")


def compare_keys(
    source_keys: Iterable[Any],
    target_keys: Iterable[Any],
    *,
    sample_limit: int = 20,
) -> dict[str, Any]:
    source_set = {str(item) for item in source_keys if item not in (None, "")}
    target_set = {str(item) for item in target_keys if item not in (None, "")}
    missing = sorted(source_set - target_set)
    extra = sorted(target_set - source_set)
    return {
        "source": len(source_set),
        "target": len(target_set),
        "missing_count": len(missing),
        "missing": missing[:sample_limit],
        "extra_count": len(extra),
        "extra": extra[:sample_limit],
    }


def reconcile_records(
    expected_rows: list[dict],
    actual_rows: list[dict],
    fields: Sequence[str] = (),
    *,
    key: str | Sequence[str] | Any = "id",
    sample_limit: int = 20,
) -> dict[str, Any]:
    expected_by_key: dict[str, dict] = {}
    for row in expected_rows:
        row_key = _row_key(row, key)
        if row_key:
            expected_by_key[row_key] = row
    actual_by_key: dict[str, dict] = {}
    for row in actual_rows:
        row_key = _row_key(row, key)
        if row_key:
            actual_by_key[row_key] = row

    result = compare_keys(expected_by_key.keys(), actual_by_key.keys(), sample_limit=sample_limit)
    mismatch_count = 0
    field_mismatches: dict[str, int] = {}
    samples: list[dict[str, Any]] = []
    if fields:
        for row_key in sorted(expected_by_key.keys() & actual_by_key.keys()):
            differing = diff_fields(expected_by_key[row_key], actual_by_key[row_key], fields)
            if not differing:
                continue
            mismatch_count += 1
            for field in differing:
                field_mismatches[field] = field_mismatches.get(field, 0) + 1
            if len(samples) < sample_limit:
                samples.append({"key": row_key, "fields": differing})
    result.update(
        {
            "mismatch_count": mismatch_count,
            "field_mismatches": dict(sorted(field_mismatches.items())),
            "samples": samples,
        }
    )
    return result


def check_property_urls(
    plan: dict[str, Any],
    target_slugs: dict[str, str | None],
    target_redirects: dict[str, str],
    *,
    sample_limit: int = 20,
) -> dict[str, Any]:
    mismatches: list[dict[str, Any]] = []
    uncovered = 0
    for prop_id, planned in plan["slugs"].items():
        if prop_id not in target_slugs:
            continue
        actual = target_slugs.get(prop_id)
        if actual == planned:
            continue
        entry: dict[str, Any] = {"id": prop_id, "planned": planned, "actual": actual}
        covered = bool(actual) and target_redirects.get(f"/{planned}") == f"/{actual}"
        entry["covered_by_redirect"] = covered
        if not covered:
            uncovered += 1
        mismatches.append(entry)

    missing_redirects = [
        item for item in plan["redirects"] if target_redirects.get(item["from_path"]) != item["to_path"]
    ]
    return {
        "source_properties": len(plan["slugs"]),
        "target_properties": len(target_slugs),
        "slug_mismatch_count": len(mismatches),
        "slug_mismatches": mismatches[:sample_limit],
        "uncovered_slug_mismatch_count": uncovered,
        "expected_redirect_count": len(plan["redirects"]),
        "missing_redirect_count": len(missing_redirects),
        "missing_redirects": missing_redirects[:sample_limit],
        "duplicates": plan.get("duplicates", []),
    }


def collect_verdict(
    tables: dict[str, dict[str, Any]],
    urls: dict[str, Any] | None = None,
) -> dict[str, Any]:
    blockers: list[str] = []
    warnings: list[str] = []
    for name, result in tables.items():
        if result.get("missing_count"):
            blockers.append(f"{name}: thiếu {result['missing_count']} bản ghi từ legacy")
        if result.get("mismatch_count"):
            blockers.append(f"{name}: {result['mismatch_count']} bản ghi lệch trường")
        if result.get("extra_count"):
            warnings.append(
                f"{name}: có thêm {result['extra_count']} bản ghi không đến từ legacy (kiểm tra thủ công)"
            )
    if urls:
        uncovered = int(urls.get("uncovered_slug_mismatch_count") or 0)
        covered = int(urls.get("slug_mismatch_count") or 0) - uncovered
        if covered > 0:
            warnings.append(f"urls: {covered} slug lệch đã có redirect 301 che")
        if uncovered:
            blockers.append(f"urls: {uncovered} slug lệch chưa có redirect 301")
        missing_redirects = int(urls.get("missing_redirect_count") or 0)
        if missing_redirects:
            blockers.append(f"urls: thiếu {missing_redirects} redirect 301 từ legacy")
    return {"ok": not blockers, "blockers": blockers, "warnings": warnings}


def _columns_with_key(fields: Sequence[str], *key_columns: str) -> list[str]:
    ordered: list[str] = []
    for column in (*key_columns, *fields):
        if column not in ordered:
            ordered.append(column)
    return ordered


def _price_history_key(row: dict) -> str:
    return "|".join(
        (
            str(row.get("property_id") or ""),
            str(normalize_compare_value(row.get("price"))),
            str(row.get("changed_by") or ""),
            str(row.get("note") or ""),
        )
    )


def _status_history_key(row: dict) -> str:
    return "|".join(
        (
            str(row.get("property_id") or ""),
            str(row.get("from_status") or ""),
            str(row.get("to_status") or ""),
            str(row.get("reason") or ""),
        )
    )


def run_reconcile(
    source_url: str,
    target_url: str,
    *,
    legacy_schema: str = "public",
    sample_limit: int = 20,
) -> dict:
    source_dsn = normalize_database_url(source_url)
    target_dsn = normalize_database_url(target_url)
    if not source_dsn or not target_dsn:
        raise RuntimeError("Thiếu URL kết nối nguồn hoặc đích (--source-url / --target-url / DATABASE_URL).")

    same_database = source_dsn == target_dsn
    source_conn = psycopg.connect(source_dsn, row_factory=dict_row)
    source_conn.read_only = True
    target_conn = source_conn if same_database else psycopg.connect(target_dsn, row_factory=dict_row)
    if not same_database:
        target_conn.read_only = True

    report: dict[str, Any] = {
        "mode": "read_only",
        "read_only": True,
        "ok": False,
        "blockers": [],
        "warnings": [],
        "legacy_schema": legacy_schema,
        "tables": {},
        "urls": {},
        "source_tables_present": [],
        "unmapped_legacy_tables": [],
        "cms_record_collections": {},
    }
    warnings: list[str] = report["warnings"]
    try:
        target_cur = target_conn.cursor()
        validate_target(target_cur)
        source_tables = load_source_tables(source_conn, legacy_schema)
        report["source_tables_present"] = sorted(source_tables)
        report["unmapped_legacy_tables"] = sorted(
            table for table in source_tables if table not in MAPPED_SOURCE_TABLES
        )
        for table in MAIN_SOURCE_TABLES:
            if table not in source_tables:
                warnings.append(f"Nguồn legacy không có bảng {legacy_schema}.{table}")

        def source_rows(
            table: str,
            *,
            where: str | None = None,
            params: tuple = (),
            order_by: str | None = None,
        ) -> list[dict]:
            if table not in source_tables:
                return []
            return fetch_rows(
                source_conn,
                legacy_schema,
                table,
                where=where,
                params=params,
                order_by=order_by,
            )

        def target_rows(
            schema: str,
            table: str,
            columns: Sequence[str] | None = None,
            *,
            where: str | None = None,
            params: tuple = (),
        ) -> list[dict]:
            if columns:
                cols_sql = pgsql.SQL(", ").join(pgsql.Identifier(column) for column in columns)
            else:
                cols_sql = pgsql.SQL("*")
            query = pgsql.SQL("SELECT {} FROM {}").format(cols_sql, pgsql.Identifier(schema, table))
            if where:
                if any(isinstance(param, (list, tuple, set)) and not param for param in params):
                    return []
                query = query + pgsql.SQL(" WHERE ") + pgsql.SQL(where)
            return list(target_cur.execute(query, params).fetchall())

        tables = report["tables"]

        if "cms_records" in source_tables:
            collection_rows = source_conn.execute(
                pgsql.SQL("SELECT collection, count(*) AS cnt FROM {} GROUP BY collection").format(
                    pgsql.Identifier(legacy_schema, "cms_records")
                )
            ).fetchall()
            report["cms_record_collections"] = {
                str(row["collection"]): int(row["cnt"]) for row in collection_rows
            }

        # companies
        companies_expected = [
            {"id": company_id}
            for row in source_rows("companies", order_by="created_at")
            if (company_id := str(row.get("id") or "").strip())
        ]
        tables["core.companies"] = reconcile_records(
            companies_expected,
            target_rows("core", "companies", ["id"]),
            sample_limit=sample_limit,
        )

        # users
        users_expected = []
        for row in source_rows("users", order_by="created_at"):
            mapped = map_user_row(row)
            if mapped["id"] and mapped["email"]:
                users_expected.append(mapped)
        tables["core.users"] = reconcile_records(
            users_expected,
            target_rows("core", "users", _columns_with_key(USERS_FIELDS, "id")),
            USERS_FIELDS,
            sample_limit=sample_limit,
        )

        # teams + members
        teams_expected = [
            {"id": team_id}
            for row in source_rows("teams", order_by="created_at")
            if (team_id := str(row.get("id") or "").strip())
            and str(row.get("lead_user_id") or row.get("leadUserId") or "").strip()
        ]
        tables["core.teams"] = reconcile_records(
            teams_expected,
            target_rows("core", "teams", ["id"]),
            sample_limit=sample_limit,
        )

        members_expected = [
            {
                "team_id": text_or_none(row.get("team_id")),
                "user_id": text_or_none(row.get("user_id")),
            }
            for row in source_rows("team_members")
            if text_or_none(row.get("team_id")) and text_or_none(row.get("user_id"))
        ]
        tables["core.team_members"] = reconcile_records(
            members_expected,
            target_rows("core", "team_members", ["team_id", "user_id"]),
            key=("team_id", "user_id"),
            sample_limit=sample_limit,
        )

        # rbac + entitlements
        role_permissions_expected = [
            {
                "role_key": text_or_none(row.get("role_key")),
                "permission_key": text_or_none(row.get("permission_key")),
            }
            for row in source_rows("role_permissions")
            if text_or_none(row.get("role_key")) and text_or_none(row.get("permission_key"))
        ]
        tables["core.role_permissions"] = reconcile_records(
            role_permissions_expected,
            target_rows("core", "role_permissions", ["role_key", "permission_key"]),
            key=("role_key", "permission_key"),
            sample_limit=sample_limit,
        )

        team_overrides_expected = [
            {
                "team_id": text_or_none(row.get("team_id")),
                "permission_key": text_or_none(row.get("permission_key")),
            }
            for row in source_rows("team_permission_overrides")
            if text_or_none(row.get("team_id")) and text_or_none(row.get("permission_key"))
        ]
        tables["core.team_permission_overrides"] = reconcile_records(
            team_overrides_expected,
            target_rows("core", "team_permission_overrides", ["team_id", "permission_key"]),
            key=("team_id", "permission_key"),
            sample_limit=sample_limit,
        )

        entitlements_expected = [
            {"id": entitlement_id}
            for row in source_rows("entitlements", order_by="starts_at")
            if (entitlement_id := text_or_none(row.get("id")))
            and text_or_none(row.get("subject_type"))
            and text_or_none(row.get("subject_id"))
        ]
        tables["core.entitlements"] = reconcile_records(
            entitlements_expected,
            target_rows("core", "entitlements", ["id"]),
            sample_limit=sample_limit,
        )

        # settings
        settings_expected = [
            {"key": key}
            for row in source_rows("settings")
            if (key := text_or_none(row.get("key")))
        ]
        tables["core.settings"] = reconcile_records(
            settings_expected,
            target_rows("core", "settings", ["key"]),
            key="key",
            sample_limit=sample_limit,
        )

        # properties
        prop_source_rows = source_rows(
            "cms_records",
            where="collection = %s",
            params=("properties",),
            order_by="created_at, id",
        )
        source_prop_ids = {
            str(row.get("id") or (parse_json(row.get("data"), {}) or {}).get("id") or "").strip()
            for row in prop_source_rows
        }
        source_prop_ids.discard("")
        target_prop_keys = target_rows("bds", "properties", ["id", "slug"])
        target_slugs = {
            str(row["id"]): (str(row.get("slug")) if row.get("slug") is not None else None)
            for row in target_prop_keys
        }
        taken_slugs = {
            str(row.get("slug") or "").strip().lower()
            for row in target_prop_keys
            if str(row["id"]) not in source_prop_ids and row.get("slug")
        }
        plan = build_property_slug_plan(prop_source_rows, taken_slugs)

        props_expected: list[dict] = []
        images_expected: list[dict] = []
        prices_expected: list[dict] = []
        statuses_expected: list[dict] = []
        for row in prop_source_rows:
            data = parse_json(row.get("data"), {}) or {}
            if not isinstance(data, dict):
                data = {}
            prop_id = str(row.get("id") or data.get("id") or "").strip()
            if not prop_id:
                continue
            slug = plan["slugs"].get(prop_id)
            if not slug:
                continue
            prop = map_property_row(row, slug)
            props_expected.append(prop)
            _, urls = extract_property_images(data)
            images_expected.extend(property_image_rows(prop, urls))
            prices, statuses = map_property_histories(row, prop)
            prices_expected.extend(prices)
            statuses_expected.extend(statuses)

        tables["bds.properties"] = reconcile_records(
            props_expected,
            target_rows("bds", "properties", _columns_with_key(PROPERTIES_FIELDS, "id")),
            PROPERTIES_FIELDS,
            sample_limit=sample_limit,
        )
        parent_prop_ids = sorted({str(row["id"]) for row in props_expected})
        tables["bds.property_images"] = reconcile_records(
            images_expected,
            target_rows(
                "bds",
                "property_images",
                _columns_with_key(PROPERTY_IMAGE_FIELDS, "id"),
                where="property_id = ANY(%s)",
                params=(parent_prop_ids,),
            ),
            PROPERTY_IMAGE_FIELDS,
            sample_limit=sample_limit,
        )
        tables["bds.property_price_history"] = reconcile_records(
            prices_expected,
            target_rows(
                "bds",
                "property_price_history",
                _columns_with_key(PRICE_HISTORY_FIELDS, "property_id"),
                where="property_id = ANY(%s)",
                params=(parent_prop_ids,),
            ),
            PRICE_HISTORY_FIELDS,
            key=_price_history_key,
            sample_limit=sample_limit,
        )
        tables["bds.property_status_history"] = reconcile_records(
            statuses_expected,
            target_rows(
                "bds",
                "property_status_history",
                _columns_with_key(STATUS_HISTORY_FIELDS, "property_id"),
                where="property_id = ANY(%s)",
                params=(parent_prop_ids,),
            ),
            STATUS_HISTORY_FIELDS,
            key=_status_history_key,
            sample_limit=sample_limit,
        )

        target_redirects = {
            str(row.get("from_path")): str(row.get("to_path") or "")
            for row in target_rows("bds", "redirects", ["from_path", "to_path"])
            if row.get("from_path")
        }
        report["urls"] = check_property_urls(plan, target_slugs, target_redirects, sample_limit=sample_limit)

        # customers
        customers_expected = []
        for row in source_rows(
            "cms_records",
            where="collection = %s",
            params=("customers",),
            order_by="created_at, id",
        ):
            mapped = map_customer_row(row)
            if mapped["id"]:
                customers_expected.append(mapped)
        tables["bds.crm_customers"] = reconcile_records(
            customers_expected,
            target_rows("bds", "crm_customers", _columns_with_key(CUSTOMERS_FIELDS, "id")),
            CUSTOMERS_FIELDS,
            sample_limit=sample_limit,
        )

        # leads + events + tags
        leads_expected = []
        for row in source_rows("leads", order_by="created_at"):
            mapped = map_lead_row(row)
            if mapped["id"]:
                leads_expected.append(mapped)
        tables["bds.leads"] = reconcile_records(
            leads_expected,
            target_rows("bds", "leads", _columns_with_key(LEADS_FIELDS, "id")),
            LEADS_FIELDS,
            sample_limit=sample_limit,
        )
        lead_ids = {str(row["id"]) for row in leads_expected}
        events_expected = []
        for row in source_rows("lead_events", order_by="created_at"):
            mapped_event, _ = map_lead_event_row(row, lead_ids)
            if mapped_event:
                events_expected.append(mapped_event)
        tables["bds.lead_events"] = reconcile_records(
            events_expected,
            target_rows(
                "bds",
                "lead_events",
                ["id", "lead_id", "event_type"],
                where="id = ANY(%s)",
                params=([str(row["id"]) for row in events_expected],),
            ),
            ("lead_id", "event_type"),
            sample_limit=sample_limit,
        )
        tags_expected = []
        for row in source_rows("lead_tags", order_by="created_at"):
            mapped_tag = map_lead_tag_row(row)
            if mapped_tag and mapped_tag["lead_id"] in lead_ids:
                tags_expected.append(mapped_tag)
        tables["bds.lead_tags"] = reconcile_records(
            tags_expected,
            target_rows(
                "bds",
                "lead_tags",
                ["id", "lead_id", "tag"],
                where="id = ANY(%s)",
                params=([str(row["id"]) for row in tags_expected],),
            ),
            ("lead_id", "tag"),
            sample_limit=sample_limit,
        )

        # viewings
        viewings_expected = []
        for row in source_rows("viewing_appointments"):
            viewing_id = str(row.get("id") or "").strip()
            if viewing_id and parse_dt(row.get("appointment_time")):
                viewings_expected.append({"id": viewing_id})
        tables["bds.viewings"] = reconcile_records(
            viewings_expected,
            target_rows("bds", "viewings", ["id"]),
            sample_limit=sample_limit,
        )

        # blog / articles
        author_names: dict[str, str] = {}
        for row in source_rows("authors"):
            if row.get("id"):
                author_names[str(row["id"])] = str(row.get("name") or "")

        categories_expected = [
            {"id": text_or_none(row.get("id"))}
            for row in source_rows("categories", order_by="sort_order")
            if text_or_none(row.get("id"))
            and text_or_none(row.get("name"))
            and text_or_none(row.get("slug"))
        ]
        tables["bds.article_categories"] = reconcile_records(
            categories_expected,
            target_rows("bds", "article_categories", ["id"]),
            sample_limit=sample_limit,
        )

        article_tags_expected = [
            {"id": text_or_none(row.get("id"))}
            for row in source_rows("tags")
            if text_or_none(row.get("id"))
            and text_or_none(row.get("name"))
            and text_or_none(row.get("slug"))
        ]
        tables["bds.article_tags"] = reconcile_records(
            article_tags_expected,
            target_rows("bds", "article_tags", ["id"]),
            sample_limit=sample_limit,
        )

        articles_expected = []
        for row in source_rows("blog_posts", order_by="created_at"):
            author_id = text_or_none(row.get("author_id"))
            article = map_article_row(row, author_names.get(author_id) if author_id else None)
            if not article:
                continue
            if article["author_name"] is None and author_id:
                article["author_name"] = author_id
            articles_expected.append(article)
        tables["bds.articles"] = reconcile_records(
            articles_expected,
            target_rows("bds", "articles", _columns_with_key(ARTICLE_FIELDS, "id")),
            ARTICLE_FIELDS,
            sample_limit=sample_limit,
        )
        article_ids = {str(row["id"]) for row in articles_expected}
        sorted_article_ids = sorted(article_ids)

        blog_post_tags_expected = [
            {
                "article_id": text_or_none(row.get("post_id")),
                "tag_id": text_or_none(row.get("tag_id")),
            }
            for row in source_rows("blog_post_tags")
            if text_or_none(row.get("post_id")) in article_ids and text_or_none(row.get("tag_id"))
        ]
        tables["bds.article_tag_links"] = reconcile_records(
            blog_post_tags_expected,
            target_rows(
                "bds",
                "article_tag_links",
                ["article_id", "tag_id"],
                where="article_id = ANY(%s)",
                params=(sorted_article_ids,),
            ),
            key=("article_id", "tag_id"),
            sample_limit=sample_limit,
        )

        def article_children_expected(
            source_table: str,
            mapper,
        ) -> list[dict]:
            children: list[dict] = []
            for row in source_rows(source_table):
                parent_id = text_or_none(row.get("post_id") or row.get("article_id"))
                if not parent_id or parent_id not in article_ids:
                    continue
                child = mapper(row, parent_id)
                if child:
                    children.append(child)
            return children

        faqs_expected = article_children_expected(
            "blog_post_faqs",
            lambda row, parent_id: {
                "id": text_or_none(row.get("id"))
                or deterministic_id("afaq", parent_id, row.get("sort_order"), row.get("question"))
            }
            if row.get("question") is not None
            else None,
        )
        links_expected = article_children_expected(
            "blog_post_internal_links",
            lambda row, parent_id: {
                "id": text_or_none(row.get("id"))
                or deterministic_id("alink", parent_id, row.get("href"), row.get("sort_order"))
            }
            if row.get("href") is not None
            else None,
        )
        revisions_expected = article_children_expected(
            "blog_post_revisions",
            lambda row, parent_id: {
                "id": text_or_none(row.get("id"))
                or deterministic_id("arev", parent_id, row.get("created_at"))
            },
        )
        audits_expected = article_children_expected(
            "blog_post_seo_audits",
            lambda row, parent_id: {
                "id": text_or_none(row.get("id"))
                or deterministic_id("aseo", parent_id, row.get("created_at"))
            },
        )
        for target_table, expected_children in (
            ("article_faqs", faqs_expected),
            ("article_internal_links", links_expected),
            ("article_revisions", revisions_expected),
            ("article_seo_audits", audits_expected),
        ):
            tables[f"bds.{target_table}"] = reconcile_records(
                expected_children,
                target_rows(
                    "bds",
                    target_table,
                    ["id"],
                    where="article_id = ANY(%s)",
                    params=(sorted_article_ids,),
                ),
                sample_limit=sample_limit,
            )

        # shortlinks
        links_rows_expected = []
        short_link_ids: set[str] = set()
        for row in source_rows("short_links", order_by="created_at"):
            link_id = text_or_none(row.get("id"))
            slug = text_or_none(row.get("slug"))
            target_url_value = text_or_none(row.get("target_url"))
            if not link_id or not slug or not target_url_value:
                continue
            short_link_ids.add(link_id)
            links_rows_expected.append(
                {
                    "id": link_id,
                    "slug": slug,
                    "target_url": target_url_value,
                    "title": row.get("title"),
                    "description": row.get("description"),
                    "entity_type": text_or_none(row.get("entity_type")),
                    "entity_id": text_or_none(row.get("entity_id")),
                    "campaign": text_or_none(row.get("campaign")),
                    "utm_source": text_or_none(row.get("utm_source")),
                    "utm_medium": text_or_none(row.get("utm_medium")),
                    "utm_campaign": text_or_none(row.get("utm_campaign")),
                    "is_active": parse_bool(row.get("is_active"), True),
                }
            )
        tables["core.short_links"] = reconcile_records(
            links_rows_expected,
            target_rows("core", "short_links", _columns_with_key(SHORT_LINK_FIELDS, "id")),
            SHORT_LINK_FIELDS,
            sample_limit=sample_limit,
        )
        clicks_expected = [
            {"id": click_id}
            for row in source_rows("short_link_clicks", order_by="clicked_at")
            if (click_id := text_or_none(row.get("id")))
            and text_or_none(row.get("short_link_id")) in short_link_ids
        ]
        tables["core.short_link_clicks"] = reconcile_records(
            clicks_expected,
            target_rows(
                "core",
                "short_link_clicks",
                ["id"],
                where="id = ANY(%s)",
                params=([str(row["id"]) for row in clicks_expected],),
            ),
            sample_limit=sample_limit,
        )

        verdict = collect_verdict(tables, report["urls"])
        blockers = verdict["blockers"]
        warnings.extend(verdict["warnings"])
        if not source_tables:
            blockers.insert(0, f"Không tìm thấy bảng nào trong schema nguồn {legacy_schema}")
        report["ok"] = not blockers
        report["blockers"] = blockers
        report["generated_at"] = now_naive().isoformat()
        return report
    finally:
        try:
            target_conn.rollback()
        except Exception:
            pass
        if not same_database:
            try:
                source_conn.rollback()
            except Exception:
                pass
            try:
                source_conn.close()
            except Exception:
                pass
        try:
            target_conn.close()
        except Exception:
            pass


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Đối chiếu chỉ đọc dữ liệu legacy public.* với schema mới core/bds."
    )
    default_target = os.environ.get("DATABASE_URL") or ""
    default_source = os.environ.get("LEGACY_DATABASE_URL") or default_target
    parser.add_argument("--source-url", default=default_source, help="URL PostgreSQL chứa dữ liệu legacy")
    parser.add_argument("--target-url", default=default_target, help="URL PostgreSQL đích (schema mới)")
    parser.add_argument("--legacy-schema", default="public", help="Schema legacy (mặc định public)")
    parser.add_argument("--sample-limit", type=int, default=20, help="Số mẫu ID/đường dẫn tối đa mỗi mục")
    parser.add_argument("--report", default="", help="Ghi báo cáo JSON ra file")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    target_url = args.target_url
    source_url = args.source_url
    if not target_url or not source_url:
        try:
            from app.config import get_settings

            settings = get_settings()
            target_url = target_url or settings.database_url
            source_url = source_url or target_url
        except Exception:
            pass
    try:
        report = run_reconcile(
            source_url,
            target_url,
            legacy_schema=args.legacy_schema,
            sample_limit=max(1, int(args.sample_limit or 20)),
        )
        write_report(args.report or None, report)
    except Exception as exc:  # noqa: BLE001
        message = re.sub(r"postgresql://\S+", "postgresql://***", str(exc))
        print(json.dumps({"status": "error", "message": message}, ensure_ascii=False))
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
