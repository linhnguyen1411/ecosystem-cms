from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import raise_error, success
from ..services.audit import write_audit
from ..services.automations import list_automations, run_demo, toggle_automation

router = APIRouter()


@router.get("/api/automations")
def get_automations(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("automation.admin")
    return success(list_automations(db))


@router.post("/api/automations/{task_id}/toggle")
def toggle_automation_route(
    task_id: str,
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("automation.admin")
    try:
        task = toggle_automation(db, task_id)
    except KeyError:
        raise_error(404, "Không tìm thấy kịch bản tự động")
    write_audit(
        db,
        ctx.user.id,
        "toggle_automation",
        "automations",
        task["id"],
        after={"status": task["status"]},
    )
    db.commit()
    return success(task)


@router.post("/api/automations/run-demo")
def run_demo_route(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("automation.admin")
    tasks = run_demo(db, ctx.user.id)
    write_audit(
        db,
        ctx.user.id,
        "run_demo_automations",
        "automations",
        "all",
        after={"active": [item["id"] for item in tasks if item["status"] == "active"]},
    )
    db.commit()
    return success(tasks)
