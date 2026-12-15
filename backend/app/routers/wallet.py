import secrets
from urllib.parse import urlencode

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import AppSetting, User, utcnow
from ..responses import raise_error, success
from ..services.audit import write_audit
from ..services.common import iso_or_none, new_id

router = APIRouter()

TOKEN_RATE_VND = 10_000
TOPUP_MIN_TOKENS = 10
TOPUP_MAX_TOKENS = 10_000
TOPUP_MAX_PENDING_PER_USER = 5
LICENSE_PLAN_TOKEN_COST = {"pro": 20, "enterprise": 100}
PAYMENT_BANK = {
    "bankBin": "970407",
    "bankName": "Techcombank",
    "accountNumber": "2628121220",
    "accountName": "NGUYEN PHAN HOANG LINH",
}
TOPUP_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _require_super(ctx: AuthContext) -> None:
    if ctx.resolved.role_key != "super_admin":
        raise_error(403, "Chỉ Super Admin mới có quyền quản lý ví token.")


def _user_data(user: User) -> dict:
    return dict(user.data) if isinstance(user.data, dict) else {}


def _wallet_view(user: User) -> dict:
    data = _user_data(user)
    raw = data.get("wallet") if isinstance(data.get("wallet"), dict) else {}
    balance = int(raw.get("balance") or 0)
    locked = int(raw.get("lockedBalance") or 0)
    return {
        "id": f"wallet-{user.id}",
        "userId": user.id,
        "balance": balance,
        "lockedBalance": locked,
        "availableBalance": max(0, balance - locked),
        "status": str(raw.get("status") or "active"),
        "updatedAt": raw.get("updatedAt") or iso_or_none(user.updated_at or user.created_at),
    }


