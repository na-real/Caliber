-- Migration 003 (DOWN): Rollback Caliber Phase 4 Stage 4A back to Migration 002 state
-- Preserves existing tables and user/session/token/audit rows; drops Stage 4A tables/schema.
-- Intentional security-preserving difference: `REVOKE ALL ON SCHEMA public FROM PUBLIC`
-- applied by 003.up.sql is NOT reverted here (caliber_app keeps explicit USAGE ON SCHEMA public).

-- 1. Drop trusted schema and all Stage 4A SECURITY DEFINER functions
DROP SCHEMA IF EXISTS auth_sec CASCADE;

-- 2. Restore Migration 002 RLS policies & grants for caliber_app
DROP POLICY IF EXISTS p_users_definer_update ON public.users;
DROP POLICY IF EXISTS p_users_definer_insert ON public.users;
DROP POLICY IF EXISTS p_users_definer_select ON public.users;
ALTER TABLE public.users NO FORCE ROW LEVEL SECURITY;
ALTER TABLE public.users DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_sessions_maint_delete ON public.sessions;
DROP POLICY IF EXISTS p_sessions_maint_select ON public.sessions;
DROP POLICY IF EXISTS p_sessions_definer_update ON public.sessions;
DROP POLICY IF EXISTS p_sessions_definer_insert ON public.sessions;
DROP POLICY IF EXISTS p_sessions_definer_select ON public.sessions;
CREATE POLICY p_sessions_tenant_iso
    ON public.sessions
    FOR ALL
    TO caliber_app
    USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
    WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);

DROP POLICY IF EXISTS p_ott_maint_delete ON public.one_time_tokens;
DROP POLICY IF EXISTS p_ott_maint_select ON public.one_time_tokens;
DROP POLICY IF EXISTS p_ott_definer_update ON public.one_time_tokens;
DROP POLICY IF EXISTS p_ott_definer_insert ON public.one_time_tokens;
DROP POLICY IF EXISTS p_ott_definer_select ON public.one_time_tokens;
CREATE POLICY p_ott_tenant_iso
    ON public.one_time_tokens
    FOR ALL
    TO caliber_app
    USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
    WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);

DROP POLICY IF EXISTS p_audit_definer_insert ON public.audit_logs;
DROP POLICY IF EXISTS p_audit_definer_select ON public.audit_logs;
CREATE POLICY p_audit_logs_read_own
    ON public.audit_logs
    FOR SELECT
    TO caliber_app
    USING (actor_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);
CREATE POLICY p_audit_logs_insert_own
    ON public.audit_logs
    FOR INSERT
    TO caliber_app
    WITH CHECK (
        actor_user_id IS NULL
        OR actor_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
    );

GRANT USAGE ON SCHEMA public TO caliber_app;
GRANT SELECT, INSERT, UPDATE ON public.users TO caliber_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.sessions TO caliber_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.one_time_tokens TO caliber_app;
GRANT SELECT, INSERT ON public.audit_logs TO caliber_app;
REVOKE UPDATE, DELETE, TRUNCATE ON public.audit_logs FROM caliber_app;

-- 3. Drop Stage 4A tables (revokes their grants/policies automatically)
DROP TABLE IF EXISTS public.auth_outbox;
DROP TABLE IF EXISTS public.pending_auth_proofs;

-- 4. Drop Stage 4A constraints, indexes, and added columns
DROP INDEX IF EXISTS public.idx_ott_expires;
DROP INDEX IF EXISTS public.idx_ott_used_at;
DROP INDEX IF EXISTS public.idx_sessions_expires;
DROP INDEX IF EXISTS public.idx_sessions_revoked_at;

ALTER TABLE public.one_time_tokens DROP CONSTRAINT IF EXISTS chk_ott_token_hash_32b;
ALTER TABLE public.sessions DROP CONSTRAINT IF EXISTS chk_sessions_ua_len;
ALTER TABLE public.sessions DROP CONSTRAINT IF EXISTS chk_sessions_ip_hash_32b;
ALTER TABLE public.sessions DROP CONSTRAINT IF EXISTS chk_sessions_token_hash_32b;
ALTER TABLE public.sessions DROP CONSTRAINT IF EXISTS chk_sessions_csrf_version_pos;

ALTER TABLE public.sessions DROP COLUMN IF EXISTS last_seen_at;
ALTER TABLE public.sessions DROP COLUMN IF EXISTS csrf_version;
ALTER TABLE public.users DROP COLUMN IF EXISTS password_changed_at;
ALTER TABLE public.users DROP COLUMN IF EXISTS verified_at;

-- 5. Revoke runtime memberships and drop Stage 4A roles cleanly
REVOKE caliber_app FROM caliber_runtime;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM caliber_auth_definer, caliber_mailer_definer, caliber_maintenance_definer;
REVOKE USAGE ON SCHEMA public FROM caliber_auth_definer, caliber_mailer_definer, caliber_maintenance_definer;

DROP ROLE IF EXISTS caliber_maintenance_runtime;
DROP ROLE IF EXISTS caliber_mailer_runtime;
DROP ROLE IF EXISTS caliber_session_runtime;
DROP ROLE IF EXISTS caliber_verifier_runtime;
DROP ROLE IF EXISTS caliber_runtime;
DROP ROLE IF EXISTS caliber_maintenance_definer;
DROP ROLE IF EXISTS caliber_mailer_definer;
DROP ROLE IF EXISTS caliber_auth_definer;
