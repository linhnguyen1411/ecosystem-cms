from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import success
from ..services.sale_workspace import build_sale_workspace
from ..services.sales import (
    admin_verify_phone,
    approve_sale_profile,
    list_sales_profiles,
    reject_sale_profile,
    sale_limits_for,
    send_phone_code,
    serialize_sale_profile,
    submit_sale_profile,
    update_sale_profile,
    verify_phone_code,
)

router = APIRouter()


@router.get("/api/sales/profile")
def my_sale_profile(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return success(serialize_sale_profile(db, ctx.user))


@router.put("/api/sales/profile")
def update_my_sale_profile(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return success(update_sale_profile(db, ctx.user, body))


@router.post("/api/sales/profile/submit")
def submit_my_sale_profile(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return success(submit_sale_profile(db, ctx, ctx.user))


@router.post("/api/sales/phone/send-code")
def send_my_phone_code(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return success(send_phone_code(db, ctx, ctx.user))


@router.post("/api/sales/phone/verify")
def verify_my_phone(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return success(verify_phone_code(db, ctx, ctx.user, body.get("code")))


@router.get("/api/sales/limits")
def my_sale_limits(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return success(sale_limits_for(db, ctx.user))


@router.get("/api/sales/workspace")
def my_sale_workspace(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return success(build_sale_workspace(db, ctx.user))


@router.get("/api/sales")
def list_sales_route(
    request: Request,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    params = request.query_params
    status_filter = str(params.get("status") or "").strip() or None
    search = str(params.get("search") or "").strip() or None
    return success(
        list_sales_profiles(db, ctx, status_filter=status_filter, search=search)
    )


@router.post("/api/sales/{user_id}/approve")
def approve_sale_route(
    user_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return success(approve_sale_profile(db, ctx, user_id))


@router.post("/api/sales/{user_id}/reject")
def reject_sale_route(
    user_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return success(reject_sale_profile(db, ctx, user_id, body))


@router.post("/api/sales/{user_id}/verify-phone")
def verify_sale_phone_route(
    user_id: str,
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    return success(admin_verify_phone(db, ctx, user_id, body))
