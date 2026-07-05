"""Async SQLAlchemy engine, session factory, and declarative base.

SQLite-only per the implementation plan (§4). The store is **file-backed**
by default (``data/consortium.db``) so accumulated data survives restarts,
with an in-memory mode (``sqlite+aiosqlite:///:memory:`` + ``StaticPool``)
selectable through ``settings.database_url`` for tests and ephemeral demos.

WAL journaling, enforced foreign keys, and a busy timeout are applied to
every connection so concurrent reads are safe and FK cascades work.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy import event
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class Base(DeclarativeBase):
    """Declarative base shared by every ORM model."""


def _normalize_url(url: str) -> str:
    """Resolve a relative file-backed SQLite URL against the repo root.

    Leaves ``:memory:`` and absolute paths untouched so tests and explicit
    overrides behave predictably regardless of the process working directory.
    """

    prefix = "sqlite+aiosqlite:///"
    if not url.startswith(prefix) or ":memory:" in url:
        return url
    raw_path = url[len(prefix) :]
    if raw_path.startswith("/"):  # already absolute
        return url
    abs_path = settings.path(raw_path)
    abs_path.parent.mkdir(parents=True, exist_ok=True)
    return f"{prefix}{abs_path}"


def _is_memory(url: str) -> bool:
    return ":memory:" in url


def _build_engine() -> AsyncEngine:
    url = _normalize_url(settings.database_url)
    kwargs: dict[str, Any] = {"echo": settings.sql_echo, "future": True}
    if _is_memory(url):
        # A single shared connection so every session sees the same in-memory DB.
        kwargs["poolclass"] = StaticPool
        kwargs["connect_args"] = {"check_same_thread": False}
    engine = create_async_engine(url, **kwargs)
    _register_pragmas(engine, memory=_is_memory(url))
    logger.info("Database engine created (url=%s)", url)
    return engine


def _register_pragmas(engine: AsyncEngine, *, memory: bool) -> None:
    """Apply SQLite PRAGMAs on every new DBAPI connection."""

    @event.listens_for(engine.sync_engine, "connect")
    def _set_pragmas(dbapi_conn: Any, _record: Any) -> None:  # noqa: ANN401
        cursor = dbapi_conn.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            if not memory:
                # WAL is meaningless for in-memory DBs and errors on some builds.
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA synchronous=NORMAL")
        finally:
            cursor.close()


engine: AsyncEngine = _build_engine()

session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency yielding a session with commit/rollback handling."""

    async with session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def create_all() -> None:
    """Create every table declared on ``Base`` if absent (idempotent)."""

    # Import models so they are registered on Base.metadata before create_all.
    import app.models.consortium  # noqa: F401  (side-effect: registration)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Schema ensured via create_all")


async def drop_all() -> None:
    """Drop every table (used by the prune/reset admin path)."""

    import app.models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    logger.info("All tables dropped")


__all__ = [
    "Base",
    "engine",
    "session_factory",
    "get_session",
    "create_all",
    "drop_all",
]
