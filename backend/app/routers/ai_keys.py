"""Super-admin AI key pool API: /api/admin/ai-keys."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import raise_error, success
from ..services import ai_keys

router = APIRouter()


def require_super_admin(ctx: AuthContext = Depends(get_current_auth)) -> AuthContext:
    if not ctx.scope_all:
        raise_error(403, "Chỉ super admin mới được quản lý kho API key AI.")
    return ctx


@router.get("/api/admin/ai-keys")
def get_ai_keys(db: Session = Depends(get_db), _ctx: AuthContext = Depends(require_super_admin)):
    accounts = ai_keys.list_accounts(db)
    summary = ai_keys.get_pool_summary(db)
    return success({"accounts": accounts, "summary": summary, "presets": ai_keys.AI_PROVIDER_PRESETS})


@router.post("/api/admin/ai-keys")
def create_ai_key(
    body: dict = Body(default={}),
    db: Session = Depends(get_db),
    _ctx: AuthContext = Depends(require_super_admin),
):
    try:
        account = ai_keys.create_account(db, body or {})
    except (ValueError, RuntimeError) as exc:
        raise_error(400, str(exc) or "Không thêm được key.")
    return JSONResponse(status_code=201, content=success(account, "Đã thêm API key."))


@router.post("/api/admin/ai-keys/test")
def test_draft_ai_key(body: dict = Body(default={}), _ctx: AuthContext = Depends(require_super_admin)):
    data = body or {}
    provider = str(data.get("provider") or "").strip()
    base_url = str(data.get("baseUrl") or "").strip()
    model = str(data.get("model") or "").strip()
    if not provider or not base_url or not model:
        raise_error(400, "Cần provider, baseUrl và model để kiểm tra.")
    result = ai_keys.test_account_config(
        {
            "provider": provider,
            "baseUrl": base_url,
            "model": model,
            "apiKey": str(data.get("apiKey") or ""),
        }
    )
    return success(result)


@router.put("/api/admin/ai-keys/{account_id}")
def update_ai_key(
    account_id: str,
    body: dict = Body(default={}),
    db: Session = Depends(get_db),
    _ctx: AuthContext = Depends(require_super_admin),
):
    try:
        account = ai_keys.update_account(db, account_id, body or {})
    except (ValueError, RuntimeError) as exc:
        raise_error(400, str(exc) or "Không cập nhật được key.")
    if not account:
        raise_error(404, "Không tìm thấy key.")
    return success(account, "Đã cập nhật key.")


@router.delete("/api/admin/ai-keys/{account_id}")
def delete_ai_key(
    account_id: str,
    db: Session = Depends(get_db),
    _ctx: AuthContext = Depends(require_super_admin),
):
    if not ai_keys.delete_account(db, account_id):
        raise_error(404, "Không tìm thấy key.")
    return success(None, "Đã xoá key.")


@router.post("/api/admin/ai-keys/{account_id}/test")
def test_saved_ai_key(
    account_id: str,
    db: Session = Depends(get_db),
    _ctx: AuthContext = Depends(require_super_admin),
):
    result = ai_keys.test_saved_account(db, account_id)
    if not result:
        raise_error(404, "Không tìm thấy key.")
    return success(result)


@router.post("/api/admin/ai-keys/{account_id}/reset-usage")
def reset_ai_key_usage(
    account_id: str,
    db: Session = Depends(get_db),
    _ctx: AuthContext = Depends(require_super_admin),
):
    account = ai_keys.reset_usage(db, account_id)
    if not account:
        raise_error(404, "Không tìm thấy key.")
    return success(account, "Đã đặt lại dung lượng đã dùng.")
