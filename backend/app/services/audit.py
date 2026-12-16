from sqlalchemy.orm import Session

from ..models import AuditLog, utcnow
from .common import new_id

SENSITIVE_KEY_PARTS = (
    "password",
    "token",
    "secret",
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "otp",
    "private_key",
)


def _is_sensitive_key(key: str) -> bool:
    lowered = str(key or "").lower()
    return any(part in lowered for part in SENSITIVE_KEY_PARTS)


def mask_sensitive(value):
    if isinstance(value, dict):
        return {
            key: ("***" if _is_sensitive_key(key) else mask_sensitive(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [mask_sensitive(item) for item in value]
    return value


def write_audit(
    db: Session,
    actor_id: str | None,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    before: dict | None = None,
    after: dict | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
) -> AuditLog:
    entry = AuditLog(
        id=new_id("audit"),
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before=mask_sensitive(before) if before is not None else None,
        after=mask_sensitive(after) if after is not None else None,
        ip=ip,
        user_agent=user_agent,
        created_at=utcnow(),
    )
    db.add(entry)
    return entry
