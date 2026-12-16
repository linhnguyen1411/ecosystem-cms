from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import raise_error, success
from ..services.analytics import build_event_fields, record_event
from ..services.audit import write_audit
from ..services.common import iso_or_none
from ..services.settings import get_app_settings
from ..services.utilities import (
    OCCULT_TOOL_KEYS,
    TOOL_SLUGS,
    calculate_utility,
    compare_properties,
    get_utility_row,
    list_utility_rows,
    resolve_tool_key,
    serialize_utility,
    update_utility_tool,
)

router = APIRouter()


@router.get("/api/public/utilities")
def public_utilities(db: Session = Depends(get_db)):
    rows = list_utility_rows(db)
    return success([serialize_utility(row) for row in rows])


@router.get("/api/public/utilities/{tool_key}")
def public_utility_detail(tool_key: str, db: Session = Depends(get_db)):
    row = get_utility_row(db, tool_key)
    if not row or row.status != "active":
        raise_error(404, "Không tìm thấy tiện ích.")
    settings = get_app_settings(db)
    data = serialize_utility(row)
    data["hotline"] = settings.get("hotline")
    return success(data)


@router.post("/api/public/utilities/{tool_key}/calculate")
def calculate_utility_route(
    tool_key: str,
    request: Request,
    body: dict = Body(default={}),
    db: Session = Depends(get_db),
):
    inputs = body.get("inputs") if isinstance(body.get("inputs"), dict) else body
    canonical_key = resolve_tool_key(tool_key)
    result = calculate_utility(db, tool_key, inputs)
    settings = get_app_settings(db)
    result["hotline"] = settings.get("hotline")
    metadata_inputs = result.get("inputs")
    if canonical_key in OCCULT_TOOL_KEYS:
        metadata_inputs = {"redacted": True}
    body_site_key = str(body.get("site_key") or "bds").strip()[:32] or "bds"
    extra_meta = {
        key: body.get(key)
        for key in ("source", "channel", "campaign", "landing_page")
        if body.get(key) not in (None, "")
    }
    fields = build_event_fields(
        {
            "event_type": "utility_use",
            "site_key": body_site_key,
            "tool_key": canonical_key,
            "utility_key": canonical_key,
            "page_path": str(body.get("page_path") or f"/tien-ich/{TOOL_SLUGS.get(canonical_key, canonical_key)}"),
            "session_id": body.get("session_id"),
            "visitor_id": body.get("visitor_id"),
            "metadata": {
                **extra_meta,
                "tool_key": canonical_key,
                "formula_version": result.get("formula_version"),
                "inputs": metadata_inputs,
            },
        },
        user_agent=request.headers.get("user-agent"),
        referrer_header=request.headers.get("referer"),
        client_ip=request.client.host if request.client else None,
        query_params=request.query_params,
        host=request.headers.get("host"),
    )
    fields["entity_type"] = "utility"
    fields["entity_id"] = canonical_key
    record_event(db, fields.pop("event_type"), **fields)
    db.commit()
    return success(result)


@router.post("/api/public/utilities/compare-properties")
def compare_properties_route(body: dict = Body(default={}), db: Session = Depends(get_db)):
    ids = body.get("property_ids") or body.get("propertyIds")
    if not isinstance(ids, list):
        ids = []
        for key in ("property_a_id", "property_b_id", "propertyAId", "propertyBId"):
            value = body.get(key)
            if value:
                ids.append(str(value))
    if len(ids) < 2:
        raise_error(400, "Vui lòng chọn ít nhất 2 bất động sản để so sánh.")
    return success(compare_properties(db, ids))


@router.get("/api/utilities")
def admin_utilities(ctx: AuthContext = Depends(get_current_auth), db: Session = Depends(get_db)):
    ctx.require_scope("settings.system")
    rows = list_utility_rows(db, include_inactive=True)
    return success([serialize_utility(row) for row in rows])


@router.put("/api/utilities/{tool_key}")
def update_utility_route(
    tool_key: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    canonical_key = resolve_tool_key(tool_key)
    before_row = get_utility_row(db, canonical_key)
    if not before_row:
        raise_error(404, "Không tìm thấy tiện ích.")
    before = {
        "formula_version": before_row.formula_version,
        "status": before_row.status,
        "updated_at": iso_or_none(before_row.updated_at),
    }
    row = update_utility_tool(db, canonical_key, body)
    write_audit(
        db,
        ctx.user.id,
        "update",
        "utility_tool",
        str(row.key),
        before=before,
        after={
            "formula_version": row.formula_version,
            "status": row.status,
            "updated_at": iso_or_none(row.updated_at),
        },
    )
    db.commit()
    db.refresh(row)
    return success(serialize_utility(row))
