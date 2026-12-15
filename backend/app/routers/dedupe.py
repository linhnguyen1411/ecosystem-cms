from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import Property
from ..responses import raise_error, success
from ..services.audit import write_audit
from ..services.dedupe import (
    _input_from_draft,
    _user_name_map,
    build_dedupe_weekly_report,
    find_create_warnings,
    get_dedupe_settings,
    list_open_clusters,
    merge_listings,
    property_to_dedupe_input,
    resolve_lead_attribution,
    scoped_dedupe_properties,
    score_listing_pair,
    set_redirect_approval,
    to_dedupe_member_view,
    unmerge_listing,
)
from ..services.properties import property_access_resource
from ..services.settings import get_app_settings, save_app_settings

router = APIRouter()


def _property_or_404(db: Session, property_id: str) -> Property:
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise_error(404, "Không tìm thấy bất động sản")
    return prop


def _require_distribute(ctx: AuthContext, prop: Property) -> None:
    if not ctx.can_access(property_access_resource(prop), "property.distribute"):
        raise_error(403, "Bạn không có quyền kiểm duyệt bất động sản này.")


def _merged_groups(db: Session, properties: list[Property]) -> list[dict]:
    users = _user_name_map(db)
    grouped: dict[str, dict[str, list[Property]]] = {}
    for prop in properties:
        meta = prop.meta if isinstance(prop.meta, dict) else {}
        dedupe = meta.get("dedupe") if isinstance(meta.get("dedupe"), dict) else None
        if not dedupe or dedupe.get("status") not in ("canonical", "duplicate"):
            continue
        group_id = str(dedupe.get("group_id") or "").strip()
        if not group_id:
            continue
        bucket = grouped.setdefault(group_id, {"canonical": [], "duplicate": []})
        if dedupe.get("status") == "canonical":
            bucket["canonical"].append(prop)
        else:
            bucket["duplicate"].append(prop)
    groups: list[dict] = []
    for group_id, bucket in grouped.items():
        duplicates = bucket["duplicate"]
        if not duplicates and not bucket["canonical"]:
            continue
        canonical_prop = bucket["canonical"][0] if bucket["canonical"] else None
        if canonical_prop is None:
            linked_id = next(
                (
                    (dup.meta or {}).get("dedupe", {}).get("canonical_property_id")
                    for dup in duplicates
                    if isinstance(dup.meta, dict)
                ),
                None,
            )
            canonical_prop = next((prop for prop in properties if prop.id == linked_id), None)
        pending_redirect = sum(
            1
            for dup in duplicates
            if not (isinstance(dup.meta, dict) and (dup.meta.get("dedupe") or {}).get("redirect_approved"))
        )
        groups.append(
            {
                "group_id": group_id,
                "canonical": to_dedupe_member_view(db, canonical_prop, user_names=users)
                if canonical_prop is not None
                else None,
                "duplicates": [to_dedupe_member_view(db, dup, user_names=users) for dup in duplicates],
                "pending_redirect": pending_redirect,
            }
        )
    return groups


