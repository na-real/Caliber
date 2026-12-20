"""
Real PostgreSQL 16 integration tests for Caliber Phase 3 (schema, RLS, least privilege).

Runs automatically in GitHub Actions CI against a `postgres:16` service container.
Skipped cleanly when CALIBER_TEST_ADMIN_URL / CALIBER_TEST_APP_URL are not configured.
"""

from __future__ import annotations

import hashlib
import os
import pathlib
import sys
import unittest
import uuid
from datetime import datetime, timedelta, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api.db import PostgresConfig, load_postgres_config, tenant_transaction

ADMIN_URL = os.environ.get("CALIBER_TEST_ADMIN_URL", "").strip()
APP_URL = os.environ.get("CALIBER_TEST_APP_URL", "").strip()
SKIP_REASON = "PostgreSQL integration test env vars (CALIBER_TEST_ADMIN_URL, CALIBER_TEST_APP_URL) not set."


class PostgresConfigUnitTests(unittest.TestCase):
    """Pure unit tests that run everywhere (even without a live PostgreSQL server)."""

    def test_production_rejects_missing_sslmode(self) -> None:
        orig_env = os.environ.get("CALIBER_ENV")
        orig_url = os.environ.get("CALIBER_DATABASE_URL")
        try:
            os.environ["CALIBER_ENV"] = "production"
            os.environ["CALIBER_DATABASE_URL"] = "postgresql://caliber_app:pass@db.example:5432/caliber"
            with self.assertRaises(ValueError):
                load_postgres_config()
        finally:
            if orig_env is None:
                os.environ.pop("CALIBER_ENV", None)
            else:
                os.environ["CALIBER_ENV"] = orig_env
            if orig_url is None:
                os.environ.pop("CALIBER_DATABASE_URL", None)
            else:
                os.environ["CALIBER_DATABASE_URL"] = orig_url

    def test_production_accepts_verify_full(self) -> None:
        orig_env = os.environ.get("CALIBER_ENV")
        orig_url = os.environ.get("CALIBER_DATABASE_URL")
        try:
            os.environ["CALIBER_ENV"] = "production"
            os.environ["CALIBER_DATABASE_URL"] = (
                "postgresql://caliber_app:pass@db.example:5432/caliber?sslmode=verify-full"
            )
            cfg = load_postgres_config()
            self.assertIsInstance(cfg, PostgresConfig)
            self.assertEqual(cfg.env, "production")
        finally:
            if orig_env is None:
                os.environ.pop("CALIBER_ENV", None)
            else:
                os.environ["CALIBER_ENV"] = orig_env
            if orig_url is None:
                os.environ.pop("CALIBER_DATABASE_URL", None)
            else:
                os.environ["CALIBER_DATABASE_URL"] = orig_url


