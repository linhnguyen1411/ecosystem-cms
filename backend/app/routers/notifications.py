import math

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import Notification, utcnow
from ..responses import raise_error, success
from ..services.notifications import serialize_notification

router = APIRouter()


@router.get("/api/notifications")
def list_notifications(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    params = request.query_params
    items = (
        db.query(Notification)
        .filter(Notification.user_id == ctx.user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .all()
    )
    unread = str(params.get("unread") or "").strip().lower()
    if unread in ("1", "true", "yes"):
        items = [n for n in items if n.read_at is None]
    notif_type = str(params.get("type") or "").strip()
    if notif_type:
        items = [n for n in items if n.type == notif_type]
    mapped = [serialize_notification(n) for n in items]

    if not str(params.get("page") or "").strip():
        return success(mapped)
    try:
        page = max(1, int(str(params.get("page"))))
    except ValueError:
        page = 1
    try:
        limit = min(100, max(1, int(str(params.get("limit") or "20"))))
    except ValueError:
        limit = 20
    total = len(mapped)
    total_pages = max(1, math.ceil(total / limit) if total else 1)
    safe_page = min(page, total_pages)
    start = (safe_page - 1) * limit
    return success(
        {
            "items": mapped[start : start + limit],
            "pagination": {
                "page": safe_page,
                "limit": limit,
                "total": total,
                "totalPages": total_pages,
            },
        }
    )


@router.post("/api/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    row = db.query(Notification).filter(Notification.id == notification_id).first()
    if not row or row.user_id != ctx.user.id:
        raise_error(404, "Không tìm thấy thông báo")
    if row.read_at is None:
        row.read_at = utcnow()
        db.commit()
        db.refresh(row)
    return success(serialize_notification(row))


@router.post("/api/notifications/read-all")
def mark_all_notifications_read(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    now = utcnow()
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == ctx.user.id, Notification.read_at.is_(None))
        .all()
    )
    for row in rows:
        row.read_at = now
    db.commit()
    return success({"updated": len(rows)})
