-- Migration 002 (DOWN): Remove RLS Policies, Append-Only Trigger & Runtime Grants

DROP POLICY IF EXISTS p_audit_logs_insert_own ON audit_logs;
DROP POLICY IF EXISTS p_audit_logs_read_own ON audit_logs;
ALTER TABLE audit_logs NO FORCE ROW LEVEL SECURITY;
ALTER TABLE audit_logs DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_ott_tenant_iso ON one_time_tokens;
ALTER TABLE one_time_tokens NO FORCE ROW LEVEL SECURITY;
ALTER TABLE one_time_tokens DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_sessions_tenant_iso ON sessions;
ALTER TABLE sessions NO FORCE ROW LEVEL SECURITY;
ALTER TABLE sessions DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_user_experiments_tenant_iso ON user_experiments;
ALTER TABLE user_experiments NO FORCE ROW LEVEL SECURITY;
ALTER TABLE user_experiments DISABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS p_user_datasets_tenant_iso ON user_datasets;
ALTER TABLE user_datasets NO FORCE ROW LEVEL SECURITY;
ALTER TABLE user_datasets DISABLE ROW LEVEL SECURITY;

DROP TRIGGER IF EXISTS trg_audit_logs_no_update_delete ON audit_logs;
DROP FUNCTION IF EXISTS prevent_audit_log_mutation();
DROP FUNCTION IF EXISTS current_tenant_user_id();

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM caliber_app;
REVOKE USAGE ON SCHEMA public FROM caliber_app;
