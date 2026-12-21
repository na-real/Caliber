-- Migration 004 (UP): Caliber Phase 4B-0 — Migration 003 Security Corrections
-- Run as caliber_migrator AFTER 001, 002, and 003.
-- Does NOT modify Migrations 001, 002, or 003; preserves all user/session/token/audit data.
--
-- Corrections applied:
--   1. Cross-user session revocation fix in auth_sec.create_session() (AND s.user_id = v_user_id).
--   2. Signed assertion subject binding via p_expected_user_id on create_session() &
--      soft_delete_account_by_session().
--   3. MFA fail-closed protection: lookup_for_login() returns mfa_enabled and create_session()
--      rechecks and rejects mfa_enabled = TRUE with ERRCODE '42501'.
--   4. Hardened auth_sec.append_audit_event(): recursive JSONB secret-key rejection, max depth 5
--      (raises 22023 on excessive nesting), strict event-specific allowed metadata keys, and
--      mandatory authenticated actor for authenticated event types.
--   5. auth_sec.reset_password_by_token(): invalidates ALL other outstanding password_reset
--      tokens for the user and writes auth.password_reset_confirm audit event atomically.
--   6. auth_sec.soft_delete_account_by_session(): writes account.delete audit event atomically
--      before revoking the session.

BEGIN;

-- =============================================================================
-- 1. auth_sec.lookup_for_login (adds mfa_enabled BOOLEAN; DROP/CREATE required)
-- =============================================================================

DROP FUNCTION IF EXISTS auth_sec.lookup_for_login(TEXT);

