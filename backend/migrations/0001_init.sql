-- CMS multi-schema PostgreSQL initialization
-- Generated from backend/app/models.py. Safe to run once on a fresh database.
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS bds;
CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS analytics.daily_metrics (
	id BIGSERIAL NOT NULL, 
	metric_date TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	site_key VARCHAR NOT NULL, 
	metric VARCHAR NOT NULL, 
	entity_type VARCHAR, 
	entity_id VARCHAR, 
	channel VARCHAR, 
	value BIGINT NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_analytics_daily_metrics UNIQUE (metric_date, site_key, metric, entity_type, entity_id, channel)
);

CREATE TABLE IF NOT EXISTS analytics.events (
	id BIGSERIAL NOT NULL, 
	occurred_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	site_key VARCHAR NOT NULL, 
	session_id VARCHAR, 
	visitor_id VARCHAR, 
	user_id VARCHAR, 
	event_type VARCHAR NOT NULL, 
	entity_type VARCHAR, 
	entity_id VARCHAR, 
	page_path VARCHAR, 
	referrer TEXT, 
	utm_source VARCHAR, 
	utm_medium VARCHAR, 
	utm_campaign VARCHAR, 
	device VARCHAR, 
	metadata JSONB, 
	ip_hash VARCHAR, 
	PRIMARY KEY (id)
);
CREATE INDEX IF NOT EXISTS ix_analytics_events_entity ON analytics.events (entity_type, entity_id);
CREATE INDEX IF NOT EXISTS ix_analytics_events_occurred ON analytics.events (occurred_at);
CREATE INDEX IF NOT EXISTS ix_analytics_events_type ON analytics.events (event_type);

CREATE TABLE IF NOT EXISTS bds.article_categories (
	id VARCHAR NOT NULL, 
	site_key VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	slug VARCHAR NOT NULL, 
	description TEXT, 
	hub_path VARCHAR NOT NULL, 
	legacy_hub_path VARCHAR, 
	sort_order INTEGER NOT NULL, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (slug)
);

CREATE TABLE IF NOT EXISTS bds.article_tags (
	id VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	slug VARCHAR NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (slug)
);

CREATE TABLE IF NOT EXISTS bds.articles (
	id VARCHAR NOT NULL, 
	site_key VARCHAR NOT NULL, 
	kind VARCHAR NOT NULL, 
	title VARCHAR NOT NULL, 
	slug VARCHAR NOT NULL, 
	excerpt TEXT NOT NULL, 
	content TEXT NOT NULL, 
	content_markdown TEXT, 
	content_html TEXT, 
	meta_title VARCHAR NOT NULL, 
	meta_description TEXT NOT NULL, 
	canonical_url VARCHAR, 
	cover_image VARCHAR, 
	status VARCHAR NOT NULL, 
	category_id VARCHAR, 
	author_id VARCHAR, 
	author_name VARCHAR, 
	published_at TIMESTAMP WITHOUT TIME ZONE, 
	reading_time INTEGER, 
	word_count INTEGER, 
	seo_score INTEGER, 
	content_quality_score INTEGER, 
	source_type VARCHAR NOT NULL, 
	primary_keyword VARCHAR, 
	secondary_keywords JSONB, 
	target_intent VARCHAR, 
	cluster VARCHAR, 
	article_type VARCHAR, 
	is_pillar BOOLEAN NOT NULL, 
	is_indexable BOOLEAN NOT NULL, 
	landing_area VARCHAR, 
	landing_budget_max NUMERIC(18, 4), 
	landing_property_type VARCHAR, 
	related_suggestions JSONB, 
	related_post_ids JSONB, 
	legacy_id VARCHAR, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (slug)
);
CREATE INDEX IF NOT EXISTS ix_bds_articles_legacy_id ON bds.articles (legacy_id);
CREATE INDEX IF NOT EXISTS ix_bds_articles_status_published ON bds.articles (status, published_at);

