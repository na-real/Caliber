-- Migration 003 (UP): Caliber Phase 4 Stage 4A — Auth Foundations & Privilege Hardening
-- Run as the privileged schema owner role (caliber_migrator) AFTER 001 & 002.
-- Preserves existing migrations 001 and 002 and preserves existing rows.
-- Note: Login passwords for runtime roles are NEVER committed to Git; assign them
-- out-of-band via secret manager (or ephemeral CI ALTER ROLE statements).

-- =============================================================================
-- 1. Schema hardening & new auth tables (immutable CHECK constraints only)
-- =============================================================================

ALTER TABLE public.users
    ADD COLUMN IF NOT EXISTS verified_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS password_changed_at TIMESTAMPTZ;

ALTER TABLE public.sessions
    ADD COLUMN IF NOT EXISTS csrf_version INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now();

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_sessions_csrf_version_pos') THEN
        ALTER TABLE public.sessions
            ADD CONSTRAINT chk_sessions_csrf_version_pos CHECK (csrf_version >= 1);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_sessions_token_hash_32b') THEN
        ALTER TABLE public.sessions
            ADD CONSTRAINT chk_sessions_token_hash_32b CHECK (octet_length(token_hash) = 32);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_sessions_ip_hash_32b') THEN
        ALTER TABLE public.sessions
            ADD CONSTRAINT chk_sessions_ip_hash_32b CHECK (ip_hash IS NULL OR octet_length(ip_hash) = 32);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_sessions_ua_len') THEN
        ALTER TABLE public.sessions
            ADD CONSTRAINT chk_sessions_ua_len CHECK (user_agent IS NULL OR length(user_agent) <= 512);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'chk_ott_token_hash_32b') THEN
        ALTER TABLE public.one_time_tokens
            ADD CONSTRAINT chk_ott_token_hash_32b CHECK (octet_length(token_hash) = 32);
    END IF;
END
$$;

