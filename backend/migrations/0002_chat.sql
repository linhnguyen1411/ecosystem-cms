-- Chat lưu trữ cho Lily AI (public) và trợ lý nội bộ (additive, schema core).
-- Không đụng schema public của Node cũ.
CREATE TABLE IF NOT EXISTS core.chat_messages (
	id VARCHAR NOT NULL,
	user_id VARCHAR NOT NULL,
	company_id VARCHAR,
	role VARCHAR NOT NULL,
	message TEXT NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id)
);
CREATE INDEX IF NOT EXISTS ix_core_chat_messages_user_created ON core.chat_messages (user_id, created_at);

CREATE TABLE IF NOT EXISTS core.public_chat_guests (
	session_id VARCHAR NOT NULL,
	name VARCHAR NOT NULL,
	phone VARCHAR,
	customer_id VARCHAR,
	ai_enabled BOOLEAN NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (session_id)
);
CREATE INDEX IF NOT EXISTS ix_core_public_chat_guests_updated ON core.public_chat_guests (updated_at);
