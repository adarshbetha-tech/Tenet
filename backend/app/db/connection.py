import os
import ssl
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import certifi
from sqlalchemy.engine import make_url

from app.core.config import settings


def is_postgresql_url(raw_url: str) -> bool:
    lowered = (raw_url or "").strip().lower()
    return lowered.startswith("postgresql") or lowered.startswith("postgres://")


def _resolve_ca_bundle(custom_cert: str | None = None) -> str:
    candidate = (custom_cert or settings.DB_SSL_ROOT_CERT or "").strip()
    if candidate:
        # Normalize Windows-style relative separators so shared .env files work on macOS/Linux/Windows.
        has_windows_drive = len(candidate) >= 2 and candidate[1] == ":" and candidate[0].isalpha()
        normalized = candidate if has_windows_drive else candidate.replace("\\", "/")
        p = Path(normalized).expanduser()
        if not p.is_absolute():
            p = Path(__file__).resolve().parents[2] / p
        if not p.exists():
            raise FileNotFoundError(
                f"Configured DB_SSL_ROOT_CERT does not exist: {candidate} (resolved to {p}). "
                "Download prod-ca-2021.crt from Supabase Dashboard -> Project Settings -> Database -> SSL Configuration."
            )
        return str(p)
    return certifi.where()


def _build_tls_ssl_context(verify_cert: bool = True, cafile: str | None = None) -> ssl.SSLContext:
    """Create strict TLS context backed by custom CA (e.g., Supabase CA) or certifi."""
    if verify_cert:
        resolved_ca = _resolve_ca_bundle(cafile)
        ctx = ssl.create_default_context(cafile=resolved_ca)
        ctx.check_hostname = True
        ctx.verify_mode = ssl.CERT_REQUIRED
        return ctx
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def build_async_engine_config(raw_url: str) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """
    Normalize SQLite or PostgreSQL/Supabase URL for SQLAlchemy Async without
    silent fallback. Returns (async_url, connect_args, engine_kwargs).
    """
    url_str = (raw_url or "").strip()
    if not url_str:
        raise ValueError("DATABASE_URL cannot be empty")

    if not is_postgresql_url(url_str):
        if url_str.startswith("sqlite:///"):
            url_str = url_str.replace("sqlite:///", "sqlite+aiosqlite:///", 1)
        return url_str, {"check_same_thread": False}, {"future": True}

    if url_str.startswith("postgres://"):
        url_str = "postgresql+asyncpg://" + url_str[len("postgres://"):]
    elif url_str.startswith("postgresql://"):
        url_str = "postgresql+asyncpg://" + url_str[len("postgresql://"):]
    elif url_str.startswith("postgresql+psycopg2://"):
        url_str = "postgresql+asyncpg://" + url_str[len("postgresql+psycopg2://"):]

    parsed = urlparse(url_str)
    query_params = parse_qs(parsed.query, keep_blank_values=True)
    sslmode = (query_params.pop("sslmode", [""])[0] or "").strip().lower()
    sslrootcert = (query_params.pop("sslrootcert", [""])[0] or "").strip() or None
    query_params.pop("channel_binding", None)

    clean_query = urlencode(query_params, doseq=True)
    clean_url = urlunparse(parsed._replace(query=clean_query))

    host = (parsed.hostname or "").lower()
    is_local_host = host in {"localhost", "127.0.0.1", "::1"}
    require_tls = sslmode != "disable" and (not is_local_host or sslmode in {"require", "verify-ca", "verify-full"})

    connect_args: dict[str, Any] = {
        "timeout": settings.DB_CONNECT_TIMEOUT_SECONDS,
        "command_timeout": settings.DB_COMMAND_TIMEOUT_SECONDS,
        "statement_cache_size": settings.DB_STATEMENT_CACHE_SIZE,
    }
    if require_tls:
        # Strict certificate verification enabled by default; custom Supabase CA supported via DB_SSL_ROOT_CERT/sslrootcert
        verify_mode = settings.DB_SSL_VERIFY and sslmode != "require-no-verify"
        connect_args["ssl"] = _build_tls_ssl_context(verify_cert=verify_mode, cafile=sslrootcert)

    engine_kwargs: dict[str, Any] = {
        "future": True,
        "pool_pre_ping": True,
        "pool_size": settings.DB_POOL_SIZE,
        "max_overflow": settings.DB_MAX_OVERFLOW,
        "pool_recycle": settings.DB_POOL_RECYCLE_SECONDS,
        "pool_timeout": settings.DB_POOL_TIMEOUT_SECONDS,
    }
    return clean_url, connect_args, engine_kwargs


def get_sanitized_db_info(raw_url: str | None = None) -> dict[str, Any]:
    """Return safe, non-secret database telemetry for readiness checks and docs."""
    target = (raw_url or settings.DATABASE_URL or "").strip()
    try:
        parsed = make_url(target)
        host = (parsed.host or "").lower()
        is_pg = is_postgresql_url(target)
        return {
            "dialect": "postgresql" if is_pg else "sqlite",
            "port": parsed.port,
            "tls_enabled": bool(is_pg and host not in {"localhost", "127.0.0.1", "::1"}),
            "pooler_port_5432": bool(is_pg and parsed.port == 5432),
            "supabase_configured": bool(is_pg and "supabase" in host),
        }
    except Exception:
        return {"dialect": "unknown", "tls_enabled": False}
