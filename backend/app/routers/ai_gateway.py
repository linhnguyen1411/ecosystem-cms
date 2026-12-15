"""AI Gateway status/provider compatibility API matching the legacy admin page."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import raise_error, success
from ..services import ai_keys
from ..services.ai import generate_text, get_ai_provider_status, get_ai_runtime_summary
from ..services.settings import get_app_settings

router = APIRouter()

_LABELS = {"gemini": "Gemini", "kira": "Kira", "local": "Ollama (local)"}


def _provider_rows(db: Session) -> tuple[list[dict], dict]:
    settings = get_app_settings(db)
    statuses = get_ai_provider_status(settings)
    rows: list[dict] = []
    for index, item in enumerate(statuses):
        provider = item.get("provider")
        row_id = item.get("id") or provider
        ok = bool(item.get("ok"))
        if provider == "ollama":
            status = "idle"
            online = True
        else:
            status = "healthy" if ok else "unconfigured"
            online = ok
        endpoint = item.get("endpoint")
        if provider == "gemini" and not endpoint:
            endpoint = "https://generativelanguage.googleapis.com/v1beta"
        rows.append(
            {
                "id": row_id,
                "label": _LABELS.get(row_id, provider or row_id),
                "status": status,
                "online": online,
                "model": item.get("model") or "",
                "endpoint": endpoint,
                "quotaPercent": None,
                "latencyMs": None,
                "avgLatencyMs": None,
                "callsToday": 0,
                "successRate": 1,
                "errorRate": 0,
                "message": item.get("message") or "",
                "supportsVision": provider == "gemini",
                "priority": index + 1,
                "cost": {"inputPer1k": 0, "outputPer1k": 0, "note": "Theo gói nhà cung cấp"},
            }
        )
    summary = ai_keys.get_pool_summary(db)
    accounts = ai_keys.list_accounts(db)
    enabled_accounts = [acc for acc in accounts if acc.get("enabled")]
    percents = [
        float(acc["todayPercent"])
        for acc in enabled_accounts
        if isinstance(acc.get("todayPercent"), (int, float))
    ]
    pool_status = "healthy" if summary["available"] > 0 else ("degraded" if summary["enabled"] > 0 else "unconfigured")
    if summary["total"] > 0:
        errors = [str(acc.get("lastError") or "") for acc in enabled_accounts if acc.get("lastError")]
        message = f"{summary['available']}/{summary['enabled']} key khả dụng"
        if summary["exhausted"]:
            message += f", {summary['exhausted']} key hết hạn mức"
        if errors:
            message += f". Lỗi gần nhất: {errors[0][:120]}"
        model_text = ", ".join(
            sorted({str(acc.get("model") or "").strip() for acc in enabled_accounts if acc.get("model")})
        ) or "No model"
        rows.insert(
            0,
            {
                "id": "pool",
                "label": "Kho API Key AI",
                "status": pool_status,
                "online": summary["available"] > 0,
                "model": model_text,
                "endpoint": settings.get("site_url") or "local-pool",
                "quotaPercent": round(max(percents), 1) if percents else None,
                "latencyMs": None,
                "avgLatencyMs": None,
                "callsToday": 0,
                "successRate": 1,
                "errorRate": 0,
                "message": message,
                "supportsVision": False,
                "priority": 0,
                "cost": {"inputPer1k": 0, "outputPer1k": 0, "note": "Xoay vòng nhiều key theo hạn mức"},
            },
        )
    return rows, summary


def _briefing(rows: list[dict], summary: dict) -> str:
    lines = ["Trạng thái AI Gateway:"]
    for row in rows:
        lines.append(
            f"- {row['label']}: {row['status']} · model {row['model']} · {row['message']}"
        )
    lines.append(
        f"Kho API Key AI: {summary['available']} khả dụng / {summary['enabled']} bật / {summary['total']} tổng."
    )
    return "\n".join(lines)


@router.get("/api/ai-gateway/providers")
def ai_gateway_providers(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("agent.runtime")
    rows, _summary = _provider_rows(db)
    return success(rows)


@router.get("/api/ai-gateway/health")
def ai_gateway_health(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("agent.runtime")
    rows, _summary = _provider_rows(db)
    return success(rows)


@router.get("/api/ai-gateway/status")
def ai_gateway_status(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("agent.runtime")
    rows, summary = _provider_rows(db)
    runtime = get_ai_runtime_summary(db, get_app_settings(db))
    return success(
        {
            "text": _briefing(rows, summary),
            "providers": rows,
            "aiStatus": runtime["aiStatus"],
            "aiStatusLabel": runtime["aiStatusLabel"],
            "pool": runtime["pool"],
        }
    )


@router.post("/api/ai-gateway/chat")
def ai_gateway_chat(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("agent.runtime")
    if not ctx.scope_all:
        raise_error(403, "AI Gateway chat chỉ dành cho chủ hệ thống.")
    prompt = str((body or {}).get("prompt") or (body or {}).get("message") or "").strip()
    if not prompt:
        raise_error(400, "Vui lòng nhập prompt.")
    preferred = body.get("preferredProviders") if isinstance(body, dict) else None
    try:
        text = generate_text(
            db,
            "You are a helpful assistant for real estate operations.",
            prompt,
            temperature=float(body.get("temperature")) if isinstance(body.get("temperature"), (int, float)) else 0.2,
            preferred_providers=preferred if isinstance(preferred, list) else None,
        )
    except Exception as exc:  # noqa: BLE001
        raise_error(502, str(exc) or "AI Gateway chat thất bại.")
    return success({"text": text})
