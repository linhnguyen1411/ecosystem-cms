"""Chat storage for core.chat_messages / core.public_chat_guests."""

from __future__ import annotations

import os
from datetime import datetime

from sqlalchemy.orm import Session

from ..models import ChatMessage, CrmCustomer, PublicChatGuest, iso, utcnow
from .common import new_id, normalize_phone


def serialize_chat_message(row: ChatMessage) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "company_id": row.company_id,
        "role": row.role,
        "message": row.message,
        "created_at": iso(row.created_at),
    }


def serialize_public_guest(guest: PublicChatGuest, stats: dict | None = None) -> dict:
    stats = stats or {}
    return {
        "session_id": guest.session_id,
        "sessionId": guest.session_id,
        "name": guest.name,
        "phone": guest.phone or "",
        "customer_id": guest.customer_id,
        "customerId": guest.customer_id,
        "ai_enabled": 1 if guest.ai_enabled else 0,
        "aiEnabled": bool(guest.ai_enabled),
        "created_at": iso(guest.created_at),
        "updated_at": iso(guest.updated_at),
        "last_message": stats.get("last_message"),
        "last_message_at": stats.get("last_message_at"),
        "message_count": stats.get("count", 0),
    }


def save_chat_message(
    db: Session,
    *,
    user_id: str,
    role: str,
    message: str,
    company_id: str | None = None,
    message_id: str | None = None,
    created_at: datetime | None = None,
) -> dict:
    now = created_at or utcnow()
    prefix = "chat-public" if str(user_id).startswith("public-") else "chat"
    row = ChatMessage(
        id=message_id or new_id(f"{prefix}-{role}"),
        user_id=user_id,
        company_id=company_id,
        role=role,
        message=str(message),
        created_at=now,
    )
    db.add(row)
    db.commit()
    return serialize_chat_message(row)


def get_chat_history_by_user(db: Session, user_id: str, limit: int = 50) -> list[dict]:
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id == user_id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(limit)
        .all()
    )
    return [serialize_chat_message(row) for row in rows]


def get_chat_session_meta(db: Session, user_id: str) -> dict | None:
    row = (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id == user_id)
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .first()
    )
    return {"company_id": row.company_id} if row else None


def delete_chat_history_by_user(db: Session, user_id: str) -> int:
    count = db.query(ChatMessage).filter(ChatMessage.user_id == user_id).delete(synchronize_session=False)
    db.commit()
    return int(count or 0)


def get_public_chat_guest(db: Session, session_id: str) -> PublicChatGuest | None:
    return db.query(PublicChatGuest).filter(PublicChatGuest.session_id == session_id).first()


def _guest_stats(db: Session, user_ids: list[str]) -> dict[str, dict]:
    if not user_ids:
        return {}
    rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.user_id.in_(user_ids))
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .all()
    )
    stats: dict[str, dict] = {}
    for row in rows:
        entry = stats.setdefault(row.user_id, {"last_message": None, "last_message_at": None, "count": 0})
        if entry["last_message"] is None:
            entry["last_message"] = row.message
            entry["last_message_at"] = iso(row.created_at)
        entry["count"] += 1
    return stats


def get_public_chat_guests(db: Session) -> list[dict]:
    guests = db.query(PublicChatGuest).order_by(PublicChatGuest.updated_at.desc()).all()
    stats = _guest_stats(db, [f"public-{guest.session_id}" for guest in guests])
    return [
        serialize_public_guest(guest, stats.get(f"public-{guest.session_id}"))
        for guest in guests
    ]


def get_enriched_public_chat_guest(db: Session, session_id: str) -> dict | None:
    guest = get_public_chat_guest(db, session_id)
    if not guest:
        return None
    stats = _guest_stats(db, [f"public-{session_id}"])
    return serialize_public_guest(guest, stats.get(f"public-{session_id}"))


def upsert_public_chat_guest(
    db: Session,
    *,
    session_id: str,
    name: str,
    phone: str,
    customer_id: str | None = None,
) -> dict:
    now = utcnow()
    guest = db.query(PublicChatGuest).filter(PublicChatGuest.session_id == session_id).first()
    if guest:
        guest.name = name
        guest.phone = phone
        if customer_id:
            guest.customer_id = customer_id
        guest.updated_at = now
    else:
        guest = PublicChatGuest(
            session_id=session_id,
            name=name,
            phone=phone,
            customer_id=customer_id,
            ai_enabled=True,
            created_at=now,
            updated_at=now,
        )
        db.add(guest)
    db.commit()
    return get_enriched_public_chat_guest(db, session_id) or serialize_public_guest(guest)


def update_public_chat_guest_ai(db: Session, session_id: str, ai_enabled: bool) -> dict | None:
    guest = get_public_chat_guest(db, session_id)
    if not guest:
        return None
    guest.ai_enabled = bool(ai_enabled)
    guest.updated_at = utcnow()
    db.commit()
    return get_enriched_public_chat_guest(db, session_id)


def delete_public_chat_guest(db: Session, session_id: str) -> int:
    count = db.query(PublicChatGuest).filter(PublicChatGuest.session_id == session_id).delete(synchronize_session=False)
    db.commit()
    return int(count or 0)


def ensure_guest_customer(db: Session, session_id: str, name: str, phone: str) -> str:
    customer_id = f"guest-{session_id}"
    existing = db.query(CrmCustomer).filter(CrmCustomer.id == customer_id).first()
    if existing:
        return customer_id
    now = utcnow()
    db.add(
        CrmCustomer(
            id=customer_id,
            site_key="bds",
            name=name,
            phone=phone,
            phone_normalized=normalize_phone(phone),
            email=None,
            demand_type="buy",
            status="new",
            source="website",
            budget_min=None,
            budget_max=None,
            preferred_areas=[],
            property_types=["Khác"],
            notes=f"Guest chat session: {session_id}",
            ai_summary="Khách guest bắt đầu trò chuyện từ website.",
            lead_score=35,
            assigned_sale_id=None,
            owner_user_id=os.environ.get("DEFAULT_OWNER_USER_ID") or "user-owner-1",
            company_id=os.environ.get("DEFAULT_COMPANY_ID") or "comp-da-nang",
            team_id=None,
            created_by_user_id=None,
            assigned_member_ids=[],
            version=0,
            created_at=now,
            updated_at=now,
        )
    )
    db.flush()
    return customer_id