CREATE TABLE IF NOT EXISTS bds.crm_customers (
	id VARCHAR NOT NULL, 
	site_key VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	phone VARCHAR, 
	phone_normalized VARCHAR, 
	email VARCHAR, 
	demand_type VARCHAR, 
	status VARCHAR NOT NULL, 
	source VARCHAR, 
	budget_min NUMERIC(18, 4), 
	budget_max NUMERIC(18, 4), 
	preferred_areas JSONB NOT NULL, 
	property_types JSONB NOT NULL, 
	notes TEXT, 
	ai_summary TEXT, 
	lead_score INTEGER NOT NULL, 
	assigned_sale_id VARCHAR, 
	owner_user_id VARCHAR, 
	company_id VARCHAR, 
	team_id VARCHAR, 
	created_by_user_id VARCHAR, 
	assigned_member_ids JSONB NOT NULL, 
	legacy_id VARCHAR, 
	version INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);
CREATE INDEX IF NOT EXISTS ix_bds_crm_customers_assigned_sale_id ON bds.crm_customers (assigned_sale_id);
CREATE INDEX IF NOT EXISTS ix_bds_crm_customers_legacy_id ON bds.crm_customers (legacy_id);
CREATE INDEX IF NOT EXISTS ix_bds_crm_customers_phone_norm ON bds.crm_customers (phone_normalized);

CREATE TABLE IF NOT EXISTS bds.leads (
	id VARCHAR NOT NULL, 
	site_key VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	phone VARCHAR, 
	email VARCHAR, 
	city VARCHAR, 
	interest_type VARCHAR, 
	budget_range VARCHAR, 
	budget_min BIGINT, 
	budget_max BIGINT, 
	source VARCHAR, 
	channel VARCHAR, 
	utm_source VARCHAR, 
	utm_medium VARCHAR, 
	utm_campaign VARCHAR, 
	page_path VARCHAR, 
	property_id VARCHAR, 
	article_id VARCHAR, 
	utility_key VARCHAR, 
	affiliate_link_id VARCHAR, 
	magnet_slug VARCHAR, 
	short_link_slug VARCHAR, 
	investor_score INTEGER NOT NULL, 
	status VARCHAR NOT NULL, 
	access_token VARCHAR, 
	assigned_sale_id VARCHAR, 
	assigned_member_ids JSONB NOT NULL, 
	emails_sent INTEGER NOT NULL, 
	first_message TEXT, 
	note TEXT, 
	metadata JSONB, 
	call_count INTEGER NOT NULL, 
	last_called_at TIMESTAMP WITHOUT TIME ZONE, 
	last_called_by VARCHAR, 
	callback_at TIMESTAMP WITHOUT TIME ZONE, 
	call_note TEXT, 
	converted_customer_id VARCHAR, 
	converted_at TIMESTAMP WITHOUT TIME ZONE, 
	converted_by VARCHAR, 
	first_seen_at TIMESTAMP WITHOUT TIME ZONE, 
	last_seen_at TIMESTAMP WITHOUT TIME ZONE, 
	legacy_id VARCHAR, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);
CREATE INDEX IF NOT EXISTS ix_bds_leads_assigned_sale_id ON bds.leads (assigned_sale_id);
CREATE INDEX IF NOT EXISTS ix_bds_leads_legacy_id ON bds.leads (legacy_id);
CREATE INDEX IF NOT EXISTS ix_bds_leads_phone ON bds.leads (phone);
CREATE INDEX IF NOT EXISTS ix_bds_leads_property_id ON bds.leads (property_id);
CREATE INDEX IF NOT EXISTS ix_bds_leads_status ON bds.leads (status);

