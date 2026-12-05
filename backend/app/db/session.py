from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import declarative_base

from app.core.config import settings
from app.db.connection import build_async_engine_config, get_sanitized_db_info

_async_url, _connect_args, _engine_kwargs = build_async_engine_config(settings.DATABASE_URL)

engine = create_async_engine(
    _async_url,
    echo=settings.DEBUG,
    connect_args=_connect_args,
    **_engine_kwargs,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

Base = declarative_base()


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


async def check_database_readiness() -> tuple[bool, dict]:
    """Verify live database connectivity using SELECT 1 without exposing credentials."""
    safe_info = get_sanitized_db_info(settings.DATABASE_URL)
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True, {**safe_info, "connected": True}
    except Exception:
        return False, {**safe_info, "connected": False}