CREATE FUNCTION auth_sec.lookup_for_login(
    p_email TEXT
)
RETURNS TABLE (
    user_id       UUID,
    password_hash TEXT,
    role          TEXT,
    is_verified   BOOLEAN,
    mfa_enabled   BOOLEAN,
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
    SELECT u.id, u.password_hash, u.role, u.is_verified, u.mfa_enabled, u.deleted_at
    FROM public.users u
    WHERE u.email = v_email
    LIMIT 1;
END;
$$;

ALTER FUNCTION auth_sec.lookup_for_login(TEXT) OWNER TO caliber_auth_definer;
REVOKE ALL ON FUNCTION auth_sec.lookup_for_login(TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_sec.lookup_for_login(TEXT) TO caliber_verifier_runtime;

-- =============================================================================
-- 2. auth_sec.create_session (expected user binding, MFA block, owner-scoped revoke)
-- =============================================================================

DROP FUNCTION IF EXISTS auth_sec.create_session(BYTEA, BYTEA, TIMESTAMPTZ, BYTEA, TEXT, BYTEA);

CREATE FUNCTION auth_sec.create_session(
    p_proof_hash        BYTEA,
    p_expected_user_id  UUID,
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
    v_user_id     UUID;
    v_verified    BOOLEAN;
    v_mfa_enabled BOOLEAN;
    v_deleted     TIMESTAMPTZ;
    v_now         TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_proof_hash IS NULL OR pg_catalog.octet_length(p_proof_hash) <> 32
       OR p_token_hash IS NULL OR pg_catalog.octet_length(p_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Hashes must be 32 bytes' USING ERRCODE = '22023';
    END IF;
    IF p_expected_user_id IS NULL THEN
        RAISE EXCEPTION 'Expected user ID is required' USING ERRCODE = '22023';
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

    UPDATE public.pending_auth_proofs AS p
    SET consumed_at = v_now
    WHERE p.proof_hash = p_proof_hash
      AND p.user_id = p_expected_user_id
      AND p.action = 'login'
      AND p.session_id IS NULL
      AND p.consumed_at IS NULL
      AND p.expires_at > v_now
    RETURNING p.user_id INTO v_user_id;

    IF v_user_id IS NULL THEN
        RETURN;
    END IF;

    SELECT u.is_verified, u.mfa_enabled, u.deleted_at
    INTO v_verified, v_mfa_enabled, v_deleted
    FROM public.users u
    WHERE u.id = v_user_id;

    IF NOT COALESCE(v_verified, FALSE) OR v_deleted IS NOT NULL THEN
        RAISE EXCEPTION 'Account is not eligible for session creation' USING ERRCODE = '42501';
    END IF;

    IF COALESCE(v_mfa_enabled, FALSE) THEN
        RAISE EXCEPTION 'MFA-enabled accounts cannot create password-only sessions' USING ERRCODE = '42501';
    END IF;

    IF p_revoke_token_hash IS NOT NULL THEN
        IF pg_catalog.octet_length(p_revoke_token_hash) <> 32 THEN
            RAISE EXCEPTION 'Revoke token hash must be 32 bytes' USING ERRCODE = '22023';
        END IF;
        UPDATE public.sessions AS s
        SET revoked_at = v_now
        WHERE s.token_hash = p_revoke_token_hash
          AND s.user_id = v_user_id
          AND s.revoked_at IS NULL;
    END IF;

    RETURN QUERY
    INSERT INTO public.sessions AS s (token_hash, user_id, csrf_version, expires_at, ip_hash, user_agent)
    VALUES (p_token_hash, v_user_id, 1, p_expires_at, p_ip_hash, p_user_agent)
    RETURNING s.id, s.csrf_version;
END;
$$;

ALTER FUNCTION auth_sec.create_session(BYTEA, UUID, BYTEA, TIMESTAMPTZ, BYTEA, TEXT, BYTEA) OWNER TO caliber_auth_definer;
REVOKE ALL ON FUNCTION auth_sec.create_session(BYTEA, UUID, BYTEA, TIMESTAMPTZ, BYTEA, TEXT, BYTEA) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_sec.create_session(BYTEA, UUID, BYTEA, TIMESTAMPTZ, BYTEA, TEXT, BYTEA) TO caliber_session_runtime;

-- =============================================================================
-- 3. auth_sec.soft_delete_account_by_session (expected user binding + atomic audit)
-- =============================================================================

DROP FUNCTION IF EXISTS auth_sec.soft_delete_account_by_session(BYTEA, BYTEA);

CREATE FUNCTION auth_sec.soft_delete_account_by_session(
    p_session_token_hash BYTEA,
    p_proof_hash         BYTEA,
    p_expected_user_id   UUID
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_session_id UUID;
    v_user_id    UUID;
    v_proof_user UUID;
    v_now        TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_session_token_hash IS NULL OR pg_catalog.octet_length(p_session_token_hash) <> 32
       OR p_proof_hash IS NULL OR pg_catalog.octet_length(p_proof_hash) <> 32 THEN
        RAISE EXCEPTION 'Hashes must be 32 bytes' USING ERRCODE = '22023';
    END IF;
    IF p_expected_user_id IS NULL THEN
        RAISE EXCEPTION 'Expected user ID is required' USING ERRCODE = '22023';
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

    IF v_session_id IS NULL OR v_user_id <> p_expected_user_id THEN
        RETURN FALSE;
    END IF;

    UPDATE public.pending_auth_proofs AS p
    SET consumed_at = v_now
    WHERE p.proof_hash = p_proof_hash
      AND p.action = 'delete_account'
      AND p.user_id = p_expected_user_id
      AND p.session_id = v_session_id
      AND p.consumed_at IS NULL
      AND p.expires_at > v_now
    RETURNING p.user_id INTO v_proof_user;

    IF v_proof_user IS NULL THEN
        RETURN FALSE;
    END IF;

    -- Record atomic audit event with resolved actor before revoking the session
    INSERT INTO public.audit_logs (actor_user_id, event_type, resource_type, resource_id, outcome, metadata)
    VALUES (v_user_id, 'account.delete', 'user', v_user_id, 'success', '{}'::jsonb);

    UPDATE public.users AS u
    SET deleted_at = v_now,
        email = 'deleted+' || u.id::text || '@deleted.invalid',
        updated_at = v_now
    WHERE u.id = v_user_id AND u.deleted_at IS NULL;

    UPDATE public.sessions AS s
    SET revoked_at = v_now
    WHERE s.user_id = v_user_id AND s.revoked_at IS NULL;

    UPDATE public.one_time_tokens AS t
    SET used_at = v_now
    WHERE t.user_id = v_user_id AND t.used_at IS NULL;

    RETURN TRUE;
END;
$$;

ALTER FUNCTION auth_sec.soft_delete_account_by_session(BYTEA, BYTEA, UUID) OWNER TO caliber_auth_definer;
REVOKE ALL ON FUNCTION auth_sec.soft_delete_account_by_session(BYTEA, BYTEA, UUID) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_sec.soft_delete_account_by_session(BYTEA, BYTEA, UUID) TO caliber_session_runtime;

-- =============================================================================
-- 4. auth_sec.reset_password_by_token (invalidate all reset OTTs + atomic audit)
-- =============================================================================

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
    v_now     TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_ott_token_hash IS NULL OR pg_catalog.octet_length(p_ott_token_hash) <> 32 THEN
        RAISE EXCEPTION 'Token hash must be 32 bytes' USING ERRCODE = '22023';
    END IF;
    IF p_new_password_hash IS NULL OR p_new_password_hash NOT LIKE '$argon2id$%' OR pg_catalog.length(p_new_password_hash) NOT BETWEEN 60 AND 255 THEN
        RAISE EXCEPTION 'Invalid password hash format' USING ERRCODE = '22023';
    END IF;

    UPDATE public.one_time_tokens AS t
    SET used_at = v_now
    WHERE t.token_hash = p_ott_token_hash
      AND t.purpose = 'password_reset'
      AND t.used_at IS NULL
      AND t.expires_at > v_now
    RETURNING t.user_id INTO v_user_id;

    IF v_user_id IS NULL THEN
        RETURN FALSE;
    END IF;

    UPDATE public.users AS u
    SET password_hash = p_new_password_hash,
        password_changed_at = v_now,
        updated_at = v_now
    WHERE u.id = v_user_id AND u.deleted_at IS NULL;

    IF NOT FOUND THEN
        RETURN FALSE;
    END IF;

    -- Invalidate ALL other outstanding password_reset tokens for this user
    UPDATE public.one_time_tokens AS t
    SET used_at = v_now
    WHERE t.user_id = v_user_id
      AND t.purpose = 'password_reset'
      AND t.used_at IS NULL;

    -- Revoke all active sessions for this user
    UPDATE public.sessions AS s
    SET revoked_at = v_now
    WHERE s.user_id = v_user_id AND s.revoked_at IS NULL;

    -- Atomically record password reset confirmation with the resolved user as actor
    INSERT INTO public.audit_logs (actor_user_id, event_type, resource_type, resource_id, outcome, metadata)
    VALUES (v_user_id, 'auth.password_reset_confirm', 'user', v_user_id, 'success', '{}'::jsonb);

    RETURN TRUE;
END;
$$;

ALTER FUNCTION auth_sec.reset_password_by_token(BYTEA, TEXT) OWNER TO caliber_auth_definer;
REVOKE ALL ON FUNCTION auth_sec.reset_password_by_token(BYTEA, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_sec.reset_password_by_token(BYTEA, TEXT) TO caliber_session_runtime;

-- =============================================================================
-- 5. auth_sec.append_audit_event (recursive secret check, depth <= 5, strict
--    event metadata allowlist, mandatory actor for authenticated events)
-- =============================================================================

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
    v_actor        UUID := NULL;
    v_key          TEXT;
    v_allowed_keys TEXT[];
    v_max_depth    INTEGER;
    v_bad_key      BOOLEAN;
    v_now          TIMESTAMPTZ := pg_catalog.now();
BEGIN
    IF p_event_type NOT IN (
        'auth.register', 'auth.email_verify', 'auth.email_resend',
        'auth.login', 'auth.login_anomaly', 'auth.logout',
        'auth.password_reset_request',
        'auth.csrf_rotate', 'authz.role_denied',
        'account.export', 'test.event'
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

    -- Bounded recursive inspection across objects and arrays (max depth 5)
    WITH RECURSIVE walk(val, depth) AS (
        SELECT p_metadata, 1
        UNION ALL
        SELECT elem.val, w.depth + 1
        FROM walk w
        CROSS JOIN LATERAL (
            SELECT e.value AS val
            FROM pg_catalog.jsonb_each(w.val) e
            WHERE pg_catalog.jsonb_typeof(w.val) = 'object'
            UNION ALL
            SELECT a.value AS val
            FROM pg_catalog.jsonb_array_elements(w.val) a
            WHERE pg_catalog.jsonb_typeof(w.val) = 'array'
        ) elem
        WHERE pg_catalog.jsonb_typeof(w.val) IN ('object', 'array')
          AND w.depth <= 6
    )
    SELECT pg_catalog.max(w.depth) INTO v_max_depth FROM walk w;

    IF COALESCE(v_max_depth, 0) > 5 THEN
        RAISE EXCEPTION 'Audit metadata nesting exceeds maximum depth of 5' USING ERRCODE = '22023';
    END IF;

    WITH RECURSIVE walk(val, depth) AS (
        SELECT p_metadata, 1
        UNION ALL
        SELECT elem.val, w.depth + 1
        FROM walk w
        CROSS JOIN LATERAL (
            SELECT e.value AS val
            FROM pg_catalog.jsonb_each(w.val) e
            WHERE pg_catalog.jsonb_typeof(w.val) = 'object'
            UNION ALL
            SELECT a.value AS val
            FROM pg_catalog.jsonb_array_elements(w.val) a
            WHERE pg_catalog.jsonb_typeof(w.val) = 'array'
        ) elem
        WHERE pg_catalog.jsonb_typeof(w.val) IN ('object', 'array')
          AND w.depth <= 5
    ),
    keys AS (
        SELECT k.key_name
        FROM walk w
        CROSS JOIN LATERAL pg_catalog.jsonb_object_keys(w.val) AS k(key_name)
        WHERE pg_catalog.jsonb_typeof(w.val) = 'object'
    )
    SELECT EXISTS (
        SELECT 1 FROM keys
        WHERE pg_catalog.lower(key_name) ~ '(password|token|cookie|secret|hash|email|authorization|jwt|csrf|assertion|private_key)'
    ) INTO v_bad_key;

    IF COALESCE(v_bad_key, FALSE) THEN
        RAISE EXCEPTION 'Forbidden secret key in audit metadata' USING ERRCODE = '22023';
    END IF;

    -- Event-specific top-level allowed metadata keys
    v_allowed_keys := CASE p_event_type
        WHEN 'auth.register'               THEN ARRAY['reason', 'channel']
        WHEN 'auth.email_verify'           THEN ARRAY['reason']
        WHEN 'auth.email_resend'           THEN ARRAY['reason']
        WHEN 'auth.login'                  THEN ARRAY['method', 'rotated']
        WHEN 'auth.login_anomaly'          THEN ARRAY['reason', 'attempts']
        WHEN 'auth.logout'                 THEN ARRAY['scope']
        WHEN 'auth.password_reset_request' THEN ARRAY['reason']
        WHEN 'auth.csrf_rotate'            THEN ARRAY['csrf_version']
        WHEN 'authz.role_denied'           THEN ARRAY['required_role', 'reason']
        WHEN 'account.export'              THEN ARRAY['format', 'row_count']
        WHEN 'test.event'                  THEN ARRAY['marker', 'ok', 'reason']
        ELSE ARRAY[]::TEXT[]
    END;

    FOR v_key IN SELECT pg_catalog.jsonb_object_keys(p_metadata) LOOP
        IF NOT (v_key = ANY (v_allowed_keys)) THEN
            RAISE EXCEPTION 'Metadata key not allowed for event type' USING ERRCODE = '22023';
        END IF;
    END LOOP;

    -- Resolve actor from active session if provided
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

    -- Authenticated event types MUST resolve a non-NULL actor
    IF p_event_type IN ('auth.login', 'auth.logout', 'auth.csrf_rotate', 'authz.role_denied', 'account.export')
       AND v_actor IS NULL THEN
        RAISE EXCEPTION 'Authenticated event requires a valid active session' USING ERRCODE = '22023';
    END IF;

    INSERT INTO public.audit_logs (actor_user_id, event_type, resource_type, resource_id, outcome, metadata)
    VALUES (v_actor, p_event_type, p_resource_type, p_resource_id, p_outcome, p_metadata);
END;
$$;

ALTER FUNCTION auth_sec.append_audit_event(BYTEA, TEXT, TEXT, UUID, TEXT, JSONB) OWNER TO caliber_auth_definer;
REVOKE ALL ON FUNCTION auth_sec.append_audit_event(BYTEA, TEXT, TEXT, UUID, TEXT, JSONB) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_sec.append_audit_event(BYTEA, TEXT, TEXT, UUID, TEXT, JSONB) TO caliber_app, caliber_verifier_runtime, caliber_session_runtime;

COMMIT;
