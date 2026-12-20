# Caliber — PostgreSQL Database Security Runbook

## 1. Architecture Separation

| Store | Purpose | Access |
| :--- | :--- | :--- |
| **SQLite** (`data/marketing_analytics.db`) | Public synthetic benchmark demo only | Read-only via existing demo routes |
| **PostgreSQL 15/16+** | Private multi-tenant user accounts, sessions, tokens, datasets, experiments & audit logs | Server-side only, TLS-required in production, `caliber_app` least-privilege role |

## 2. Database Roles

1. **`caliber_migrator`** (schema owner, CI/CD & ops only): runs DDL migrations (`sql/migrations/*.up.sql`). Never used by the running Flask/Gunicorn app.
2. **`caliber_app`** (runtime application role): `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS`, `NOREPLICATION`. Granted only DML on application tables and `SELECT, INSERT` (append-only) on `audit_logs`.

Assign the `caliber_app` password out-of-band through your secret manager — never commit credentials to Git:

```sql
ALTER ROLE caliber_app WITH LOGIN PASSWORD '<from-secret-manager>';
```

## 3. Applying & Rolling Back Migrations

Run migrations in order as `caliber_migrator`:

```bash
psql "$CALIBER_MIGRATOR_URL" -v ON_ERROR_STOP=1 -f sql/migrations/001_auth_and_tenancy.up.sql
psql "$CALIBER_MIGRATOR_URL" -v ON_ERROR_STOP=1 -f sql/migrations/002_rls_and_roles.up.sql
```

Rollback in reverse order (note `001.down.sql` drops private tables — take an encrypted backup first):

```bash
psql "$CALIBER_MIGRATOR_URL" -v ON_ERROR_STOP=1 -f sql/migrations/002_rls_and_roles.down.sql
psql "$CALIBER_MIGRATOR_URL" -v ON_ERROR_STOP=1 -f sql/migrations/001_auth_and_tenancy.down.sql
```

## 4. Connection Pool & Tenant Context Safety

- Every private query **must** execute inside `api.db.tenant_transaction(conn, user_id)`.
- `tenant_transaction()` calls `SELECT set_config('app.current_user_id', %s, true)` (equivalent to `SET LOCAL`), which PostgreSQL automatically resets on `COMMIT` or `ROLLBACK`.
- If `app.current_user_id` is missing or empty, `NULLIF(current_setting('app.current_user_id', true), '')::uuid` evaluates to `NULL`, so **fail-closed RLS returns zero rows and blocks writes**.
- **Defense in depth:** Application-level endpoints must also enforce explicit `WHERE owner_id = %s` ownership predicates alongside RLS.

## 5. TLS Enforcement

Set `CALIBER_ENV=production` and include `sslmode=require` (or `verify-ca` / `verify-full`) in `CALIBER_DATABASE_URL`:

```text
CALIBER_DATABASE_URL=postgresql://caliber_app:<secret>@db.example.internal:5432/caliber?sslmode=verify-full
```

`api/db.py` rejects non-TLS production DSNs at startup.

## 6. Encrypted Backups & Restore Verification

Encrypt logical backups before storing off-host:

```bash
pg_dump --format=custom --no-owner "$CALIBER_MIGRATOR_URL" \
  | age --recipient "$BACKUP_AGE_PUBLIC_KEY" \
  > "caliber-$(date -u +%Y%m%dT%H%M%SZ).dump.age"
```

Verify restores periodically in an isolated staging database:

```bash
age --decrypt --identity "$BACKUP_AGE_IDENTITY" caliber-YYYYMMDDTHHMMSSZ.dump.age \
  | pg_restore --clean --if-exists --no-owner --dbname="$STAGING_DB_URL"
```

## 7. Phase 4 Stage 4A Role Separation, Proofs & Encrypted Outbox

Migration `003_auth_hardening.up.sql` hardens the database foundation without modifying migrations `001` or `002`:

- **Dedicated `auth_sec` schema** (owned by `caliber_migrator`, `REVOKE ALL FROM PUBLIC`). Every `SECURITY DEFINER` function pins `SET search_path = pg_catalog, pg_temp`, uses schema-qualified references, avoids dynamic SQL and `SELECT *`, revokes `PUBLIC` execute, and grants `EXECUTE` strictly to its runtime role.
- **Three `NOLOGIN` function-owner roles** (all `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS`, `NOREPLICATION`): `caliber_auth_definer`, `caliber_mailer_definer`, `caliber_maintenance_definer`.
- **Five isolated runtime roles** (`caliber_runtime` inherits `caliber_app` only; `caliber_verifier_runtime`, `caliber_session_runtime`, `caliber_mailer_runtime`, and `caliber_maintenance_runtime` are `NOINHERIT` with zero group memberships). `caliber_app` stays `NOLOGIN`.
- **Direct access removed:** Runtime roles have **zero** direct table grants on `users`, `sessions`, `one_time_tokens`, `pending_auth_proofs`, `auth_outbox`, or `audit_logs`. `caliber_auth_definer` has no `UPDATE` grant on `users.role` or `users.mfa_enabled`.
- **Proof lifecycle:** `pending_auth_proofs` uses immutable relative `CHECK` constraints (no `now()` in `CHECK`s, max 30s TTL). Only `caliber_verifier_runtime` may call `lookup_for_login`, `lookup_for_step_up`, and `record_verified_proof`; only `caliber_session_runtime` may consume proofs via `create_session` or `soft_delete_account_by_session` (deriving identity strictly from the recorded proof row).
- **Encrypted outbox & delivery guarantee:** `auth_outbox` stores only authenticated ciphertext (X25519 + HKDF-SHA256 + AES-256-GCM; raw tokens are never stored). Claim ownership uses 32-byte `claim_token_hash` leases with exponential retry backoff + jitter and dead-letter ciphertext scrubbing. **SMTP delivery is at-least-once, not exactly-once** — safe because verification/reset tokens are single-use.
- **Bounded cleanup:** `caliber_maintenance_runtime` calls `auth_sec.cleanup_expired_auth_records(batch_size)` while preserving unexpired `pending_auth_proofs` for replay protection.
- **Rollback note (intentional difference):** Rolling back `003_auth_hardening.down.sql` restores Migration 002 tables, policies, and `caliber_app` grants, **except** `REVOKE ALL ON SCHEMA public FROM PUBLIC` is intentionally kept revoked as a security-preserving hardening (`caliber_app` retains explicit `USAGE ON SCHEMA public`).
- **Known limitations:** TOTP MFA (`mfa_enabled`) remains deferred; Flask auth endpoints and frontend auth UI are not yet implemented; live PostgreSQL 16 tests execute in GitHub Actions CI (`tests.test_postgres_auth_hardening`).
