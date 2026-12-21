"""
Role-separated PostgreSQL connection pools for Caliber's isolated services.

Design guarantees:
- Each service instantiates ONLY its own dedicated pool class (no generic role selector).
- No global mutable pool registry and no cross-role connection sharing.
- Enforces TLS in production, bounded pool sizes, acquisition/connect/statement timeouts.
- Never returns raw connections/cursors outside controlled transaction helpers.
- Redacts credentials/DSNs on every error.
- Only `RuntimeDbPool` exposes `tenant_transaction(user_id)` using transaction-local
  `SET LOCAL app.current_user_id` so context cannot leak across reused connections.
"""

from __future__ import annotations

import uuid
from contextlib import contextmanager
from typing import Callable, Iterator

from api.config import (
    GatewayConfig,
    MailerConfig,
    MaintenanceConfig,
    PoolSettings,
    SessionIssuerConfig,
    VerifierConfig,
    validate_postgres_dsn,
)


class DatabasePoolError(RuntimeError):
    """Credential-safe wrapper for PostgreSQL pool lifecycle and acquisition failures."""


def _default_pool_factory(dsn: str, settings: PoolSettings):
    from psycopg_pool import ConnectionPool

    return ConnectionPool(
        conninfo=dsn,
        min_size=settings.min_size,
        max_size=settings.max_size,
        timeout=settings.acquire_timeout_s,
        open=False,
        kwargs={
            "autocommit": False,
            "connect_timeout": settings.connect_timeout_s,
            "options": f"-c statement_timeout={settings.statement_timeout_ms}",
        },
    )


class _BaseRolePool:
    """Internal base providing deterministic lifecycle and credential-safe errors."""

    _expected_role: str

    def __init__(
        self,
        dsn: str,
        env: str,
        settings: PoolSettings,
        *,
        pool_factory: Callable[[str, PoolSettings], object] | None = None,
    ) -> None:
        self._role = self._expected_role
        self._dsn = validate_postgres_dsn(
            dsn,
            env,
            env_var_name=f"{self._role}_dsn",
            expected_role=self._role,
        )
        self._settings = settings
        self._pool_factory = pool_factory or _default_pool_factory
        self._pool = None

    @property
    def role(self) -> str:
        return self._role

    @property
    def is_open(self) -> bool:
        return self._pool is not None

    def open(self) -> None:
        if self._pool is not None:
            return
        try:
            pool = self._pool_factory(self._dsn, self._settings)
            pool.open(wait=True, timeout=self._settings.acquire_timeout_s)
            self._pool = pool
        except Exception as exc:
            raise DatabasePoolError(
                f"Failed to open PostgreSQL pool for role '{self._role}' ({type(exc).__name__})."
            ) from None

    def close(self) -> None:
        if self._pool is None:
            return
        pool = self._pool
        self._pool = None
        try:
            pool.close()
        except Exception as exc:
            raise DatabasePoolError(
                f"Failed to close PostgreSQL pool for role '{self._role}' ({type(exc).__name__})."
            ) from None

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, _exc_type, _exc, _tb) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator:
        """Yield a cursor inside an explicit COMMIT/ROLLBACK transaction."""
        if self._pool is None:
            raise DatabasePoolError(f"PostgreSQL pool for role '{self._role}' is not open.")
        conn_cm = self._pool.connection(timeout=self._settings.acquire_timeout_s)
        try:
            conn = conn_cm.__enter__()
        except Exception as exc:
            raise DatabasePoolError(
                f"Failed to acquire connection for role '{self._role}' ({type(exc).__name__})."
            ) from None

        exc_info = (None, None, None)
        try:
            with conn.transaction():
                with conn.cursor() as cur:
                    yield cur
        except DatabasePoolError:
            exc_info = (DatabasePoolError, None, None)
            raise
        except Exception as exc:
            exc_info = (type(exc), exc, exc.__traceback__)
            if type(exc).__name__ in ("PoolTimeout", "OperationalError"):
                raise DatabasePoolError(
                    f"Database connection error for role '{self._role}' ({type(exc).__name__})."
                ) from None
            raise
        finally:
            conn_cm.__exit__(*exc_info)


class RuntimeDbPool(_BaseRolePool):
    """Pool exclusively for the public Flask API Gateway (`caliber_runtime`)."""

    _expected_role = "caliber_runtime"

    @classmethod
    def from_config(
        cls,
        config: GatewayConfig,
        *,
        pool_factory: Callable[[str, PoolSettings], object] | None = None,
    ) -> "RuntimeDbPool":
        return cls(config.runtime_db_url, config.env, config.pool, pool_factory=pool_factory)

    @contextmanager
    def tenant_transaction(self, user_id: uuid.UUID | str | None) -> Iterator:
        """
        Execute tenant-scoped queries inside a transaction with `SET LOCAL app.current_user_id`.

        PostgreSQL clears the setting automatically on COMMIT or ROLLBACK so tenant context
        cannot leak across pooled connections.
        """
        tenant_value = "" if user_id is None else str(uuid.UUID(str(user_id)))
        with self.transaction() as cur:
            try:
                cur.execute(
                    "SELECT set_config('app.current_user_id', %s, true)",
                    (tenant_value,),
                )
                yield cur
            finally:
                # Defensive reset if caller catches errors inside the block on a live cursor
                try:
                    cur.execute("SELECT set_config('app.current_user_id', '', true)")
                except Exception:
                    pass


class VerifierDbPool(_BaseRolePool):
    """Pool exclusively for the Verifier Service (`caliber_verifier_runtime`)."""

    _expected_role = "caliber_verifier_runtime"

    @classmethod
    def from_config(
        cls,
        config: VerifierConfig,
        *,
        pool_factory: Callable[[str, PoolSettings], object] | None = None,
    ) -> "VerifierDbPool":
        return cls(config.verifier_db_url, config.env, config.pool, pool_factory=pool_factory)


class SessionIssuerDbPool(_BaseRolePool):
    """Pool exclusively for the Session Issuer (`caliber_session_runtime`)."""

    _expected_role = "caliber_session_runtime"

    @classmethod
    def from_config(
        cls,
        config: SessionIssuerConfig,
        *,
        pool_factory: Callable[[str, PoolSettings], object] | None = None,
    ) -> "SessionIssuerDbPool":
        return cls(config.session_db_url, config.env, config.pool, pool_factory=pool_factory)


class MailerDbPool(_BaseRolePool):
    """Pool exclusively for the Mailer Worker (`caliber_mailer_runtime`)."""

    _expected_role = "caliber_mailer_runtime"

    @classmethod
    def from_config(
        cls,
        config: MailerConfig,
        *,
        pool_factory: Callable[[str, PoolSettings], object] | None = None,
    ) -> "MailerDbPool":
        return cls(config.mailer_db_url, config.env, config.pool, pool_factory=pool_factory)


class MaintenanceDbPool(_BaseRolePool):
    """Pool exclusively for the Maintenance Worker (`caliber_maintenance_runtime`)."""

    _expected_role = "caliber_maintenance_runtime"

    @classmethod
    def from_config(
        cls,
        config: MaintenanceConfig,
        *,
        pool_factory: Callable[[str, PoolSettings], object] | None = None,
    ) -> "MaintenanceDbPool":
        return cls(config.maintenance_db_url, config.env, config.pool, pool_factory=pool_factory)
