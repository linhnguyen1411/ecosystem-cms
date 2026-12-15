from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import raise_error, success
from ..services.analytics import build_event_fields, record_event
from ..services.common import iso_or_none
from ..services.reports import build_alerts, build_effectiveness, build_overview

router = APIRouter()


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip() or None
    return request.client.host if request.client else None


def _event_kwargs(request: Request, body: dict, base: dict | None = None) -> dict:
    return build_event_fields(
        body,
        user_agent=request.headers.get("user-agent"),
        referrer_header=request.headers.get("referer"),
        client_ip=_client_ip(request),
        query_params=request.query_params,
        base=base,
    )


def _serialize_recorded(event) -> dict:
    return {
        "id": event.id,
        "event_type": event.event_type,
        "entity_type": event.entity_type,
        "entity_id": event.entity_id,
        "recorded_at": iso_or_none(event.occurred_at),
    }


@router.post("/api/public/events")
def public_event(request: Request, body: dict = Body(default={}), db: Session = Depends(get_db)):
    fields = _event_kwargs(request, body)
    event = record_event(db, fields.pop("event_type"), **fields)
    db.commit()
    db.refresh(event)
    return success(_serialize_recorded(event))


@router.post("/api/public/events/batch")
def public_events_batch(
    request: Request, body: dict = Body(default={}), db: Session = Depends(get_db)
):
    events = body.get("events") if isinstance(body, dict) else None
    if not isinstance(events, list) or not events:
        raise_error(400, "Danh sách sự kiện không hợp lệ.")
    if len(events) > 50:
        raise_error(400, "Tối đa 50 sự kiện mỗi lần gửi.")
    base = {key: value for key, value in body.items() if key != "events"}
    recorded = []
    for item in events:
        if not isinstance(item, dict):
            raise_error(400, "Sự kiện không hợp lệ.")
        fields = _event_kwargs(request, item, base=base)
        event = record_event(db, fields.pop("event_type"), **fields)
        recorded.append(event)
    db.commit()
    for event in recorded:
        db.refresh(event)
    return success(
        {
            "recorded": len(recorded),
            "events": [_serialize_recorded(event) for event in recorded],
        }
    )


@router.get("/api/analytics/overview")
def analytics_overview(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    days: str | None = None,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    site_key: str = "bds",
):
    ctx.require_scope("property.distribute")
    data = build_overview(
        db, ctx, days_raw=days, from_raw=from_, to_raw=to, site_key=site_key
    )
    return success(data)


@router.get("/api/analytics/effectiveness")
def analytics_effectiveness(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    group_by: str = "property",
    entity_type: str | None = None,
    days: str | None = None,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = None,
    site_key: str = "bds",
    limit: str | None = None,
    channel: str | None = None,
):
    ctx.require_scope("property.distribute")
    data = build_effectiveness(
        db,
        ctx,
        group_by=entity_type or group_by,
        days_raw=days,
        from_raw=from_,
        to_raw=to,
        site_key=site_key,
        limit_raw=limit,
        channel=channel,
    )
    return success(data)


@router.get("/api/analytics/alerts")
def analytics_alerts(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    min_views: str | None = None,
    stale_days: str | None = None,
    days: str | None = None,
    limit: str | None = None,
):
    ctx.require_scope("property.distribute")
    data = build_alerts(
        db,
        ctx,
        min_views_raw=min_views,
        stale_days_raw=stale_days,
        days_raw=days,
        limit_raw=limit,
    )
    return success(data)
