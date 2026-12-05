import ssl
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import certifi
import httpx
import pytest

from app.core.config import BACKEND_DIR, Settings, settings
from app.db.connection import _resolve_ca_bundle, build_async_engine_config, get_sanitized_db_info
from app.main import app


def test_supabase_session_pooler_url_normalization_and_tls():
    raw = "postgres://postgres.projref:SuperSecretPass!@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    with patch.object(settings, "DB_SSL_ROOT_CERT", ""):
        async_url, connect_args, engine_kwargs = build_async_engine_config(raw)

        assert async_url == "postgresql+asyncpg://postgres.projref:SuperSecretPass!@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
        assert "sslmode" not in async_url
        assert engine_kwargs["pool_pre_ping"] is True
        assert engine_kwargs["pool_size"] == settings.DB_POOL_SIZE
        assert engine_kwargs["max_overflow"] == settings.DB_MAX_OVERFLOW
        assert engine_kwargs["pool_recycle"] == settings.DB_POOL_RECYCLE_SECONDS
        assert engine_kwargs["pool_timeout"] == settings.DB_POOL_TIMEOUT_SECONDS
        assert connect_args["timeout"] == settings.DB_CONNECT_TIMEOUT_SECONDS
        assert connect_args["command_timeout"] == settings.DB_COMMAND_TIMEOUT_SECONDS
        assert connect_args["statement_cache_size"] == settings.DB_STATEMENT_CACHE_SIZE

        ssl_ctx = connect_args["ssl"]
        assert isinstance(ssl_ctx, ssl.SSLContext)
        assert ssl_ctx.verify_mode == ssl.CERT_REQUIRED
        assert ssl_ctx.check_hostname is True

    # Custom DB_SSL_ROOT_CERT resolution works cleanly
    with patch.object(settings, "DB_SSL_ROOT_CERT", certifi.where()):
        _, custom_args, _ = build_async_engine_config(raw)
        assert isinstance(custom_args["ssl"], ssl.SSLContext)
        assert custom_args["ssl"].verify_mode == ssl.CERT_REQUIRED

    # Missing configured DB_SSL_ROOT_CERT raises FileNotFoundError explicitly
    with patch.object(settings, "DB_SSL_ROOT_CERT", "certs/nonexistent-ca.crt"):
        with pytest.raises(FileNotFoundError):
            build_async_engine_config(raw)


def test_sanitized_db_info_never_leaks_credentials():
    raw = "postgresql://secretuser:MySecretPassword99@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    info = get_sanitized_db_info(raw)
    serialized = str(info)
    assert "secretuser" not in serialized
    assert "MySecretPassword99" not in serialized
    assert "aws-0-ap-south-1" not in serialized
    assert info["dialect"] == "postgresql"
    assert info["port"] == 5432
    assert info["tls_enabled"] is True
    assert info["pooler_port_5432"] is True
    assert info["supabase_configured"] is True


def test_alembic_postgresql_offline_sql_generation():
    backend_dir = Path(__file__).resolve().parents[1]
    pg_url = "postgresql+asyncpg://postgres:placeholder@aws-0-region.pooler.supabase.com:5432/postgres"
    res = subprocess.run(
        [sys.executable, "-m", "alembic", "-x", f"db_url={pg_url}", "upgrade", "head", "--sql"],
        cwd=str(backend_dir),
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"Alembic Postgres offline SQL failed:\n{res.stdout}\n{res.stderr}"
    sql_out = res.stdout
    assert "CREATE TABLE workspaces" in sql_out
    assert "CREATE TABLE otp_challenges" in sql_out
    assert "uq_users_verified_phone" in sql_out
    assert "AT TIME ZONE 'UTC'" in sql_out
    assert "PRAGMA" not in sql_out
    assert "_alembic_tmp_" not in sql_out


@pytest.mark.asyncio
async def test_health_ready_no_silent_sqlite_fallback():
    with patch("app.main.check_database_readiness") as mock_ready:
        mock_ready.return_value = (False, {"dialect": "postgresql", "port": 5432, "connected": False})
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health/ready")
        assert resp.status_code == 503
        body = resp.json()
        assert body["status"] == "not_ready"
        assert body["database"]["connected"] is False
        assert body["database"]["dialect"] == "postgresql"

        mock_ready.return_value = (True, {"dialect": "postgresql", "port": 5432, "connected": True})
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            ok_resp = await client.get("/health/ready")
        assert ok_resp.status_code == 200
        assert ok_resp.json()["status"] == "ready"


def test_windows_style_ssl_cert_path_normalization(tmp_path):
    cert_dir = BACKEND_DIR / "tests"
    assert cert_dir.exists()
    # Windows-style backslash path relative to backend/ should normalize cleanly across OSes
    resolved = _resolve_ca_bundle(r"tests\test_database_config.py")
    assert Path(resolved).resolve() == Path(__file__).resolve()


def test_settings_cross_os_allowed_origins_and_env_path():
    assert str(BACKEND_DIR / ".env") in Settings.Config.env_file
    assert Settings.parse_allowed_origins('["http://localhost:3000","http://127.0.0.1:3000"]') == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    assert Settings.parse_allowed_origins("http://localhost:3000, http://127.0.0.1:3000") == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
