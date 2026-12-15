from sqlalchemy.orm import Session

from ..models import Notification, utcnow
from .common import iso_or_none, new_id


def create_notification(
    db: Session,
    user_id: str | None,
    *,
    type: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    data: dict | None = None,
) -> Notification | None:
    if not user_id:
        return None
    notification = Notification(
        id=new_id("noti"),
        user_id=user_id,
        type=type,
        title=title,
        body=body,
        link=link,
        data=data,
        created_at=utcnow(),
    )
    db.add(notification)
    return notification


def serialize_notification(row: Notification) -> dict:
    return {
        "id": row.id,
        "user_id": row.user_id,
        "type": row.type,
        "title": row.title,
        "body": row.body,
        "link": row.link,
        "data": row.data,
        "read_at": iso_or_none(row.read_at),
        "is_read": row.read_at is not None,
        "created_at": iso_or_none(row.created_at),
    }