@router.get("/api/properties/dedupe/candidates")
def dedupe_candidates(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    settings = get_dedupe_settings(get_app_settings(db))
    properties = scoped_dedupe_properties(db, ctx)
    clusters = list_open_clusters(db, properties, settings) if settings["enabled"] else []
    merged_groups = _merged_groups(db, properties)
    merged_duplicates = sum(len(group["duplicates"]) for group in merged_groups)
    pending_redirect = sum(group["pending_redirect"] for group in merged_groups)
    return success(
        {
            "clusters": clusters,
            "mergedGroups": merged_groups,
            "settings": settings,
            "disabled": not settings["enabled"],
            "summary": {
                "open_clusters": len(clusters),
                "confident_clusters": sum(1 for cluster in clusters if cluster["confidence"] == "confident"),
                "merged_duplicates": merged_duplicates,
                "pending_redirect": pending_redirect,
            },
        }
    )


@router.get("/api/properties/dedupe/pair/{first_id}/{second_id}")
def dedupe_pair(
    first_id: str,
    second_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    first = _property_or_404(db, first_id)
    second = _property_or_404(db, second_id)
    _require_distribute(ctx, first)
    _require_distribute(ctx, second)
    breakdown = score_listing_pair(property_to_dedupe_input(first), property_to_dedupe_input(second))
    users = _user_name_map(db)
    return success(
        {
            "first": to_dedupe_member_view(db, first, user_names=users),
            "second": to_dedupe_member_view(db, second, user_names=users),
            "score": breakdown["total"],
            "breakdown": breakdown,
        }
    )


@router.post("/api/properties/dedupe/check")
def dedupe_check(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.write")
    raw = body if isinstance(body, dict) else {}
    draft = raw.get("draft") if isinstance(raw.get("draft"), dict) else raw
    settings = get_dedupe_settings(get_app_settings(db))
    draft_input = _input_from_draft(draft)
    if not draft_input.get("owner_key"):
        draft_input["owner_key"] = ctx.user.id
    properties = db.query(Property).all()
    warnings = (
        find_create_warnings(db, draft_input, properties, settings)
        if settings["enabled"] and settings["warnOnCreate"]
        else []
    )
    classification = warnings[0]["confidence"] if warnings else "different"
    attribution = resolve_lead_attribution(db, None, draft_input, settings["leadAttribution"])
    lead_preview = {
        key: str(value)
        for key, value in attribution.items()
        if value is not None
    }
    lead_preview["rule"] = settings["leadAttribution"]
    return success(
        {
            "warnings": warnings,
            "classification": classification,
            "requires_distinct_reason": classification == "confident",
            "lead_preview": lead_preview,
            "settings": {
                "enabled": settings["enabled"],
                "warn_on_create": settings["warnOnCreate"],
                "confident_threshold": settings["confidentThreshold"],
                "suspected_threshold": settings["suspectedThreshold"],
                "lead_attribution": settings["leadAttribution"],
            },
        }
    )


@router.post("/api/properties/dedupe/merge")
def dedupe_merge(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    properties = scoped_dedupe_properties(db, ctx)
    result = merge_listings(db, ctx, body if isinstance(body, dict) else {}, properties)
    return success(result, message="Đã gộp tin trùng.")


@router.post("/api/properties/dedupe/unmerge")
def dedupe_unmerge(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    raw = body if isinstance(body, dict) else {}
    duplicate_id = str(raw.get("duplicateId") or raw.get("duplicate_id") or "").strip()
    if not duplicate_id:
        raise_error(400, "Thiếu tin cần tách.")
    prop = _property_or_404(db, duplicate_id)
    _require_distribute(ctx, prop)
    result = unmerge_listing(db, ctx, duplicate_id, str(raw.get("reason") or "").strip())
    return success(result, message="Đã tách tin khỏi nhóm gộp.")


@router.post("/api/properties/dedupe/approve-redirect")
def dedupe_approve_redirect(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    raw = body if isinstance(body, dict) else {}
    duplicate_id = str(raw.get("duplicateId") or raw.get("duplicate_id") or "").strip()
    if not duplicate_id:
        raise_error(400, "Thiếu tin cần duyệt 301.")
    prop = _property_or_404(db, duplicate_id)
    _require_distribute(ctx, prop)
    result = set_redirect_approval(db, ctx, duplicate_id, bool(raw.get("approved")))
    return success(result)


@router.get("/api/properties/dedupe/settings")
def dedupe_get_settings(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    return success(get_dedupe_settings(get_app_settings(db)))


@router.put("/api/properties/dedupe/settings")
def dedupe_update_settings(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if not ctx.scope_all:
        raise_error(403, "Chỉ Super Admin mới được sửa cấu hình chống trùng.")
    raw = body if isinstance(body, dict) else {}
    current = get_dedupe_settings(get_app_settings(db))
    updates: dict = {}

    if "enabled" in raw:
        updates["dedupe_enabled"] = bool(raw.get("enabled"))
    if "warnOnCreate" in raw:
        updates["dedupe_warn_on_create"] = bool(raw.get("warnOnCreate"))
    confident = current["confidentThreshold"]
    suspected = current["suspectedThreshold"]
    if "confidentThreshold" in raw:
        try:
            confident = int(raw.get("confidentThreshold"))
        except (TypeError, ValueError):
            raise_error(400, "Ngưỡng trùng chắc chắn không hợp lệ.")
        if confident < 60 or confident > 100:
            raise_error(400, "Ngưỡng trùng chắc chắn phải trong khoảng 60-100.")
        updates["dedupe_confident_threshold"] = confident
    if "suspectedThreshold" in raw:
        try:
            suspected = int(raw.get("suspectedThreshold"))
        except (TypeError, ValueError):
            raise_error(400, "Ngưỡng nghi trùng không hợp lệ.")
        if suspected < 30 or suspected > 99:
            raise_error(400, "Ngưỡng nghi trùng phải trong khoảng 30-99.")
        updates["dedupe_suspected_threshold"] = suspected
    if suspected >= confident:
        raise_error(400, "Ngưỡng nghi trùng phải nhỏ hơn ngưỡng trùng chắc chắn.")
    if "leadAttribution" in raw:
        attribution = str(raw.get("leadAttribution") or "").strip()
        if attribution not in ("origin_sale", "canonical_owner", "both"):
            raise_error(400, "Cách ghi nhận lead không hợp lệ.")
        updates["dedupe_lead_attribution"] = attribution
    if "expiryDays" in raw:
        try:
            expiry_days = int(raw.get("expiryDays"))
        except (TypeError, ValueError):
            raise_error(400, "Số ngày quá hạn không hợp lệ.")
        if expiry_days < 7 or expiry_days > 365:
            raise_error(400, "Số ngày quá hạn phải trong khoảng 7-365.")
        updates["listing_expiry_days"] = expiry_days

    before = current
    updated = save_app_settings(db, updates, actor_id=ctx.user.id)
    write_audit(
        db,
        ctx.user.id,
        "update_dedupe_settings",
        "settings",
        "dedupe",
        before=before,
        after=get_dedupe_settings(updated),
    )
    db.commit()
    return success(get_dedupe_settings(updated), message="Đã lưu cấu hình chống trùng.")


@router.get("/api/properties/dedupe/report")
def dedupe_report(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("property.distribute")
    settings = get_dedupe_settings(get_app_settings(db))
    properties = scoped_dedupe_properties(db, ctx)
    return success(build_dedupe_weekly_report(db, properties, settings))
