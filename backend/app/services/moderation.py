from datetime import timedelta

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..models import (
    Property,
    PropertyReport,
    Team,
    utcnow,
)
from ..responses import raise_error
from .audit import write_audit
from .common import iso_or_none, new_id, slugify_value
from .notifications import create_notification
from .properties import (
    add_status_history,
    is_public_property,
    property_access_resource,
    serialize_property,
)
from .sales import assert_sale_can_publish
from .settings import get_app_settings, listing_requires_approval
from .spam import apply_spam_flags

QUEUE_REASONS = ("pending", "reported", "expired", "stale_price", "missing_images", "spam_suspect")


def _property_owner_ids(prop: Property) -> set[str]:
    return {
        value
        for value in (prop.owner_user_id, prop.created_by_user_id, prop.assigned_sale_id)
        if value
    }


def _notify_property_owner(
    db: Session,
    prop: Property,
    actor_id: str,
    *,
    type: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    data: dict | None = None,
) -> None:
    for user_id in sorted(_property_owner_ids(prop)):
        if user_id == actor_id:
            continue
        create_notification(
            db,
            user_id,
            type=type,
            title=title,
            body=body,
            link=link or f"/my/properties/{prop.id}",
            data=data or {"property_id": prop.id},
        )


def _notify_property_moderators(
    db: Session,
    prop: Property,
    actor_id: str,
    *,
    type: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    data: dict | None = None,
) -> None:
    recipients: set[str] = set()
    if prop.team_id:
        team = db.query(Team).filter(Team.id == prop.team_id).first()
        if team and team.lead_user_id:
            recipients.add(team.lead_user_id)
    else:
        root = db.query(Team).filter(Team.is_platform_root.is_(True)).first()
        if root and root.lead_user_id:
            recipients.add(root.lead_user_id)
    for user_id in sorted(recipients):
        if user_id == actor_id:
            continue
        create_notification(
            db,
            user_id,
            type=type,
            title=title,
            body=body,
            link=link or f"/admin/moderation/{prop.id}",
            data=data or {"property_id": prop.id},
        )


def submit_property(db: Session, ctx, prop: Property, body: dict | None = None) -> dict:
    body = body or {}
    if prop.status == "pending":
        return serialize_property(db, prop, include_history=True)
    if prop.status not in ("draft", "rejected", "hidden"):
        raise_error(400, "Chỉ tin nháp, tin bị từ chối hoặc tin đang ẩn mới có thể gửi duyệt.")
    assert_sale_can_publish(db, ctx, prop)
    settings = get_app_settings(db)
    requires_approval = listing_requires_approval(
        settings, ctx.resolved.role_key, ctx.user.agent_tier
    )
    previous = prop.status
    now = utcnow()
    prop.last_updated_by = ctx.user.id
    prop.version = (prop.version or 0) + 1
    prop.updated_at = now
    apply_spam_flags(db, prop)
    if requires_approval:
        prop.status = "pending"
        reason = str(body.get("reason") or "").strip() or "Gửi duyệt"
        add_status_history(db, prop.id, previous, "pending", ctx.user.id, reason)
        write_audit(
            db,
            ctx.user.id,
            "submit",
            "property",
            prop.id,
            before={"status": previous},
            after={"status": "pending"},
        )
        _notify_property_moderators(
            db,
            prop,
            ctx.user.id,
            type="property_submitted",
            title="Tin mới chờ kiểm duyệt",
            body=prop.title,
            data={"property_id": prop.id, "submitted_by": ctx.user.id},
        )
    else:
        try:
            expiry_days = int(settings.get("listing_expiry_days") or 30)
        except (TypeError, ValueError):
            expiry_days = 30
        expiry_days = min(365, max(1, expiry_days))
        prop.status = "available"
        prop.published_at = prop.published_at or now
        prop.approved_at = now
        prop.approved_by = ctx.user.id
        prop.expires_at = now + timedelta(days=expiry_days)
        reason = str(body.get("reason") or "").strip() or "Tự động duyệt theo chính sách kiểm duyệt"
        add_status_history(db, prop.id, previous, "available", ctx.user.id, reason)
        write_audit(
            db,
            ctx.user.id,
            "submit",
            "property",
            prop.id,
            before={"status": previous},
            after={
                "status": "available",
                "auto_approved": True,
                "reason": reason,
                "expires_at": iso_or_none(prop.expires_at),
            },
        )
    db.commit()
    db.refresh(prop)
    return serialize_property(db, prop, include_history=True)


