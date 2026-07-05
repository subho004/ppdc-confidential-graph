"""Application startup/shutdown orchestration.

On startup we (1) create runtime data directories, (2) ensure the SQLite
schema exists, (3) load persisted HE key material, and (4) rehydrate the
in-memory graph from the relational source of truth. Steps 3–4 are wired
to the engine/repository singletons once those layers are constructed.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import settings
from app.core.logging import get_logger
from app.db.database import create_all, session_factory

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info("Consortium starting up")
    settings.ensure_dirs()
    await create_all()
    await _load_keys()
    await _rehydrate_graph()
    logger.info("Consortium startup complete")
    yield
    logger.info("Consortium shutting down")


async def _load_keys() -> None:
    """Load persisted HE keys so stored ciphertexts stay decryptable."""

    from app.api.deps import get_keyholder

    keyholder = get_keyholder()
    keyholder.load_or_create()
    logger.info("HE key material ready (backend=%s)", keyholder.backend_name)


async def _rehydrate_graph() -> None:
    """Rebuild the in-memory NetworkX graph from SQLite on boot."""

    from app.api.deps import get_graph_repo
    from app.repositories.edge_repo import EdgeRepository
    from app.repositories.identity_repo import IdentityRepository

    graph_repo = get_graph_repo()
    async with session_factory() as session:
        identities = await IdentityRepository(session).list_all()
        edges = await EdgeRepository(session).list_all()
    graph_repo.rehydrate(identities, edges)
    logger.info(
        "Graph rehydrated: %d nodes, %d edges",
        graph_repo.graph.number_of_nodes(),
        graph_repo.graph.number_of_edges(),
    )


__all__ = ["lifespan"]