CREATE TABLE IF NOT EXISTS bds.properties (
	id VARCHAR NOT NULL, 
	site_key VARCHAR NOT NULL, 
	title VARCHAR NOT NULL, 
	slug VARCHAR NOT NULL, 
	slug_history JSONB NOT NULL, 
	property_type VARCHAR NOT NULL, 
	transaction_type VARCHAR NOT NULL, 
	area_name VARCHAR, 
	district VARCHAR, 
	ward VARCHAR, 
	street VARCHAR, 
	location VARCHAR NOT NULL, 
	project_name VARCHAR, 
	market_zone VARCHAR, 
	block VARCHAR, 
	lot VARCHAR, 
	area_m2 NUMERIC(14, 2) NOT NULL, 
	dimensions VARCHAR, 
	direction VARCHAR, 
	road_width_m NUMERIC(10, 2), 
	floors INTEGER, 
	bedrooms INTEGER, 
	bathrooms INTEGER, 
	legal_status VARCHAR, 
	price NUMERIC(18, 4) NOT NULL, 
	price_unit VARCHAR NOT NULL, 
	price_per_m2 NUMERIC(18, 4), 
	status VARCHAR NOT NULL, 
	listing_source VARCHAR, 
	owner_user_id VARCHAR, 
	created_by_user_id VARCHAR, 
	assigned_sale_id VARCHAR, 
	company_id VARCHAR, 
	team_id VARCHAR, 
	assigned_member_ids JSONB NOT NULL, 
	description TEXT, 
	rich_description TEXT, 
	weak_points TEXT, 
	internal_notes TEXT, 
	selling_points JSONB NOT NULL, 
	contact_phone VARCHAR, 
	cover_image TEXT, 
	images_count INTEGER NOT NULL, 
	view_count INTEGER NOT NULL, 
	contact_count INTEGER NOT NULL, 
	is_featured BOOLEAN NOT NULL, 
	seo_title VARCHAR, 
	meta_description TEXT, 
	published_at TIMESTAMP WITHOUT TIME ZONE, 
	approved_at TIMESTAMP WITHOUT TIME ZONE, 
	approved_by VARCHAR, 
	expires_at TIMESTAMP WITHOUT TIME ZONE, 
	last_updated_by VARCHAR, 
	legacy_id VARCHAR, 
	metadata JSONB NOT NULL, 
	version INTEGER NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (slug)
);
CREATE INDEX IF NOT EXISTS ix_bds_properties_area_name ON bds.properties (area_name);
CREATE INDEX IF NOT EXISTS ix_bds_properties_assigned_sale_id ON bds.properties (assigned_sale_id);
CREATE INDEX IF NOT EXISTS ix_bds_properties_created_by_user_id ON bds.properties (created_by_user_id);
CREATE INDEX IF NOT EXISTS ix_bds_properties_legacy_id ON bds.properties (legacy_id);
CREATE INDEX IF NOT EXISTS ix_bds_properties_owner_user_id ON bds.properties (owner_user_id);
CREATE INDEX IF NOT EXISTS ix_bds_properties_price ON bds.properties (price);
CREATE INDEX IF NOT EXISTS ix_bds_properties_status ON bds.properties (status);
CREATE INDEX IF NOT EXISTS ix_bds_properties_team_id ON bds.properties (team_id);

CREATE TABLE IF NOT EXISTS bds.redirects (
	id VARCHAR NOT NULL, 
	from_path VARCHAR NOT NULL, 
	to_path VARCHAR NOT NULL, 
	status_code INTEGER NOT NULL, 
	reason VARCHAR, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (from_path)
);

CREATE TABLE IF NOT EXISTS bds.utility_tools (
	key VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	description TEXT, 
	formula_version VARCHAR NOT NULL, 
	assumptions JSONB NOT NULL, 
	status VARCHAR NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (key)
);

CREATE TABLE IF NOT EXISTS bds.viewings (
	id VARCHAR NOT NULL, 
	customer_id VARCHAR, 
	lead_id VARCHAR, 
	property_id VARCHAR, 
	sale_id VARCHAR, 
	scheduled_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	status VARCHAR NOT NULL, 
	result_note TEXT, 
	created_by VARCHAR, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);
