"""Unit tests for Phase 4B-1 centralized config & role-separated PostgreSQL pools.

Uses mocks only — does NOT claim live PostgreSQL or Redis connectivity/security.
"""

from __future__ import annotations

import pathlib
import sys
import unittest
import uuid
from contextlib import contextmanager

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api.config import (
    ConfigError,
    PoolSettings,
    load_gateway_config,
    load_mailer_config,
    load_maintenance_config,
    load_session_issuer_config,
    load_verifier_config,
    validate_postgres_dsn,
    validate_redis_url,
)
from api.db_pools import (
    DatabasePoolError,
    MailerDbPool,
    MaintenanceDbPool,
    RuntimeDbPool,
    SessionIssuerDbPool,
    VerifierDbPool,
)

LONG_SECRET = "s" * 40


class _FakeCursor:
    def __init__(self, log: list) -> None:
        self.log = log

    def execute(self, sql: str, params=None) -> None:
        self.log.append(("exec", sql, params))


class _FakeConnection:
    def __init__(self, log: list) -> None:
        self.log = log

    @contextmanager
    def transaction(self):
        self.log.append(("tx_begin",))
        try:
            yield
            self.log.append(("tx_commit",))
        except Exception:
            self.log.append(("tx_rollback",))
            raise

    @contextmanager
    def cursor(self):
        yield _FakeCursor(self.log)


class _FakePool:
    def __init__(self, *, fail_open: bool = False, fail_acquire: bool = False) -> None:
        self.opened = False
        self.closed = False
        self.fail_open = fail_open
        self.fail_acquire = fail_acquire
        self.log: list = []

    def open(self, wait: bool = True, timeout: float = 5.0) -> None:
        if self.fail_open:
            raise RuntimeError("secret-password-should-not-leak")
        self.opened = True

    def close(self) -> None:
        self.closed = True

    @contextmanager
    def connection(self, timeout: float = 5.0):
        if self.fail_acquire:
            raise RuntimeError("pool exhausted secret-dsn")
        yield _FakeConnection(self.log)


class ConfigValidationTests(unittest.TestCase):
    def test_postgres_tls_and_role_validation(self) -> None:
        ok = "postgresql://caliber_runtime:pw@db.internal:5432/caliber?sslmode=verify-full"
        self.assertEqual(
            validate_postgres_dsn(ok, "production", env_var_name="DB_URL", expected_role="caliber_runtime"),
            ok,
        )
        # Missing sslmode in production rejected
        with self.assertRaises(ConfigError) as ctx:
            validate_postgres_dsn(
                "postgresql://caliber_runtime:supersecret@db.internal:5432/caliber",
                "production",
                env_var_name="DB_URL",
                expected_role="caliber_runtime",
            )
        self.assertNotIn("supersecret", str(ctx.exception))

        # Weak, blank, duplicate, or conflicting sslmode values must ALL be rejected
        for query in (
            "?sslmode=verify-full&sslmode=disable",
            "?sslmode=&sslmode=verify-full",
            "?sslmode=disable",
            "?sslmode=prefer",
            "?sslmode=allow",
        ):
            with self.assertRaises(ConfigError, msg=query):
                validate_postgres_dsn(
                    f"postgresql://caliber_runtime:pw@db.internal:5432/caliber{query}",
                    "production",
                    env_var_name="DB_URL",
                    expected_role="caliber_runtime",
                )

        # Wrong role rejected
        with self.assertRaises(ConfigError):
            validate_postgres_dsn(
                "postgresql://caliber_verifier_runtime:pw@db.internal:5432/caliber?sslmode=verify-full",
                "production",
                env_var_name="DB_URL",
                expected_role="caliber_runtime",
            )

    def test_redis_tls_and_auth_validation(self) -> None:
        with self.assertRaises(ConfigError):
            validate_redis_url("redis://:pw@cache.internal:6379/0", "production")
        with self.assertRaises(ConfigError):
            validate_redis_url("rediss://cache.internal:6379/0", "production")
        ok = "rediss://:pw@cache.internal:6379/0"
        self.assertEqual(validate_redis_url(ok, "production"), ok)

    def test_gateway_rejects_privileged_env_and_redacts_repr(self) -> None:
        base_env = {
            "CALIBER_ENV": "production",
            "CALIBER_RUNTIME_DB_URL": "postgresql://caliber_runtime:pw@db:5432/caliber?sslmode=verify-full",
            "CALIBER_REDIS_URL": "rediss://:rpw@redis:6379/0",
            "CALIBER_CSRF_SECRET": LONG_SECRET,
            "CALIBER_IP_HMAC_KEY": LONG_SECRET,
        }
        cfg = load_gateway_config(base_env)
        rendered = repr(cfg)
        self.assertNotIn("pw", rendered)
        self.assertNotIn(LONG_SECRET, rendered)

        for forbidden_var, val in (
            ("CALIBER_VERIFIER_DB_URL", "postgresql://caliber_verifier_runtime:pw@db/caliber?sslmode=verify-full"),
            ("CALIBER_MIGRATOR_DB_URL", "postgresql://caliber_migrator:pw@db/caliber?sslmode=verify-full"),
            ("CALIBER_DATABASE_URL", "postgresql://caliber_runtime:pw@db/caliber?sslmode=verify-full"),
            ("CALIBER_SMTP_PASSWORD", "smtp-secret-value"),
        ):
            with self.assertRaises(ConfigError, msg=forbidden_var):
                load_gateway_config({**base_env, forbidden_var: val})

        # Missing/short secret fails closed in production
        with self.assertRaises(ConfigError):
            load_gateway_config({**base_env, "CALIBER_CSRF_SECRET": "short"})

    def test_service_loaders_enforce_exact_roles(self) -> None:
        with self.assertRaises(ConfigError):
            load_mailer_config(
                {
                    "CALIBER_ENV": "production",
                    "CALIBER_MAILER_DB_URL": "postgresql://caliber_mailer_runtime:pw@db/c?sslmode=verify-full",
                    "CALIBER_MAIL_BACKEND": "console",
                }
            )
        cfg = load_maintenance_config(
            {
                "CALIBER_ENV": "test",
                "CALIBER_MAINTENANCE_DB_URL": "postgresql://caliber_maintenance_runtime@localhost/c",
            }
        )
        self.assertEqual(cfg.batch_size, 500)


