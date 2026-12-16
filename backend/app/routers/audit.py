import math

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import AuditLog, User
from ..responses import success
from ..services.common import saigon_iso

router = APIRouter()

ACTION_LABELS = {
    "create": "thêm mới",
    "update": "cập nhật",
    "delete": "xóa",
    "login": "đăng nhập",
    "logout": "đăng xuất",
    "approve": "duyệt",
    "reject": "từ chối",
    "import": "nhập",
    "sync": "đồng bộ",
}
ENTITY_LABELS = {
    "site_product": "dịch vụ/sản phẩm vận hành",
    "content_plan": "kế hoạch nội dung",
    "service_health": "sức khỏe dịch vụ",
    "deal_vault": "kho deal",
    "deal_cart": "giỏ deal",
    "deal_assignment": "lịch gán vị trí",
    "user": "người dùng",
    "role": "vai trò",
    "property": "tin bất động sản",
    "article": "bài viết",
    "affiliate_product": "sản phẩm affiliate",
    "affiliate_link": "link affiliate",
    "deal": "deal",
    "settings": "cấu hình hệ thống",
    "system_settings": "cấu hình hệ thống",
}
FIELD_LABELS = {
    "name": "tên",
    "key": "mã",
    "domain": "tên miền",
    "kind": "loại",
    "status": "trạng thái",
    "admin_url": "URL quản trị riêng",
    "admin_enabled": "bật nút quản trị riêng",
    "public_url": "URL công khai",
    "hotline": "hotline",
    "path": "đường dẫn",
    "features": "tính năng",
    "notes": "ghi chú",
    "brand": "thương hiệu",
    "config": "cấu hình",
    "start_date": "ngày bắt đầu",
    "total": "số mục",
    "approval_status": "trạng thái duyệt",
    "decision": "quyết định",
    "title": "tiêu đề",
    "role": "vai trò",
    "is_active": "trạng thái hoạt động",
    "email": "email",
}


def _actor_labels(db: Session, rows: list[AuditLog]) -> dict[str, str]:
    actor_ids = {row.actor_id for row in rows if row.actor_id}
    labels: dict[str, str] = {}
    if not actor_ids:
        return labels
    for user in db.query(User).filter(User.id.in_(actor_ids)).all():
        label = str(user.name or "").strip()
        labels[user.id] = label or "Quản trị viên"
    return labels


def _describe(row: AuditLog, actor_label: str) -> str:
    action_label = ACTION_LABELS.get(row.action, "thao tác")
    entity_label = ENTITY_LABELS.get(row.entity_type, "dữ liệu")
    before = row.before if isinstance(row.before, dict) else {}
    after = row.after if isinstance(row.after, dict) else {}
    target = (
        after.get("name")
        or after.get("title")
        or after.get("key")
        or before.get("name")
        or before.get("title")
        or before.get("key")
        or ""
    )
    sentence = f"{actor_label} đã {action_label} {entity_label}"
    if target:
        sentence += f" “{target}”"
    if not target and row.entity_id:
        sentence += f" ({row.entity_id})"
    changed: list[str] = []
    if before or after:
        for key in sorted(set(before) | set(after)):
            if before.get(key) != after.get(key):
                label = FIELD_LABELS.get(key)
                if label and label not in changed:
                    changed.append(label)
    if changed:
        sentence += ": " + ", ".join(changed[:8])
    return sentence + "."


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
    actor_map = _actor_labels(db, rows)
    mapped = []
    for row in rows:
        actor_label = "Hệ thống" if not row.actor_id else actor_map.get(row.actor_id, "Quản trị viên")
        mapped.append(
            {
                "id": row.id,
                "actor_id": row.actor_id,
                "actor_label": actor_label,
                "action": row.action,
                "action_label": ACTION_LABELS.get(row.action, row.action),
                "entity_type": row.entity_type,
                "entity_label": ENTITY_LABELS.get(row.entity_type, row.entity_type),
                "entity_id": row.entity_id,
                "summary": _describe(row, actor_label),
                "before": row.before,
                "after": row.after,
                "ip": row.ip,
                "user_agent": row.user_agent,
                "created_at": saigon_iso(row.created_at),
            }
        )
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