CREATE INDEX IF NOT EXISTS ix_bds_viewings_customer_id ON bds.viewings (customer_id);
CREATE INDEX IF NOT EXISTS ix_bds_viewings_lead_id ON bds.viewings (lead_id);
CREATE INDEX IF NOT EXISTS ix_bds_viewings_property_id ON bds.viewings (property_id);

CREATE TABLE IF NOT EXISTS core.ad_slots (
	id VARCHAR NOT NULL, 
	slot_key VARCHAR NOT NULL, 
	title VARCHAR, 
	html TEXT, 
	context_key VARCHAR, 
	is_active BOOLEAN NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (slot_key)
);

CREATE TABLE IF NOT EXISTS core.affiliate_products (
	id VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	provider VARCHAR, 
	url TEXT, 
	status VARCHAR NOT NULL, 
	metadata JSONB, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS core.audit_logs (
	id VARCHAR NOT NULL, 
	actor_id VARCHAR, 
	action VARCHAR NOT NULL, 
	entity_type VARCHAR NOT NULL, 
	entity_id VARCHAR, 
	before JSONB, 
	after JSONB, 
	ip VARCHAR, 
	user_agent TEXT, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);
CREATE INDEX IF NOT EXISTS ix_core_audit_logs_actor_id ON core.audit_logs (actor_id);

CREATE TABLE IF NOT EXISTS core.companies (
	id VARCHAR NOT NULL, 
	data JSONB NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS core.entitlements (
	id VARCHAR NOT NULL, 
	subject_type VARCHAR NOT NULL, 
	subject_id VARCHAR NOT NULL, 
	plan VARCHAR NOT NULL, 
	features JSONB NOT NULL, 
	starts_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	source VARCHAR NOT NULL, 
	granted_by VARCHAR, 
	PRIMARY KEY (id)
);

CREATE TABLE IF NOT EXISTS core.notifications (
	id VARCHAR NOT NULL, 
	user_id VARCHAR NOT NULL, 
	type VARCHAR NOT NULL, 
	title VARCHAR NOT NULL, 
	body TEXT, 
	link VARCHAR, 
	data JSONB, 
	read_at TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id)
);
CREATE INDEX IF NOT EXISTS ix_core_notifications_user_id ON core.notifications (user_id);

CREATE TABLE IF NOT EXISTS core.role_permissions (
	role_key VARCHAR NOT NULL, 
	permission_key VARCHAR NOT NULL, 
	scope VARCHAR NOT NULL, 
	premium_only BOOLEAN NOT NULL, 
	PRIMARY KEY (role_key, permission_key)
);

CREATE TABLE IF NOT EXISTS core.settings (
	key VARCHAR NOT NULL, 
	data JSONB NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (key)
);

CREATE TABLE IF NOT EXISTS core.short_links (
	id VARCHAR NOT NULL, 
	slug VARCHAR NOT NULL, 
	target_url TEXT NOT NULL, 
	title VARCHAR, 
	description TEXT, 
	entity_type VARCHAR, 
	entity_id VARCHAR, 
	campaign VARCHAR, 
	utm_source VARCHAR, 
	utm_medium VARCHAR, 
	utm_campaign VARCHAR, 
	is_active BOOLEAN NOT NULL, 
	expires_at TIMESTAMP WITHOUT TIME ZONE, 
	created_by VARCHAR, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (slug)
);

CREATE TABLE IF NOT EXISTS core.site_products (
	id VARCHAR NOT NULL, 
	key VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	domain VARCHAR NOT NULL, 
	kind VARCHAR NOT NULL, 
	status VARCHAR NOT NULL, 
	config JSONB NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (key)
);

CREATE TABLE IF NOT EXISTS core.team_members (
	team_id VARCHAR NOT NULL, 
	user_id VARCHAR NOT NULL, 
	status VARCHAR NOT NULL, 
	approved_by VARCHAR, 
	joined_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (team_id, user_id)
);

CREATE TABLE IF NOT EXISTS core.team_permission_overrides (
	team_id VARCHAR NOT NULL, 
	permission_key VARCHAR NOT NULL, 
	scope VARCHAR NOT NULL, 
	PRIMARY KEY (team_id, permission_key)
);

CREATE TABLE IF NOT EXISTS core.teams (
	id VARCHAR NOT NULL, 
	lead_user_id VARCHAR NOT NULL, 
	referral_code VARCHAR NOT NULL, 
	is_platform_root BOOLEAN NOT NULL, 
	name VARCHAR, 
	company_id VARCHAR, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (lead_user_id), 
	UNIQUE (referral_code)
);

CREATE TABLE IF NOT EXISTS core.users (
	id VARCHAR NOT NULL, 
	email VARCHAR NOT NULL, 
	role VARCHAR NOT NULL, 
	company_id VARCHAR, 
	version INTEGER NOT NULL, 
	data JSONB NOT NULL, 
	password_hash VARCHAR, 
	token_version INTEGER NOT NULL, 
	referral_code VARCHAR, 
	status VARCHAR NOT NULL, 
	name VARCHAR NOT NULL, 
	phone VARCHAR, 
	phone_verified_at TIMESTAMP WITHOUT TIME ZONE, 
	avatar_url VARCHAR, 
	bio TEXT, 
	public_slug VARCHAR, 
	show_public_profile BOOLEAN NOT NULL, 
	must_change_password BOOLEAN NOT NULL, 
	referred_by VARCHAR, 
	agent_tier VARCHAR, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email), 
	UNIQUE (referral_code)
);

