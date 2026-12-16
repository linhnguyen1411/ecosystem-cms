CREATE SCHEMA IF NOT EXISTS analytics;

CREATE TABLE IF NOT EXISTS analytics.house_and_life_registrations (
    id VARCHAR PRIMARY KEY,
    service_key VARCHAR NOT NULL,
    contact_channel VARCHAR NOT NULL,
    contact_value VARCHAR NOT NULL,
    consent BOOLEAN NOT NULL DEFAULT TRUE,
    source VARCHAR,
    utm_source VARCHAR,
    utm_medium VARCHAR,
    utm_campaign VARCHAR,
    referrer TEXT,
    page_path VARCHAR,
    device VARCHAR,
    is_test BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_hol_registrations_created
    ON analytics.house_and_life_registrations (created_at);
CREATE INDEX IF NOT EXISTS ix_hol_registrations_service
    ON analytics.house_and_life_registrations (service_key);
