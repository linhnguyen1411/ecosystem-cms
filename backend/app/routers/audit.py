import math

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import AuditLog
from ..responses import success
from ..services.common import iso_or_none

router = APIRouter()


@router.get("/api/audit-logs")
def list_audit_logs(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("settings.system")
    params = request.query_params
    query = db.query(AuditLog)
    entity_type = str(params.get("entity_type") or params.get("entityType") or "").strip()
    if entity_type:
        query = query.filter(AuditLog.entity_type == entity_type)
    entity_id = str(params.get("entity_id") or params.get("entityId") or "").strip()
    if entity_id:
        query = query.filter(AuditLog.entity_id == entity_id)
    action = str(params.get("action") or "").strip()
    if action:
        query = query.filter(AuditLog.action == action)
    actor_id = str(params.get("actor_id") or params.get("actorId") or "").strip()
    if actor_id:
        query = query.filter(AuditLog.actor_id == actor_id)

    rows = query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).all()
    mapped = [
        {
            "id": row.id,
            "actor_id": row.actor_id,
            "action": row.action,
            "entity_type": row.entity_type,
            "entity_id": row.entity_id,
            "before": row.before,
            "after": row.after,
            "ip": row.ip,
            "user_agent": row.user_agent,
            "created_at": iso_or_none(row.created_at),
        }
        for row in rows
    ]
    if not str(params.get("page") or "").strip():
        return success(mapped)
    try:
        page = max(1, int(str(params.get("page"))))
    except ValueError:
        page = 1
    try:
        limit = min(100, max(1, int(str(params.get("limit") or "50"))))
    except ValueError:
        limit = 50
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
