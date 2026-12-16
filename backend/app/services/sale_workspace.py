"""Bàn làm việc sale: tin của tôi, lý do từ chối, lượt xem/liên hệ, nhắc cập nhật/gia hạn,
lead được giao, lịch xem và thông báo liên quan."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from ..models import Lead, Notification, Property, PropertyImage, PropertyStatusHistory, User, Viewing, utcnow
from .common import iso_or_none
from .notifications import serialize_notification
from .properties import sale_status_for
from .viewings import serialize_viewing


def _cover_image(db: Session, prop: Property) -> str:
    if prop.cover_image:
        return prop.cover_image
    row = (
        db.query(PropertyImage)
        .filter(PropertyImage.property_id == prop.id)
        .order_by(PropertyImage.sort_order.asc(), PropertyImage.created_at.asc())
        .first()
    )
    return row.url if row and row.url else ""


def build_sale_workspace(db: Session, user: User) -> dict:
    now = utcnow()
    expiry_soon = now + timedelta(days=3)
    stale_threshold = now - timedelta(days=14)
    props = db.query(Property).order_by(Property.updated_at.desc(), Property.id.desc()).all()
    own = [
        prop
        for prop in props
        if prop.owner_user_id == user.id
        or prop.created_by_user_id == user.id
        or prop.assigned_sale_id == user.id
    ]
    own_ids = {prop.id for prop in own}

    rejected_reason: dict[str, str] = {}
    if own_ids:
        rows = (
            db.query(PropertyStatusHistory)
            .filter(
                PropertyStatusHistory.property_id.in_(list(own_ids)),
                PropertyStatusHistory.to_status == "rejected",
            )
            .order_by(PropertyStatusHistory.changed_at.desc(), PropertyStatusHistory.id.desc())
            .all()
        )
        for row in rows:
            if row.property_id not in rejected_reason and row.reason:
                rejected_reason[row.property_id] = row.reason

    listings = []
    needs_update_count = 0
    expired_count = 0
    for prop in own:
        is_expired = prop.status == "expired" or (
            prop.expires_at is not None and prop.expires_at <= now
        )
        update_reasons: list[str] = []
        if is_expired:
            update_reasons.append("expired")
        elif prop.status == "available":
            if prop.expires_at is not None and prop.expires_at <= expiry_soon:
                update_reasons.append("expiring_soon")
            if prop.updated_at is not None and prop.updated_at <= stale_threshold:
                update_reasons.append("stale_content")
        if is_expired:
            expired_count += 1
        if update_reasons:
            needs_update_count += 1
        listings.append(
            {
                "id": prop.id,
                "title": prop.title,
                "slug": prop.slug,
                "status": prop.status,
                "sale_status": sale_status_for(prop.status),
                "transaction_type": prop.transaction_type,
                "property_type": prop.property_type,
                "price": float(prop.price or 0),
                "area_m2": float(prop.area_m2 or 0),
                "location": prop.location,
                "view_count": prop.view_count or 0,
                "contact_count": prop.contact_count or 0,
                "cover_image": _cover_image(db, prop),
                "rejection_reason": rejected_reason.get(prop.id),
                "is_expired": is_expired,
                "needs_update": bool(update_reasons),
                "update_reasons": update_reasons,
                "expires_at": iso_or_none(prop.expires_at),
                "created_at": iso_or_none(prop.created_at),
                "updated_at": iso_or_none(prop.updated_at),
            }
        )

    lead_rows = (
        db.query(Lead)
        .filter(Lead.status != "converted_to_customer", Lead.converted_customer_id.is_(None))
        .order_by(Lead.created_at.desc(), Lead.id.desc())
        .all()
    )
    leads = []
    for lead in lead_rows:
        assigned_members = lead.assigned_member_ids or []
        if lead.assigned_sale_id != user.id and user.id not in assigned_members:
            continue
        leads.append(
            {
                "id": lead.id,
                "name": lead.name,
                "phone": lead.phone or "",
                "status": lead.status,
                "source": lead.source,
                "city": lead.city,
                "budget_range": lead.budget_range,
                "interest_type": lead.interest_type,
                "property_id": lead.property_id,
                "note": lead.note,
                "created_at": iso_or_none(lead.created_at),
            }
        )

    viewing_rows = db.query(Viewing).order_by(Viewing.scheduled_at.asc(), Viewing.id.asc()).all()
    viewings = [
        serialize_viewing(row)
        for row in viewing_rows
        if row.sale_id == user.id or row.created_by == user.id or row.property_id in own_ids
    ]

    notifications = (
        db.query(Notification)
        .filter(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(10)
        .all()
    )

    return {
        "user_id": user.id,
        "counts": {
            "listings": len(listings),
            "available": sum(1 for item in listings if item["status"] == "available"),
            "pending": sum(1 for item in listings if item["status"] == "pending"),
            "rejected": sum(1 for item in listings if item["status"] == "rejected"),
            "expired": expired_count,
            "needs_update": needs_update_count,
            "leads": len(leads),
            "viewings": len(viewings),
            "unread_notifications": sum(1 for item in notifications if item.read_at is None),
        },
        "listings": listings,
        "leads": leads,
        "viewings": viewings,
        "notifications": [serialize_notification(row) for row in notifications],
    }
