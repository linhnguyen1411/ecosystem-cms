from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import success
from ..services.bds_source import get_source_config, reconcile_with_source, source_status

router = APIRouter()


@router.get("/api/integrations/bds-source/status")
def bds_source_status(ctx: AuthContext = Depends(get_current_auth)):
    ctx.require_scope("settings.system")
    return success(source_status(get_source_config()))


@router.get("/api/integrations/bds-source/reconcile")
def bds_source_reconcile(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    days: int = Query(default=30, ge=1, le=365),
    sample_limit: int = Query(default=20, ge=1, le=100),
):
    ctx.require_scope("settings.system")
    report = reconcile_with_source(
        db,
        config=get_source_config(),
        days=days,
        sample_limit=sample_limit,
    )
    return success(report)
