"""API CMS dịch vụ: cấu hình dịch vụ, dashboard tổng + từng dịch vụ, báo cáo, sức khỏe, kế hoạch nội dung."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import SiteProduct, utcnow
from ..responses import raise_error, success
from ..services.audit import write_audit
from ..services.common import new_id, saigon_now_iso
from ..services.content_plan import (
    get_content_plan,
    plan_summary,
    save_content_plan,
    update_content_plan_item,
)
from ..services.hlcp_registry import (
    latest_hlcp_health,
    manifest_status,
    probe_service_health,
    refresh_manifest,
)
from ..services.satellite_content import validated_articles
from ..services.service_cms import (
    build_dashboard,
    build_overview,
    build_reports,
    cms_health,
    service_health as check_service_health,
)
from ..services.services_registry import (
    ALLOWED_KINDS,
    ALLOWED_STATUSES,
    DEFAULT_SERVICE_MAP,
    SERVICE_KEYS,
    get_service,
    known_service_keys,
    list_services,
    normalize_domain,
    normalize_service_config,
    serialize_product_as_service,
)

router = APIRouter()


class ServiceConfigUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=200)
    domain: str | None = Field(default=None, max_length=255)
    kind: str | None = Field(default=None, max_length=32)
    status: str | None = Field(default=None, max_length=32)
    hotline: str | None = Field(default=None, max_length=40)
    admin_url: str | None = Field(default=None, max_length=500)
    admin_enabled: StrictBool | None = None
    public_url: str | None = Field(default=None, max_length=500)
    path: str | None = Field(default=None, max_length=200)
    features: dict | None = None
    notes: str | None = Field(default=None, max_length=500)
    brand: str | None = Field(default=None, max_length=120)

    @field_validator("kind")
    @classmethod
    def validate_kind(cls, value):
        if value is not None and value not in ALLOWED_KINDS:
            raise ValueError("Loại dịch vụ không hợp lệ.")
        return value

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        if value is not None and value not in ALLOWED_STATUSES:
            raise ValueError("Trạng thái dịch vụ không hợp lệ.")
        return value


def _config_version(config) -> int:
    try:
        return max(1, int((config or {}).get("config_version") or 1))
    except (TypeError, ValueError, AttributeError):
        return 1


def _require_admin(ctx: AuthContext) -> None:
    ctx.require_scope("settings.system")


@router.get("/api/service-cms/services")
def service_list(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    return success(list_services(db))


@router.put("/api/service-cms/services/{key}")
def service_update(
    key: str,
    payload: ServiceConfigUpdate = Body(...),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    normalized = str(key or "").strip().lower()
    if normalized not in known_service_keys(db):
        raise_error(404, "Không tìm thấy dịch vụ.")
    defaults = DEFAULT_SERVICE_MAP.get(normalized, {})
    row = db.query(SiteProduct).filter(SiteProduct.key == normalized).first()
    updates = payload.model_dump(exclude_unset=True)
    if "domain" in updates and updates["domain"] is not None:
        updates["domain"] = normalize_domain(updates["domain"])
    config_fields = {
        field: updates[field]
        for field in ("admin_url", "admin_enabled", "public_url", "hotline", "path", "features", "notes", "brand")
        if field in updates
    }
    now = utcnow()
    if row is None:
        base_config = dict((defaults.get("config") or {}))
        merged_config = normalize_service_config(base_config, config_fields)
        merged_config["config_version"] = 1
        row = SiteProduct(
            id=new_id("sp"),
            key=normalized,
            name=updates.get("name") or defaults.get("name") or normalized,
            domain=updates.get("domain") or "",
            kind=updates.get("kind") or defaults.get("kind") or "satellite",
            status=updates.get("status") or defaults.get("status") or "planned",
            config=merged_config,
            created_at=now,
            updated_at=now,
        )
        db.add(row)
        write_audit(
            db,
            ctx.user.id,
            "create",
            "site_product",
            row.id,
            after={
                "key": row.key,
                "name": row.name,
                "domain": row.domain,
                "status": row.status,
                "admin_url": merged_config.get("admin_url") or "",
                "admin_enabled": bool(merged_config.get("admin_enabled")),
                "public_url": merged_config.get("public_url") or "",
            },
        )
    else:
        before = {
            "name": row.name,
            "domain": row.domain,
            "kind": row.kind,
            "status": row.status,
            "admin_url": (row.config or {}).get("admin_url") if isinstance(row.config, dict) else "",
            "admin_enabled": bool((row.config or {}).get("admin_enabled")) if isinstance(row.config, dict) else False,
            "public_url": (row.config or {}).get("public_url") if isinstance(row.config, dict) else "",
            "hotline": (row.config or {}).get("hotline") if isinstance(row.config, dict) else "",
            "config": row.config,
        }
        for field in ("name", "domain", "kind", "status"):
            if field in updates and updates[field] is not None:
                setattr(row, field, updates[field])
        existing_config = row.config if isinstance(row.config, dict) else {}
        next_version = _config_version(existing_config) + 1
        row.config = normalize_service_config(existing_config, config_fields)
        row.config["config_version"] = next_version
        row.updated_at = now
        write_audit(
            db,
            ctx.user.id,
            "update",
            "site_product",
            row.id,
            before=before,
            after={
                "name": row.name,
                "domain": row.domain,
                "kind": row.kind,
                "status": row.status,
                "admin_url": row.config.get("admin_url") or "",
                "admin_enabled": bool(row.config.get("admin_enabled")),
                "public_url": row.config.get("public_url") or "",
                "hotline": row.config.get("hotline") or "",
                "config": row.config,
            },
        )
    db.commit()
    db.refresh(row)
    return success(serialize_product_as_service(row))


@router.get("/api/service-cms/overview")
def service_overview(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    days: str | None = None,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    probe: bool = False,
):
    _require_admin(ctx)
    data = build_overview(db, days_raw=days, from_raw=from_, to_raw=to, probe=probe)
    return success(data)


@router.get("/api/service-cms/services/{key}/dashboard")
def service_dashboard(
    key: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    days: str | None = None,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    probe: bool = False,
):
    _require_admin(ctx)
    service = get_service(db, key)
    if service is None:
        raise_error(404, "Không tìm thấy dịch vụ.")
    data = build_dashboard(
        db,
        service,
        days_raw=days,
        from_raw=from_,
        to_raw=to,
        probe=probe,
    )
    return success(data)


@router.get("/api/service-cms/reports")
def service_reports(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    days: str | None = None,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    service_key: str = "all",
    group_by: str = "service",
    channel: str | None = None,
):
    _require_admin(ctx)
    data = build_reports(
        db,
        days_raw=days,
        from_raw=from_,
        to_raw=to,
        service_key=service_key,
        group_by=group_by,
        channel=channel,
    )
    return success(data)


@router.get("/api/service-cms/health")
def service_health_overview(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    probe: bool = False,
):
    _require_admin(ctx)
    services = [item for item in list_services(db) if item["key"] in SERVICE_KEYS]
    payloads = []
    for service in services:
        key = service["key"]
        if probe:
            refresh_manifest(db, key)
            probe_service_health(db, key)
        item = check_service_health(db, service, probe=probe)
        item["hlcp"] = {
            "manifest": manifest_status(db, key),
            "health": latest_hlcp_health(db, key),
        }
        payloads.append(item)
    return success(
        {
            "generated_at": saigon_now_iso(),
            "cms": cms_health(db),
            "services": payloads,
        }
    )


@router.get("/api/service-cms/services/{key}/health")
def service_health_one(
    key: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    probe: bool = False,
):
    _require_admin(ctx)
    service = get_service(db, key)
    if service is None:
        raise_error(404, "Không tìm thấy dịch vụ.")
    normalized_key = service["key"]
    if probe:
        refresh_manifest(db, normalized_key)
        probe_service_health(db, normalized_key)
    result = check_service_health(db, service, probe=probe)
    result["hlcp"] = {
        "manifest": manifest_status(db, normalized_key),
        "health": latest_hlcp_health(db, normalized_key),
    }
    return success(result)


@router.get("/api/service-cms/satellite/articles")
def satellite_articles_report(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    result = validated_articles()
    service_map = {item["key"]: item for item in list_services(db)}
    articles_payload = []
    for a in result["articles"]:
        service = service_map.get(a.get("service_key") or "") or {}
        domain = str(service.get("domain") or "").strip().lower()
        canonical_path = a.get("canonical_path") or ""
        canonical_url = f"https://{domain}{canonical_path}" if domain and canonical_path.startswith("/") else canonical_path
        articles_payload.append(
            {
                "service_key": a.get("service_key"),
                "slug": a.get("slug"),
                "title": a.get("title"),
                "meta_title": a.get("meta_title"),
                "meta_description": a.get("meta_description"),
                "excerpt": a.get("excerpt") or "",
                "body_html": a.get("body_html") or "",
                "canonical_path": canonical_path,
                "canonical_url": canonical_url,
                "domain_configured": bool(domain),
                "public_url": service.get("public_url") or "",
                "author": a.get("author"),
                "published_at": a.get("published_at"),
                "updated_at": a.get("updated_at"),
                "approval_status": a.get("approval_status") or "pending",
                "approval_note": a.get("approval_note") or "",
                "robots": a.get("robots"),
                "sitemap": a.get("sitemap"),
                "public_visible": str(a.get("approval_status") or "pending") == "approved",
                "internal_links": a.get("internal_links") or [],
                "bds_links": a.get("bds_links") or [],
                "affiliate_links": a.get("affiliate_links") or [],
                "sources": a.get("sources") or [],
            }
        )
    return success(
        {
            "report": result["report"],
            "errors": result["errors"],
            "total": len(result["report"]),
            "valid": sum(1 for item in result["report"] if item["valid"]),
            "articles": articles_payload,
        }
    )


@router.get("/api/service-cms/content-plan")
def content_plan_get(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    start_date: str | None = None,
):
    _require_admin(ctx)
    plan = get_content_plan(db, start_date=start_date)
    return success({**plan, "summary": plan_summary(plan)})


@router.put("/api/service-cms/content-plan")
def content_plan_put(
    payload: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    before = get_content_plan(db)
    plan = save_content_plan(db, payload)
    write_audit(
        db,
        ctx.user.id,
        "update",
        "content_plan",
        "service_content_plan",
        before={"start_date": before.get("start_date"), "total": len(before.get("items", []))},
        after={"start_date": plan.get("start_date"), "total": len(plan.get("items", []))},
    )
    db.commit()
    return success({**plan, "summary": plan_summary(plan)})


@router.patch("/api/service-cms/content-plan/items/{item_id}")
def content_plan_item_patch(
    item_id: str,
    payload: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_admin(ctx)
    allowed = {
        "title",
        "content_type",
        "channel",
        "distribution_source",
        "target_bds_url",
        "status",
        "approval_status",
        "approval_note",
        "metrics",
        "metrics_source",
        "decision",
        "decision_note",
        "day",
    }
    updates = {key: value for key, value in (payload or {}).items() if key in allowed}
    plan = update_content_plan_item(db, item_id, updates)
    write_audit(
        db,
        ctx.user.id,
        "update",
        "content_plan",
        item_id,
        before=None,
        after={"status": updates.get("status"), "approval_status": updates.get("approval_status"), "decision": updates.get("decision")},
    )
    db.commit()
    return success({**plan, "summary": plan_summary(plan)})
