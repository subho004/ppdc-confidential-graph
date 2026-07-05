"""Programmatic seeding: load datasets through the real ingest pipeline.

Reusable by both the API (via :class:`DatasetService`) and the CLI scripts. It
builds the same service graph the API wires through DI, so seeding exercises the
production code path — no privileged backdoor (plan §10.2).
"""

from __future__ import annotations

from app.api.deps import get_he_backend, get_graph_repo, get_keyholder
from app.core.config import settings
from app.core.logging import get_logger
from app.db.database import create_all, session_factory
from app.repositories.bank_repo import BankRepository
from app.repositories.contribution_repo import ContributionRepository
from app.repositories.edge_repo import EdgeRepository
from app.repositories.identity_repo import IdentityRepository
from app.schemas.consortium import DatasetSeedResponse
from app.services.bank_service import BankService
from app.services.dataset_service import DatasetService
from app.services.ingest_service import IngestService
from app.services.resolution_service import ResolutionService

logger = get_logger(__name__)


async def run_seed() -> DatasetSeedResponse:
    """Load ``demo/datasets/`` into a fresh-or-existing store and resolve."""

    settings.ensure_dirs()
    await create_all()
    get_keyholder().load_or_create()
    graph_repo = get_graph_repo()
    he_backend = get_he_backend()

    async with session_factory() as session:
        bank_repo = BankRepository(session)
        contribution_repo = ContributionRepository(session)
        identity_repo = IdentityRepository(session)
        edge_repo = EdgeRepository(session)

        dataset_service = DatasetService(
            BankService(bank_repo),
            IngestService(
                bank_repo,
                contribution_repo,
                identity_repo,
                edge_repo,
                graph_repo,
                he_backend,
            ),
            ResolutionService(contribution_repo, identity_repo, edge_repo, graph_repo),
        )
        result = await dataset_service.seed()
        await session.commit()
    logger.info("Seed finished: %s", result.model_dump())
    return result


__all__ = ["run_seed"]
