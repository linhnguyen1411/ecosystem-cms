from collections import Counter, defaultdict
from datetime import timedelta

from sqlalchemy.orm import Session

from ..models import AnalyticsEvent, Article, CrmCustomer, Lead, Property, User, UtilityTool, utcnow
from ..responses import raise_error
from .analytics import (
    CONTACT_EVENT_TYPES,
    channel_from_event,
    is_view_event,
    source_from_event,
)
from .common import iso_or_none, parse_iso_datetime
from .customers import customer_access_resource
from .properties import property_access_resource
from .utilities import DEFAULT_UTILITY_TOOLS

GROUP_ALIASES = {
    "listing": "property",
    "property": "property",
    "sale": "sale",
    "article": "article",
    "utility": "utility",
    "channel": "channel",
    "source": "source",
    "campaign": "campaign",
    "page": "page",
    "content": "page",
}
ALLOWED_GROUPS = {"property", "sale", "article", "utility", "channel", "source", "campaign", "page"}
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


def _parse_days(raw, default: int = 30) -> int:
    if raw in (None, ""):
        return default
    try:
        value = int(float(str(raw)))
    except (TypeError, ValueError):
        raise_error(400, "Số ngày phải là số nguyên hợp lệ.")
    if value < 1 or value > 365:
        raise_error(400, "Số ngày phải từ 1 đến 365.")
    return value


def _parse_clamp(raw, label: str, default: int, minimum: int, maximum: int) -> int:
    if raw in (None, ""):
        return default
    try:
        value = int(float(str(raw)))
    except (TypeError, ValueError):
        raise_error(400, f"{label} phải là số nguyên hợp lệ.")
    if value < minimum or value > maximum:
        raise_error(400, f"{label} phải từ {minimum} đến {maximum}.")
    return value


def _parse_period(days_raw=None, from_raw=None, to_raw=None) -> tuple:
    days = _parse_days(days_raw)
    end = parse_iso_datetime(to_raw) if to_raw else utcnow()
    if end is None:
        raise_error(400, "Thời gian kết thúc không hợp lệ.")
    start = parse_iso_datetime(from_raw) if from_raw else end - timedelta(days=days)
    if start is None:
        raise_error(400, "Thời gian bắt đầu không hợp lệ.")
    if start > end:
        raise_error(400, "Khoảng thời gian không hợp lệ.")
    return start, end


def _period_payload(start, end, site_key: str) -> dict:
    return {
        "from": iso_or_none(start),
        "to": iso_or_none(end),
        "site_key": site_key,
    }


def accessible_property_ids(db: Session, ctx) -> set[str] | None:
    if ctx.scope_for("property.distribute") == "all":
        return None
    ids: set[str] = set()
    for prop in db.query(Property).all():
        if ctx.can_access(property_access_resource(prop), "property.distribute"):
            ids.add(prop.id)
    return ids


def _load_events(
    db: Session,
    ctx,
    *,
    start,
    end,
    site_key: str = "bds",
    accessible_ids: set[str] | None = None,
    use_access_scope: bool = True,
) -> list[AnalyticsEvent]:
    query = db.query(AnalyticsEvent).filter(
        AnalyticsEvent.occurred_at >= start,
        AnalyticsEvent.occurred_at <= end,
    )
    if site_key and site_key != "all":
        query = query.filter(AnalyticsEvent.site_key == site_key)
    events = query.order_by(AnalyticsEvent.occurred_at.asc(), AnalyticsEvent.id.asc()).all()
    if not use_access_scope:
        return events
    ids = accessible_property_ids(db, ctx) if accessible_ids is None else accessible_ids
    if ids is None:
        return events
    filtered: list[AnalyticsEvent] = []
    for event in events:
        meta = event.meta if isinstance(event.meta, dict) else {}
        if event.entity_type == "property":
            if event.entity_id in ids:
                filtered.append(event)
            continue
        property_ref = meta.get("property_id") or meta.get("propertyId")
        if property_ref and str(property_ref) not in ids:
            continue
        filtered.append(event)
    return filtered


def _property_ref(event: AnalyticsEvent) -> str | None:
    if event.entity_type == "property" and event.entity_id:
        return str(event.entity_id)
    meta = event.meta if isinstance(event.meta, dict) else {}
    value = meta.get("property_id") or meta.get("propertyId")
    return str(value) if value else None


