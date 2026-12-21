"""
PostgreSQL multi-tenant database configuration for Caliber.

Strictly separate from the public SQLite benchmark database.
Requires TLS (`sslmode=require` or stronger) when CALIBER_ENV=production.
All tenant-scoped queries MUST run inside `tenant_transaction()` so that
PostgreSQL clears `app.current_user_id` automatically on COMMIT/ROLLBACK,
preventing tenant context leakage across pooled connections.
"""

from __future__ import annotations

import os
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator
from urllib.parse import parse_qs, urlparse

SAFE_PROD_SSLMODES = frozenset({"require", "verify-ca", "verify-full"})


@dataclass(frozen=True)
class PostgresConfig:
    dsn: str
    env: str
    connect_timeout: int = 5
    statement_timeout_ms: int = 5000


def load_postgres_config() -> PostgresConfig:
    """Load and validate PostgreSQL settings from environment variables."""
    env = os.environ.get("CALIBER_ENV", "development").strip().lower()
    dsn = os.environ.get("CALIBER_DATABASE_URL", "").strip()
    if not dsn:
        raise RuntimeError("CALIBER_DATABASE_URL is not configured.")

    parsed = urlparse(dsn)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise ValueError("CALIBER_DATABASE_URL must use the postgresql:// scheme.")

    if env == "production":
        sslmode = (parse_qs(parsed.query).get("sslmode") or [""])[0].lower()
        if sslmode not in SAFE_PROD_SSLMODES:
            raise ValueError(
                "Production PostgreSQL connections must enforce TLS "
                "(sslmode=require, verify-ca, or verify-full)."
            )

    return PostgresConfig(dsn=dsn, env=env)


def connect_postgres(config: PostgresConfig | None = None):
    """Open a PostgreSQL connection using psycopg v3 with safe timeouts."""
    import psycopg  # Lazy import keeps public SQLite demo usable without psycopg

    cfg = config or load_postgres_config()
    return psycopg.connect(
        cfg.dsn,
        autocommit=False,
        connect_timeout=cfg.connect_timeout,
        options=f"-c statement_timeout={cfg.statement_timeout_ms}",
    )


@contextmanager
def tenant_transaction(conn, user_id: uuid.UUID | str | None) -> Iterator:
    """
    Execute queries inside an explicit transaction with transaction-local tenant context.

    - Uses `SET LOCAL app.current_user_id` so context CANNOT survive COMMIT or ROLLBACK
      into a subsequent request sharing the same pooled connection.
    - When `user_id` is None, sets an empty string so fail-closed RLS returns zero rows
      and rejects unauthorized writes.
    """
    tenant_value = "" if user_id is None else str(uuid.UUID(str(user_id)))
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                "SELECT set_config('app.current_user_id', %s, true)",
                (tenant_value,),
            )
            yield cur