@unittest.skipUnless(ADMIN_URL and APP_URL, SKIP_REASON)
class PostgresTenancyIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        import psycopg

        cls.psycopg = psycopg
        cls.admin_conn = psycopg.connect(ADMIN_URL, autocommit=False)
        cls.app_conn = psycopg.connect(APP_URL, autocommit=False)

        # Ensure clean test slate using migrations
        with cls.admin_conn.transaction():
            with cls.admin_conn.cursor() as cur:
                cur.execute("DELETE FROM audit_logs")
                cur.execute("DELETE FROM user_experiments")
                cur.execute("DELETE FROM user_datasets")
                cur.execute("DELETE FROM one_time_tokens")
                cur.execute("DELETE FROM sessions")
                cur.execute("DELETE FROM users")

                cls.user_a = uuid.uuid4()
                cls.user_b = uuid.uuid4()
                cur.execute(
                    "INSERT INTO users (id, email, password_hash) VALUES (%s, %s, %s), (%s, %s, %s)",
                    (
                        cls.user_a,
                        f"usera-{cls.user_a.hex[:8]}@example.test",
                        "$argon2id$v=19$m=65536,t=3,p=4$test$hashA",
                        cls.user_b,
                        f"userb-{cls.user_b.hex[:8]}@example.test",
                        "$argon2id$v=19$m=65536,t=3,p=4$test$hashB",
                    ),
                )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.app_conn.close()
        cls.admin_conn.close()

    def test_unique_email_constraint(self) -> None:
        email = f"dup-{uuid.uuid4().hex[:8]}@example.test"
        with self.assertRaises(self.psycopg.errors.UniqueViolation):
            with self.admin_conn.transaction():
                with self.admin_conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO users (email, password_hash) VALUES (%s, %s)",
                        (email, "$argon2id$placeholder1"),
                    )
                    cur.execute(
                        "INSERT INTO users (email, password_hash) VALUES (%s, %s)",
                        (email, "$argon2id$placeholder2"),
                    )

    def test_rls_fail_closed_without_tenant_context(self) -> None:
        with tenant_transaction(self.app_conn, self.user_a) as cur:
            cur.execute(
                "INSERT INTO user_datasets (owner_id, name, row_count) VALUES (%s, %s, %s)",
                (self.user_a, "User A Secret Dataset", 10),
            )

        # Missing/empty context must return 0 rows and block INSERT.
        with tenant_transaction(self.app_conn, None) as cur:
            cur.execute("SELECT COUNT(*) FROM user_datasets")
            self.assertEqual(cur.fetchone()[0], 0)

        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with tenant_transaction(self.app_conn, None) as cur:
                cur.execute(
                    "INSERT INTO user_datasets (owner_id, name, row_count) VALUES (%s, %s, %s)",
                    (self.user_a, "Unauthorized Dataset", 1),
                )

    def test_cross_user_isolation_and_ownership_protection(self) -> None:
        with tenant_transaction(self.app_conn, self.user_a) as cur:
            cur.execute(
                "INSERT INTO user_datasets (owner_id, name, row_count) VALUES (%s, %s, %s) RETURNING id",
                (self.user_a, "Alpha Private", 42),
            )
            dataset_a_id = cur.fetchone()[0]
            cur.execute(
                "INSERT INTO user_experiments (owner_id, dataset_id, name) VALUES (%s, %s, %s) RETURNING id",
                (self.user_a, dataset_a_id, "Alpha Experiment"),
            )
            exp_a_id = cur.fetchone()[0]

        # User B cannot read, update, or delete User A's records.
        with tenant_transaction(self.app_conn, self.user_b) as cur:
            cur.execute("SELECT id FROM user_datasets WHERE id = %s", (dataset_a_id,))
            self.assertIsNone(cur.fetchone())
            cur.execute("UPDATE user_datasets SET name = 'Hacked' WHERE id = %s", (dataset_a_id,))
            self.assertEqual(cur.rowcount, 0)
            cur.execute("DELETE FROM user_experiments WHERE id = %s", (exp_a_id,))
            self.assertEqual(cur.rowcount, 0)

        # User B cannot insert a record pretending to be owned by User A.
        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with tenant_transaction(self.app_conn, self.user_b) as cur:
                cur.execute(
                    "INSERT INTO user_datasets (owner_id, name, row_count) VALUES (%s, %s, %s)",
                    (self.user_a, "Spoofed Owner", 5),
                )

        # User A cannot reassign ownership to User B.
        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with tenant_transaction(self.app_conn, self.user_a) as cur:
                cur.execute(
                    "UPDATE user_datasets SET owner_id = %s WHERE id = %s",
                    (self.user_b, dataset_a_id),
                )

    def test_connection_reuse_and_rollback_clear_tenant_context(self) -> None:
        # Roll back a transaction after setting User A context.
        try:
            with tenant_transaction(self.app_conn, self.user_a) as cur:
                cur.execute("SELECT current_setting('app.current_user_id', true)")
                self.assertEqual(cur.fetchone()[0], str(self.user_a))
                raise RuntimeError("Simulated request failure")
        except RuntimeError:
            pass

        # Same pooled connection must NOT retain User A context.
        with self.app_conn.transaction():
            with self.app_conn.cursor() as cur:
                cur.execute("SELECT current_setting('app.current_user_id', true)")
                self.assertIn(cur.fetchone()[0], (None, ""))
                cur.execute("SELECT COUNT(*) FROM user_datasets")
                self.assertEqual(cur.fetchone()[0], 0)

    def test_audit_logs_append_only_and_no_ddl_for_app_role(self) -> None:
        with tenant_transaction(self.app_conn, self.user_a) as cur:
            cur.execute(
                "INSERT INTO audit_logs (actor_user_id, event_type, outcome) VALUES (%s, %s, %s) RETURNING id",
                (self.user_a, "test.event", "success"),
            )
            log_id = cur.fetchone()[0]

        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with tenant_transaction(self.app_conn, self.user_a) as cur:
                cur.execute("UPDATE audit_logs SET event_type = 'tampered' WHERE id = %s", (log_id,))

        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with tenant_transaction(self.app_conn, self.user_a) as cur:
                cur.execute("DELETE FROM audit_logs WHERE id = %s", (log_id,))

        with self.assertRaises(self.psycopg.errors.InsufficientPrivilege):
            with self.app_conn.transaction():
                with self.app_conn.cursor() as cur:
                    cur.execute("DROP TABLE user_datasets")

    def test_sessions_and_tokens_are_tenant_isolated(self) -> None:
        token_hash = hashlib.sha256(b"opaque-session-token-a").digest()
        expires = datetime.now(timezone.utc) + timedelta(hours=1)
        with tenant_transaction(self.app_conn, self.user_a) as cur:
            cur.execute(
                "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, %s)",
                (token_hash, self.user_a, expires),
            )
        with tenant_transaction(self.app_conn, self.user_b) as cur:
            cur.execute("SELECT COUNT(*) FROM sessions WHERE token_hash = %s", (token_hash,))
            self.assertEqual(cur.fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
