-- Kho API key AI + AI drafts cho blog (additive, schema core).
-- Không đụng schema public của Node cũ.
CREATE TABLE IF NOT EXISTS core.ai_provider_accounts (
	id VARCHAR NOT NULL,
	provider VARCHAR NOT NULL,
	label VARCHAR NOT NULL DEFAULT '',
	base_url VARCHAR NOT NULL DEFAULT '',
	model VARCHAR NOT NULL DEFAULT '',
	api_key_enc TEXT NOT NULL DEFAULT '',
	enabled BOOLEAN NOT NULL DEFAULT TRUE,
	priority INTEGER NOT NULL DEFAULT 100,
	daily_token_limit INTEGER,
	monthly_token_limit INTEGER,
	used_tokens_today INTEGER NOT NULL DEFAULT 0,
	used_tokens_month INTEGER NOT NULL DEFAULT 0,
	usage_day VARCHAR NOT NULL DEFAULT '',
	usage_month VARCHAR NOT NULL DEFAULT '',
	last_error TEXT,
	last_used_at TIMESTAMP WITHOUT TIME ZONE,
	last_tested_at TIMESTAMP WITHOUT TIME ZONE,
	last_test_ok BOOLEAN,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);
CREATE INDEX IF NOT EXISTS ix_core_ai_provider_accounts_enabled_priority
	ON core.ai_provider_accounts (enabled, priority);

CREATE TABLE IF NOT EXISTS core.blog_ai_drafts (
	id VARCHAR NOT NULL,
	post_id VARCHAR,
	status VARCHAR NOT NULL DEFAULT 'pending',
	input JSONB NOT NULL DEFAULT '{}'::jsonb,
	output_markdown TEXT,
	article_type VARCHAR,
	error_message TEXT,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT fk_core_blog_ai_drafts_post FOREIGN KEY (post_id)
		REFERENCES bds.articles (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS ix_core_blog_ai_drafts_status_created
	ON core.blog_ai_drafts (status, created_at);
