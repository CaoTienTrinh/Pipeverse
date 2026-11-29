from __future__ import annotations

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings


def build_async_engine(database_url: str | None = None, echo: bool | None = None) -> AsyncEngine:
    """Create an AsyncEngine configured for PostgreSQL (asyncpg) or SQLite (aiosqlite in tests)."""
    settings = get_settings()
    target_url = database_url or settings.database_url
    target_echo = settings.database_echo if echo is None else echo

    engine_kwargs: dict[str, object] = {"echo": target_echo, "future": True}
    if not target_url.startswith("sqlite"):
        engine_kwargs["pool_pre_ping"] = True

    return create_async_engine(target_url, **engine_kwargs)


engine: AsyncEngine = build_async_engine()
AsyncSessionLocal: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI / Service dependency yielding an AsyncSession."""
    async with AsyncSessionLocal() as session:
        yield session