CREATE TABLE IF NOT EXISTS bds.article_faqs (
	id VARCHAR NOT NULL, 
	article_id VARCHAR NOT NULL, 
	question TEXT NOT NULL, 
	answer TEXT NOT NULL, 
	sort_order INTEGER NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(article_id) REFERENCES bds.articles (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_bds_article_faqs_article_id ON bds.article_faqs (article_id);

CREATE TABLE IF NOT EXISTS bds.article_internal_links (
	id VARCHAR NOT NULL, 
	article_id VARCHAR NOT NULL, 
	label VARCHAR NOT NULL, 
	href VARCHAR NOT NULL, 
	sort_order INTEGER NOT NULL, 
	is_auto BOOLEAN NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(article_id) REFERENCES bds.articles (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_bds_article_internal_links_article_id ON bds.article_internal_links (article_id);

CREATE TABLE IF NOT EXISTS bds.article_revisions (
	id VARCHAR NOT NULL, 
	article_id VARCHAR NOT NULL, 
	snapshot JSONB NOT NULL, 
	note TEXT, 
	created_by VARCHAR, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(article_id) REFERENCES bds.articles (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_bds_article_revisions_article_id ON bds.article_revisions (article_id);

CREATE TABLE IF NOT EXISTS bds.article_seo_audits (
	id VARCHAR NOT NULL, 
	article_id VARCHAR NOT NULL, 
	passed BOOLEAN NOT NULL, 
	score INTEGER NOT NULL, 
	results JSONB NOT NULL, 
	warnings JSONB, 
	errors JSONB, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(article_id) REFERENCES bds.articles (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_bds_article_seo_audits_article_id ON bds.article_seo_audits (article_id);

CREATE TABLE IF NOT EXISTS bds.article_tag_links (
	article_id VARCHAR NOT NULL, 
	tag_id VARCHAR NOT NULL, 
	PRIMARY KEY (article_id, tag_id), 
	FOREIGN KEY(article_id) REFERENCES bds.articles (id) ON DELETE CASCADE, 
	FOREIGN KEY(tag_id) REFERENCES bds.article_tags (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bds.customer_interactions (
	id VARCHAR NOT NULL, 
	customer_id VARCHAR NOT NULL, 
	sale_id VARCHAR, 
	channel VARCHAR, 
	kind VARCHAR NOT NULL, 
	note TEXT, 
	happened_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	next_follow_up_at TIMESTAMP WITHOUT TIME ZONE, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(customer_id) REFERENCES bds.crm_customers (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_bds_customer_interactions_customer_id ON bds.customer_interactions (customer_id);

CREATE TABLE IF NOT EXISTS bds.lead_events (
	id VARCHAR NOT NULL, 
	lead_id VARCHAR, 
	session_id VARCHAR, 
	event_type VARCHAR NOT NULL, 
	event_data JSONB, 
	page_path VARCHAR, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(lead_id) REFERENCES bds.leads (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_bds_lead_events_lead_id ON bds.lead_events (lead_id);

CREATE TABLE IF NOT EXISTS bds.lead_tags (
	id VARCHAR NOT NULL, 
	lead_id VARCHAR NOT NULL, 
	tag VARCHAR NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_bds_lead_tags UNIQUE (lead_id, tag), 
	FOREIGN KEY(lead_id) REFERENCES bds.leads (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_bds_lead_tags_lead_id ON bds.lead_tags (lead_id);

CREATE TABLE IF NOT EXISTS bds.property_images (
	id VARCHAR NOT NULL, 
	property_id VARCHAR NOT NULL, 
	url TEXT NOT NULL, 
	sort_order INTEGER NOT NULL, 
	is_cover BOOLEAN NOT NULL, 
	width INTEGER, 
	height INTEGER, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(property_id) REFERENCES bds.properties (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_bds_property_images_property_id ON bds.property_images (property_id);

CREATE TABLE IF NOT EXISTS bds.property_price_history (
	id VARCHAR NOT NULL, 
	property_id VARCHAR NOT NULL, 
	price NUMERIC(18, 4) NOT NULL, 
	changed_by VARCHAR, 
	changed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	note TEXT, 
	PRIMARY KEY (id), 
	FOREIGN KEY(property_id) REFERENCES bds.properties (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_bds_property_price_history_property_id ON bds.property_price_history (property_id);

CREATE TABLE IF NOT EXISTS bds.property_reports (
	id VARCHAR NOT NULL, 
	property_id VARCHAR NOT NULL, 
	reporter_user_id VARCHAR, 
	reason TEXT NOT NULL, 
	status VARCHAR NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(property_id) REFERENCES bds.properties (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_bds_property_reports_property_id ON bds.property_reports (property_id);

CREATE TABLE IF NOT EXISTS bds.property_status_history (
	id VARCHAR NOT NULL, 
	property_id VARCHAR NOT NULL, 
	from_status VARCHAR, 
	to_status VARCHAR NOT NULL, 
	reason TEXT, 
	changed_by VARCHAR, 
	changed_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(property_id) REFERENCES bds.properties (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS ix_bds_property_status_history_property_id ON bds.property_status_history (property_id);

CREATE TABLE IF NOT EXISTS core.affiliate_links (
	id VARCHAR NOT NULL, 
	product_id VARCHAR, 
	slug VARCHAR NOT NULL, 
	target_url TEXT NOT NULL, 
	context_key VARCHAR, 
	status VARCHAR NOT NULL, 
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(product_id) REFERENCES core.affiliate_products (id), 
	UNIQUE (slug)
);

CREATE TABLE IF NOT EXISTS core.short_link_clicks (
	id VARCHAR NOT NULL, 
	short_link_id VARCHAR NOT NULL, 
	ip_hash VARCHAR, 
	user_agent TEXT, 
	device VARCHAR, 
	browser VARCHAR, 
	os VARCHAR, 
	referer TEXT, 
	utm_source VARCHAR, 
	utm_medium VARCHAR, 
	utm_campaign VARCHAR, 
	clicked_at TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(short_link_id) REFERENCES core.short_links (id) ON DELETE CASCADE
);

-- Default core.site_products seed (bds satellite)
INSERT INTO core.site_products (id, key, name, domain, kind, status, config, created_at, updated_at) VALUES ('site-bds', 'bds', 'Bất động sản Đà Nẵng', 'https://bdsdanang.site', 'flagship', 'active', '{}'::jsonb, NOW(), NOW()) ON CONFLICT (key) DO NOTHING;