def approve_property(db: Session, ctx, prop: Property, body: dict | None = None) -> dict:
    body = body or {}
    if prop.status not in ("pending", "rejected", "draft"):
        raise_error(400, "Chỉ có thể duyệt tin đang chờ duyệt, tin nháp hoặc tin bị từ chối.")
    days = body.get("expires_in_days", 30)
    try:
        days = int(days)
    except (TypeError, ValueError):
        days = 30
    days = min(365, max(1, days))
    previous = prop.status
    now = utcnow()
    prop.status = "available"
    prop.published_at = prop.published_at or now
    prop.approved_at = now
    prop.approved_by = ctx.user.id
    prop.expires_at = now + timedelta(days=days)
    prop.last_updated_by = ctx.user.id
    prop.version = (prop.version or 0) + 1
    prop.updated_at = now
    reason = str(body.get("reason") or "").strip() or "Đã duyệt tin"
    add_status_history(db, prop.id, previous, "available", ctx.user.id, reason)
    write_audit(
        db,
        ctx.user.id,
        "approve",
        "property",
        prop.id,
        before={"status": previous},
        after={"status": "available", "expires_at": iso_or_none(prop.expires_at)},
    )
    _notify_property_owner(
        db,
        prop,
        ctx.user.id,
        type="property_approved",
        title="Tin đã được duyệt",
        body=prop.title,
        data={"property_id": prop.id, "approved_by": ctx.user.id},
    )
    db.commit()
    db.refresh(prop)
    return serialize_property(db, prop, include_history=True)


def reject_property(db: Session, ctx, prop: Property, body: dict | None = None) -> dict:
    body = body or {}
    reason = str(body.get("reason") or body.get("rejection_reason") or "").strip()
    if not reason:
        raise_error(400, "Vui lòng nhập lý do từ chối tin.")
    if prop.status not in ("pending", "available", "draft"):
        raise_error(400, "Chỉ có thể từ chối tin đang chờ duyệt, tin nháp hoặc tin đang đăng.")
    previous = prop.status
    now = utcnow()
    prop.status = "rejected"
    prop.last_updated_by = ctx.user.id
    prop.version = (prop.version or 0) + 1
    prop.updated_at = now
    add_status_history(db, prop.id, previous, "rejected", ctx.user.id, reason)
    write_audit(
        db,
        ctx.user.id,
        "reject",
        "property",
        prop.id,
        before={"status": previous},
        after={"status": "rejected", "reason": reason},
    )
    _notify_property_owner(
        db,
        prop,
        ctx.user.id,
        type="property_rejected",
        title="Tin bị từ chối kiểm duyệt",
        body=f"{prop.title}: {reason}",
        data={"property_id": prop.id, "reason": reason, "rejected_by": ctx.user.id},
    )
    db.commit()
    db.refresh(prop)
    return serialize_property(db, prop, include_history=True)


