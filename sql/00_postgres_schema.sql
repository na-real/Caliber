-- PostgreSQL 15+ Schema DDL for PayPulse (Marketing, Payments & A/B Experimentation)
-- Mirrors sql/01_schema.sql with native PostgreSQL types and constraints.

DROP TABLE IF EXISTS payment_transactions;
DROP TABLE IF EXISTS conversion_events;
DROP TABLE IF EXISTS experiment_assignments;
DROP TABLE IF EXISTS campaigns;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    customer_id      BIGINT PRIMARY KEY,
    signup_date      DATE NOT NULL,
    signup_cohort    CHAR(7) NOT NULL,   -- YYYY-MM format
    region           VARCHAR(32) NOT NULL,
    device_type      VARCHAR(32) NOT NULL,
    customer_tier    VARCHAR(32) NOT NULL,
    acquisition_src  VARCHAR(32) NOT NULL
);

CREATE TABLE campaigns (
    campaign_id      VARCHAR(16) PRIMARY KEY,
    name             VARCHAR(128) NOT NULL,
    short_name       VARCHAR(64) NOT NULL,
    channel          VARCHAR(32) NOT NULL,
    objective        TEXT NOT NULL,
    hypothesis       TEXT NOT NULL,
    primary_metric   VARCHAR(64) NOT NULL,
    guardrail_metric VARCHAR(64) NOT NULL,
    start_date       DATE NOT NULL,
    end_date         DATE NOT NULL,
    budget_usd       NUMERIC(12, 2) NOT NULL,
    target_mde_rel   NUMERIC(6, 4) NOT NULL,
    alpha            NUMERIC(6, 4) NOT NULL DEFAULT 0.05,
    expected_split   NUMERIC(6, 4) NOT NULL DEFAULT 0.50,
    variant_label    VARCHAR(128) NOT NULL,
    control_label    VARCHAR(128) NOT NULL
);

CREATE TABLE experiment_assignments (
    assignment_id    BIGINT PRIMARY KEY,
    campaign_id      VARCHAR(16) NOT NULL REFERENCES campaigns(campaign_id),
    customer_id      BIGINT NOT NULL REFERENCES customers(customer_id),
    variant          VARCHAR(16) NOT NULL CHECK (variant IN ('control', 'treatment')),
    assigned_date    DATE NOT NULL,
    channel_touch    VARCHAR(32) NOT NULL,
    exposed          SMALLINT NOT NULL CHECK (exposed IN (0, 1)),
    UNIQUE (campaign_id, customer_id)
);

CREATE TABLE conversion_events (
    event_id         BIGINT PRIMARY KEY,
    assignment_id    BIGINT NOT NULL REFERENCES experiment_assignments(assignment_id),
    campaign_id      VARCHAR(16) NOT NULL REFERENCES campaigns(campaign_id),
    customer_id      BIGINT NOT NULL REFERENCES customers(customer_id),
    event_date       DATE NOT NULL,
    viewed           SMALLINT NOT NULL CHECK (viewed IN (0, 1)),
    clicked          SMALLINT NOT NULL CHECK (clicked IN (0, 1)),
    converted        SMALLINT NOT NULL CHECK (converted IN (0, 1)),
    retained_30d     SMALLINT NOT NULL CHECK (retained_30d IN (0, 1)),
    order_value_usd  NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    discount_usd     NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    net_revenue_usd  NUMERIC(12, 2) NOT NULL DEFAULT 0.00
);

CREATE TABLE payment_transactions (
    transaction_id     BIGINT PRIMARY KEY,
    event_id           BIGINT NOT NULL REFERENCES conversion_events(event_id),
    assignment_id      BIGINT NOT NULL REFERENCES experiment_assignments(assignment_id),
    campaign_id        VARCHAR(16) NOT NULL REFERENCES campaigns(campaign_id),
    customer_id        BIGINT NOT NULL REFERENCES customers(customer_id),
    transaction_date   DATE NOT NULL,
    payment_method     VARCHAR(24) NOT NULL CHECK (payment_method IN ('PayPal Wallet', 'Card', 'Bank Transfer', 'Pay Later')),
    transaction_status VARCHAR(16) NOT NULL CHECK (transaction_status IN ('succeeded', 'failed', 'declined', 'refunded')),
    failure_reason     VARCHAR(64),
    is_retry           SMALLINT NOT NULL CHECK (is_retry IN (0, 1)),
    retry_attempt      SMALLINT NOT NULL DEFAULT 0,
    amount_usd         NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    processing_fee_usd NUMERIC(12, 2) NOT NULL DEFAULT 0.00
);

CREATE INDEX idx_assignments_campaign_variant ON experiment_assignments (campaign_id, variant);
CREATE INDEX idx_assignments_customer ON experiment_assignments (customer_id);
CREATE INDEX idx_events_campaign_date ON conversion_events (campaign_id, event_date);
CREATE INDEX idx_events_customer ON conversion_events (customer_id);
CREATE INDEX idx_customers_segment ON customers (region, device_type, customer_tier);
CREATE INDEX idx_payments_campaign_status ON payment_transactions (campaign_id, transaction_status);
CREATE INDEX idx_payments_method_status ON payment_transactions (payment_method, transaction_status);
CREATE INDEX idx_payments_customer_date ON payment_transactions (customer_id, transaction_date);
