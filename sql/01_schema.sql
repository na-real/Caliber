-- Normalized star-inspired schema for PayPulse marketing, payments & A/B testing
-- Engine: SQLite 3 (see 00_postgres_schema.sql for PostgreSQL DDL)

DROP TABLE IF EXISTS payment_transactions;
DROP TABLE IF EXISTS conversion_events;
DROP TABLE IF EXISTS experiment_assignments;
DROP TABLE IF EXISTS campaigns;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
    customer_id      INTEGER PRIMARY KEY,
    signup_date      TEXT NOT NULL,
    signup_cohort    TEXT NOT NULL,      -- YYYY-MM format
    region           TEXT NOT NULL,      -- North America, Europe, APAC, LATAM
    device_type      TEXT NOT NULL,      -- Mobile App, Mobile Web, Desktop
    customer_tier    TEXT NOT NULL,      -- New, Occasional, Power User
    acquisition_src  TEXT NOT NULL       -- Organic, Paid Search, Email, Social, Partner
);

CREATE TABLE campaigns (
    campaign_id      TEXT PRIMARY KEY,
    name             TEXT NOT NULL,
    short_name       TEXT NOT NULL,
    channel          TEXT NOT NULL,      -- Checkout, Email, Mobile Push, Referral, Onboarding
    objective        TEXT NOT NULL,
    hypothesis       TEXT NOT NULL,
    primary_metric   TEXT NOT NULL,
    guardrail_metric TEXT NOT NULL,
    start_date       TEXT NOT NULL,
    end_date         TEXT NOT NULL,
    budget_usd       REAL NOT NULL,
    target_mde_rel   REAL NOT NULL,      -- Target relative lift (e.g., 0.08 = +8%)
    alpha            REAL NOT NULL DEFAULT 0.05,
    expected_split   REAL NOT NULL DEFAULT 0.50,
    variant_label    TEXT NOT NULL,
    control_label    TEXT NOT NULL
);

CREATE TABLE experiment_assignments (
    assignment_id    INTEGER PRIMARY KEY,
    campaign_id      TEXT NOT NULL REFERENCES campaigns(campaign_id),
    customer_id      INTEGER NOT NULL REFERENCES customers(customer_id),
    variant          TEXT NOT NULL CHECK (variant IN ('control', 'treatment')),
    assigned_date    TEXT NOT NULL,
    channel_touch    TEXT NOT NULL,
    exposed          INTEGER NOT NULL CHECK (exposed IN (0, 1)),
    UNIQUE (campaign_id, customer_id)
);

CREATE TABLE conversion_events (
    event_id         INTEGER PRIMARY KEY,
    assignment_id    INTEGER NOT NULL REFERENCES experiment_assignments(assignment_id),
    campaign_id      TEXT NOT NULL REFERENCES campaigns(campaign_id),
    customer_id      INTEGER NOT NULL REFERENCES customers(customer_id),
    event_date       TEXT NOT NULL,
    viewed           INTEGER NOT NULL CHECK (viewed IN (0, 1)),
    clicked          INTEGER NOT NULL CHECK (clicked IN (0, 1)),
    converted        INTEGER NOT NULL CHECK (converted IN (0, 1)),
    retained_30d     INTEGER NOT NULL CHECK (retained_30d IN (0, 1)),
    order_value_usd  REAL NOT NULL DEFAULT 0.0,
    discount_usd     REAL NOT NULL DEFAULT 0.0,
    net_revenue_usd  REAL NOT NULL DEFAULT 0.0
);

CREATE TABLE payment_transactions (
    transaction_id     INTEGER PRIMARY KEY,
    event_id           INTEGER NOT NULL REFERENCES conversion_events(event_id),
    assignment_id      INTEGER NOT NULL REFERENCES experiment_assignments(assignment_id),
    campaign_id        TEXT NOT NULL REFERENCES campaigns(campaign_id),
    customer_id        INTEGER NOT NULL REFERENCES customers(customer_id),
    transaction_date   TEXT NOT NULL,
    payment_method     TEXT NOT NULL CHECK (payment_method IN ('PayPal Wallet', 'Card', 'Bank Transfer', 'Pay Later')),
    transaction_status TEXT NOT NULL CHECK (transaction_status IN ('succeeded', 'failed', 'declined', 'refunded')),
    failure_reason     TEXT,
    is_retry           INTEGER NOT NULL CHECK (is_retry IN (0, 1)),
    retry_attempt      INTEGER NOT NULL DEFAULT 0,
    amount_usd         REAL NOT NULL DEFAULT 0.0,
    processing_fee_usd REAL NOT NULL DEFAULT 0.0
);

CREATE INDEX idx_assignments_campaign_variant ON experiment_assignments (campaign_id, variant);
CREATE INDEX idx_assignments_customer ON experiment_assignments (customer_id);
CREATE INDEX idx_events_campaign_date ON conversion_events (campaign_id, event_date);
CREATE INDEX idx_events_customer ON conversion_events (customer_id);
CREATE INDEX idx_customers_segment ON customers (region, device_type, customer_tier);
CREATE INDEX idx_payments_campaign_status ON payment_transactions (campaign_id, transaction_status);
CREATE INDEX idx_payments_method_status ON payment_transactions (payment_method, transaction_status);
CREATE INDEX idx_payments_customer_date ON payment_transactions (customer_id, transaction_date);