def _article_ref(event: AnalyticsEvent) -> str | None:
    if event.entity_type == "article" and event.entity_id:
        return str(event.entity_id)
    meta = event.meta if isinstance(event.meta, dict) else {}
    value = meta.get("article_id") or meta.get("articleId")
    return str(value) if value else None


def _utility_ref(event: AnalyticsEvent) -> str | None:
    if event.entity_type == "utility" and event.entity_id:
        return str(event.entity_id)
    meta = event.meta if isinstance(event.meta, dict) else {}
    value = meta.get("tool_key") or meta.get("tool_id") or meta.get("utility_key")
    if value:
        return str(value)
    if event.event_type == "utility_use" and event.entity_id:
        return str(event.entity_id)
    return None


def _bump(bucket: dict, event: AnalyticsEvent) -> None:
    bucket["events"] += 1
    view = is_view_event(event.event_type)
    if view:
        bucket["views"] += 1
    else:
        bucket["actions"] += 1
    if event.event_type == "lead_submit":
        bucket["leads"] += 1
    if event.event_type == "call_click":
        bucket["call_clicks"] += 1
    if event.event_type == "zalo_click":
        bucket["zalo_clicks"] += 1
    if event.event_type == "utility_use":
        bucket["utility_uses"] += 1


def _new_bucket() -> dict:
    return {
        "events": 0,
        "views": 0,
        "actions": 0,
        "leads": 0,
        "lead_records": 0,
        "crm_customers": 0,
        "call_clicks": 0,
        "zalo_clicks": 0,
        "utility_uses": 0,
    }


def _visible_leads_in_period(db: Session, ctx, start, end) -> list[Lead]:
    if ctx.scope_for("investor_leads") == "none":
        return []
    rows = (
        db.query(Lead)
        .filter(Lead.created_at >= start, Lead.created_at <= end)
        .all()
    )
    if ctx.scope_for("investor_leads") == "all" or ctx.resolved.role_key == "super_admin":
        return rows
    return [
        row
        for row in rows
        if ctx.user.id in (row.assigned_member_ids or []) or row.assigned_sale_id == ctx.user.id
    ]


def _visible_customers_in_period(db: Session, ctx, start, end) -> list[CrmCustomer]:
    if ctx.scope_for("crm") == "none":
        return []
    rows = (
        db.query(CrmCustomer)
        .filter(CrmCustomer.created_at >= start, CrmCustomer.created_at <= end)
        .all()
    )
    return [row for row in rows if ctx.can_access(customer_access_resource(row), "crm")]


def _with_rates(bucket: dict) -> dict:
    views = bucket.get("views", 0)
    contacts = bucket.get("call_clicks", 0) + bucket.get("zalo_clicks", 0) + bucket.get("leads", 0)
    result = dict(bucket)
    result["contacts"] = contacts
    result["contact_rate"] = round(contacts / views, 4) if views else 0
    result["lead_rate"] = round(bucket.get("leads", 0) / views, 4) if views else 0
    result["score"] = round(bucket.get("leads", 0) * 10 + contacts * 2 + bucket.get("actions", 0), 2)
    return result


def _list_from_map(mapping: dict[str, dict], key_name: str, *, limit: int | None = None) -> list[dict]:
    items = []
    for key, bucket in mapping.items():
        item = {key_name: key}
        item.update(_with_rates(bucket))
        items.append(item)
    items.sort(key=lambda item: (-item["events"], -item["leads"], str(item[key_name])))
    return items[:limit] if limit else items


