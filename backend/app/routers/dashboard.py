from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import AuthContext, get_current_auth
from ..models import (
    Article,
    CrmCustomer,
    Entitlement,
    Lead,
    Notification,
    Property,
    TeamMember,
    utcnow,
)
from ..responses import raise_error, success
from ..services.ai import get_ai_runtime_summary
from ..services.common import iso_or_none
from ..services.customers import customer_access_resource
from ..services.settings import get_app_settings
from ..services.properties import (
    property_access_resource,
    sale_status_for,
)

router = APIRouter()


def _can_see_lead(ctx: AuthContext, lead: Lead) -> bool:
    if ctx.scope_for("investor_leads") == "all":
        return True
    if ctx.resolved.role_key == "super_admin":
        return True
    assigned = lead.assigned_member_ids or []
    return ctx.user.id in assigned or lead.assigned_sale_id == ctx.user.id


def _visible_properties(db: Session, ctx: AuthContext) -> list[Property]:
    if ctx.scope_for("property.read") == "none":
        return []
    rows = db.query(Property).all()
    return [prop for prop in rows if ctx.can_access(property_access_resource(prop), "property.read")]


def _visible_customers(db: Session, ctx: AuthContext) -> list[CrmCustomer]:
    if ctx.scope_for("crm") == "none":
        return []
    rows = db.query(CrmCustomer).all()
    return [row for row in rows if ctx.can_access(customer_access_resource(row), "crm")]


def _visible_leads(db: Session, ctx: AuthContext) -> list[Lead]:
    if ctx.scope_for("investor_leads") == "none":
        return []
    rows = db.query(Lead).order_by(Lead.created_at.desc(), Lead.id.desc()).all()
    return [row for row in rows if _can_see_lead(ctx, row)]


def _is_open_lead(lead: Lead) -> bool:
    return lead.status != "converted_to_customer" and not lead.converted_customer_id


def _portal(ctx: AuthContext) -> str:
    return "admin" if ctx.resolved.role_key == "super_admin" else "my"


def _snapshot_metric(
    metric_id: str,
    title: str,
    value: int,
    href: str,
) -> dict:
    return {
        "id": metric_id,
        "title": title,
        "value": str(value),
        "valueNumeric": value,
        "trendVsYesterday": None,
        "trendVs7d": None,
        "trendDirection": None,
        "href": href,
        "hasData": value > 0,
    }