def moderation_queue(db: Session, ctx, *, stale_days: int = 30, limit: int = 200) -> dict:
    now = utcnow()
    stale_before = now - timedelta(days=max(1, stale_days))
    rows = db.query(Property).order_by(Property.updated_at.desc(), Property.id.desc()).all()
    rows = [p for p in rows if ctx.can_access(property_access_resource(p), "property.distribute")]
    open_reports = (
        db.query(PropertyReport)
        .filter(PropertyReport.status == "open")
        .order_by(PropertyReport.created_at.desc())
        .all()
    )
    reports_by_property: dict[str, list[PropertyReport]] = {}
    for report in open_reports:
        reports_by_property.setdefault(report.property_id, []).append(report)

    counts = {reason: 0 for reason in QUEUE_REASONS}
    items: list[tuple[int, Property, list[str], list[PropertyReport]]] = []
    for prop in rows:
        reasons: list[str] = []
        if prop.status == "pending":
            reasons.append("pending")
        property_reports = reports_by_property.get(prop.id, [])
        if property_reports:
            reasons.append("reported")
        if prop.status == "available" and prop.expires_at and prop.expires_at < now:
            reasons.append("expired")
        if prop.status == "available" and prop.updated_at and prop.updated_at < stale_before:
            reasons.append("stale_price")
        if prop.status in ("pending", "available") and (prop.images_count or 0) == 0:
            reasons.append("missing_images")
        spam_flags = (prop.meta or {}).get("spam_flags") if isinstance(prop.meta, dict) else None
        if prop.status in ("pending", "available") and spam_flags:
            reasons.append("spam_suspect")
        if not reasons:
            continue
        for reason in reasons:
            counts[reason] += 1
        priority = 0
        if "pending" in reasons:
            priority = 0
        elif "reported" in reasons:
            priority = 1
        elif "spam_suspect" in reasons:
            priority = 2
        elif "expired" in reasons:
            priority = 3
        elif "stale_price" in reasons:
            priority = 4
        else:
            priority = 5
        items.append((priority, prop, reasons, property_reports))

    items.sort(key=lambda entry: (entry[0], -entry[1].created_at.timestamp(), entry[1].id))
    limited = items[: max(1, min(limit, 500))]
    mapped = []
    for _priority, prop, reasons, property_reports in limited:
        dto = serialize_property(db, prop)
        dto["queue_reasons"] = reasons
        dto["open_reports"] = [
            {
                "id": r.id,
                "reason": r.reason,
                "created_at": iso_or_none(r.created_at),
            }
            for r in property_reports
        ]
        mapped.append(dto)
    return {"counts": counts, "items": mapped}


def _normalized_text(value: str | None) -> str:
    return slugify_value(str(value or ""), max_length=200)


def _title_tokens(title: str | None) -> set[str]:
    return {token for token in _normalized_text(title).split("-") if len(token) > 1}


def _safe_ratio_diff(a: float, b: float) -> float | None:
    if a <= 0 or b <= 0:
        return None
    return abs(a - b) / max(a, b)


def dedupe_score(prop: Property, candidate: Property) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []
    project_a = _normalized_text(prop.project_name)
    project_b = _normalized_text(candidate.project_name)
    if project_a and project_a == project_b:
        score += 35
        reasons.append("same_project")
    block_a = _normalized_text(prop.block)
    block_b = _normalized_text(candidate.block)
    lot_a = _normalized_text(prop.lot)
    lot_b = _normalized_text(candidate.lot)
    if block_a and block_b and block_a == block_b:
        score += 15
        reasons.append("same_block")
    if lot_a and lot_b and lot_a == lot_b:
        score += 15
        reasons.append("same_lot")
    if (block_a and lot_a and block_b and lot_b) and (block_a == block_b and lot_a == lot_b):
        score += 10
        reasons.append("same_block_lot")

    area_diff = _safe_ratio_diff(float(prop.area_m2 or 0), float(candidate.area_m2 or 0))
    if area_diff is not None:
        if area_diff <= 0.02:
            score += 25
            reasons.append("same_area")
        elif area_diff <= 0.05:
            score += 12
            reasons.append("similar_area")
    price_diff = _safe_ratio_diff(float(prop.price or 0), float(candidate.price or 0))
    if price_diff is not None:
        if price_diff <= 0.05:
            score += 20
            reasons.append("same_price")
        elif price_diff <= 0.1:
            score += 8
            reasons.append("similar_price")

    area_name_a = _normalized_text(prop.area_name or prop.district or prop.location)
    area_name_b = _normalized_text(candidate.area_name or candidate.district or candidate.location)
    if area_name_a and area_name_a == area_name_b:
        score += 15
        reasons.append("same_location")

    tokens_a = _title_tokens(prop.title)
    tokens_b = _title_tokens(candidate.title)
    if tokens_a and tokens_b:
        union = tokens_a | tokens_b
        overlap = len(tokens_a & tokens_b) / len(union)
        if overlap >= 0.6:
            score += 15
            reasons.append("same_title")
        elif overlap >= 0.4:
            score += 8
            reasons.append("similar_title")

    if (prop.property_type or "") == (candidate.property_type or "") and prop.property_type:
        score += 5
        reasons.append("same_type")
    if (prop.transaction_type or "") != (candidate.transaction_type or ""):
        score -= 20
        reasons.append("different_transaction")
    return score, reasons


