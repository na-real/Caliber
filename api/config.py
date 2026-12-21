"""
Centralized, fail-closed environment configuration for Caliber's isolated services.

Security guarantees:
- Validates explicit environment names (`development`, `test`, `production`).
- Enforces TLS (`sslmode=require|verify-ca|verify-full`, preferring `verify-full`)
  for every PostgreSQL DSN in production and validates the expected DB role username.
- Enforces authenticated TLS (`rediss://` with password) for Redis in production.
- Prevents the public API Gateway from loading privileged service DB URLs in production.
- Redacts all DSNs, Redis URLs, and secret values in `__repr__` and error messages.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Mapping
from urllib.parse import parse_qs, urlparse

VALID_ENVS = frozenset({"development", "test", "production"})
SAFE_PROD_SSLMODES = frozenset({"require", "verify-ca", "verify-full"})
FORBIDDEN_GATEWAY_ENV_VARS = (
    "CALIBER_MIGRATOR_DB_URL",
    "CALIBER_DATABASE_URL",
    "CALIBER_VERIFIER_DB_URL",
    "CALIBER_SESSION_DB_URL",
    "CALIBER_MAILER_DB_URL",
    "CALIBER_MAINTENANCE_DB_URL",
    "CALIBER_ED25519_PRIVATE_KEY",
    "CALIBER_X25519_PRIVATE_KEYS",
    "CALIBER_SMTP_PASSWORD",
)
MIN_SECRET_LENGTH = 32


class ConfigError(ValueError):
    """Raised when configuration is missing, weak, or violates service boundaries."""


def _environ(env_map: Mapping[str, str] | None) -> Mapping[str, str]:
    return os.environ if env_map is None else env_map


def parse_env(env_map: Mapping[str, str] | None = None) -> str:
    """Parse and strictly validate CALIBER_ENV (defaults to development only when unset)."""
    raw = _environ(env_map).get("CALIBER_ENV")
    if raw is None or not raw.strip():
        return "development"
    value = raw.strip().lower()
    if value not in VALID_ENVS:
        raise ConfigError("CALIBER_ENV must be one of: development, test, production.")
    return value


def validate_postgres_dsn(
    dsn: str,
    env: str,
    *,
    env_var_name: str,
    expected_role: str | None = None,
) -> str:
    """Validate a PostgreSQL DSN without ever echoing the DSN or credentials in errors."""
    cleaned = (dsn or "").strip()
    if not cleaned:
        raise ConfigError(f"{env_var_name} is required.")

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise ConfigError(f"{env_var_name} must use the postgresql:// scheme.")
    if not parsed.hostname:
        raise ConfigError(f"{env_var_name} must include a hostname.")
    if not parsed.username:
        raise ConfigError(f"{env_var_name} must include a database username.")

    if expected_role and parsed.username != expected_role:
        raise ConfigError(
            f"{env_var_name} must connect as role '{expected_role}', not a different role."
        )

    if env == "production":
        sslmodes = parse_qs(parsed.query, keep_blank_values=True).get("sslmode") or []
        if len(sslmodes) != 1:
            raise ConfigError(
                f"{env_var_name} in production must specify exactly one sslmode parameter "
                "(require, verify-ca, or verify-full; verify-full recommended)."
            )
        sslmode = sslmodes[0].strip().lower()
        if not sslmode or sslmode not in SAFE_PROD_SSLMODES:
            raise ConfigError(
                f"{env_var_name} in production must enforce TLS "
                "(sslmode=require, verify-ca, or verify-full; verify-full recommended)."
            )
        if not parsed.password:
            raise ConfigError(f"{env_var_name} in production must require authentication.")

    return cleaned


def validate_redis_url(url: str, env: str, *, env_var_name: str = "CALIBER_REDIS_URL") -> str:
    """Validate Redis URL; production requires authenticated TLS (`rediss://`)."""
    cleaned = (url or "").strip()
    if not cleaned:
        raise ConfigError(f"{env_var_name} is required.")

    parsed = urlparse(cleaned)
    if env == "production":
        if parsed.scheme != "rediss":
            raise ConfigError(f"{env_var_name} in production must use TLS (rediss://).")
        if not parsed.password:
            raise ConfigError(f"{env_var_name} in production must require authentication.")
    elif parsed.scheme not in ("redis", "rediss"):
        raise ConfigError(f"{env_var_name} must use redis:// or rediss://.")

    if not parsed.hostname:
        raise ConfigError(f"{env_var_name} must include a hostname.")
    return cleaned


def _require_secret(env_map: Mapping[str, str], var_name: str, env: str) -> str:
    value = env_map.get(var_name, "").strip()
    if not value:
        raise ConfigError(f"{var_name} is required.")
    if env == "production" and len(value) < MIN_SECRET_LENGTH:
        raise ConfigError(f"{var_name} must be at least {MIN_SECRET_LENGTH} characters in production.")
    return value


@dataclass(frozen=True)
class PoolSettings:
    min_size: int = 1
    max_size: int = 10
    acquire_timeout_s: float = 5.0
    connect_timeout_s: int = 5
    statement_timeout_ms: int = 5000

    def __post_init__(self) -> None:
        if self.min_size < 0 or self.max_size < 1 or self.min_size > self.max_size:
            raise ConfigError("Invalid PostgreSQL pool size bounds.")
        if self.acquire_timeout_s <= 0 or self.connect_timeout_s < 1 or self.statement_timeout_ms < 100:
            raise ConfigError("Invalid PostgreSQL pool timeout bounds.")


@dataclass(frozen=True)
class GatewayConfig:
    env: str
    runtime_db_url: str = field(repr=False)
    redis_url: str = field(repr=False)
    csrf_secret: str = field(repr=False)
    ip_hmac_key: str = field(repr=False)
    trusted_proxy_hops: int = 0
    pool: PoolSettings = field(default_factory=PoolSettings)


@dataclass(frozen=True)
class VerifierConfig:
    env: str
    verifier_db_url: str = field(repr=False)
    ed25519_key_id: str
    ed25519_private_key_pem: str = field(repr=False)
    pool: PoolSettings = field(default_factory=PoolSettings)


@dataclass(frozen=True)
class SessionIssuerConfig:
    env: str
    session_db_url: str = field(repr=False)
    x25519_active_key_id: str
    x25519_public_key_pem: str = field(repr=False)
    pool: PoolSettings = field(default_factory=PoolSettings)


@dataclass(frozen=True)
class MailerConfig:
    env: str
    mailer_db_url: str = field(repr=False)
    mail_backend: str
    pool: PoolSettings = field(default_factory=PoolSettings)


@dataclass(frozen=True)
class MaintenanceConfig:
    env: str
    maintenance_db_url: str = field(repr=False)
    batch_size: int = 500
    pool: PoolSettings = field(default_factory=lambda: PoolSettings(min_size=0, max_size=2))


def load_gateway_config(env_map: Mapping[str, str] | None = None) -> GatewayConfig:
    """Load configuration exclusively for the public Flask API Gateway (`caliber_runtime`)."""
    m = _environ(env_map)
    env = parse_env(m)

    if env == "production":
        present = [name for name in FORBIDDEN_GATEWAY_ENV_VARS if m.get(name, "").strip()]
        if present:
            raise ConfigError(
                f"Gateway must not hold privileged service credentials in production: {', '.join(present)}."
            )

    runtime_url = validate_postgres_dsn(
        m.get("CALIBER_RUNTIME_DB_URL", ""),
        env,
        env_var_name="CALIBER_RUNTIME_DB_URL",
        expected_role="caliber_runtime",
    )
    redis_url = validate_redis_url(m.get("CALIBER_REDIS_URL", ""), env)
    csrf_secret = _require_secret(m, "CALIBER_CSRF_SECRET", env)
    ip_hmac_key = _require_secret(m, "CALIBER_IP_HMAC_KEY", env)

    raw_hops = m.get("CALIBER_TRUSTED_PROXY_HOPS", "0").strip() or "0"
    try:
        hops = int(raw_hops)
    except ValueError as exc:
        raise ConfigError("CALIBER_TRUSTED_PROXY_HOPS must be a non-negative integer.") from exc
    if hops < 0 or hops > 10:
        raise ConfigError("CALIBER_TRUSTED_PROXY_HOPS must be between 0 and 10.")

    return GatewayConfig(
        env=env,
        runtime_db_url=runtime_url,
        redis_url=redis_url,
        csrf_secret=csrf_secret,
        ip_hmac_key=ip_hmac_key,
        trusted_proxy_hops=hops,
    )


def load_verifier_config(env_map: Mapping[str, str] | None = None) -> VerifierConfig:
    """Load configuration exclusively for the Verifier Service (`caliber_verifier_runtime`)."""
    m = _environ(env_map)
    env = parse_env(m)
    dsn = validate_postgres_dsn(
        m.get("CALIBER_VERIFIER_DB_URL", ""),
        env,
        env_var_name="CALIBER_VERIFIER_DB_URL",
        expected_role="caliber_verifier_runtime",
    )
    key_id = _require_secret(m, "CALIBER_ED25519_KEY_ID", "development")
    priv_pem = _require_secret(m, "CALIBER_ED25519_PRIVATE_KEY", env)
    return VerifierConfig(env=env, verifier_db_url=dsn, ed25519_key_id=key_id, ed25519_private_key_pem=priv_pem)


def load_session_issuer_config(env_map: Mapping[str, str] | None = None) -> SessionIssuerConfig:
    """Load configuration exclusively for the Session Issuer (`caliber_session_runtime`)."""
    m = _environ(env_map)
    env = parse_env(m)
    dsn = validate_postgres_dsn(
        m.get("CALIBER_SESSION_DB_URL", ""),
        env,
        env_var_name="CALIBER_SESSION_DB_URL",
        expected_role="caliber_session_runtime",
    )
    x_key_id = _require_secret(m, "CALIBER_X25519_ACTIVE_KEY_ID", "development")
    x_pub = _require_secret(m, "CALIBER_X25519_PUBLIC_KEY", "development")
    return SessionIssuerConfig(
        env=env,
        session_db_url=dsn,
        x25519_active_key_id=x_key_id,
        x25519_public_key_pem=x_pub,
    )


def load_mailer_config(env_map: Mapping[str, str] | None = None) -> MailerConfig:
    """Load configuration exclusively for the Mailer Worker (`caliber_mailer_runtime`)."""
    m = _environ(env_map)
    env = parse_env(m)
    dsn = validate_postgres_dsn(
        m.get("CALIBER_MAILER_DB_URL", ""),
        env,
        env_var_name="CALIBER_MAILER_DB_URL",
        expected_role="caliber_mailer_runtime",
    )
    backend = m.get("CALIBER_MAIL_BACKEND", "console" if env != "production" else "").strip().lower()
    if backend not in ("console", "smtp"):
        raise ConfigError("CALIBER_MAIL_BACKEND must be 'console' or 'smtp'.")
    if env == "production" and backend != "smtp":
        raise ConfigError("Production Mailer Worker must use CALIBER_MAIL_BACKEND=smtp.")
    return MailerConfig(env=env, mailer_db_url=dsn, mail_backend=backend)


def load_maintenance_config(env_map: Mapping[str, str] | None = None) -> MaintenanceConfig:
    """Load configuration exclusively for the Maintenance Worker (`caliber_maintenance_runtime`)."""
    m = _environ(env_map)
    env = parse_env(m)
    dsn = validate_postgres_dsn(
        m.get("CALIBER_MAINTENANCE_DB_URL", ""),
        env,
        env_var_name="CALIBER_MAINTENANCE_DB_URL",
        expected_role="caliber_maintenance_runtime",
    )
    raw_batch = m.get("CALIBER_CLEANUP_BATCH_SIZE", "500").strip() or "500"
    try:
        batch_size = int(raw_batch)
    except ValueError as exc:
        raise ConfigError("CALIBER_CLEANUP_BATCH_SIZE must be an integer.") from exc
    if batch_size < 1 or batch_size > 1000:
        raise ConfigError("CALIBER_CLEANUP_BATCH_SIZE must be between 1 and 1000.")
    return MaintenanceConfig(env=env, maintenance_db_url=dsn, batch_size=batch_size)