def build_overview(
    db: Session,
    ctx,
    *,
    days_raw=None,
    from_raw=None,
    to_raw=None,
    site_key: str = "bds",
) -> dict:
    start, end = _parse_period(days_raw, from_raw, to_raw)
    events = _load_events(db, ctx, start=start, end=end, site_key=site_key)

    totals = _new_bucket()
    by_event_type: Counter = Counter()
    by_day: dict[str, dict] = defaultdict(_new_bucket)
    by_source: dict[str, dict] = defaultdict(_new_bucket)
    by_channel: dict[str, dict] = defaultdict(_new_bucket)
    by_page: dict[str, dict] = defaultdict(_new_bucket)
    by_property: dict[str, dict] = defaultdict(_new_bucket)
    by_utility: dict[str, dict] = defaultdict(_new_bucket)
    by_article: dict[str, dict] = defaultdict(_new_bucket)
    visitors: set[str] = set()

    for event in events:
        _bump(totals, event)
        by_event_type[event.event_type] += 1
        day_key = event.occurred_at.date().isoformat()
        _bump(by_day[day_key], event)
        _bump(by_source[source_from_event(event)], event)
        _bump(by_channel[channel_from_event(event)], event)
        _bump(by_page[str(event.page_path or "(không rõ)")], event)
        prop_id = _property_ref(event)
        if prop_id:
            _bump(by_property[prop_id], event)
        utility_key = _utility_ref(event)
        if utility_key:
            _bump(by_utility[utility_key], event)
        article_id = _article_ref(event)
        if article_id:
            _bump(by_article[article_id], event)
        visitor = event.session_id or event.visitor_id
        if visitor:
            visitors.add(str(visitor))

    visible_leads = _visible_leads_in_period(db, ctx, start, end)
    visible_customers = _visible_customers_in_period(db, ctx, start, end)
    visible_lead_ids = {lead.id for lead in visible_leads}
    for lead in visible_leads:
        day_key = lead.created_at.date().isoformat()
        by_day.setdefault(day_key, _new_bucket())["lead_records"] += 1
    for customer in visible_customers:
        day_key = customer.created_at.date().isoformat()
        by_day.setdefault(day_key, _new_bucket())["crm_customers"] += 1

    unmatched_event_leads = 0
    for event in events:
        if event.event_type != "lead_submit":
            continue
        meta = event.meta if isinstance(event.meta, dict) else {}
        lead_id = meta.get("lead_id") or meta.get("leadId")
        if not lead_id or str(lead_id) not in visible_lead_ids:
            unmatched_event_leads += 1
    totals["lead_records"] = len(visible_leads)
    totals["crm_customers"] = len(visible_customers)
    totals["leads"] = len(visible_leads) + unmatched_event_leads

    day_series = []
    cursor = start.date()
    end_date = end.date()
    if (end_date - cursor).days > 366:
        cursor = end_date - timedelta(days=366)
    while cursor <= end_date:
        key = cursor.isoformat()
        bucket = by_day.get(key) or _new_bucket()
        day_series.append({"date": key, **_with_rates(bucket)})
        cursor += timedelta(days=1)

    property_ids = list(by_property.keys())
    property_rows = (
        db.query(Property).filter(Property.id.in_(property_ids)).all() if property_ids else []
    )
    property_map = {prop.id: prop for prop in property_rows}
    top_properties = []
    for prop_id, bucket in by_property.items():
        prop = property_map.get(prop_id)
        item = {"property_id": prop_id}
        item.update(_with_rates(bucket))
        item.update(
            {
                "title": prop.title if prop else None,
                "slug": prop.slug if prop else None,
                "status": prop.status if prop else None,
            }
        )
        top_properties.append(item)
    top_properties.sort(key=lambda item: (-item["views"], -item["leads"], -item["events"]))
    top_properties = top_properties[:10]

    utility_keys = list(by_utility.keys())
    tool_rows = (
        db.query(UtilityTool).filter(UtilityTool.key.in_(utility_keys)).all() if utility_keys else []
    )
    tool_names = {
        key: spec["name"] for key, spec in DEFAULT_UTILITY_TOOLS.items()
    }
    tool_names.update({row.key: row.name for row in tool_rows})
    top_utilities = []
    for key, bucket in by_utility.items():
        item = {"tool_key": key, "name": tool_names.get(key, key)}
        item.update(_with_rates(bucket))
        top_utilities.append(item)
    top_utilities.sort(key=lambda item: (-item["utility_uses"], -item["events"]))
    top_utilities = top_utilities[:10]

    article_ids = list(by_article.keys())
    article_rows = (
        db.query(Article).filter(Article.id.in_(article_ids)).all() if article_ids else []
    )
    article_map = {row.id: row for row in article_rows}
    top_articles = []
    for article_id, bucket in by_article.items():
        article = article_map.get(article_id)
        item = {"article_id": article_id}
        item.update(_with_rates(bucket))
        item.update(
            {
                "title": article.title if article else None,
                "slug": article.slug if article else None,
                "status": article.status if article else None,
            }
        )
        top_articles.append(item)
    top_articles.sort(key=lambda item: (-item["views"], -item["leads"], -item["events"]))
    top_articles = top_articles[:10]

    totals_payload = _with_rates(totals)
    totals_payload["visitors"] = len(visitors)

    return {
        "period": _period_payload(start, end, site_key),
        "totals": totals_payload,
        "by_event_type": [
            {"event_type": key, "count": count}
            for key, count in sorted(by_event_type.items(), key=lambda pair: (-pair[1], pair[0]))
        ],
        "by_day": day_series,
        "by_source": _list_from_map(by_source, "source", limit=20),
        "by_channel": _list_from_map(by_channel, "channel", limit=20),
        "by_page": [
            {"page_path": item["page_path"], **{k: v for k, v in item.items() if k != "page_path"}}
            for item in _list_from_map(by_page, "page_path", limit=20)
        ],
        "top_properties": top_properties,
        "top_utilities": top_utilities,
        "top_articles": top_articles,
    }