CREATE TABLE IF NOT EXISTS public.pending_auth_proofs (
    proof_hash   BYTEA PRIMARY KEY CHECK (octet_length(proof_hash) = 32),
    user_id      UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    action       TEXT NOT NULL CHECK (action IN ('login', 'delete_account')),
    session_id   UUID REFERENCES public.sessions(id) ON DELETE CASCADE,
    issued_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at   TIMESTAMPTZ NOT NULL,
    consumed_at  TIMESTAMPTZ,
    CHECK (expires_at > issued_at),
    CHECK (expires_at <= issued_at + interval '30 seconds'),
    CHECK ((action = 'login' AND session_id IS NULL)
        OR (action = 'delete_account' AND session_id IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS public.auth_outbox (
    id                UUID PRIMARY KEY,
    key_id            TEXT NOT NULL CHECK (length(key_id) BETWEEN 1 AND 32),
    template          TEXT NOT NULL CHECK (template IN ('email_verification', 'password_reset')),
    ciphertext        BYTEA CHECK (ciphertext IS NULL OR octet_length(ciphertext) BETWEEN 16 AND 4096),
    nonce             BYTEA CHECK (nonce IS NULL OR octet_length(nonce) = 12),
    ephemeral_pub     BYTEA CHECK (ephemeral_pub IS NULL OR octet_length(ephemeral_pub) = 32),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at        TIMESTAMPTZ NOT NULL,
    next_attempt_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    claimed_at        TIMESTAMPTZ,
    lease_expires_at  TIMESTAMPTZ,
    claim_token_hash  BYTEA CHECK (claim_token_hash IS NULL OR octet_length(claim_token_hash) = 32),
    attempts          INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    max_attempts      INTEGER NOT NULL DEFAULT 5 CHECK (max_attempts BETWEEN 1 AND 10),
    dead_lettered_at  TIMESTAMPTZ,
    CHECK (expires_at > created_at),
    CHECK (dead_lettered_at IS NOT NULL OR (ciphertext IS NOT NULL AND nonce IS NOT NULL AND ephemeral_pub IS NOT NULL))
);

-- Supporting indexes for bounded cleanup and outbox claiming
CREATE INDEX IF NOT EXISTS idx_pending_proofs_expires
    ON public.pending_auth_proofs (expires_at);
CREATE INDEX IF NOT EXISTS idx_ott_expires
    ON public.one_time_tokens (expires_at);
CREATE INDEX IF NOT EXISTS idx_ott_used_at
    ON public.one_time_tokens (used_at) WHERE used_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_sessions_expires
    ON public.sessions (expires_at);
CREATE INDEX IF NOT EXISTS idx_sessions_revoked_at
    ON public.sessions (revoked_at) WHERE revoked_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_outbox_claimable
    ON public.auth_outbox (next_attempt_at, expires_at) WHERE dead_lettered_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_outbox_cleanup
    ON public.auth_outbox (expires_at);
CREATE INDEX IF NOT EXISTS idx_outbox_dead_letter
    ON public.auth_outbox (dead_lettered_at) WHERE dead_lettered_at IS NOT NULL;

-- =============================================================================
-- 2. Trusted schema and isolated least-privilege role hierarchy
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS auth_sec;
REVOKE ALL ON SCHEMA auth_sec FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
ALTER DEFAULT PRIVILEGES IN SCHEMA auth_sec REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

-- Ensure caliber_app stays strictly NOLOGIN / NOBYPASSRLS (group privilege role)
ALTER ROLE caliber_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;

DO $$
DECLARE
    r TEXT;
BEGIN
    -- Three separate NOLOGIN function-owner roles
    FOREACH r IN ARRAY ARRAY['caliber_auth_definer', 'caliber_mailer_definer', 'caliber_maintenance_definer'] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format(
                'CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION',
                r
            );
        END IF;
    END LOOP;

    -- Five runtime roles (created NOLOGIN; operators/CI enable LOGIN with out-of-band passwords)
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'caliber_runtime') THEN
        CREATE ROLE caliber_runtime NOLOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;

    FOREACH r IN ARRAY ARRAY[
        'caliber_verifier_runtime',
        'caliber_session_runtime',
        'caliber_mailer_runtime',
        'caliber_maintenance_runtime'
    ] LOOP
        IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
            EXECUTE format(
                'CREATE ROLE %I NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION',
                r
            );
        END IF;
    END LOOP;
END
$$;

-- Only caliber_runtime inherits caliber_app (for user_datasets / user_experiments + session helpers)
GRANT caliber_app TO caliber_runtime;

GRANT USAGE ON SCHEMA public TO caliber_auth_definer, caliber_mailer_definer, caliber_maintenance_definer;
GRANT USAGE ON SCHEMA auth_sec TO caliber_app, caliber_verifier_runtime, caliber_session_runtime, caliber_mailer_runtime, caliber_maintenance_runtime;
GRANT USAGE ON SCHEMA auth_sec TO caliber_auth_definer, caliber_mailer_definer, caliber_maintenance_definer;

-- =============================================================================
-- 3. Revoke broad runtime grants & apply exact function-owner column grants
-- =============================================================================

REVOKE ALL ON public.users FROM caliber_app, PUBLIC;
REVOKE ALL ON public.sessions FROM caliber_app, PUBLIC;
REVOKE ALL ON public.one_time_tokens FROM caliber_app, PUBLIC;
REVOKE ALL ON public.pending_auth_proofs FROM caliber_app, PUBLIC;
REVOKE ALL ON public.auth_outbox FROM caliber_app, PUBLIC;
REVOKE ALL ON public.audit_logs FROM caliber_app, PUBLIC;

-- Retain only tenant-owned data CRUD on caliber_app (enforced by existing FORCE RLS)
GRANT SELECT, INSERT, UPDATE, DELETE ON public.user_datasets TO caliber_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.user_experiments TO caliber_app;

-- caliber_auth_definer: minimal column-level grants (NO UPDATE on role or mfa_enabled; NO DELETE on users)
GRANT SELECT (id, email, password_hash, role, is_verified, mfa_enabled, created_at, verified_at, deleted_at)
    ON public.users TO caliber_auth_definer;
GRANT INSERT (email, password_hash, role, is_verified, mfa_enabled)
    ON public.users TO caliber_auth_definer;
GRANT UPDATE (email, password_hash, is_verified, verified_at, password_changed_at, deleted_at, updated_at)
    ON public.users TO caliber_auth_definer;

GRANT SELECT (id, token_hash, user_id, csrf_version, created_at, last_seen_at, expires_at, revoked_at)
    ON public.sessions TO caliber_auth_definer;
GRANT INSERT (token_hash, user_id, csrf_version, expires_at, ip_hash, user_agent)
    ON public.sessions TO caliber_auth_definer;
GRANT UPDATE (last_seen_at, csrf_version, revoked_at)
    ON public.sessions TO caliber_auth_definer;

GRANT SELECT (id, token_hash, user_id, purpose, expires_at, used_at)
    ON public.one_time_tokens TO caliber_auth_definer;
GRANT INSERT (token_hash, user_id, purpose, expires_at)
    ON public.one_time_tokens TO caliber_auth_definer;
GRANT UPDATE (used_at)
    ON public.one_time_tokens TO caliber_auth_definer;

GRANT SELECT (proof_hash, user_id, action, session_id, issued_at, expires_at, consumed_at)
    ON public.pending_auth_proofs TO caliber_auth_definer;
GRANT INSERT (proof_hash, user_id, action, session_id, issued_at, expires_at)
    ON public.pending_auth_proofs TO caliber_auth_definer;
GRANT UPDATE (consumed_at)
    ON public.pending_auth_proofs TO caliber_auth_definer;

-- caliber_auth_definer can ONLY enqueue encrypted mail into auth_outbox (cannot claim/read/delete)
GRANT INSERT (id, key_id, template, ciphertext, nonce, ephemeral_pub, expires_at)
    ON public.auth_outbox TO caliber_auth_definer;

-- caliber_auth_definer append-only + session-scoped read on audit_logs
GRANT SELECT (id, actor_user_id, event_type, resource_type, resource_id, outcome, metadata, created_at)
    ON public.audit_logs TO caliber_auth_definer;
GRANT INSERT (actor_user_id, event_type, resource_type, resource_id, outcome, metadata)
    ON public.audit_logs TO caliber_auth_definer;

-- caliber_mailer_definer: ONLY public.auth_outbox claim/update/delete
GRANT SELECT (id, key_id, template, ciphertext, nonce, ephemeral_pub, expires_at, next_attempt_at, claimed_at, lease_expires_at, claim_token_hash, attempts, max_attempts, dead_lettered_at)
    ON public.auth_outbox TO caliber_mailer_definer;
GRANT UPDATE (claimed_at, lease_expires_at, claim_token_hash, next_attempt_at, attempts, dead_lettered_at, ciphertext, nonce, ephemeral_pub)
    ON public.auth_outbox TO caliber_mailer_definer;
GRANT DELETE ON public.auth_outbox TO caliber_mailer_definer;

-- caliber_maintenance_definer: ONLY bounded cleanup SELECT (id/pk/time) + DELETE
GRANT SELECT (proof_hash, expires_at) ON public.pending_auth_proofs TO caliber_maintenance_definer;
GRANT DELETE ON public.pending_auth_proofs TO caliber_maintenance_definer;

GRANT SELECT (id, expires_at, used_at) ON public.one_time_tokens TO caliber_maintenance_definer;
GRANT DELETE ON public.one_time_tokens TO caliber_maintenance_definer;

GRANT SELECT (id, expires_at, revoked_at) ON public.sessions TO caliber_maintenance_definer;
GRANT DELETE ON public.sessions TO caliber_maintenance_definer;

GRANT SELECT (id, expires_at, dead_lettered_at) ON public.auth_outbox TO caliber_maintenance_definer;
GRANT DELETE ON public.auth_outbox TO caliber_maintenance_definer;

-- =============================================================================
-- 4. FORCE ROW LEVEL SECURITY on all protected tables
-- =============================================================================

-- public.users: separate INSERT / SELECT / UPDATE policies; NO runtime policy
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.users FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_users_definer_select ON public.users;
CREATE POLICY p_users_definer_select ON public.users
    FOR SELECT TO caliber_auth_definer USING (true);

DROP POLICY IF EXISTS p_users_definer_insert ON public.users;
CREATE POLICY p_users_definer_insert ON public.users
    FOR INSERT TO caliber_auth_definer
    WITH CHECK (
        role = 'user'
        AND is_verified = FALSE
        AND mfa_enabled = FALSE
        AND deleted_at IS NULL
    );

DROP POLICY IF EXISTS p_users_definer_update ON public.users;
CREATE POLICY p_users_definer_update ON public.users
    FOR UPDATE TO caliber_auth_definer
    USING (deleted_at IS NULL)
    WITH CHECK (true);

-- public.sessions: replace caliber_app policy with caliber_auth_definer only
DROP POLICY IF EXISTS p_sessions_tenant_iso ON public.sessions;
ALTER TABLE public.sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sessions FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_sessions_definer_select ON public.sessions;
CREATE POLICY p_sessions_definer_select ON public.sessions
    FOR SELECT TO caliber_auth_definer USING (true);
DROP POLICY IF EXISTS p_sessions_definer_insert ON public.sessions;
CREATE POLICY p_sessions_definer_insert ON public.sessions
    FOR INSERT TO caliber_auth_definer WITH CHECK (true);
DROP POLICY IF EXISTS p_sessions_definer_update ON public.sessions;
CREATE POLICY p_sessions_definer_update ON public.sessions
    FOR UPDATE TO caliber_auth_definer USING (true) WITH CHECK (true);
DROP POLICY IF EXISTS p_sessions_maint_select ON public.sessions;
CREATE POLICY p_sessions_maint_select ON public.sessions
    FOR SELECT TO caliber_maintenance_definer USING (true);
DROP POLICY IF EXISTS p_sessions_maint_delete ON public.sessions;
CREATE POLICY p_sessions_maint_delete ON public.sessions
    FOR DELETE TO caliber_maintenance_definer
    USING (expires_at < now() - interval '7 days' OR revoked_at < now() - interval '7 days');

-- public.one_time_tokens: caliber_auth_definer + bounded maintenance delete
DROP POLICY IF EXISTS p_ott_tenant_iso ON public.one_time_tokens;
ALTER TABLE public.one_time_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.one_time_tokens FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_ott_definer_select ON public.one_time_tokens;
CREATE POLICY p_ott_definer_select ON public.one_time_tokens
    FOR SELECT TO caliber_auth_definer USING (true);
DROP POLICY IF EXISTS p_ott_definer_insert ON public.one_time_tokens;
CREATE POLICY p_ott_definer_insert ON public.one_time_tokens
    FOR INSERT TO caliber_auth_definer WITH CHECK (true);
DROP POLICY IF EXISTS p_ott_definer_update ON public.one_time_tokens;
CREATE POLICY p_ott_definer_update ON public.one_time_tokens
    FOR UPDATE TO caliber_auth_definer USING (true) WITH CHECK (true);
DROP POLICY IF EXISTS p_ott_maint_select ON public.one_time_tokens;
CREATE POLICY p_ott_maint_select ON public.one_time_tokens
    FOR SELECT TO caliber_maintenance_definer USING (true);
DROP POLICY IF EXISTS p_ott_maint_delete ON public.one_time_tokens;
CREATE POLICY p_ott_maint_delete ON public.one_time_tokens
    FOR DELETE TO caliber_maintenance_definer
    USING (expires_at < now() OR used_at < now() - interval '7 days');

-- public.pending_auth_proofs: caliber_auth_definer + expired-only maintenance delete
ALTER TABLE public.pending_auth_proofs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pending_auth_proofs FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_proofs_definer_select ON public.pending_auth_proofs;
CREATE POLICY p_proofs_definer_select ON public.pending_auth_proofs
    FOR SELECT TO caliber_auth_definer USING (true);
DROP POLICY IF EXISTS p_proofs_definer_insert ON public.pending_auth_proofs;
CREATE POLICY p_proofs_definer_insert ON public.pending_auth_proofs
    FOR INSERT TO caliber_auth_definer WITH CHECK (consumed_at IS NULL);
DROP POLICY IF EXISTS p_proofs_definer_update ON public.pending_auth_proofs;
CREATE POLICY p_proofs_definer_update ON public.pending_auth_proofs
    FOR UPDATE TO caliber_auth_definer USING (consumed_at IS NULL) WITH CHECK (true);
DROP POLICY IF EXISTS p_proofs_maint_select ON public.pending_auth_proofs;
CREATE POLICY p_proofs_maint_select ON public.pending_auth_proofs
    FOR SELECT TO caliber_maintenance_definer USING (true);
DROP POLICY IF EXISTS p_proofs_maint_delete ON public.pending_auth_proofs;
CREATE POLICY p_proofs_maint_delete ON public.pending_auth_proofs
    FOR DELETE TO caliber_maintenance_definer
    USING (expires_at < now());

-- public.auth_outbox: insert-only definer, claim/complete mailer, expired/dead-letter maintenance
ALTER TABLE public.auth_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auth_outbox FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_outbox_definer_insert ON public.auth_outbox;
CREATE POLICY p_outbox_definer_insert ON public.auth_outbox
    FOR INSERT TO caliber_auth_definer WITH CHECK (dead_lettered_at IS NULL AND attempts = 0);
DROP POLICY IF EXISTS p_outbox_mailer_select ON public.auth_outbox;
CREATE POLICY p_outbox_mailer_select ON public.auth_outbox
    FOR SELECT TO caliber_mailer_definer USING (true);
DROP POLICY IF EXISTS p_outbox_mailer_update ON public.auth_outbox;
CREATE POLICY p_outbox_mailer_update ON public.auth_outbox
    FOR UPDATE TO caliber_mailer_definer USING (true) WITH CHECK (true);
DROP POLICY IF EXISTS p_outbox_mailer_delete ON public.auth_outbox;
CREATE POLICY p_outbox_mailer_delete ON public.auth_outbox
    FOR DELETE TO caliber_mailer_definer USING (true);
DROP POLICY IF EXISTS p_outbox_maint_select ON public.auth_outbox;
CREATE POLICY p_outbox_maint_select ON public.auth_outbox
    FOR SELECT TO caliber_maintenance_definer USING (true);
DROP POLICY IF EXISTS p_outbox_maint_delete ON public.auth_outbox;
CREATE POLICY p_outbox_maint_delete ON public.auth_outbox
    FOR DELETE TO caliber_maintenance_definer
    USING ((dead_lettered_at IS NOT NULL AND dead_lettered_at < now() - interval '7 days')
        OR expires_at < now() - interval '1 day');

-- public.audit_logs: replace caliber_app policies with caliber_auth_definer only
DROP POLICY IF EXISTS p_audit_logs_read_own ON public.audit_logs;
DROP POLICY IF EXISTS p_audit_logs_insert_own ON public.audit_logs;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_audit_definer_select ON public.audit_logs;
CREATE POLICY p_audit_definer_select ON public.audit_logs
    FOR SELECT TO caliber_auth_definer USING (true);
DROP POLICY IF EXISTS p_audit_definer_insert ON public.audit_logs;
CREATE POLICY p_audit_definer_insert ON public.audit_logs
    FOR INSERT TO caliber_auth_definer WITH CHECK (true);

-- =============================================================================
-- 5. SECURITY DEFINER functions (fixed search_path = pg_catalog, pg_temp; no SQLi)
-- =============================================================================

-- 5a. auth_sec.register_user_with_token (atomic, returns VOID for anti-enumeration)
CREATE OR REPLACE FUNCTION auth_sec.register_user_with_token(
    p_email         TEXT,
    p_password_hash TEXT,
    p_ott_token_hash BYTEA,
    p_ttl_seconds   INTEGER,
    p_outbox_id     UUID,
    p_key_id        TEXT,
    p_ciphertext    BYTEA,
    p_nonce         BYTEA,
    p_ephemeral_pub BYTEA
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_email   TEXT;
    v_user_id UUID;
    v_expires TIMESTAMPTZ;
BEGIN
    v_email := pg_catalog.lower(pg_catalog.btrim(p_email));
    IF v_email IS NULL OR pg_catalog.length(v_email) < 3 OR pg_catalog.length(v_email) > 320 OR v_email NOT LIKE '%_@_%._%' THEN
        RAISE EXCEPTION 'Invalid email format' USING ERRCODE = '22023';
    END IF;
    IF p_password_hash IS NULL OR p_password_hash NOT LIKE '$argon2id$%' OR pg_catalog.length(p_password_hash) NOT BETWEEN 60 AND 255 THEN
        RAISE EXCEPTION 'Invalid password hash format' USING ERRCODE = '22023';
    END IF;
    IF p_ott_token_hash IS NULL OR pg_catalog.octet_length(p_ott_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;
    IF p_ttl_seconds IS NULL OR p_ttl_seconds NOT BETWEEN 60 AND 86400 THEN
        RAISE EXCEPTION 'Verification TTL must be between 60 and 86400 seconds' USING ERRCODE = '22023';
    END IF;
    IF p_outbox_id IS NULL OR p_key_id IS NULL OR pg_catalog.length(p_key_id) NOT BETWEEN 1 AND 32 THEN
        RAISE EXCEPTION 'Invalid outbox key metadata' USING ERRCODE = '22023';
    END IF;
    IF p_ciphertext IS NULL OR pg_catalog.octet_length(p_ciphertext) NOT BETWEEN 16 AND 4096
       OR p_nonce IS NULL OR pg_catalog.octet_length(p_nonce) <> 12
       OR p_ephemeral_pub IS NULL OR pg_catalog.octet_length(p_ephemeral_pub) <> 32 THEN
        RAISE EXCEPTION 'Invalid encrypted outbox payload' USING ERRCODE = '22023';
    END IF;

    BEGIN
        INSERT INTO public.users (email, password_hash, role, is_verified, mfa_enabled)
        VALUES (v_email, p_password_hash, 'user', FALSE, FALSE)
        RETURNING id INTO v_user_id;
    EXCEPTION WHEN unique_violation THEN
        RETURN;
    END;

    v_expires := pg_catalog.now() + pg_catalog.make_interval(secs => p_ttl_seconds);

    INSERT INTO public.one_time_tokens (token_hash, user_id, purpose, expires_at)
    VALUES (p_ott_token_hash, v_user_id, 'email_verification', v_expires);

    INSERT INTO public.auth_outbox (id, key_id, template, ciphertext, nonce, ephemeral_pub, expires_at)
    VALUES (p_outbox_id, p_key_id, 'email_verification', p_ciphertext, p_nonce, p_ephemeral_pub, v_expires);
END;
$$;

-- 5b. auth_sec.issue_verification_token (resend, returns VOID)
CREATE OR REPLACE FUNCTION auth_sec.issue_verification_token(
    p_email         TEXT,
    p_ott_token_hash BYTEA,
    p_ttl_seconds   INTEGER,
    p_outbox_id     UUID,
    p_key_id        TEXT,
    p_ciphertext    BYTEA,
    p_nonce         BYTEA,
    p_ephemeral_pub BYTEA
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_email   TEXT;
    v_user_id UUID;
    v_expires TIMESTAMPTZ;
BEGIN
    v_email := pg_catalog.lower(pg_catalog.btrim(p_email));
    IF v_email IS NULL OR pg_catalog.length(v_email) < 3 OR pg_catalog.length(v_email) > 320 THEN
        RAISE EXCEPTION 'Invalid email format' USING ERRCODE = '22023';
    END IF;
    IF p_ott_token_hash IS NULL OR pg_catalog.octet_length(p_ott_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;
    IF p_ttl_seconds IS NULL OR p_ttl_seconds NOT BETWEEN 60 AND 86400 THEN
        RAISE EXCEPTION 'Verification TTL must be between 60 and 86400 seconds' USING ERRCODE = '22023';
    END IF;
    IF p_outbox_id IS NULL OR p_key_id IS NULL OR pg_catalog.length(p_key_id) NOT BETWEEN 1 AND 32
       OR p_ciphertext IS NULL OR pg_catalog.octet_length(p_ciphertext) NOT BETWEEN 16 AND 4096
       OR p_nonce IS NULL OR pg_catalog.octet_length(p_nonce) <> 12
       OR p_ephemeral_pub IS NULL OR pg_catalog.octet_length(p_ephemeral_pub) <> 32 THEN
        RAISE EXCEPTION 'Invalid encrypted outbox payload' USING ERRCODE = '22023';
    END IF;

    SELECT u.id INTO v_user_id
    FROM public.users u
    WHERE u.email = v_email AND u.is_verified = FALSE AND u.deleted_at IS NULL
    LIMIT 1;

    IF v_user_id IS NULL THEN
        RETURN;
    END IF;

    UPDATE public.one_time_tokens
    SET used_at = pg_catalog.now()
    WHERE user_id = v_user_id AND purpose = 'email_verification' AND used_at IS NULL;

    v_expires := pg_catalog.now() + pg_catalog.make_interval(secs => p_ttl_seconds);

    INSERT INTO public.one_time_tokens (token_hash, user_id, purpose, expires_at)
    VALUES (p_ott_token_hash, v_user_id, 'email_verification', v_expires);

    INSERT INTO public.auth_outbox (id, key_id, template, ciphertext, nonce, ephemeral_pub, expires_at)
    VALUES (p_outbox_id, p_key_id, 'email_verification', p_ciphertext, p_nonce, p_ephemeral_pub, v_expires);
END;
$$;

-- 5c. auth_sec.verify_email_by_token (derives user solely from token)
CREATE OR REPLACE FUNCTION auth_sec.verify_email_by_token(
    p_ott_token_hash BYTEA
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_id UUID;
BEGIN
    IF p_ott_token_hash IS NULL OR pg_catalog.octet_length(p_ott_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;

    UPDATE public.one_time_tokens
    SET used_at = pg_catalog.now()
    WHERE token_hash = p_ott_token_hash
      AND purpose = 'email_verification'
      AND used_at IS NULL
      AND expires_at > pg_catalog.now()
    RETURNING user_id INTO v_user_id;

    IF v_user_id IS NULL THEN
        RETURN FALSE;
    END IF;

    UPDATE public.users
    SET is_verified = TRUE, verified_at = pg_catalog.now(), updated_at = pg_catalog.now()
    WHERE id = v_user_id AND deleted_at IS NULL;

    RETURN FOUND;
END;
$$;

-- 5d. auth_sec.issue_password_reset_token (max 30m TTL, returns VOID)
CREATE OR REPLACE FUNCTION auth_sec.issue_password_reset_token(
    p_email         TEXT,
    p_ott_token_hash BYTEA,
    p_ttl_seconds   INTEGER,
    p_outbox_id     UUID,
    p_key_id        TEXT,
    p_ciphertext    BYTEA,
    p_nonce         BYTEA,
    p_ephemeral_pub BYTEA
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_email   TEXT;
    v_user_id UUID;
    v_expires TIMESTAMPTZ;
BEGIN
    v_email := pg_catalog.lower(pg_catalog.btrim(p_email));
    IF v_email IS NULL OR pg_catalog.length(v_email) < 3 OR pg_catalog.length(v_email) > 320 THEN
        RAISE EXCEPTION 'Invalid email format' USING ERRCODE = '22023';
    END IF;
    IF p_ott_token_hash IS NULL OR pg_catalog.octet_length(p_ott_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;
    IF p_ttl_seconds IS NULL OR p_ttl_seconds NOT BETWEEN 60 AND 1800 THEN
        RAISE EXCEPTION 'Password reset TTL must be between 60 and 1800 seconds' USING ERRCODE = '22023';
    END IF;
    IF p_outbox_id IS NULL OR p_key_id IS NULL OR pg_catalog.length(p_key_id) NOT BETWEEN 1 AND 32
       OR p_ciphertext IS NULL OR pg_catalog.octet_length(p_ciphertext) NOT BETWEEN 16 AND 4096
       OR p_nonce IS NULL OR pg_catalog.octet_length(p_nonce) <> 12
       OR p_ephemeral_pub IS NULL OR pg_catalog.octet_length(p_ephemeral_pub) <> 32 THEN
        RAISE EXCEPTION 'Invalid encrypted outbox payload' USING ERRCODE = '22023';
    END IF;

    SELECT u.id INTO v_user_id
    FROM public.users u
    WHERE u.email = v_email AND u.deleted_at IS NULL
    LIMIT 1;

    IF v_user_id IS NULL THEN
        RETURN;
    END IF;

    UPDATE public.one_time_tokens
    SET used_at = pg_catalog.now()
    WHERE user_id = v_user_id AND purpose = 'password_reset' AND used_at IS NULL;

    v_expires := pg_catalog.now() + pg_catalog.make_interval(secs => p_ttl_seconds);

    INSERT INTO public.one_time_tokens (token_hash, user_id, purpose, expires_at)
    VALUES (p_ott_token_hash, v_user_id, 'password_reset', v_expires);

    INSERT INTO public.auth_outbox (id, key_id, template, ciphertext, nonce, ephemeral_pub, expires_at)
    VALUES (p_outbox_id, p_key_id, 'password_reset', p_ciphertext, p_nonce, p_ephemeral_pub, v_expires);
END;
$$;

-- 5e. auth_sec.reset_password_by_token (derives user solely from token; revokes all sessions)
CREATE OR REPLACE FUNCTION auth_sec.reset_password_by_token(
    p_ott_token_hash    BYTEA,
    p_new_password_hash TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_id UUID;
BEGIN
    IF p_ott_token_hash IS NULL OR pg_catalog.octet_length(p_ott_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;
    IF p_new_password_hash IS NULL OR p_new_password_hash NOT LIKE '$argon2id$%' OR pg_catalog.length(p_new_password_hash) NOT BETWEEN 60 AND 255 THEN
        RAISE EXCEPTION 'Invalid password hash format' USING ERRCODE = '22023';
    END IF;

    UPDATE public.one_time_tokens
    SET used_at = pg_catalog.now()
    WHERE token_hash = p_ott_token_hash
      AND purpose = 'password_reset'
      AND used_at IS NULL
      AND expires_at > pg_catalog.now()
    RETURNING user_id INTO v_user_id;

    IF v_user_id IS NULL THEN
        RETURN FALSE;
    END IF;

    UPDATE public.users
    SET password_hash = p_new_password_hash, password_changed_at = pg_catalog.now(), updated_at = pg_catalog.now()
    WHERE id = v_user_id AND deleted_at IS NULL;

    IF NOT FOUND THEN
        RETURN FALSE;
    END IF;

    UPDATE public.sessions
    SET revoked_at = pg_catalog.now()
    WHERE user_id = v_user_id AND revoked_at IS NULL;

    RETURN TRUE;
END;
$$;

-- 5f. auth_sec.lookup_for_login (verifier-only; does NOT mint any proof)
CREATE OR REPLACE FUNCTION auth_sec.lookup_for_login(
    p_email TEXT
)
RETURNS TABLE (
    user_id       UUID,
    password_hash TEXT,
    role          TEXT,
    is_verified   BOOLEAN,
    deleted_at    TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_email TEXT;
BEGIN
    v_email := pg_catalog.lower(pg_catalog.btrim(p_email));
    IF v_email IS NULL OR pg_catalog.length(v_email) < 3 OR pg_catalog.length(v_email) > 320 THEN
        RETURN;
    END IF;

    RETURN QUERY
    SELECT u.id, u.password_hash, u.role, u.is_verified, u.deleted_at
    FROM public.users u
    WHERE u.email = v_email
    LIMIT 1;
END;
$$;

-- 5g. auth_sec.lookup_for_step_up (verifier-only; bound strictly to active session)
CREATE OR REPLACE FUNCTION auth_sec.lookup_for_step_up(
    p_session_token_hash BYTEA
)
RETURNS TABLE (
    session_id    UUID,
    user_id       UUID,
    password_hash TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF p_session_token_hash IS NULL OR pg_catalog.octet_length(p_session_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Session token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;

    RETURN QUERY
    SELECT s.id, u.id, u.password_hash
    FROM public.sessions s
    JOIN public.users u ON u.id = s.user_id
    WHERE s.token_hash = p_session_token_hash
      AND s.revoked_at IS NULL
      AND s.expires_at > pg_catalog.now()
      AND s.last_seen_at > pg_catalog.now() - interval '24 hours'
      AND u.deleted_at IS NULL
    LIMIT 1;
END;
$$;

-- 5h. auth_sec.record_verified_proof (verifier-only)
CREATE OR REPLACE FUNCTION auth_sec.record_verified_proof(
    p_proof_hash  BYTEA,
    p_user_id     UUID,
    p_action      TEXT,
    p_session_id  UUID,
    p_ttl_seconds INTEGER
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_ok    BOOLEAN;
    v_session_ok BOOLEAN;
    v_now        TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_proof_hash IS NULL OR pg_catalog.octet_length(p_proof_hash) <> 32 THEN
        RAISE EXCEPTION 'Proof hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;
    IF p_user_id IS NULL THEN
        RAISE EXCEPTION 'User ID is required' USING ERRCODE = '22023';
    END IF;
    IF p_action NOT IN ('login', 'delete_account') THEN
        RAISE EXCEPTION 'Invalid proof action' USING ERRCODE = '22023';
    END IF;
    IF p_ttl_seconds IS NULL OR p_ttl_seconds NOT BETWEEN 5 AND 30 THEN
        RAISE EXCEPTION 'Proof TTL must be between 5 and 30 seconds' USING ERRCODE = '22023';
    END IF;

    SELECT TRUE INTO v_user_ok
    FROM public.users u
    WHERE u.id = p_user_id AND u.deleted_at IS NULL;

    IF NOT COALESCE(v_user_ok, FALSE) THEN
        RAISE EXCEPTION 'Proof target user unavailable' USING ERRCODE = '22023';
    END IF;

    IF p_action = 'login' AND p_session_id IS NOT NULL THEN
        RAISE EXCEPTION 'Login proof must not specify a session ID' USING ERRCODE = '22023';
    END IF;

    IF p_action = 'delete_account' THEN
        IF p_session_id IS NULL THEN
            RAISE EXCEPTION 'Delete proof requires active session ID' USING ERRCODE = '22023';
        END IF;
        SELECT TRUE INTO v_session_ok
        FROM public.sessions s
        WHERE s.id = p_session_id
          AND s.user_id = p_user_id
          AND s.revoked_at IS NULL
          AND s.expires_at > v_now
          AND s.last_seen_at > v_now - interval '24 hours';
        IF NOT COALESCE(v_session_ok, FALSE) THEN
            RAISE EXCEPTION 'Delete proof requires valid active session for user' USING ERRCODE = '22023';
        END IF;
    END IF;

    INSERT INTO public.pending_auth_proofs (proof_hash, user_id, action, session_id, issued_at, expires_at)
    VALUES (p_proof_hash, p_user_id, p_action, p_session_id, v_now, v_now + pg_catalog.make_interval(secs => p_ttl_seconds));
END;
$$;

-- 5i. auth_sec.create_session (session-issuer-only; NO p_user_id)
CREATE OR REPLACE FUNCTION auth_sec.create_session(
    p_proof_hash        BYTEA,
    p_token_hash        BYTEA,
    p_expires_at        TIMESTAMPTZ,
    p_ip_hash           BYTEA,
    p_user_agent        TEXT,
    p_revoke_token_hash BYTEA DEFAULT NULL
)
RETURNS TABLE (
    session_id   UUID,
    csrf_version INTEGER
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_id  UUID;
    v_verified BOOLEAN;
    v_deleted  TIMESTAMPTZ;
    v_now      TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_proof_hash IS NULL OR pg_catalog.octet_length(p_proof_hash) <> 32
       OR p_token_hash IS NULL OR pg_catalog.octet_length(p_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Hashes must be 32 bytes' USING ERRCODE = '22023';
    END IF;
    IF p_ip_hash IS NOT NULL AND pg_catalog.octet_length(p_ip_hash) <> 32 THEN
        RAISE EXCEPTION 'IP hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;
    IF p_user_agent IS NOT NULL AND pg_catalog.length(p_user_agent) > 512 THEN
        RAISE EXCEPTION 'User agent exceeds 512 characters' USING ERRCODE = '22023';
    END IF;
    IF p_expires_at IS NULL OR p_expires_at <= v_now OR p_expires_at > v_now + interval '7 days' THEN
        RAISE EXCEPTION 'Session expiration must be in the future and at most 7 days' USING ERRCODE = '22023';
    END IF;

    UPDATE public.pending_auth_proofs
    SET consumed_at = v_now
    WHERE proof_hash = p_proof_hash
      AND action = 'login'
      AND session_id IS NULL
      AND consumed_at IS NULL
      AND expires_at > v_now
    RETURNING user_id INTO v_user_id;

    IF v_user_id IS NULL THEN
        RETURN;
    END IF;

    SELECT u.is_verified, u.deleted_at INTO v_verified, v_deleted
    FROM public.users u
    WHERE u.id = v_user_id;

    IF NOT COALESCE(v_verified, FALSE) OR v_deleted IS NOT NULL THEN
        RAISE EXCEPTION 'Account is not eligible for session creation' USING ERRCODE = '42501';
    END IF;

    IF p_revoke_token_hash IS NOT NULL THEN
        IF pg_catalog.octet_length(p_revoke_token_hash) <> 32 THEN
            RAISE EXCEPTION 'Revoke token hash must be 32 bytes' USING ERRCODE = '22023';
        END IF;
        UPDATE public.sessions
        SET revoked_at = v_now
        WHERE token_hash = p_revoke_token_hash AND revoked_at IS NULL;
    END IF;

    RETURN QUERY
    INSERT INTO public.sessions (token_hash, user_id, csrf_version, expires_at, ip_hash, user_agent)
    VALUES (p_token_hash, v_user_id, 1, p_expires_at, p_ip_hash, p_user_agent)
    RETURNING id, public.sessions.csrf_version;
END;
$$;

-- 5j. auth_sec.soft_delete_account_by_session (session-issuer-only; bound to session + delete proof)
CREATE OR REPLACE FUNCTION auth_sec.soft_delete_account_by_session(
    p_session_token_hash BYTEA,
    p_proof_hash         BYTEA
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_session_id   UUID;
    v_user_id      UUID;
    v_proof_user   UUID;
    v_proof_sess   UUID;
    v_now          TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_session_token_hash IS NULL OR pg_catalog.octet_length(p_session_token_hash) <> 32
       OR p_proof_hash IS NULL OR pg_catalog.octet_length(p_proof_hash) <> 32 THEN
        RAISE EXCEPTION 'Hashes must be 32 bytes' USING ERRCODE = '22023';
    END IF;

    SELECT s.id, s.user_id INTO v_session_id, v_user_id
    FROM public.sessions s
    JOIN public.users u ON u.id = s.user_id
    WHERE s.token_hash = p_session_token_hash
      AND s.revoked_at IS NULL
      AND s.expires_at > v_now
      AND s.last_seen_at > v_now - interval '24 hours'
      AND u.deleted_at IS NULL
    LIMIT 1;

    IF v_session_id IS NULL THEN
        RETURN FALSE;
    END IF;

    UPDATE public.pending_auth_proofs
    SET consumed_at = v_now
    WHERE proof_hash = p_proof_hash
      AND action = 'delete_account'
      AND user_id = v_user_id
      AND session_id = v_session_id
      AND consumed_at IS NULL
      AND expires_at > v_now
    RETURNING user_id, session_id INTO v_proof_user, v_proof_sess;

    IF v_proof_user IS NULL THEN
        RETURN FALSE;
    END IF;

    UPDATE public.users
    SET deleted_at = v_now,
        email = 'deleted+' || id::text || '@deleted.invalid',
        updated_at = v_now
    WHERE id = v_user_id AND deleted_at IS NULL;

    UPDATE public.sessions
    SET revoked_at = v_now
    WHERE user_id = v_user_id AND revoked_at IS NULL;

    UPDATE public.one_time_tokens
    SET used_at = v_now
    WHERE user_id = v_user_id AND used_at IS NULL;

    RETURN TRUE;
END;
$$;

-- 5k. auth_sec.get_my_profile (general runtime; replaces direct users SELECT)
CREATE OR REPLACE FUNCTION auth_sec.get_my_profile(
    p_session_token_hash BYTEA
)
RETURNS TABLE (
    user_id      UUID,
    email        TEXT,
    role         TEXT,
    is_verified  BOOLEAN,
    mfa_enabled  BOOLEAN,
    csrf_version INTEGER,
    session_id   UUID,
    created_at   TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_now TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_session_token_hash IS NULL OR pg_catalog.octet_length(p_session_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Session token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;

    RETURN QUERY
    SELECT u.id, u.email, u.role, u.is_verified, u.mfa_enabled, s.csrf_version, s.id, u.created_at
    FROM public.sessions s
    JOIN public.users u ON u.id = s.user_id
    WHERE s.token_hash = p_session_token_hash
      AND s.revoked_at IS NULL
      AND s.expires_at > v_now
      AND s.last_seen_at > v_now - interval '24 hours'
      AND u.deleted_at IS NULL
    LIMIT 1;

    UPDATE public.sessions
    SET last_seen_at = v_now
    WHERE token_hash = p_session_token_hash
      AND revoked_at IS NULL
      AND expires_at > v_now
      AND last_seen_at < v_now - interval '5 minutes';
END;
$$;

-- 5l. auth_sec.rotate_csrf_version, list_my_sessions, revoke_current_session, revoke_all_my_sessions
CREATE OR REPLACE FUNCTION auth_sec.rotate_csrf_version(p_session_token_hash BYTEA)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_ver INTEGER;
    v_now TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_session_token_hash IS NULL OR pg_catalog.octet_length(p_session_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Session token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;

    UPDATE public.sessions
    SET csrf_version = csrf_version + 1
    WHERE token_hash = p_session_token_hash
      AND revoked_at IS NULL
      AND expires_at > v_now
      AND last_seen_at > v_now - interval '24 hours'
    RETURNING csrf_version INTO v_ver;

    RETURN v_ver;
END;
$$;

CREATE OR REPLACE FUNCTION auth_sec.list_my_sessions(p_session_token_hash BYTEA)
RETURNS TABLE (
    session_id   UUID,
    created_at   TIMESTAMPTZ,
    last_seen_at TIMESTAMPTZ,
    expires_at   TIMESTAMPTZ,
    is_current   BOOLEAN
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_id UUID;
    v_sid     UUID;
    v_now     TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_session_token_hash IS NULL OR pg_catalog.octet_length(p_session_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Session token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;

    SELECT s.id, s.user_id INTO v_sid, v_user_id
    FROM public.sessions s
    JOIN public.users u ON u.id = s.user_id
    WHERE s.token_hash = p_session_token_hash
      AND s.revoked_at IS NULL
      AND s.expires_at > v_now
      AND s.last_seen_at > v_now - interval '24 hours'
      AND u.deleted_at IS NULL
    LIMIT 1;

    IF v_user_id IS NULL THEN
        RETURN;
    END IF;

    RETURN QUERY
    SELECT s.id, s.created_at, s.last_seen_at, s.expires_at, (s.id = v_sid)
    FROM public.sessions s
    WHERE s.user_id = v_user_id
      AND s.revoked_at IS NULL
      AND s.expires_at > v_now
    ORDER BY s.last_seen_at DESC
    LIMIT 50;
END;
$$;

CREATE OR REPLACE FUNCTION auth_sec.revoke_current_session(p_session_token_hash BYTEA)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF p_session_token_hash IS NULL OR pg_catalog.octet_length(p_session_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Session token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;

    UPDATE public.sessions
    SET revoked_at = pg_catalog.now()
    WHERE token_hash = p_session_token_hash AND revoked_at IS NULL;

    RETURN FOUND;
END;
$$;

CREATE OR REPLACE FUNCTION auth_sec.revoke_all_my_sessions(p_session_token_hash BYTEA)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_id UUID;
    v_count   INTEGER;
    v_now     TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_session_token_hash IS NULL OR pg_catalog.octet_length(p_session_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Session token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;

    SELECT s.user_id INTO v_user_id
    FROM public.sessions s
    JOIN public.users u ON u.id = s.user_id
    WHERE s.token_hash = p_session_token_hash
      AND s.revoked_at IS NULL
      AND s.expires_at > v_now
      AND s.last_seen_at > v_now - interval '24 hours'
      AND u.deleted_at IS NULL
    LIMIT 1;

    IF v_user_id IS NULL THEN
        RETURN 0;
    END IF;

    UPDATE public.sessions
    SET revoked_at = v_now
    WHERE user_id = v_user_id AND revoked_at IS NULL;

    GET DIAGNOSTICS v_count = ROW_COUNT;
    RETURN v_count;
END;
$$;

-- 5m. Controlled audit logging (allow-listed events, bounded metadata, no secret keys)
CREATE OR REPLACE FUNCTION auth_sec.append_audit_event(
    p_session_token_hash BYTEA,
    p_event_type         TEXT,
    p_resource_type      TEXT,
    p_resource_id        UUID,
    p_outcome            TEXT,
    p_metadata           JSONB DEFAULT '{}'::jsonb
)
RETURNS VOID
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_actor UUID := NULL;
    v_key   TEXT;
    v_now   TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_event_type NOT IN (
        'auth.register', 'auth.email_verify', 'auth.email_resend',
        'auth.login', 'auth.login_anomaly', 'auth.logout',
        'auth.password_reset_request', 'auth.password_reset_confirm',
        'auth.csrf_rotate', 'authz.role_denied',
        'account.export', 'account.delete', 'test.event'
    ) THEN
        RAISE EXCEPTION 'Event type not allow-listed' USING ERRCODE = '22023';
    END IF;
    IF p_outcome NOT IN ('success', 'denied', 'failure') THEN
        RAISE EXCEPTION 'Invalid audit outcome' USING ERRCODE = '22023';
    END IF;
    IF p_metadata IS NULL THEN
        p_metadata := '{}'::jsonb;
    END IF;
    IF pg_catalog.pg_column_size(p_metadata) > 2048 THEN
        RAISE EXCEPTION 'Audit metadata exceeds 2048 bytes' USING ERRCODE = '22023';
    END IF;
    IF pg_catalog.jsonb_typeof(p_metadata) <> 'object' THEN
        RAISE EXCEPTION 'Audit metadata must be a JSON object' USING ERRCODE = '22023';
    END IF;

    FOR v_key IN SELECT pg_catalog.jsonb_object_keys(p_metadata) LOOP
        IF pg_catalog.lower(v_key) ~ '(password|token|cookie|secret|hash|email|authorization)' THEN
            RAISE EXCEPTION 'Forbidden key in audit metadata' USING ERRCODE = '22023';
        END IF;
    END LOOP;

    IF p_session_token_hash IS NOT NULL THEN
        IF pg_catalog.octet_length(p_session_token_hash) <> 32 THEN
            RAISE EXCEPTION 'Session token hash must be 32 bytes' USING ERRCODE = '22023';
        END IF;
        SELECT s.user_id INTO v_actor
        FROM public.sessions s
        WHERE s.token_hash = p_session_token_hash
          AND s.revoked_at IS NULL
          AND s.expires_at > v_now
        LIMIT 1;
    END IF;

    INSERT INTO public.audit_logs (actor_user_id, event_type, resource_type, resource_id, outcome, metadata)
    VALUES (v_actor, p_event_type, p_resource_type, p_resource_id, p_outcome, p_metadata);
END;
$$;

CREATE OR REPLACE FUNCTION auth_sec.list_my_audit_events(
    p_session_token_hash BYTEA,
    p_limit              INTEGER DEFAULT 50
)
RETURNS TABLE (
    event_id      UUID,
    event_type    TEXT,
    resource_type TEXT,
    resource_id   UUID,
    outcome       TEXT,
    metadata      JSONB,
    created_at    TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_user_id UUID;
    v_limit   INTEGER;
    v_now     TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_session_token_hash IS NULL OR pg_catalog.octet_length(p_session_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Session token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;
    IF p_limit IS NULL OR p_limit NOT BETWEEN 1 AND 100 THEN
        RAISE EXCEPTION 'Limit must be between 1 and 100' USING ERRCODE = '22023';
    END IF;
    v_limit := p_limit;

    SELECT s.user_id INTO v_user_id
    FROM public.sessions s
    JOIN public.users u ON u.id = s.user_id
    WHERE s.token_hash = p_session_token_hash
      AND s.revoked_at IS NULL
      AND s.expires_at > v_now
      AND s.last_seen_at > v_now - interval '24 hours'
      AND u.deleted_at IS NULL
    LIMIT 1;

    IF v_user_id IS NULL THEN
        RETURN;
    END IF;

    RETURN QUERY
    SELECT a.id, a.event_type, a.resource_type, a.resource_id, a.outcome, a.metadata, a.created_at
    FROM public.audit_logs a
    WHERE a.actor_user_id = v_user_id
    ORDER BY a.created_at DESC
    LIMIT v_limit;
END;
$$;

-- 5n. Mailer functions (owned by caliber_mailer_definer; at-least-once delivery)
CREATE OR REPLACE FUNCTION auth_sec.claim_outbox_batch(
    p_limit         INTEGER,
    p_lease_seconds INTEGER
)
RETURNS TABLE (
    outbox_id     UUID,
    claim_token   BYTEA,
    key_id        TEXT,
    template      TEXT,
    ciphertext    BYTEA,
    nonce         BYTEA,
    ephemeral_pub BYTEA,
    expires_at    TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_row   RECORD;
    v_token BYTEA;
    v_now   TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_limit IS NULL OR p_limit NOT BETWEEN 1 AND 50 THEN
        RAISE EXCEPTION 'Batch limit must be between 1 and 50' USING ERRCODE = '22023';
    END IF;
    IF p_lease_seconds IS NULL OR p_lease_seconds NOT BETWEEN 30 AND 300 THEN
        RAISE EXCEPTION 'Lease duration must be between 30 and 300 seconds' USING ERRCODE = '22023';
    END IF;

    FOR v_row IN
        SELECT o.id, o.key_id, o.template, o.ciphertext, o.nonce, o.ephemeral_pub, o.expires_at
        FROM public.auth_outbox o
        WHERE o.dead_lettered_at IS NULL
          AND o.expires_at > v_now
          AND o.next_attempt_at <= v_now
          AND (o.lease_expires_at IS NULL OR o.lease_expires_at < v_now)
          AND o.attempts < o.max_attempts
        ORDER BY o.next_attempt_at ASC
        LIMIT p_limit
        FOR UPDATE SKIP LOCKED
    LOOP
        v_token := public.gen_random_bytes(32);

        UPDATE public.auth_outbox
        SET claimed_at = v_now,
            lease_expires_at = v_now + pg_catalog.make_interval(secs => p_lease_seconds),
            claim_token_hash = pg_catalog.sha256(v_token),
            attempts = attempts + 1
        WHERE id = v_row.id;

        outbox_id := v_row.id;
        claim_token := v_token;
        key_id := v_row.key_id;
        template := v_row.template;
        ciphertext := v_row.ciphertext;
        nonce := v_row.nonce;
        ephemeral_pub := v_row.ephemeral_pub;
        expires_at := v_row.expires_at;
        RETURN NEXT;
    END LOOP;
END;
$$;

CREATE OR REPLACE FUNCTION auth_sec.complete_outbox_item(
    p_outbox_id   UUID,
    p_claim_token BYTEA,
    p_delivered   BOOLEAN
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_attempts     INTEGER;
    v_max_attempts INTEGER;
    v_expires      TIMESTAMPTZ;
    v_delay_secs   INTEGER;
    v_now          TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_outbox_id IS NULL OR p_claim_token IS NULL OR pg_catalog.octet_length(p_claim_token) <> 32 THEN
        RAISE EXCEPTION 'Invalid outbox completion arguments' USING ERRCODE = '22023';
    END IF;

    SELECT o.attempts, o.max_attempts, o.expires_at
    INTO v_attempts, v_max_attempts, v_expires
    FROM public.auth_outbox o
    WHERE o.id = p_outbox_id
      AND o.claim_token_hash = pg_catalog.sha256(p_claim_token)
      AND o.lease_expires_at > v_now
      AND o.dead_lettered_at IS NULL
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN FALSE;
    END IF;

    IF p_delivered THEN
        DELETE FROM public.auth_outbox WHERE id = p_outbox_id;
        RETURN TRUE;
    END IF;

    IF v_attempts >= v_max_attempts OR v_expires <= v_now THEN
        UPDATE public.auth_outbox
        SET dead_lettered_at = v_now,
            ciphertext = NULL,
            nonce = NULL,
            ephemeral_pub = NULL,
            claim_token_hash = NULL,
            lease_expires_at = NULL
        WHERE id = p_outbox_id;
        RETURN TRUE;
    END IF;

    -- Exponential backoff (30s * 2^(attempts-1), capped at 3600s) + jitter (0..15s)
    v_delay_secs := pg_catalog.least(3600, 30 * (pg_catalog.power(2, pg_catalog.greatest(v_attempts - 1, 0))::INTEGER))
                    + pg_catalog.floor(pg_catalog.random() * 15)::INTEGER;

    UPDATE public.auth_outbox
    SET claim_token_hash = NULL,
        claimed_at = NULL,
        lease_expires_at = NULL,
        next_attempt_at = v_now + pg_catalog.make_interval(secs => v_delay_secs)
    WHERE id = p_outbox_id;

    RETURN TRUE;
END;
$$;

-- 5o. Maintenance cleanup (owned by caliber_maintenance_definer; bounded batches)
CREATE OR REPLACE FUNCTION auth_sec.cleanup_expired_auth_records(
    p_batch_size INTEGER DEFAULT 500
)
RETURNS TABLE (
    proofs_deleted   INTEGER,
    ott_deleted      INTEGER,
    sessions_deleted INTEGER,
    outbox_deleted   INTEGER
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_proofs   INTEGER := 0;
    v_ott      INTEGER := 0;
    v_sessions INTEGER := 0;
    v_outbox   INTEGER := 0;
    v_now      TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_batch_size IS NULL OR p_batch_size NOT BETWEEN 1 AND 1000 THEN
        RAISE EXCEPTION 'Batch size must be between 1 and 1000' USING ERRCODE = '22023';
    END IF;

    -- Never deletes unexpired proofs (preserves replay protection)
    WITH doomed AS (
        SELECT proof_hash FROM public.pending_auth_proofs
        WHERE expires_at < v_now
        ORDER BY expires_at ASC
        LIMIT p_batch_size
    )
    DELETE FROM public.pending_auth_proofs p USING doomed d WHERE p.proof_hash = d.proof_hash;
    GET DIAGNOSTICS v_proofs = ROW_COUNT;

    WITH doomed AS (
        SELECT id FROM public.one_time_tokens
        WHERE expires_at < v_now OR (used_at IS NOT NULL AND used_at < v_now - interval '7 days')
        ORDER BY expires_at ASC
        LIMIT p_batch_size
    )
    DELETE FROM public.one_time_tokens t USING doomed d WHERE t.id = d.id;
    GET DIAGNOSTICS v_ott = ROW_COUNT;

    WITH doomed AS (
        SELECT id FROM public.sessions
        WHERE expires_at < v_now - interval '7 days'
           OR (revoked_at IS NOT NULL AND revoked_at < v_now - interval '7 days')
        ORDER BY expires_at ASC
        LIMIT p_batch_size
    )
    DELETE FROM public.sessions s USING doomed d WHERE s.id = d.id;
    GET DIAGNOSTICS v_sessions = ROW_COUNT;

    WITH doomed AS (
        SELECT id FROM public.auth_outbox
        WHERE (dead_lettered_at IS NOT NULL AND dead_lettered_at < v_now - interval '7 days')
           OR expires_at < v_now - interval '1 day'
        ORDER BY expires_at ASC
        LIMIT p_batch_size
    )
    DELETE FROM public.auth_outbox o USING doomed d WHERE o.id = d.id;
    GET DIAGNOSTICS v_outbox = ROW_COUNT;

    RETURN QUERY SELECT v_proofs, v_ott, v_sessions, v_outbox;
END;
$$;

-- =============================================================================
-- 6. Function ownership, REVOKE FROM PUBLIC, and exact per-role EXECUTE grants
-- =============================================================================

ALTER FUNCTION auth_sec.register_user_with_token(TEXT, TEXT, BYTEA, INTEGER, UUID, TEXT, BYTEA, BYTEA, BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.issue_verification_token(TEXT, BYTEA, INTEGER, UUID, TEXT, BYTEA, BYTEA, BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.verify_email_by_token(BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.issue_password_reset_token(TEXT, BYTEA, INTEGER, UUID, TEXT, BYTEA, BYTEA, BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.reset_password_by_token(BYTEA, TEXT) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.lookup_for_login(TEXT) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.lookup_for_step_up(BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.record_verified_proof(BYTEA, UUID, TEXT, UUID, INTEGER) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.create_session(BYTEA, BYTEA, TIMESTAMPTZ, BYTEA, TEXT, BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.soft_delete_account_by_session(BYTEA, BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.get_my_profile(BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.rotate_csrf_version(BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.list_my_sessions(BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.revoke_current_session(BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.revoke_all_my_sessions(BYTEA) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.append_audit_event(BYTEA, TEXT, TEXT, UUID, TEXT, JSONB) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.list_my_audit_events(BYTEA, INTEGER) OWNER TO caliber_auth_definer;
ALTER FUNCTION auth_sec.claim_outbox_batch(INTEGER, INTEGER) OWNER TO caliber_mailer_definer;
ALTER FUNCTION auth_sec.complete_outbox_item(UUID, BYTEA, BOOLEAN) OWNER TO caliber_mailer_definer;
ALTER FUNCTION auth_sec.cleanup_expired_auth_records(INTEGER) OWNER TO caliber_maintenance_definer;

REVOKE ALL ON ALL FUNCTIONS IN SCHEMA auth_sec FROM PUBLIC;

-- Verifier runtime ONLY
GRANT EXECUTE ON FUNCTION auth_sec.lookup_for_login(TEXT) TO caliber_verifier_runtime;
GRANT EXECUTE ON FUNCTION auth_sec.lookup_for_step_up(BYTEA) TO caliber_verifier_runtime;
GRANT EXECUTE ON FUNCTION auth_sec.record_verified_proof(BYTEA, UUID, TEXT, UUID, INTEGER) TO caliber_verifier_runtime;
GRANT EXECUTE ON FUNCTION auth_sec.append_audit_event(BYTEA, TEXT, TEXT, UUID, TEXT, JSONB) TO caliber_verifier_runtime;

-- Session / Auth issuer runtime ONLY
GRANT EXECUTE ON FUNCTION auth_sec.register_user_with_token(TEXT, TEXT, BYTEA, INTEGER, UUID, TEXT, BYTEA, BYTEA, BYTEA) TO caliber_session_runtime;
GRANT EXECUTE ON FUNCTION auth_sec.issue_verification_token(TEXT, BYTEA, INTEGER, UUID, TEXT, BYTEA, BYTEA, BYTEA) TO caliber_session_runtime;
GRANT EXECUTE ON FUNCTION auth_sec.verify_email_by_token(BYTEA) TO caliber_session_runtime;
GRANT EXECUTE ON FUNCTION auth_sec.issue_password_reset_token(TEXT, BYTEA, INTEGER, UUID, TEXT, BYTEA, BYTEA, BYTEA) TO caliber_session_runtime;
GRANT EXECUTE ON FUNCTION auth_sec.reset_password_by_token(BYTEA, TEXT) TO caliber_session_runtime;
GRANT EXECUTE ON FUNCTION auth_sec.create_session(BYTEA, BYTEA, TIMESTAMPTZ, BYTEA, TEXT, BYTEA) TO caliber_session_runtime;
GRANT EXECUTE ON FUNCTION auth_sec.soft_delete_account_by_session(BYTEA, BYTEA) TO caliber_session_runtime;
GRANT EXECUTE ON FUNCTION auth_sec.append_audit_event(BYTEA, TEXT, TEXT, UUID, TEXT, JSONB) TO caliber_session_runtime;

-- General app runtime (via caliber_app group role)
GRANT EXECUTE ON FUNCTION auth_sec.get_my_profile(BYTEA) TO caliber_app;
GRANT EXECUTE ON FUNCTION auth_sec.rotate_csrf_version(BYTEA) TO caliber_app;
GRANT EXECUTE ON FUNCTION auth_sec.list_my_sessions(BYTEA) TO caliber_app;
GRANT EXECUTE ON FUNCTION auth_sec.revoke_current_session(BYTEA) TO caliber_app;
GRANT EXECUTE ON FUNCTION auth_sec.revoke_all_my_sessions(BYTEA) TO caliber_app;
GRANT EXECUTE ON FUNCTION auth_sec.append_audit_event(BYTEA, TEXT, TEXT, UUID, TEXT, JSONB) TO caliber_app;
GRANT EXECUTE ON FUNCTION auth_sec.list_my_audit_events(BYTEA, INTEGER) TO caliber_app;

-- Mailer worker ONLY
GRANT EXECUTE ON FUNCTION auth_sec.claim_outbox_batch(INTEGER, INTEGER) TO caliber_mailer_runtime;
GRANT EXECUTE ON FUNCTION auth_sec.complete_outbox_item(UUID, BYTEA, BOOLEAN) TO caliber_mailer_runtime;

-- Maintenance worker ONLY
GRANT EXECUTE ON FUNCTION auth_sec.cleanup_expired_auth_records(INTEGER) TO caliber_maintenance_runtime;
