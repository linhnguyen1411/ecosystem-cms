"""Rollup cơ bản theo giờ/ngày cho 6 metric lõi + affiliate_clicks (giai đoạn 1)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..hlcp_errors import HlcpError
from ..models import AnalyticsEvent, HlcpRollup, iso, utcnow
from .analytics import event_provenance
from .services_registry import SERVICE_KEYS

CORE_METRICS = (
    "visits",
    "page_views",
    "signups",
    "active_users",
    "conversions",
    "affiliate_clicks",
)

VIEW_EVENT_SET = {"page_view", "listing_view", "article_view"}

CONVERSION_EVENTS = {
    "bds": "lead_submit",
    "houseandlife": "lead_submit",
    "varena": "match_record",
    "iqkids": "signup",
    "nongsan": "order_submit",
    "giaitri": "game_complete",
}

FIRST_PARTY_OBJECT_TYPES = {"user", "account"}


def _event_time_column():
    return func.coalesce(AnalyticsEvent.received_at, AnalyticsEvent.occurred_at)


def _bucket_bounds(base: datetime, granularity: str) -> tuple[datetime, datetime]:
    if granularity == "hour":
        start = base.replace(minute=0, second=0, microsecond=0)
        return start, start + timedelta(hours=1)
    start = base.replace(hour=0, minute=0, second=0, microsecond=0)
    return start, start + timedelta(days=1)


def _bump_rollup(
    db: Session,
    service_key: str,
    granularity: str,
    bucket_start: datetime,
    metric: str,
    amount: int = 1,
) -> None:
    row = (
        db.query(HlcpRollup)
        .filter(
            HlcpRollup.service_key == service_key,
            HlcpRollup.granularity == granularity,
            HlcpRollup.bucket_start == bucket_start,
            HlcpRollup.metric == metric,
        )
        .first()
    )
    now = utcnow()
    if row is None:
        db.add(
            HlcpRollup(
                service_key=service_key,
                granularity=granularity,
                bucket_start=bucket_start,
                metric=metric,
                value=amount,
                updated_at=now,
            )
        )
        db.flush()
        return
    row.value = int(row.value or 0) + amount
    row.updated_at = now
    db.flush()


def _is_first_view_in_bucket(
    db: Session, event: AnalyticsEvent, bucket_start: datetime, bucket_end: datetime
) -> bool:
    has_session = bool(event.session_id)
    has_visitor = bool(event.visitor_id)
    if not has_session and not has_visitor:
        return False
    query = db.query(AnalyticsEvent.id).filter(
        AnalyticsEvent.site_key == event.site_key,
        AnalyticsEvent.event_type.in_(VIEW_EVENT_SET),
        _event_time_column() >= bucket_start,
        _event_time_column() < bucket_end,
    )
    if has_session:
        query = query.filter(AnalyticsEvent.session_id == event.session_id)
    else:
        query = query.filter(
            AnalyticsEvent.session_id.is_(None),
            AnalyticsEvent.visitor_id == event.visitor_id,
        )
    if event.id is not None:
        query = query.filter(AnalyticsEvent.id != event.id)
    return query.first() is None


def _is_first_entity_in_bucket(
    db: Session, event: AnalyticsEvent, bucket_start: datetime, bucket_end: datetime
) -> bool:
    if not event.entity_id:
        return False
    query = db.query(AnalyticsEvent.id).filter(
        AnalyticsEvent.site_key == event.site_key,
        AnalyticsEvent.entity_type == event.entity_type,
        AnalyticsEvent.entity_id == event.entity_id,
        _event_time_column() >= bucket_start,
        _event_time_column() < bucket_end,
    )
    if event.id is not None:
        query = query.filter(AnalyticsEvent.id != event.id)
    return query.first() is None


def record_event_rollup(db: Session, event: AnalyticsEvent, provenance: str) -> None:
    if provenance != "real":
        return
    if event.environment not in (None, "production"):
        return
    service_key = str(event.site_key or "")
    if service_key not in SERVICE_KEYS:
        return
    base_time = event.received_at or event.occurred_at
    if base_time is None:
        return
    event_type = str(event.event_type or "")
    for granularity in ("hour", "day"):
        start, end = _bucket_bounds(base_time, granularity)
        if event_type in VIEW_EVENT_SET:
            _bump_rollup(db, service_key, granularity, start, "page_views")
            if _is_first_view_in_bucket(db, event, start, end):
                _bump_rollup(db, service_key, granularity, start, "visits")
        if event_type == "signup":
            _bump_rollup(db, service_key, granularity, start, "signups")
        if event.entity_type in FIRST_PARTY_OBJECT_TYPES and event.entity_id:
            if _is_first_entity_in_bucket(db, event, start, end):
                _bump_rollup(db, service_key, granularity, start, "active_users")
        if event_type == CONVERSION_EVENTS.get(service_key):
            _bump_rollup(db, service_key, granularity, start, "conversions")
        if event_type == "affiliate_click":
            _bump_rollup(db, service_key, granularity, start, "affiliate_clicks")


def rollup_summary(db: Session, service_key: str, from_date: date, to_date: date) -> dict:
    start = datetime.combine(from_date, time.min)
    end = datetime.combine(to_date + timedelta(days=1), time.min)
    rows = (
        db.query(HlcpRollup.metric, func.coalesce(func.sum(HlcpRollup.value), 0))
        .filter(
            HlcpRollup.service_key == service_key,
            HlcpRollup.granularity == "day",
            HlcpRollup.bucket_start >= start,
            HlcpRollup.bucket_start < end,
        )
        .group_by(HlcpRollup.metric)
        .all()
    )
    totals = {str(metric): int(value or 0) for metric, value in rows}
    measured = bool(rows)
    if not measured:
        events = (
            db.query(AnalyticsEvent)
            .filter(
                AnalyticsEvent.site_key == service_key,
                _event_time_column() >= start,
                _event_time_column() < end,
            )
            .all()
        )
        measured = any(event_provenance(event) == "real" for event in events)
    metrics = {
        metric: (totals.get(metric, 0) if measured else None) for metric in CORE_METRICS
    }
    return {"measured": measured, "totals": totals, "metrics": metrics}


def _coerce_date(value, field: str) -> date:
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    text = str(value or "").strip()
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise HlcpError(
            400,
            "invalid_request",
            f"{field} must be YYYY-MM-DD",
        )


def build_summary_payload(db: Session, service_key: str, period_from, period_to) -> dict:
    key = str(service_key or "").strip().lower()
    if key not in SERVICE_KEYS:
        raise HlcpError(404, "not_found", "service not found")
    start_date = _coerce_date(period_from, "from")
    end_date = _coerce_date(period_to, "to")
    if end_date < start_date:
        raise HlcpError(400, "invalid_request", "to must be greater than or equal to from")
    if (end_date - start_date).days > 366:
        raise HlcpError(400, "invalid_request", "period must not exceed 366 days")
    summary = rollup_summary(db, key, start_date, end_date)
    return {
        "protocol": "hlcp/1",
        "service_key": key,
        "period_from": start_date.isoformat(),
        "period_to": end_date.isoformat(),
        "timezone": "Asia/Ho_Chi_Minh",
        "data_state": "real" if summary["measured"] else "not_connected",
        "updated_at": iso(utcnow()),
        "metrics": summary["metrics"],
    }