def build_effectiveness(
    db: Session,
    ctx,
    *,
    group_by: str = "property",
    days_raw=None,
    from_raw=None,
    to_raw=None,
    site_key: str = "bds",
    limit_raw=None,
    channel: str | None = None,
) -> dict:
    raw_group = str(group_by or "property").strip().lower()
    resolved_group = GROUP_ALIASES.get(raw_group, raw_group)
    if resolved_group not in ALLOWED_GROUPS:
        raise_error(400, "Nhóm báo cáo không hợp lệ.")
    limit = _parse_clamp(limit_raw, "Giới hạn", 50, 1, 200)
    start, end = _parse_period(days_raw, from_raw, to_raw)
    events = _load_events(db, ctx, start=start, end=end, site_key=site_key)
    channel_filter = str(channel or "").strip().lower()
    if channel_filter:
        events = [event for event in events if channel_from_event(event) == channel_filter]

    buckets: dict[str, dict] = defaultdict(_new_bucket)

    if resolved_group == "sale":
        user_roles = {row.id: row.role for row in db.query(User).all()}
        prop_sales: dict[str, str] = {}
        for prop in db.query(Property).all():
            sale_id = prop.assigned_sale_id
            if not sale_id and prop.owner_user_id:
                if user_roles.get(prop.owner_user_id) not in ("super_admin", "owner"):
                    sale_id = prop.owner_user_id
            prop_sales[prop.id] = sale_id or "unassigned"
        for event in events:
            prop_id = _property_ref(event)
            if not prop_id:
                continue
            key = prop_sales.get(prop_id, "unassigned")
            _bump(buckets[key], event)
    else:
        for event in events:
            key: str | None
            if resolved_group == "property":
                key = _property_ref(event)
            elif resolved_group == "article":
                key = _article_ref(event)
            elif resolved_group == "utility":
                key = _utility_ref(event)
            elif resolved_group == "channel":
                key = channel_from_event(event)
            elif resolved_group == "source":
                key = source_from_event(event)
            elif resolved_group == "campaign":
                meta = event.meta if isinstance(event.meta, dict) else {}
                key = str(event.utm_campaign or meta.get("campaign") or "none")
            else:
                key = str(event.page_path or "(không rõ)")
            if key is None or key == "":
                continue
            _bump(buckets[key], event)

    keys = list(buckets.keys())
    titles: dict[str, dict] = {}
    if resolved_group == "property":
        rows = db.query(Property).filter(Property.id.in_(keys)).all() if keys else []
        titles = {
            row.id: {
                "title": row.title,
                "slug": row.slug,
                "status": row.status,
                "assigned_sale_id": row.assigned_sale_id,
            }
            for row in rows
        }
    elif resolved_group == "article":
        rows = db.query(Article).filter(Article.id.in_(keys)).all() if keys else []
        titles = {
            row.id: {"title": row.title, "slug": row.slug, "status": row.status} for row in rows
        }
    elif resolved_group == "utility":
        rows = db.query(UtilityTool).filter(UtilityTool.key.in_(keys)).all() if keys else []
        tool_names = {key: spec["name"] for key, spec in DEFAULT_UTILITY_TOOLS.items()}
        tool_names.update({row.key: row.name for row in rows})
        titles = {key: {"title": tool_names.get(key, key)} for key in keys}
    elif resolved_group == "sale":
        rows = db.query(User).filter(User.id.in_(keys)).all() if keys else []
        titles = {
            row.id: {"title": row.name or row.email or row.id, "email": row.email} for row in rows
        }

    items = []
    for key, bucket in buckets.items():
        item = {"key": key}
        item.update(_with_rates(bucket))
        if key in titles:
            item.update(titles[key])
        elif resolved_group == "sale" and key == "unassigned":
            item["title"] = "Chưa gán sale"
        items.append(item)
    items.sort(key=lambda item: (-item["score"], -item["views"], -item["leads"], str(item["key"])))
    return {
        "period": _period_payload(start, end, site_key),
        "group_by": resolved_group,
        "limit": limit,
        "items": items[:limit],
    }


