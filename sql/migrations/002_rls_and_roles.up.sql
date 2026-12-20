-- Migration 002 (UP): Least-Privilege Runtime Role, FORCE RLS & Append-Only Audit Trigger
-- Run as privileged schema owner role (e.g., caliber_migrator) AFTER 001_auth_and_tenancy.up.sql.
-- Note: Assign caliber_app's login password out-of-band via secret manager / ALTER ROLE, never in Git.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'caliber_app') THEN
        CREATE ROLE caliber_app NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOREPLICATION;
    END IF;
END
$$;

-- Enforce append-only immutability on audit_logs via trigger (defense in depth alongside REVOKE).
CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only; % operations are prohibited', TG_OP
        USING ERRCODE = '42501';
END;
$$;

DROP TRIGGER IF EXISTS trg_audit_logs_no_update_delete ON audit_logs;
CREATE TRIGGER trg_audit_logs_no_update_delete
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW
    EXECUTE FUNCTION prevent_audit_log_mutation();

-- Helper: fail-closed parsing of transaction-local tenant UUID.
-- Returns NULL when unset or empty, so RLS policies match zero rows and reject writes.
CREATE OR REPLACE FUNCTION current_tenant_user_id()
RETURNS UUID
LANGUAGE sql
STABLE
AS $$
    SELECT NULLIF(current_setting('app.current_user_id', true), '')::uuid;
$$;

-- Least-privilege table grants for runtime application role.
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM caliber_app;

GRANT USAGE ON SCHEMA public TO caliber_app;
GRANT EXECUTE ON FUNCTION current_tenant_user_id() TO caliber_app;

GRANT SELECT, INSERT, UPDATE ON users TO caliber_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON sessions TO caliber_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON one_time_tokens TO caliber_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON user_datasets TO caliber_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON user_experiments TO caliber_app;

-- Append-only access on audit_logs.
GRANT SELECT, INSERT ON audit_logs TO caliber_app;
REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM caliber_app;

-- Force Row-Level Security on every private tenant-owned table.
ALTER TABLE user_datasets ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_datasets FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_user_datasets_tenant_iso ON user_datasets;
CREATE POLICY p_user_datasets_tenant_iso
    ON user_datasets
    FOR ALL
    TO caliber_app
    USING (owner_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
    WITH CHECK (owner_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);

ALTER TABLE user_experiments ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_experiments FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_user_experiments_tenant_iso ON user_experiments;
CREATE POLICY p_user_experiments_tenant_iso
    ON user_experiments
    FOR ALL
    TO caliber_app
    USING (owner_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
    WITH CHECK (owner_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);

ALTER TABLE sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE sessions FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_sessions_tenant_iso ON sessions;
CREATE POLICY p_sessions_tenant_iso
    ON sessions
    FOR ALL
    TO caliber_app
    USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
    WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);

ALTER TABLE one_time_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE one_time_tokens FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_ott_tenant_iso ON one_time_tokens;
CREATE POLICY p_ott_tenant_iso
    ON one_time_tokens
    FOR ALL
    TO caliber_app
    USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
    WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);

ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_audit_logs_read_own ON audit_logs;
CREATE POLICY p_audit_logs_read_own
    ON audit_logs
    FOR SELECT
    TO caliber_app
    USING (actor_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);

DROP POLICY IF EXISTS p_audit_logs_insert_own ON audit_logs;
CREATE POLICY p_audit_logs_insert_own
    ON audit_logs
    FOR INSERT
    TO caliber_app
    WITH CHECK (
        actor_user_id IS NULL
        OR actor_user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
    );
