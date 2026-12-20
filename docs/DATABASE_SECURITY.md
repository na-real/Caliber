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

## 7. Known Limitations (Phase 3)

- `users` does not yet have RLS enabled because pre-auth login/registration lookup requires resolving an email before `app.current_user_id` is known; Phase 4 will add auth routes with explicit column minimization and server-side scoping.
- TOTP MFA columns (`mfa_enabled`) are placeholders only; MFA is deferred.
- Live PostgreSQL testing runs in GitHub Actions CI (`postgres:16` service container) when `CALIBER_TEST_DATABASE_URL` is configured.