def build_alerts(
    db: Session,
    ctx,
    *,
    min_views_raw=None,
    stale_days_raw=None,
    days_raw=None,
    limit_raw=None,
) -> dict:
    min_views = _parse_clamp(min_views_raw, "Ngưỡng lượt xem", 10, 1, 1_000_000)
    stale_days = _parse_clamp(stale_days_raw, "Số ngày chưa cập nhật", 30, 1, 365)
    days = _parse_days(days_raw)
    limit = _parse_clamp(limit_raw, "Giới hạn", 100, 1, 200)
    now = utcnow()
    start = now - timedelta(days=days)

    scope_ids = accessible_property_ids(db, ctx)
    props = db.query(Property).all()
    if scope_ids is not None:
        props = [prop for prop in props if prop.id in scope_ids]

    events = _load_events(
        db,
        ctx,
        start=start,
        end=now,
        site_key="bds",
        accessible_ids=scope_ids,
    )
    views_by_prop: Counter = Counter()
    contacts_by_prop: Counter = Counter()
    leads_by_prop: Counter = Counter()
    for event in events:
        prop_id = _property_ref(event)
        if not prop_id:
            continue
        if is_view_event(event.event_type):
            views_by_prop[prop_id] += 1
        if event.event_type in CONTACT_EVENT_TYPES:
            contacts_by_prop[prop_id] += 1
        if event.event_type == "lead_submit":
            leads_by_prop[prop_id] += 1

    lead_rows = (
        db.query(Lead)
        .filter(Lead.created_at >= start, Lead.property_id.isnot(None))
        .all()
    )
    leads_by_property = Counter(str(row.property_id) for row in lead_rows)

    alerts = []
    for prop in props:
        views = max(int(prop.view_count or 0), int(views_by_prop.get(prop.id, 0)))
        contacts = (
            int(prop.contact_count or 0)
            + int(contacts_by_prop.get(prop.id, 0))
            + int(leads_by_property.get(prop.id, 0))
        )
        expired_at = prop.expires_at
        expired = prop.status == "expired" or (
            expired_at is not None and expired_at < now and prop.status in ("available", "expired")
        )
        if prop.status == "available" and views >= min_views and contacts == 0:
            alerts.append(
                {
                    "type": "high_views_no_contact",
                    "severity": "warning",
                    "property_id": prop.id,
                    "title": prop.title,
                    "slug": prop.slug,
                    "message": f"Tin có {views} lượt xem nhưng chưa ghi nhận liên hệ nào trong {days} ngày.",
                    "metrics": {
                        "views": views,
                        "contacts": contacts,
                        "leads_in_window": int(leads_by_prop.get(prop.id, 0)),
                        "price": float(prop.price or 0),
                    },
                }
            )
        if expired and views > 0:
            days_expired = None
            if expired_at is not None:
                days_expired = max(0, (now - expired_at).days)
            alerts.append(
                {
                    "type": "expired_with_traffic",
                    "severity": "error",
                    "property_id": prop.id,
                    "title": prop.title,
                    "slug": prop.slug,
                    "message": f"Tin đã hết hạn nhưng vẫn có {views} lượt xem; nên gia hạn hoặc cập nhật trạng thái.",
                    "metrics": {
                        "views": views,
                        "status": prop.status,
                        "expires_at": iso_or_none(expired_at),
                        "days_expired": days_expired,
                    },
                }
            )
        if prop.status == "available" and prop.updated_at is not None:
            days_since_update = max(0, (now - prop.updated_at).days)
            if days_since_update >= stale_days:
                alerts.append(
                    {
                        "type": "stale_price",
                        "severity": "info",
                        "property_id": prop.id,
                        "title": prop.title,
                        "slug": prop.slug,
                        "message": f"Tin chưa cập nhật {days_since_update} ngày; nên kiểm tra lại giá và thông tin.",
                        "metrics": {
                            "days_since_update": days_since_update,
                            "views": views,
                            "price": float(prop.price or 0),
                        },
                    }
                )

    alerts.sort(
        key=lambda item: (
            SEVERITY_ORDER.get(item["severity"], 9),
            -int(item["metrics"].get("views") or 0),
            str(item["property_id"]),
        )
    )
    counts = Counter(item["type"] for item in alerts)
    return {
        "generated_at": iso_or_none(now),
        "filters": {"min_views": min_views, "stale_days": stale_days, "days": days},
        "counts": dict(counts),
        "total": len(alerts),
        "alerts": alerts[:limit],
    }
