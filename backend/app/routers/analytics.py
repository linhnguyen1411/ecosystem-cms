from collections import defaultdict
from datetime import timedelta

from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..responses import raise_error, success
from ..models import AffiliateLink, AffiliateProduct, AnalyticsEvent, utcnow
from ..services.affiliate_meta import get_all_link_meta, revenue_summary
from ..services.analytics import build_event_fields, event_provenance, record_event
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
        host=request.headers.get("host"),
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

@router.get("/api/analytics/affiliate-clicks")
def analytics_affiliate_clicks(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
    days: int = Query(default=30, ge=1, le=365),
    site_key: str = "bds",
):
    ctx.require_scope("property.distribute")
    end = utcnow()
    start = end - timedelta(days=days)
    query = db.query(AnalyticsEvent).filter(
        AnalyticsEvent.event_type == "affiliate_click",
        AnalyticsEvent.occurred_at >= start,
        AnalyticsEvent.occurred_at <= end,
    )
    if site_key and site_key != "all":
        query = query.filter(AnalyticsEvent.site_key == site_key)
    events = query.order_by(AnalyticsEvent.occurred_at.asc()).all()
    products = {row.id: row for row in db.query(AffiliateProduct).all()}
    links = {row.id: row for row in db.query(AffiliateLink).all()}
    link_meta_map = get_all_link_meta(db)
    by_link: dict[str, dict] = {}
    by_product: dict[str, int] = defaultdict(int)
    by_context: dict[str, int] = defaultdict(int)
    by_service: dict[str, dict] = defaultdict(lambda: {"clicks": 0, "real_clicks": 0, "sample_clicks": 0})
    for event in events:
        meta = event.meta if isinstance(event.meta, dict) else {}
        link_id = event.entity_id or ""
        link = links.get(link_id)
        product_id = meta.get("product_id") or (link.product_id if link else None)
        product_name = products[product_id].name if product_id in products else None
        context_key = meta.get("context_key") or (link.context_key if link else None) or ""
        slug = meta.get("slug") or (link.slug if link else "")
        link_meta = link_meta_map.get(link_id) or {}
        service_key = (
            meta.get("service_key")
            or link_meta.get("service_key")
            or "bds"
        )
        position = meta.get("position") or link_meta.get("position") or ""
        provenance = event_provenance(event)
        row = by_link.setdefault(
            link_id or slug,
            {
                "link_id": link_id,
                "slug": slug,
                "product_id": product_id,
                "product_name": product_name,
                "context_key": context_key or None,
                "service_key": service_key,
                "position": position,
                "clicks": 0,
                "real_clicks": 0,
                "sample_clicks": 0,
                "last_click_at": None,
            },
        )
        row["clicks"] += 1
        row[f"{provenance}_clicks"] += 1
        row["last_click_at"] = iso_or_none(event.occurred_at)
        by_product[str(product_id or "")] += 1
        by_context[context_key or ""] += 1
        bucket = by_service[service_key or "unknown"]
        bucket["clicks"] += 1
        bucket[f"{provenance}_clicks"] += 1

    revenue_by_link: dict[str, dict] = {}
    for link_id, row in by_link.items():
        meta = link_meta_map.get(link_id) or {}
        revenue_by_link[link_id] = revenue_summary(meta)
        row["commission_note"] = meta.get("commission_note") or ""
        row["revenue_note"] = meta.get("revenue_note") or ""
        summary = revenue_by_link[link_id]
        row["revenue_recorded"] = summary["revenue_recorded"]
        row["revenue_evidence_present"] = summary["revenue_evidence_present"]

    total_real = sum(1 for event in events if event_provenance(event) == "real")
    total_sample = len(events) - total_real
    return success(
        {
            "period": {
                "from": iso_or_none(start),
                "to": iso_or_none(end),
                "days": days,
                "site_key": site_key,
            },
            "total_clicks": len(events),
            "real_clicks": total_real,
            "sample_clicks": total_sample,
            "data_status": "real" if total_real else ("sample" if total_sample else "not_connected"),
            "by_link": sorted(by_link.values(), key=lambda item: (-item["clicks"], item["slug"] or "")),
            "by_product": [
                {
                    "product_id": product_id or None,
                    "product_name": products[product_id].name if product_id in products else "Không gắn sản phẩm",
                    "clicks": clicks,
                }
                for product_id, clicks in sorted(by_product.items(), key=lambda kv: -kv[1])
            ],
            "by_context": [
                {"context_key": key or None, "clicks": clicks}
                for key, clicks in sorted(by_context.items(), key=lambda kv: -kv[1])
            ],
            "by_service": [
                {"service_key": key, **value}
                for key, value in sorted(by_service.items(), key=lambda kv: (-kv[1]["clicks"], kv[0]))
            ],
        }
    )
