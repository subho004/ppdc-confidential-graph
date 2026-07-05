"""Shared pytest fixtures.

Forces an in-memory SQLite DB, the fast null HE backend, and a temp datasets
directory **before** the app is imported, so the whole suite is hermetic and
leaves no files behind (guide §Testing).
"""

from __future__ import annotations

import os
import tempfile

# Must be set before importing the app (settings are read at import time).
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("HE_BACKEND", "null")
os.environ.setdefault("DP_BACKEND", "opendp")
_TMP_DATASETS = tempfile.mkdtemp(prefix="consortium-test-datasets-")
os.environ.setdefault("DATASETS_DIR", _TMP_DATASETS)

from collections.abc import AsyncIterator  # noqa: E402

import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.db.database import create_all, drop_all  # noqa: E402
from main import app  # noqa: E402


@pytest_asyncio.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """An ASGI client with a freshly-created schema and clean singletons."""

    from app.api.deps import get_graph_repo, get_keyholder

    await drop_all()
    await create_all()
    get_graph_repo().clear()
    get_keyholder().load_or_create()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