def _transactions(user: User) -> list[dict]:
    data = _user_data(user)
    rows = data.get("wallet_transactions")
    return [dict(row) for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _set_wallet(user: User, *, balance: int | None = None, locked: int | None = None) -> dict:
    data = _user_data(user)
    raw = dict(data.get("wallet")) if isinstance(data.get("wallet"), dict) else {}
    if balance is not None:
        raw["balance"] = max(0, int(balance))
    if locked is not None:
        raw["lockedBalance"] = max(0, int(locked))
    raw.setdefault("balance", 0)
    raw.setdefault("lockedBalance", 0)
    raw["status"] = raw.get("status") or "active"
    raw["updatedAt"] = iso_or_none(utcnow())
    data["wallet"] = raw
    user.data = data
    user.updated_at = utcnow()
    return _wallet_view(user)


def _append_transaction(user: User, entry: dict) -> None:
    data = _user_data(user)
    rows = data.get("wallet_transactions")
    rows = list(rows) if isinstance(rows, list) else []
    rows.append(entry)
    data["wallet_transactions"] = rows[-500:]
    user.data = data
    user.updated_at = utcnow()


def _load_topups(db: Session) -> list[dict]:
    row = db.query(AppSetting).filter(AppSetting.key == "wallet_topups").first()
    items = row.data.get("items") if row and isinstance(row.data, dict) else []
    return [dict(item) for item in items if isinstance(item, dict)] if isinstance(items, list) else []


def _save_topups(db: Session, items: list[dict]) -> None:
    row = db.query(AppSetting).filter(AppSetting.key == "wallet_topups").first()
    if row:
        row.data = {"items": items}
        row.updated_at = utcnow()
    else:
        db.add(AppSetting(key="wallet_topups", data={"items": items}, updated_at=utcnow()))


def _topup_code() -> str:
    suffix = "".join(secrets.choice(TOPUP_CODE_ALPHABET) for _ in range(8))
    return f"TOPUP{suffix}"


def _enrich_topup(item: dict, users: dict[str, User]) -> dict:
    user = users.get(item.get("userId"))
    enriched = dict(item)
    if user:
        enriched["email"] = user.email
        enriched["name"] = user.name
    return enriched


def _users_by_id(db: Session) -> dict[str, User]:
    return {user.id: user for user in db.query(User).all()}


def _build_qr_url(amount_vnd: int, content: str) -> str:
    params = urlencode(
        {
            "amount": str(amount_vnd),
            "addInfo": content,
            "accountName": PAYMENT_BANK["accountName"],
        }
    )
    return (
        f"https://img.vietqr.io/image/{PAYMENT_BANK['bankBin']}-"
        f"{PAYMENT_BANK['accountNumber']}-compact2.png?{params}"
    )


def _topup_config() -> dict:
    return {
        "tokenRateVnd": TOKEN_RATE_VND,
        "minTokens": TOPUP_MIN_TOKENS,
        "maxTokens": TOPUP_MAX_TOKENS,
        "bank": PAYMENT_BANK,
        "planCosts": LICENSE_PLAN_TOKEN_COST,
    }


def _credit_wallet_for_topup(db: Session, ctx_user_id: str | None, target: User, request_item: dict, note: str) -> tuple[dict, dict, dict]:
    wallet_before = _wallet_view(target)
    tokens = int(request_item.get("tokens") or 0)
    balance_before = wallet_before["balance"]
    balance_after = balance_before + tokens
    wallet = _set_wallet(target, balance=balance_after)
    now_iso = iso_or_none(utcnow())
    transaction = {
        "id": new_id("wtx"),
        "walletId": wallet["id"],
        "userId": target.id,
        "amount": tokens,
        "balanceBefore": balance_before,
        "balanceAfter": balance_after,
        "type": "topup",
        "status": "completed",
        "referenceId": request_item.get("id"),
        "note": note or f"Nạp {tokens} token",
        "createdBy": ctx_user_id,
        "createdAt": now_iso,
    }
    _append_transaction(target, transaction)
    request_item["status"] = "approved"
    request_item["reviewedBy"] = ctx_user_id
    request_item["reviewedAt"] = now_iso
    request_item["walletTransactionId"] = transaction["id"]
    if note:
        request_item["note"] = note
    return wallet, transaction, request_item


@router.get("/api/admin/wallets")
def admin_wallets(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_super(ctx)
    search = str(request.query_params.get("search") or "").strip().lower()
    rows = []
    for user in db.query(User).order_by(User.created_at.asc(), User.id.asc()).all():
        if search:
            haystack = f"{user.name or ''} {user.email or ''} {user.id}".lower()
            if search not in haystack:
                continue
        view = _wallet_view(user)
        view["email"] = user.email
        view["name"] = user.name
        rows.append(view)
    return success(rows)


@router.post("/api/admin/wallets/deposit")
def admin_deposit(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_super(ctx)
    raw = body if isinstance(body, dict) else {}
    user_id = str(raw.get("userId") or raw.get("user_id") or "").strip()
    try:
        amount = int(raw.get("amount"))
    except (TypeError, ValueError):
        raise_error(400, "Số token cần nạp không hợp lệ.")
    if amount <= 0:
        raise_error(400, "Số token cần nạp phải lớn hơn 0.")
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise_error(404, "Không tìm thấy người dùng.")
    note = str(raw.get("note") or "").strip()
    wallet_before = _wallet_view(target)
    balance_before = wallet_before["balance"]
    balance_after = balance_before + amount
    wallet = _set_wallet(target, balance=balance_after)
    transaction = {
        "id": new_id("wtx"),
        "walletId": wallet["id"],
        "userId": target.id,
        "amount": amount,
        "balanceBefore": balance_before,
        "balanceAfter": balance_after,
        "type": "admin_deposit",
        "status": "completed",
        "referenceId": None,
        "note": note,
        "createdBy": ctx.user.id,
        "createdAt": iso_or_none(utcnow()),
    }
    _append_transaction(target, transaction)
    db.add(target)
    write_audit(
        db,
        ctx.user.id,
        "admin_deposit_tokens",
        "user",
        target.id,
        after={"amount": amount, "balanceAfter": balance_after, "note": note},
    )
    db.commit()
    db.refresh(target)
    return success({"wallet": _wallet_view(target), "transaction": transaction}, message="Đã nạp token.")


@router.get("/api/admin/wallets/{user_id}/transactions")
def admin_user_transactions(
    user_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_super(ctx)
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise_error(404, "Không tìm thấy người dùng.")
    return success(list(reversed(_transactions(target))))


@router.get("/api/wallet/my")
def my_wallet(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    wallet = _wallet_view(ctx.user)
    transactions = list(reversed(_transactions(ctx.user)))
    topups = [item for item in _load_topups(db) if item.get("userId") == ctx.user.id]
    return success(
        {
            "wallet": wallet,
            "transactions": transactions,
            "planCosts": LICENSE_PLAN_TOKEN_COST,
            "topUpConfig": _topup_config(),
            "topUpRequests": list(reversed(topups)),
        }
    )


@router.post("/api/wallet/upgrade-license")
def upgrade_license_with_tokens(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    raise_error(501, "Nâng cấp gói bằng token chưa hỗ trợ trong bản web MVP.")


@router.get("/api/wallet/topup-requests")
def my_topup_requests(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    items = [item for item in _load_topups(db) if item.get("userId") == ctx.user.id]
    return success(list(reversed(items)))


@router.post("/api/wallet/topup-requests")
def create_topup_request(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    raw = body if isinstance(body, dict) else {}
    try:
        tokens = int(raw.get("tokens"))
    except (TypeError, ValueError):
        raise_error(400, "Số token không hợp lệ.")
    if tokens < TOPUP_MIN_TOKENS:
        raise_error(400, f"Số token nạp tối thiểu là {TOPUP_MIN_TOKENS} token.")
    if tokens > TOPUP_MAX_TOKENS:
        raise_error(400, f"Số token nạp tối đa mỗi yêu cầu là {TOPUP_MAX_TOKENS} token.")
    items = _load_topups(db)
    pending_count = sum(
        1 for item in items if item.get("userId") == ctx.user.id and item.get("status") == "pending"
    )
    if pending_count >= TOPUP_MAX_PENDING_PER_USER:
        raise_error(400, "Bạn đã có quá nhiều yêu cầu nạp token đang chờ duyệt.")
    amount_vnd = tokens * TOKEN_RATE_VND
    item = {
        "id": new_id("topup"),
        "code": _topup_code(),
        "userId": ctx.user.id,
        "tokens": tokens,
        "amountVnd": amount_vnd,
        "status": "pending",
        "note": None,
        "reviewedBy": None,
        "reviewedAt": None,
        "walletTransactionId": None,
        "createdAt": iso_or_none(utcnow()),
    }
    items.append(item)
    _save_topups(db, items)
    db.commit()
    payment = {
        "code": item["code"],
        "tokens": tokens,
        "amountVnd": amount_vnd,
        "qrUrl": _build_qr_url(amount_vnd, item["code"]),
        "bank": PAYMENT_BANK,
        "tokenRateVnd": TOKEN_RATE_VND,
    }
    return success({"request": item, "payment": payment}, message="Đã tạo yêu cầu nạp token.")


@router.post("/api/wallet/topup-requests/{request_id}/cancel")
def cancel_topup_request(
    request_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    items = _load_topups(db)
    target = next((item for item in items if item.get("id") == request_id), None)
    if not target:
        raise_error(404, "Không tìm thấy yêu cầu nạp token.")
    if target.get("userId") != ctx.user.id:
        raise_error(403, "Bạn không có quyền hủy yêu cầu này.")
    if target.get("status") != "pending":
        raise_error(400, "Chỉ có thể hủy yêu cầu đang chờ duyệt.")
    target["status"] = "cancelled"
    _save_topups(db, items)
    db.commit()
    return success(None, message="Đã hủy yêu cầu nạp token.")


@router.get("/api/admin/wallet/topup-requests")
def admin_topup_requests(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_super(ctx)
    params = request.query_params
    status = str(params.get("status") or "pending").strip().lower()
    search = str(params.get("search") or "").strip().lower()
    users = _users_by_id(db)
    result = []
    for item in reversed(_load_topups(db)):
        if status and status != "all" and item.get("status") != status:
            continue
        enriched = _enrich_topup(item, users)
        if search:
            haystack = f"{enriched.get('code') or ''} {enriched.get('email') or ''} {enriched.get('name') or ''}".lower()
            if search not in haystack:
                continue
        result.append(enriched)
    return success(result)


@router.post("/api/admin/wallet/topup-requests/{request_id}/approve")
def approve_topup_request(
    request_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_super(ctx)
    raw = body if isinstance(body, dict) else {}
    items = _load_topups(db)
    target = next((item for item in items if item.get("id") == request_id), None)
    if not target:
        raise_error(404, "Không tìm thấy yêu cầu nạp token.")
    if target.get("status") != "pending":
        raise_error(400, "Yêu cầu nạp token đã được xử lý.")
    user = db.query(User).filter(User.id == target.get("userId")).first()
    if not user:
        raise_error(404, "Không tìm thấy người dùng.")
    wallet, transaction, target = _credit_wallet_for_topup(
        db, ctx.user.id, user, target, str(raw.get("note") or "").strip()
    )
    _save_topups(db, items)
    db.add(user)
    write_audit(
        db,
        ctx.user.id,
        "approve_topup",
        "wallet_topup_request",
        request_id,
        after={"status": "approved", "tokens": target.get("tokens"), "userId": target.get("userId")},
    )
    db.commit()
    db.refresh(user)
    return success(
        {"request": target, "wallet": _wallet_view(user), "transaction": transaction},
        message="Đã duyệt yêu cầu nạp token.",
    )


@router.post("/api/admin/wallet/topup-requests/{request_id}/reject")
def reject_topup_request(
    request_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    _require_super(ctx)
    raw = body if isinstance(body, dict) else {}
    reason = str(raw.get("reason") or "").strip()
    if not reason:
        raise_error(400, "Vui lòng nhập lý do từ chối.")
    items = _load_topups(db)
    target = next((item for item in items if item.get("id") == request_id), None)
    if not target:
        raise_error(404, "Không tìm thấy yêu cầu nạp token.")
    if target.get("status") != "pending":
        raise_error(400, "Yêu cầu nạp token đã được xử lý.")
    target["status"] = "rejected"
    target["note"] = reason
    target["reviewedBy"] = ctx.user.id
    target["reviewedAt"] = iso_or_none(utcnow())
    _save_topups(db, items)
    write_audit(
        db,
        ctx.user.id,
        "reject_topup",
        "wallet_topup_request",
        request_id,
        after={"status": "rejected", "reason": reason},
    )
    db.commit()
    return success(_enrich_topup(target, _users_by_id(db)), message="Đã từ chối yêu cầu nạp token.")
