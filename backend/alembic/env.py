import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import settings
from app.db.connection import build_async_engine_config, is_postgresql_url
from app.db.session import Base
from app.models import entities  # noqa: F401  Ensure all ORM models register on Base.metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_target_url() -> str:
    """
    Resolve migration target URL without falling back across dialects silently.
    Precedence: `-x db_url=...` -> `ALEMBIC_DATABASE_URL` -> `settings.DATABASE_URL` -> `settings.SYNC_DATABASE_URL`.
    """
    x_args = context.get_x_argument(as_dictionary=True)
    if x_args.get("db_url"):
        return str(x_args["db_url"])
    env_url = os.getenv("ALEMBIC_DATABASE_URL")
    if env_url:
        return env_url
    return settings.DATABASE_URL or settings.SYNC_DATABASE_URL


def _to_sync_sqlite_url(url: str) -> str:
    if url.startswith("sqlite+aiosqlite:///"):
        return url.replace("sqlite+aiosqlite:///", "sqlite:///", 1)
    return url


def run_migrations_offline() -> None:
    url = get_target_url()
    is_pg = is_postgresql_url(url)
    offline_url = url if is_pg else _to_sync_sqlite_url(url)
    context.configure(
        url=offline_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=not is_pg,
    )
    with context.begin_transaction():
        context.run_migrations()


def _do_run_migrations(connection) -> None:
    is_sqlite = connection.dialect.name == "sqlite"
    if is_sqlite:
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=is_sqlite,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()

    if is_sqlite:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")


async def _run_async_postgres_migrations(raw_url: str) -> None:
    async_url, connect_args, _ = build_async_engine_config(raw_url)
    connectable = create_async_engine(
        async_url,
        connect_args=connect_args,
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(_do_run_migrations)
        await connection.commit()
    await connectable.dispose()


def run_migrations_online() -> None:
    url = get_target_url()
    if is_postgresql_url(url):
        asyncio.run(_run_async_postgres_migrations(url))
        return

    sync_url = _to_sync_sqlite_url(url)
    cfg_section = config.get_section(config.config_ini_section, {})
    cfg_section["sqlalchemy.url"] = sync_url

    connectable = engine_from_config(
        cfg_section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        _do_run_migrations(connection)
        connection.commit()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