def find_duplicate_candidates(db: Session, prop: Property, *, limit: int = 10) -> list[dict]:
    rows = (
        db.query(Property)
        .filter(Property.id != prop.id, Property.status != "hidden")
        .all()
    )
    prop_owner = _property_owner_account(prop)
    if not prop_owner:
        return []
    scored: list[tuple[int, list[str], Property]] = []
    for candidate in rows:
        if _property_owner_account(candidate) != prop_owner:
            continue
        score, reasons = dedupe_score(prop, candidate)
        if score >= 35:
            scored.append((score, reasons, candidate))
    scored.sort(key=lambda entry: (-entry[0], entry[2].id))
    return [
        {"property": serialize_property(db, candidate), "score": score, "reasons": reasons}
        for score, reasons, candidate in scored[: max(1, min(limit, 50))]
    ]


def _property_owner_account(prop: Property) -> str | None:
    meta = prop.meta if isinstance(prop.meta, dict) else {}
    for value in (meta.get("first_sale_user_id"), prop.created_by_user_id, prop.owner_user_id):
        if value:
            return str(value).strip() or None
    return None


def mark_duplicate(db: Session, ctx, prop: Property, body: dict) -> dict:
    canonical_id = str(body.get("canonical_property_id") or body.get("canonicalPropertyId") or "").strip()
    if not canonical_id:
        raise_error(400, "Vui lòng chọn tin chuẩn.")
    if canonical_id == prop.id:
        raise_error(400, "Không thể đánh dấu một tin trùng với chính nó.")
    canonical = db.query(Property).filter(Property.id == canonical_id).first()
    if not canonical:
        raise_error(404, "Không tìm thấy tin chuẩn.")
    prop_owner = _property_owner_account(prop)
    if not prop_owner or _property_owner_account(canonical) != prop_owner:
        raise_error(400, "Chỉ đánh dấu trùng giữa các tin cùng một tài khoản.")
    canonical_dedupe = (canonical.meta or {}).get("dedupe") if isinstance(canonical.meta, dict) else None
    if isinstance(canonical_dedupe, dict) and canonical_dedupe.get("status") == "duplicate":
        raise_error(400, "Tin chuẩn được chọn cũng đang bị đánh dấu trùng. Hãy chọn tin gốc.")
    now = utcnow()
    metadata = dict(prop.meta or {})
    before_dedupe = metadata.get("dedupe")
    metadata["dedupe"] = {
        "status": "duplicate",
        "canonical_property_id": canonical.id,
        "marked_by": ctx.user.id,
        "marked_at": iso_or_none(now),
        "redirect_approved": bool(body.get("redirect_approved")),
    }
    prop.meta = metadata
    prop.last_updated_by = ctx.user.id
    prop.version = (prop.version or 0) + 1
    prop.updated_at = now
    write_audit(
        db,
        ctx.user.id,
        "mark_duplicate",
        "property",
        prop.id,
        before={"dedupe": before_dedupe},
        after={"dedupe": metadata["dedupe"]},
    )
    _notify_property_owner(
        db,
        prop,
        ctx.user.id,
        type="property_duplicate",
        title="Tin bị đánh dấu trùng",
        body=f"Tin \"{prop.title}\" được xác định trùng với tin chuẩn \"{canonical.title}\".",
        link=f"/my/properties/{prop.id}",
        data={"property_id": prop.id, "canonical_property_id": canonical.id},
    )
    db.commit()
    db.refresh(prop)
    return serialize_property(db, prop, include_history=True)


def unmark_duplicate(db: Session, ctx, prop: Property) -> dict:
    now = utcnow()
    metadata = dict(prop.meta or {})
    before_dedupe = metadata.get("dedupe")
    metadata["dedupe"] = {
        "status": "unique",
        "cleared_by": ctx.user.id,
        "cleared_at": iso_or_none(now),
    }
    prop.meta = metadata
    prop.last_updated_by = ctx.user.id
    prop.version = (prop.version or 0) + 1
    prop.updated_at = now
    write_audit(
        db,
        ctx.user.id,
        "unmark_duplicate",
        "property",
        prop.id,
        before={"dedupe": before_dedupe},
        after={"dedupe": metadata["dedupe"]},
    )
    db.commit()
    db.refresh(prop)
    return serialize_property(db, prop, include_history=True)


