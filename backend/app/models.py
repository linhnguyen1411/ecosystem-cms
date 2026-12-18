from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy import JSON
from sqlalchemy.orm import declarative_base

Base = declarative_base()

JsonType = JSON().with_variant(JSONB, "postgresql")
BigIntPk = BigInteger().with_variant(Integer, "sqlite")


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value.isoformat() + "Z"


# ---------------------------------------------------------------------------
# core schema
# ---------------------------------------------------------------------------


class SiteProduct(Base):
    __tablename__ = "site_products"
    __table_args__ = {"schema": "core"}

    id = Column(String, primary_key=True)
    key = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    domain = Column(String, nullable=False, default="")
    kind = Column(String, nullable=False, default="satellite")
    status = Column(String, nullable=False, default="active")
    config = Column(JsonType, nullable=False, default=dict)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = {"schema": "core"}

    id = Column(String, primary_key=True)
    data = Column(JsonType, nullable=False, default=dict)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "core"}

    id = Column(String, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    role = Column(String, nullable=False, default="member")
    company_id = Column(String, nullable=True)
    version = Column(Integer, nullable=False, default=0)
    data = Column(JsonType, nullable=False, default=dict)
    password_hash = Column(String, nullable=True)
    token_version = Column(Integer, nullable=False, default=1)
    referral_code = Column(String, unique=True, nullable=True)
    status = Column(String, nullable=False, default="active")
    name = Column(String, nullable=False, default="")
    phone = Column(String, nullable=True)
    phone_verified_at = Column(DateTime, nullable=True)
    avatar_url = Column(String, nullable=True)
    bio = Column(Text, nullable=True)
    public_slug = Column(String, nullable=True)
    show_public_profile = Column(Boolean, nullable=False, default=False)
    must_change_password = Column(Boolean, nullable=False, default=False)
    referred_by = Column(String, nullable=True)
    agent_tier = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class Team(Base):
    __tablename__ = "teams"
    __table_args__ = {"schema": "core"}

    id = Column(String, primary_key=True)
    lead_user_id = Column(String, unique=True, nullable=False)
    referral_code = Column(String, unique=True, nullable=False)
    is_platform_root = Column(Boolean, nullable=False, default=False)
    name = Column(String, nullable=True)
    company_id = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class TeamMember(Base):
    __tablename__ = "team_members"
    __table_args__ = {"schema": "core"}

    team_id = Column(String, primary_key=True)
    user_id = Column(String, primary_key=True)
    status = Column(String, nullable=False)
    approved_by = Column(String, nullable=True)
    joined_at = Column(DateTime, nullable=False, default=utcnow)


class TeamPermissionOverride(Base):
    __tablename__ = "team_permission_overrides"
    __table_args__ = {"schema": "core"}

    team_id = Column(String, primary_key=True)
    permission_key = Column(String, primary_key=True)
    scope = Column(String, nullable=False)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = {"schema": "core"}

    role_key = Column(String, primary_key=True)
    permission_key = Column(String, primary_key=True)
    scope = Column(String, nullable=False)
    premium_only = Column(Boolean, nullable=False, default=False)


class Entitlement(Base):
    __tablename__ = "entitlements"
    __table_args__ = {"schema": "core"}

    id = Column(String, primary_key=True)
    subject_type = Column(String, nullable=False)
    subject_id = Column(String, nullable=False)
    plan = Column(String, nullable=False)
    features = Column(JsonType, nullable=False, default=list)
    starts_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    source = Column(String, nullable=False)
    granted_by = Column(String, nullable=True)


class AppSetting(Base):
    __tablename__ = "settings"
    __table_args__ = {"schema": "core"}

    key = Column(String, primary_key=True)
    data = Column(JsonType, nullable=False, default=dict)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        Index("ix_core_chat_messages_user_created", "user_id", "created_at"),
        {"schema": "core"},
    )

    id = Column(String, primary_key=True)
    user_id = Column(String, nullable=False)
    company_id = Column(String, nullable=True)
    role = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class PublicChatGuest(Base):
    __tablename__ = "public_chat_guests"
    __table_args__ = (
        Index("ix_core_public_chat_guests_updated", "updated_at"),
        {"schema": "core"},
    )

    session_id = Column(String, primary_key=True)
    name = Column(String, nullable=False, default="")
    phone = Column(String, nullable=True)
    customer_id = Column(String, nullable=True)
    ai_enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class AiProviderAccount(Base):
    __tablename__ = "ai_provider_accounts"
    __table_args__ = (
        Index("ix_core_ai_provider_accounts_enabled_priority", "enabled", "priority"),
        {"schema": "core"},
    )

    id = Column(String, primary_key=True)
    provider = Column(String, nullable=False)
    label = Column(String, nullable=False, default="")
    base_url = Column(String, nullable=False, default="")
    model = Column(String, nullable=False, default="")
    api_key_enc = Column(Text, nullable=False, default="")
    enabled = Column(Boolean, nullable=False, default=True)
    priority = Column(Integer, nullable=False, default=100)
    daily_token_limit = Column(Integer, nullable=True)
    monthly_token_limit = Column(Integer, nullable=True)
    used_tokens_today = Column(Integer, nullable=False, default=0)
    used_tokens_month = Column(Integer, nullable=False, default=0)
    usage_day = Column(String, nullable=False, default="")
    usage_month = Column(String, nullable=False, default="")
    last_error = Column(Text, nullable=True)
    last_used_at = Column(DateTime, nullable=True)
    last_tested_at = Column(DateTime, nullable=True)
    last_test_ok = Column(Boolean, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class BlogAiDraft(Base):
    __tablename__ = "blog_ai_drafts"
    __table_args__ = (
        Index("ix_core_blog_ai_drafts_status_created", "status", "created_at"),
        {"schema": "core"},
    )

    id = Column(String, primary_key=True)
    post_id = Column(
        String,
        ForeignKey("bds.articles.id", ondelete="SET NULL"),
        nullable=True,
    )
    status = Column(String, nullable=False, default="pending")
    input = Column(JsonType, nullable=False, default=dict)
    output_markdown = Column(Text, nullable=True)
    article_type = Column(String, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = {"schema": "core", "implicit_returning": False}

    id = Column(String, primary_key=True)
    actor_id = Column(String, nullable=True, index=True)
    action = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)
    entity_id = Column(String, nullable=True)
    before = Column(JsonType, nullable=True)
    after = Column(JsonType, nullable=True)
    ip = Column(String, nullable=True)
    user_agent = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = {"schema": "core"}

    id = Column(String, primary_key=True)
    user_id = Column(String, nullable=False, index=True)
    type = Column(String, nullable=False)
    title = Column(String, nullable=False)
    body = Column(Text, nullable=True)
    link = Column(String, nullable=True)
    data = Column(JsonType, nullable=True)
    read_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class ShortLink(Base):
    __tablename__ = "short_links"
    __table_args__ = {"schema": "core"}

    id = Column(String, primary_key=True)
    slug = Column(String, unique=True, nullable=False)
    target_url = Column(Text, nullable=False)
    title = Column(String, nullable=True)
    description = Column(Text, nullable=True)
    entity_type = Column(String, nullable=True)
    entity_id = Column(String, nullable=True)
    campaign = Column(String, nullable=True)
    utm_source = Column(String, nullable=True)
    utm_medium = Column(String, nullable=True)
    utm_campaign = Column(String, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    expires_at = Column(DateTime, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class ShortLinkClick(Base):
    __tablename__ = "short_link_clicks"
    __table_args__ = {"schema": "core"}

    id = Column(String, primary_key=True)
    short_link_id = Column(
        String, ForeignKey("core.short_links.id", ondelete="CASCADE"), nullable=False
    )
    ip_hash = Column(String, nullable=True)
    user_agent = Column(Text, nullable=True)
    device = Column(String, nullable=True)
    browser = Column(String, nullable=True)
    os = Column(String, nullable=True)
    referer = Column(Text, nullable=True)
    utm_source = Column(String, nullable=True)
    utm_medium = Column(String, nullable=True)
    utm_campaign = Column(String, nullable=True)
    clicked_at = Column(DateTime, nullable=False, default=utcnow)


class AffiliateProduct(Base):
    __tablename__ = "affiliate_products"
    __table_args__ = {"schema": "core"}

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    provider = Column(String, nullable=True)
    url = Column(Text, nullable=True)
    status = Column(String, nullable=False, default="active")
    meta = Column("metadata", JsonType, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class AffiliateLink(Base):
    __tablename__ = "affiliate_links"
    __table_args__ = {"schema": "core"}

    id = Column(String, primary_key=True)
    product_id = Column(String, ForeignKey("core.affiliate_products.id"), nullable=True)
    slug = Column(String, unique=True, nullable=False)
    target_url = Column(Text, nullable=False)
    context_key = Column(String, nullable=True)
    status = Column(String, nullable=False, default="active")
    created_at = Column(DateTime, nullable=False, default=utcnow)


class AdSlot(Base):
    __tablename__ = "ad_slots"
    __table_args__ = {"schema": "core"}

    id = Column(String, primary_key=True)
    slot_key = Column(String, unique=True, nullable=False)
    title = Column(String, nullable=True)
    html = Column(Text, nullable=True)
    context_key = Column(String, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


# ---------------------------------------------------------------------------
# bds schema
# ---------------------------------------------------------------------------


class Property(Base):
    __tablename__ = "properties"
    __table_args__ = (
        Index("ix_bds_properties_status", "status"),
        Index("ix_bds_properties_area_name", "area_name"),
        Index("ix_bds_properties_price", "price"),
        {"schema": "bds"},
    )

    id = Column(String, primary_key=True)
    site_key = Column(String, nullable=False, default="bds")
    title = Column(String, nullable=False)
    slug = Column(String, unique=True, nullable=False)
    slug_history = Column(JsonType, nullable=False, default=list)

    property_type = Column(String, nullable=False, default="Khác")
    transaction_type = Column(String, nullable=False, default="Bán")
    area_name = Column(String, nullable=True)
    district = Column(String, nullable=True)
    ward = Column(String, nullable=True)
    street = Column(String, nullable=True)
    location = Column(String, nullable=False, default="")
    project_name = Column(String, nullable=True)
    market_zone = Column(String, nullable=True)
    block = Column(String, nullable=True)
    lot = Column(String, nullable=True)
    area_m2 = Column(Numeric(14, 2), nullable=False, default=0)
    dimensions = Column(String, nullable=True)
    direction = Column(String, nullable=True)
    road_width_m = Column(Numeric(10, 2), nullable=True)
    floors = Column(Integer, nullable=True)
    bedrooms = Column(Integer, nullable=True)
    bathrooms = Column(Integer, nullable=True)
    legal_status = Column(String, nullable=True)
    price = Column(Numeric(18, 4), nullable=False, default=0)
    price_unit = Column(String, nullable=False, default="tỷ")
    price_per_m2 = Column(Numeric(18, 4), nullable=True)

    status = Column(String, nullable=False, default="pending")
    listing_source = Column(String, nullable=True, default="broker")
    owner_user_id = Column(String, nullable=True, index=True)
    created_by_user_id = Column(String, nullable=True, index=True)
    assigned_sale_id = Column(String, nullable=True, index=True)
    company_id = Column(String, nullable=True)
    team_id = Column(String, nullable=True, index=True)
    assigned_member_ids = Column(JsonType, nullable=False, default=list)

    description = Column(Text, nullable=True)
    rich_description = Column(Text, nullable=True)
    weak_points = Column(Text, nullable=True)
    internal_notes = Column(Text, nullable=True)
    selling_points = Column(JsonType, nullable=False, default=list)

    contact_phone = Column(String, nullable=True)
    cover_image = Column(Text, nullable=True)
    images_count = Column(Integer, nullable=False, default=0)
    view_count = Column(Integer, nullable=False, default=0)
    contact_count = Column(Integer, nullable=False, default=0)
    is_featured = Column(Boolean, nullable=False, default=False)
    seo_title = Column(String, nullable=True)
    meta_description = Column(Text, nullable=True)

    published_at = Column(DateTime, nullable=True)
    approved_at = Column(DateTime, nullable=True)
    approved_by = Column(String, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    last_updated_by = Column(String, nullable=True)
    legacy_id = Column(String, nullable=True, index=True)
    meta = Column("metadata", JsonType, nullable=False, default=dict)

    version = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class PropertyImage(Base):
    __tablename__ = "property_images"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    property_id = Column(
        String, ForeignKey("bds.properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url = Column(Text, nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)
    is_cover = Column(Boolean, nullable=False, default=False)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class PropertyPriceHistory(Base):
    __tablename__ = "property_price_history"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    property_id = Column(
        String, ForeignKey("bds.properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    price = Column(Numeric(18, 4), nullable=False)
    changed_by = Column(String, nullable=True)
    changed_at = Column(DateTime, nullable=False, default=utcnow)
    note = Column(Text, nullable=True)


class PropertyStatusHistory(Base):
    __tablename__ = "property_status_history"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    property_id = Column(
        String, ForeignKey("bds.properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status = Column(String, nullable=True)
    to_status = Column(String, nullable=False)
    reason = Column(Text, nullable=True)
    changed_by = Column(String, nullable=True)
    changed_at = Column(DateTime, nullable=False, default=utcnow)


class PropertyReport(Base):
    __tablename__ = "property_reports"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    property_id = Column(
        String, ForeignKey("bds.properties.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reporter_user_id = Column(String, nullable=True)
    reason = Column(Text, nullable=False)
    status = Column(String, nullable=False, default="open")
    created_at = Column(DateTime, nullable=False, default=utcnow)


class CrmCustomer(Base):
    __tablename__ = "crm_customers"
    __table_args__ = (
        Index("ix_bds_crm_customers_phone_norm", "phone_normalized"),
        {"schema": "bds"},
    )

    id = Column(String, primary_key=True)
    site_key = Column(String, nullable=False, default="bds")
    name = Column(String, nullable=False, default="Khách hàng mới")
    phone = Column(String, nullable=True)
    phone_normalized = Column(String, nullable=True)
    email = Column(String, nullable=True)
    demand_type = Column(String, nullable=True, default="buy")
    status = Column(String, nullable=False, default="new")
    source = Column(String, nullable=True, default="website")
    budget_min = Column(Numeric(18, 4), nullable=True)
    budget_max = Column(Numeric(18, 4), nullable=True)
    preferred_areas = Column(JsonType, nullable=False, default=list)
    property_types = Column(JsonType, nullable=False, default=list)
    notes = Column(Text, nullable=True)
    ai_summary = Column(Text, nullable=True)
    lead_score = Column(Integer, nullable=False, default=50)
    assigned_sale_id = Column(String, nullable=True, index=True)
    owner_user_id = Column(String, nullable=True)
    company_id = Column(String, nullable=True)
    team_id = Column(String, nullable=True)
    created_by_user_id = Column(String, nullable=True)
    assigned_member_ids = Column(JsonType, nullable=False, default=list)
    legacy_id = Column(String, nullable=True, index=True)
    version = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class CustomerInteraction(Base):
    __tablename__ = "customer_interactions"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    customer_id = Column(
        String, ForeignKey("bds.crm_customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sale_id = Column(String, nullable=True)
    channel = Column(String, nullable=True)
    kind = Column(String, nullable=False, default="note")
    note = Column(Text, nullable=True)
    happened_at = Column(DateTime, nullable=False, default=utcnow)
    next_follow_up_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Lead(Base):
    __tablename__ = "leads"
    __table_args__ = (
        Index("ix_bds_leads_phone", "phone"),
        Index("ix_bds_leads_status", "status"),
        {"schema": "bds"},
    )

    id = Column(String, primary_key=True)
    site_key = Column(String, nullable=False, default="bds")
    name = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    email = Column(String, nullable=True)
    city = Column(String, nullable=True)
    interest_type = Column(String, nullable=True)
    budget_range = Column(String, nullable=True)
    budget_min = Column(BigInteger, nullable=True)
    budget_max = Column(BigInteger, nullable=True)
    source = Column(String, nullable=True)
    channel = Column(String, nullable=True)
    utm_source = Column(String, nullable=True)
    utm_medium = Column(String, nullable=True)
    utm_campaign = Column(String, nullable=True)
    page_path = Column(String, nullable=True)
    property_id = Column(String, nullable=True, index=True)
    article_id = Column(String, nullable=True)
    utility_key = Column(String, nullable=True)
    affiliate_link_id = Column(String, nullable=True)
    magnet_slug = Column(String, nullable=True)
    short_link_slug = Column(String, nullable=True)
    investor_score = Column(Integer, nullable=False, default=0)
    status = Column(String, nullable=False, default="new")
    access_token = Column(String, nullable=True)
    assigned_sale_id = Column(String, nullable=True, index=True)
    assigned_member_ids = Column(JsonType, nullable=False, default=list)
    emails_sent = Column(Integer, nullable=False, default=0)
    first_message = Column(Text, nullable=True)
    note = Column(Text, nullable=True)
    meta = Column("metadata", JsonType, nullable=True)
    call_count = Column(Integer, nullable=False, default=0)
    last_called_at = Column(DateTime, nullable=True)
    last_called_by = Column(String, nullable=True)
    callback_at = Column(DateTime, nullable=True)
    call_note = Column(Text, nullable=True)
    converted_customer_id = Column(String, nullable=True)
    converted_at = Column(DateTime, nullable=True)
    converted_by = Column(String, nullable=True)
    first_seen_at = Column(DateTime, nullable=True)
    last_seen_at = Column(DateTime, nullable=True)
    legacy_id = Column(String, nullable=True, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class LeadEvent(Base):
    __tablename__ = "lead_events"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    lead_id = Column(
        String, ForeignKey("bds.leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    session_id = Column(String, nullable=True)
    event_type = Column(String, nullable=False)
    event_data = Column(JsonType, nullable=True)
    page_path = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class LeadTag(Base):
    __tablename__ = "lead_tags"
    __table_args__ = (UniqueConstraint("lead_id", "tag", name="uq_bds_lead_tags"), {"schema": "bds"})

    id = Column(String, primary_key=True)
    lead_id = Column(
        String, ForeignKey("bds.leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tag = Column(String, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Viewing(Base):
    __tablename__ = "viewings"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    customer_id = Column(String, nullable=True, index=True)
    lead_id = Column(String, nullable=True, index=True)
    property_id = Column(String, nullable=True, index=True)
    sale_id = Column(String, nullable=True)
    scheduled_at = Column(DateTime, nullable=False)
    status = Column(String, nullable=False, default="scheduled")
    result_note = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class ArticleCategory(Base):
    __tablename__ = "article_categories"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    site_key = Column(String, nullable=False, default="bds")
    name = Column(String, nullable=False)
    slug = Column(String, unique=True, nullable=False)
    description = Column(Text, nullable=True)
    hub_path = Column(String, nullable=False, default="")
    legacy_hub_path = Column(String, nullable=True)
    sort_order = Column(Integer, nullable=False, default=0)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class ArticleTag(Base):
    __tablename__ = "article_tags"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    slug = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Article(Base):
    __tablename__ = "articles"
    __table_args__ = (
        Index("ix_bds_articles_status_published", "status", "published_at"),
        {"schema": "bds"},
    )

    id = Column(String, primary_key=True)
    site_key = Column(String, nullable=False, default="bds")
    kind = Column(String, nullable=False, default="blog")
    title = Column(String, nullable=False)
    slug = Column(String, unique=True, nullable=False)
    excerpt = Column(Text, nullable=False, default="")
    content = Column(Text, nullable=False, default="")
    content_markdown = Column(Text, nullable=True)
    content_html = Column(Text, nullable=True)
    meta_title = Column(String, nullable=False, default="")
    meta_description = Column(Text, nullable=False, default="")
    canonical_url = Column(String, nullable=True)
    cover_image = Column(String, nullable=True)
    status = Column(String, nullable=False, default="draft")
    category_id = Column(String, nullable=True)
    author_id = Column(String, nullable=True)
    author_name = Column(String, nullable=True)
    published_at = Column(DateTime, nullable=True)
    reading_time = Column(Integer, nullable=True)
    word_count = Column(Integer, nullable=True)
    seo_score = Column(Integer, nullable=True)
    content_quality_score = Column(Integer, nullable=True)
    source_type = Column(String, nullable=False, default="manual")
    primary_keyword = Column(String, nullable=True)
    secondary_keywords = Column(JsonType, nullable=True)
    target_intent = Column(String, nullable=True)
    cluster = Column(String, nullable=True)
    article_type = Column(String, nullable=True)
    is_pillar = Column(Boolean, nullable=False, default=False)
    is_indexable = Column(Boolean, nullable=False, default=True)
    landing_area = Column(String, nullable=True)
    landing_budget_max = Column(Numeric(18, 4), nullable=True)
    landing_property_type = Column(String, nullable=True)
    related_suggestions = Column(JsonType, nullable=True)
    related_post_ids = Column(JsonType, nullable=True)
    legacy_id = Column(String, nullable=True, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class ArticleTagLink(Base):
    __tablename__ = "article_tag_links"
    __table_args__ = {"schema": "bds"}

    article_id = Column(
        String, ForeignKey("bds.articles.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id = Column(String, ForeignKey("bds.article_tags.id", ondelete="CASCADE"), primary_key=True)


class ArticleFaq(Base):
    __tablename__ = "article_faqs"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    article_id = Column(
        String, ForeignKey("bds.articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)


class ArticleInternalLink(Base):
    __tablename__ = "article_internal_links"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    article_id = Column(
        String, ForeignKey("bds.articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label = Column(String, nullable=False)
    href = Column(String, nullable=False)
    sort_order = Column(Integer, nullable=False, default=0)
    is_auto = Column(Boolean, nullable=False, default=False)


class ArticleRevision(Base):
    __tablename__ = "article_revisions"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    article_id = Column(
        String, ForeignKey("bds.articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    snapshot = Column(JsonType, nullable=False, default=dict)
    note = Column(Text, nullable=True)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class ArticleSeoAudit(Base):
    __tablename__ = "article_seo_audits"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    article_id = Column(
        String, ForeignKey("bds.articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    passed = Column(Boolean, nullable=False, default=False)
    score = Column(Integer, nullable=False, default=0)
    results = Column(JsonType, nullable=False, default=list)
    warnings = Column(JsonType, nullable=True)
    errors = Column(JsonType, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class UtilityTool(Base):
    __tablename__ = "utility_tools"
    __table_args__ = {"schema": "bds"}

    key = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    formula_version = Column(String, nullable=False, default="1")
    assumptions = Column(JsonType, nullable=False, default=dict)
    status = Column(String, nullable=False, default="active")
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class Redirect(Base):
    __tablename__ = "redirects"
    __table_args__ = {"schema": "bds"}

    id = Column(String, primary_key=True)
    from_path = Column(String, unique=True, nullable=False)
    to_path = Column(String, nullable=False)
    status_code = Column(Integer, nullable=False, default=301)
    reason = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


# ---------------------------------------------------------------------------
# analytics schema
# ---------------------------------------------------------------------------


class AnalyticsEvent(Base):
    __tablename__ = "events"
    __table_args__ = (
        Index("ix_analytics_events_occurred", "occurred_at"),
        Index("ix_analytics_events_type", "event_type"),
        Index("ix_analytics_events_entity", "entity_type", "entity_id"),
        Index("ix_analytics_events_received", "received_at"),
        Index("ix_analytics_events_env", "environment"),
        UniqueConstraint("site_key", "event_id", name="uq_analytics_events_site_event_id"),
        {"schema": "analytics"},
    )

    id = Column(BigIntPk, primary_key=True, autoincrement=True)
    occurred_at = Column(DateTime, nullable=False, default=utcnow)
    received_at = Column(DateTime, nullable=True)
    site_key = Column(String, nullable=False, default="bds")
    session_id = Column(String, nullable=True)
    visitor_id = Column(String, nullable=True)
    user_id = Column(String, nullable=True)
    event_type = Column(String, nullable=False)
    event_id = Column(String, nullable=True)
    event_source = Column(String, nullable=True)
    environment = Column(String, nullable=True)
    clock_skew = Column(Boolean, nullable=True)
    is_internal = Column(Boolean, nullable=True)
    is_smoke = Column(Boolean, nullable=True)
    payload_hash = Column(String, nullable=True)
    entity_type = Column(String, nullable=True)
    entity_id = Column(String, nullable=True)
    page_path = Column(String, nullable=True)
    referrer = Column(Text, nullable=True)
    utm_source = Column(String, nullable=True)
    utm_medium = Column(String, nullable=True)
    utm_campaign = Column(String, nullable=True)
    device = Column(String, nullable=True)
    meta = Column("metadata", JsonType, nullable=True)
    ip_hash = Column(String, nullable=True)


class HouseAndLifeRegistration(Base):
    __tablename__ = "house_and_life_registrations"
    __table_args__ = (
        Index("ix_hol_registrations_created", "created_at"),
        Index("ix_hol_registrations_service", "service_key"),
        {"schema": "analytics"},
    )

    id = Column(String, primary_key=True)
    service_key = Column(String, nullable=False)
    contact_channel = Column(String, nullable=False)
    contact_value = Column(String, nullable=False)
    consent = Column(Boolean, nullable=False, default=True)
    source = Column(String, nullable=True)
    utm_source = Column(String, nullable=True)
    utm_medium = Column(String, nullable=True)
    utm_campaign = Column(String, nullable=True)
    referrer = Column(Text, nullable=True)
    page_path = Column(String, nullable=True)
    device = Column(String, nullable=True)
    is_test = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class DailyMetric(Base):
    __tablename__ = "daily_metrics"
    __table_args__ = (
        UniqueConstraint(
            "metric_date",
            "site_key",
            "metric",
            "entity_type",
            "entity_id",
            "channel",
            name="uq_analytics_daily_metrics",
        ),
        {"schema": "analytics"},
    )

    id = Column(BigIntPk, primary_key=True, autoincrement=True)
    metric_date = Column(DateTime, nullable=False)
    site_key = Column(String, nullable=False, default="bds")
    metric = Column(String, nullable=False)
    entity_type = Column(String, nullable=True, default="")
    entity_id = Column(String, nullable=True, default="")
    channel = Column(String, nullable=True, default="")
    value = Column(BigInteger, nullable=False, default=0)


class ServiceSiteKey(Base):
    __tablename__ = "service_site_keys"
    __table_args__ = (
        Index("ix_analytics_service_site_keys_service", "service_key"),
        {"schema": "analytics"},
    )

    id = Column(String, primary_key=True)
    service_key = Column(String, nullable=False)
    public_key = Column(String, unique=True, nullable=False)
    allowed_origins = Column(JsonType, nullable=False, default=list)
    status = Column(String, nullable=False, default="active")
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class HlcpNonce(Base):
    __tablename__ = "hlcp_nonces"
    __table_args__ = (
        UniqueConstraint("service_key", "nonce", name="uq_analytics_hlcp_nonces"),
        Index("ix_analytics_hlcp_nonces_expires", "expires_at"),
        {"schema": "analytics"},
    )

    id = Column(BigIntPk, primary_key=True, autoincrement=True)
    service_key = Column(String, nullable=False)
    nonce = Column(String(128), nullable=False)
    used_at = Column(DateTime, nullable=False, default=utcnow)
    expires_at = Column(DateTime, nullable=False)


class ServiceManifest(Base):
    __tablename__ = "service_manifests"
    __table_args__ = (
        UniqueConstraint("service_key", name="uq_analytics_service_manifests"),
        {"schema": "analytics"},
    )

    id = Column(BigIntPk, primary_key=True, autoincrement=True)
    service_key = Column(String, nullable=False)
    status = Column(String, nullable=False, default="unreachable")
    reason = Column(String, nullable=True)
    payload = Column(JsonType, nullable=True)
    effective_data_state = Column(String, nullable=True)
    warnings = Column(JsonType, nullable=True)
    fetched_at = Column(DateTime, nullable=True)
    last_valid_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class ServiceHealthSample(Base):
    __tablename__ = "service_health_samples"
    __table_args__ = (
        Index("ix_analytics_service_health_service_checked", "service_key", "checked_at"),
        {"schema": "analytics"},
    )

    id = Column(BigIntPk, primary_key=True, autoincrement=True)
    service_key = Column(String, nullable=False)
    status = Column(String, nullable=False)
    http_status = Column(Integer, nullable=True)
    latency_ms = Column(Numeric(10, 2), nullable=True)
    payload = Column(JsonType, nullable=True)
    error = Column(String, nullable=True)
    checked_at = Column(DateTime, nullable=False, default=utcnow)
    created_at = Column(DateTime, nullable=False, default=utcnow)


class HlcpRollup(Base):
    __tablename__ = "hlcp_rollups"
    __table_args__ = (
        UniqueConstraint(
            "service_key",
            "granularity",
            "bucket_start",
            "metric",
            name="uq_analytics_hlcp_rollups",
        ),
        Index("ix_analytics_hlcp_rollups_lookup", "service_key", "granularity", "bucket_start"),
        {"schema": "analytics"},
    )

    id = Column(BigIntPk, primary_key=True, autoincrement=True)
    service_key = Column(String, nullable=False)
    granularity = Column(String(8), nullable=False)
    bucket_start = Column(DateTime, nullable=False)
    metric = Column(String(64), nullable=False)
    value = Column(BigInteger, nullable=False, default=0)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)