class RoleSeparatedPoolTests(unittest.TestCase):
    def test_pool_lifecycle_and_safe_error_redaction(self) -> None:
        fake = _FakePool()
        pool = RuntimeDbPool(
            "postgresql://caliber_runtime:topsecret@localhost/caliber",
            "test",
            PoolSettings(min_size=1, max_size=2),
            pool_factory=lambda _dsn, _s: fake,
        )
        self.assertFalse(pool.is_open)
        pool.open()
        self.assertTrue(pool.is_open)
        self.assertTrue(fake.opened)
        pool.close()
        self.assertFalse(pool.is_open)
        self.assertTrue(fake.closed)

        # Connection failure must not leak password/DSN
        failing = RuntimeDbPool(
            "postgresql://caliber_runtime:topsecret@localhost/caliber",
            "test",
            PoolSettings(),
            pool_factory=lambda _dsn, _s: _FakePool(fail_open=True),
        )
        with self.assertRaises(DatabasePoolError) as ctx:
            failing.open()
        self.assertNotIn("topsecret", str(ctx.exception))
        self.assertNotIn("secret-password", str(ctx.exception))

        # Exhaustion/acquire timeout must not leak credentials
        exhausted = RuntimeDbPool(
            "postgresql://caliber_runtime:topsecret@localhost/caliber",
            "test",
            PoolSettings(),
            pool_factory=lambda _dsn, _s: _FakePool(fail_acquire=True),
        )
        exhausted.open()
        with self.assertRaises(DatabasePoolError) as ctx2:
            with exhausted.transaction():
                pass
        self.assertNotIn("secret-dsn", str(ctx2.exception))
        exhausted.close()

    def test_wrong_role_pool_rejected(self) -> None:
        for cls in (RuntimeDbPool, VerifierDbPool, SessionIssuerDbPool, MailerDbPool, MaintenanceDbPool):
            with self.assertRaises(ConfigError):
                cls(
                    "postgresql://caliber_migrator:pw@localhost/caliber",
                    "test",
                    PoolSettings(),
                    pool_factory=lambda _d, _s: _FakePool(),
                )

    def test_tenant_transaction_sets_and_clears_context_on_rollback(self) -> None:
        fake = _FakePool()
        uid = uuid.uuid4()
        with RuntimeDbPool(
            "postgresql://caliber_runtime@localhost/caliber",
            "test",
            PoolSettings(),
            pool_factory=lambda _d, _s: fake,
        ) as pool:
            with self.assertRaises(RuntimeError):
                with pool.tenant_transaction(uid) as cur:
                    cur.execute("SELECT 1")
                    raise RuntimeError("boom")

        self.assertIn(("tx_begin",), fake.log)
        self.assertIn(("tx_rollback",), fake.log)
        self.assertEqual(fake.log[1], ("exec", "SELECT set_config('app.current_user_id', %s, true)", (str(uid),)))
        self.assertEqual(fake.log[-2], ("exec", "SELECT set_config('app.current_user_id', '', true)", None))


if __name__ == "__main__":
    unittest.main()
