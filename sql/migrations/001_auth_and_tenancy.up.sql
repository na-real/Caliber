-- Migration 001 (UP): Caliber PostgreSQL Auth, Tenancy & Audit Schema
-- Run as the privileged schema owner role (e.g., caliber_migrator), NEVER caliber_app.
-- Keeps all private multi-tenant records strictly separate from the public SQLite benchmark DB.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE users (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email          TEXT NOT NULL UNIQUE CHECK (email = lower(email) AND length(email) <= 320),
    password_hash  TEXT NOT NULL,  -- Argon2id PHC string; never plaintext
    role           TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    is_verified    BOOLEAN NOT NULL DEFAULT FALSE,
    mfa_enabled    BOOLEAN NOT NULL DEFAULT FALSE, -- Placeholder for future TOTP MFA
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at     TIMESTAMPTZ
);

CREATE TABLE sessions (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    token_hash     BYTEA NOT NULL UNIQUE, -- SHA-256 digest of opaque session token
    user_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at     TIMESTAMPTZ NOT NULL,
    revoked_at     TIMESTAMPTZ,
    ip_hash        BYTEA,
    user_agent     TEXT,
    CHECK (expires_at > created_at)
);

CREATE TABLE one_time_tokens (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    token_hash     BYTEA NOT NULL UNIQUE, -- SHA-256 digest of raw verification/reset token
    user_id        UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    purpose        TEXT NOT NULL CHECK (purpose IN ('email_verification', 'password_reset')),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at     TIMESTAMPTZ NOT NULL,
    used_at        TIMESTAMPTZ,
    CHECK (expires_at > created_at)
);

CREATE TABLE user_datasets (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name           TEXT NOT NULL CHECK (length(trim(name)) > 0 AND length(name) <= 160),
    description    TEXT,
    row_count      INTEGER NOT NULL DEFAULT 0 CHECK (row_count >= 0),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at     TIMESTAMPTZ
);

CREATE TABLE user_experiments (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id       UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    dataset_id     UUID REFERENCES user_datasets(id) ON DELETE SET NULL,
    name           TEXT NOT NULL CHECK (length(trim(name)) > 0 AND length(name) <= 160),
    status         TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'running', 'completed', 'archived')),
    hypothesis     TEXT,
    config_json    JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at     TIMESTAMPTZ
);

CREATE TABLE audit_logs (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id  UUID REFERENCES users(id) ON DELETE SET NULL,
    event_type     TEXT NOT NULL CHECK (length(trim(event_type)) > 0 AND length(event_type) <= 80),
    resource_type  TEXT,
    resource_id    UUID,
    outcome        TEXT NOT NULL CHECK (outcome IN ('success', 'denied', 'failure')),
    metadata       JSONB NOT NULL DEFAULT '{}'::jsonb, -- Never store passwords, raw tokens, or PII
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_sessions_user_active ON sessions (user_id, expires_at) WHERE revoked_at IS NULL;
CREATE INDEX idx_ott_user_purpose ON one_time_tokens (user_id, purpose) WHERE used_at IS NULL;
CREATE INDEX idx_user_datasets_owner ON user_datasets (owner_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_user_experiments_owner ON user_experiments (owner_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_user_experiments_dataset ON user_experiments (dataset_id);
CREATE INDEX idx_audit_logs_actor_created ON audit_logs (actor_user_id, created_at DESC);