def create_property_report(
    db: Session,
    prop: Property,
    reason: str,
    *,
    reporter_user_id: str | None = None,
) -> PropertyReport:
    report = PropertyReport(
        id=new_id("report"),
        property_id=prop.id,
        reporter_user_id=reporter_user_id,
        reason=reason,
        status="open",
        created_at=utcnow(),
    )
    db.add(report)
    return report


def serialize_report(report: PropertyReport) -> dict:
    return {
        "id": report.id,
        "property_id": report.property_id,
        "reporter_user_id": report.reporter_user_id,
        "reason": report.reason,
        "status": report.status,
        "created_at": iso_or_none(report.created_at),
    }


def build_sale_quality(db: Session, user_id: str) -> dict:
    rows = (
        db.query(Property)
        .filter(or_(Property.owner_user_id == user_id, Property.created_by_user_id == user_id))
        .all()
    )
    unique = {prop.id: prop for prop in rows}
    props = list(unique.values())
    total = len(props)
    status_counts = {
        status: sum(1 for p in props if p.status == status)
        for status in ("draft", "pending", "available", "deposited", "sold", "expired", "hidden", "rejected")
    }
    duplicate_count = sum(
        1
        for p in props
        if isinstance(p.meta, dict)
        and isinstance(p.meta.get("dedupe"), dict)
        and p.meta["dedupe"].get("status") == "duplicate"
    )
    with_images = sum(1 for p in props if (p.images_count or 0) > 0)
    now = utcnow()
    fresh_cutoff = now - timedelta(days=30)
    fresh = sum(1 for p in props if p.updated_at and p.updated_at >= fresh_cutoff)
    prop_ids = list(unique.keys())
    open_reports = 0
    if prop_ids:
        open_reports = (
            db.query(PropertyReport)
            .filter(PropertyReport.property_id.in_(prop_ids), PropertyReport.status == "open")
            .count()
        )
    visible = sum(1 for p in props if is_public_property(p))
    approved_like = status_counts["available"] + status_counts["deposited"] + status_counts["sold"]
    approval_ratio = (approved_like / total) if total else 0.0
    image_ratio = (with_images / total) if total else 0.0
    fresh_ratio = (fresh / total) if total else 0.0
    base = 60.0
    approval_points = approval_ratio * 25.0
    image_points = image_ratio * 10.0
    freshness_points = fresh_ratio * 5.0
    duplicate_penalty = duplicate_count * 10.0
    rejected_penalty = status_counts["rejected"] * 5.0
    report_penalty = open_reports * 5.0
    raw_score = (
        base
        + approval_points
        + image_points
        + freshness_points
        - duplicate_penalty
        - rejected_penalty
        - report_penalty
    )
    score = int(round(max(0.0, min(100.0, raw_score))))
    return {
        "user_id": user_id,
        "score": score,
        "grade": "A" if score >= 85 else ("B" if score >= 70 else ("C" if score >= 50 else "D")),
        "metrics": {
            "total": total,
            "visible": visible,
            "statuses": status_counts,
            "duplicates": duplicate_count,
            "with_images": with_images,
            "updated_within_30d": fresh,
            "open_reports": open_reports,
            "total_views": sum(p.view_count or 0 for p in props),
            "total_contacts": sum(p.contact_count or 0 for p in props),
        },
        "breakdown": {
            "base": base,
            "approval_ratio": round(approval_ratio, 4),
            "approval_points": round(approval_points, 2),
            "image_ratio": round(image_ratio, 4),
            "image_points": round(image_points, 2),
            "freshness_ratio": round(fresh_ratio, 4),
            "freshness_points": round(freshness_points, 2),
            "duplicate_penalty": duplicate_penalty,
            "rejected_penalty": rejected_penalty,
            "report_penalty": report_penalty,
        },
    }