@router.get("/api/dashboard")
def get_dashboard(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    portal = _portal(ctx)
    properties = _visible_properties(db, ctx)
    available_properties = [
        prop for prop in properties if sale_status_for(prop.status) == "available"
    ]
    has_distribute = ctx.scope_for("property.distribute") != "none"
    pending_properties = 0
    if has_distribute:
        pending_properties = sum(
            1
            for prop in properties
            if prop.status == "pending"
            and ctx.can_access(property_access_resource(prop), "property.distribute")
        )
    customers = _visible_customers(db, ctx)
    leads = [lead for lead in _visible_leads(db, ctx) if _is_open_lead(lead)]
    has_blog = ctx.scope_for("seo_blog.admin") != "none"
    published_posts = (
        db.query(Article).filter(Article.status == "published").count() if has_blog else 0
    )
    unread_notifications = (
        db.query(Notification)
        .filter(Notification.user_id == ctx.user.id, Notification.read_at.is_(None))
        .count()
    )

    snapshot: list[dict] = [
        _snapshot_metric(
            "properties",
            "Tin đang bán",
            len(available_properties),
            f"/{portal}/properties",
        ),
        _snapshot_metric(
            "crm",
            "Khách hàng CRM",
            len(customers),
            f"/{portal}/crm",
        ),
        _snapshot_metric(
            "investorLeads",
            "Lead nhà đầu tư",
            len(leads),
            f"/{portal}/investor-leads",
        ),
        _snapshot_metric(
            "notifications",
            "Thông báo chưa đọc",
            unread_notifications,
            f"/{portal}/profile",
        ),
    ]
    if has_distribute:
        snapshot.append(
            _snapshot_metric(
                "pendingModeration",
                "Tin chờ duyệt",
                pending_properties,
                f"/{portal}/moderation",
            )
        )
    if has_blog:
        snapshot.append(
            _snapshot_metric(
                "posts",
                "Bài viết đã đăng",
                published_posts,
                "/admin/seo/posts",
            )
        )

    summary_parts = [f"Có {len(available_properties)} tin đang bán trong phạm vi của bạn."]
    if len(customers):
        summary_parts.append(f"{len(customers)} khách hàng CRM.")
    if len(leads):
        summary_parts.append(f"{len(leads)} lead nhà đầu tư đang chờ xử lý.")
    if pending_properties:
        summary_parts.append(f"{pending_properties} tin đang chờ kiểm duyệt.")
    if unread_notifications:
        summary_parts.append(f"{unread_notifications} thông báo chưa đọc.")
    summary = " ".join(summary_parts)

    insights: list[str] = []
    if pending_properties:
        insights.append(f"Có {pending_properties} tin đang chờ kiểm duyệt.")
    if len(leads):
        insights.append(f"Có {len(leads)} lead nhà đầu tư chưa được chuyển đổi.")
    if unread_notifications:
        insights.append(f"Bạn có {unread_notifications} thông báo chưa đọc.")
    if not insights:
        insights.append("Chưa có dữ liệu vận hành nổi bật trong phạm vi của bạn.")

    recommendations: list[dict] = []
    if len(leads):
        recommendations.append(
            {
                "id": "rec-leads",
                "action": "Xử lý lead nhà đầu tư",
                "detail": f"{len(leads)} lead đang chờ liên hệ",
                "href": f"/{portal}/investor-leads",
            }
        )
    if pending_properties:
        recommendations.append(
            {
                "id": "rec-moderation",
                "action": "Duyệt tin chờ kiểm duyệt",
                "detail": f"{pending_properties} tin cần xem xét",
                "href": f"/{portal}/moderation",
            }
        )
    if len(customers):
        recommendations.append(
            {
                "id": "rec-crm",
                "action": "Chăm sóc khách hàng CRM",
                "detail": f"{len(customers)} khách hàng trong phạm vi của bạn",
                "href": f"/{portal}/crm",
            }
        )

    attention: list[dict] = []
    if pending_properties:
        attention.append(
            {
                "severity": "warning",
                "text": f"{pending_properties} tin đang chờ kiểm duyệt.",
                "href": f"/{portal}/moderation",
            }
        )
    if unread_notifications:
        attention.append(
            {
                "severity": "info",
                "text": f"{unread_notifications} thông báo chưa đọc.",
                "href": f"/{portal}/profile",
            }
        )
    if not attention:
        attention.append(
            {
                "severity": "info",
                "text": "Không có cảnh báo cần xử lý.",
                "href": f"/{portal}/dashboard",
            }
        )

    quick_actions: list[dict] = [
        {"label": "Tin đăng", "href": f"/{portal}/properties"},
    ]
    if ctx.scope_for("crm") != "none":
        quick_actions.append({"label": "CRM", "href": f"/{portal}/crm"})
    if ctx.scope_for("investor_leads") != "none":
        quick_actions.append(
            {"label": "Lead nhà đầu tư", "href": f"/{portal}/investor-leads"}
        )
    if ctx.resolved.role_key in ("super_admin", "team_lead"):
        quick_actions.append(
            {"label": "Short link", "href": f"/{portal}/short-links"}
        )
    if has_blog:
        quick_actions.append({"label": "Bài viết SEO", "href": "/admin/seo/posts"})

    ai_runtime = get_ai_runtime_summary(db, get_app_settings(db))

    data = {
        "version": "h052_executive_command",
        "generatedAt": iso_or_none(utcnow()),
        "summary": summary,
        "hero": {
            "aiStatus": ai_runtime["aiStatus"],
            "aiStatusLabel": ai_runtime["aiStatusLabel"],
            "businessHealth": None,
            "todayGoal": None,
            "expectedRevenueTy": None,
            "currentCampaign": None,
            "confidence": None,
        },
        "snapshot": snapshot,
        "insights": insights,
        "recommendations": recommendations,
        "attention": attention,
        "quickActions": quick_actions,
        "kpis": [],
    }
    return success(data)


@router.get("/api/navigation-counts")
def navigation_counts(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    properties_count = len(_visible_properties(db, ctx))
    crm_count = len(_visible_customers(db, ctx))
    investor_leads_count = (
        sum(1 for lead in _visible_leads(db, ctx) if _is_open_lead(lead))
    )
    posts_count = (
        db.query(Article).count() if ctx.scope_for("seo_blog.admin") != "none" else 0
    )
    notifications_count = (
        db.query(Notification)
        .filter(Notification.user_id == ctx.user.id, Notification.read_at.is_(None))
        .count()
    )
    return success(
        {
            "crm": crm_count,
            "properties": properties_count,
            "posts": posts_count,
            "pendingInbox": 0,
            "leadIntelligence": 0,
            "investorLeads": investor_leads_count,
            "externalInventory": 0,
            "notifications": notifications_count,
            "jobs": 0,
            "sources": 0,
            "websiteChat": 0,
            "chatHistory": 0,
        }
    )


def _license_entitlement(db: Session, ctx: AuthContext) -> tuple[str, list[str], str | None]:
    if ctx.resolved.role_key == "super_admin":
        return "platform_root", ["*"], None
    now = utcnow()
    rows = (
        db.query(Entitlement)
        .filter(
            Entitlement.subject_type == "user",
            Entitlement.subject_id == ctx.user.id,
            Entitlement.starts_at <= now,
            Entitlement.expires_at > now,
        )
        .order_by(Entitlement.expires_at.desc())
        .all()
    )
    for row in rows:
        features = list(row.features) if isinstance(row.features, list) else []
        if "*" in features or "tool.exe" in features:
            return row.plan, features, iso_or_none(row.expires_at)
    return "none", [], None


@router.get("/api/license/my-license")
@router.get("/api/license/my-key")
def my_license(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    plan, features, expires_at = _license_entitlement(db, ctx)
    return success(
        {
            "hasKey": False,
            "plan": plan,
            "features": features,
            "expiresAt": expires_at,
        }
    )


@router.post("/api/license/request-pem")
def request_pem(
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    membership = (
        db.query(TeamMember)
        .filter(TeamMember.user_id == ctx.user.id, TeamMember.status == "pending")
        .first()
    )
    if membership:
        raise_error(
            403,
            "Tài khoản đang chờ duyệt không thể cấp khóa bản quyền.",
            code="PENDING_MEMBER",
        )
    raise_error(501, "Công cụ Desktop Agent chưa hỗ trợ trong bản web MVP.")


@router.post("/api/license/upgrade-plan")
def upgrade_plan(
    body: dict = Body(default={}),
    ctx: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    ctx.require_scope("license.manage")
    raise_error(501, "Gói bản quyền Desktop Agent chưa hỗ trợ trong bản web MVP.")
