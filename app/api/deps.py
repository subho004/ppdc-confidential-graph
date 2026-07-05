"""Dependency-injection providers (plan §3.3).

Engines and the graph/key-holder are process **singletons** (constructed once,
injected everywhere); repositories and services are per-request and bound to the
request's :class:`AsyncSession`. Swapping a future engine adapter (§13) means
changing only the singleton factory here — no service touches a concrete class.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import lru_cache

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import get_session
from app.engines.dp.accountant import PrivacyAccountant
from app.engines.dp.base import DPMechanism
from app.engines.dp.opendp_mech import build_dp_mechanism
from app.engines.he.base import HEBackend
from app.engines.he.keyholder import KeyHolder
from app.repositories.audit_repo import AuditRepository
from app.repositories.bank_repo import BankRepository
from app.repositories.budget_repo import BudgetRepository
from app.repositories.contribution_repo import ContributionRepository
from app.repositories.edge_repo import EdgeRepository
from app.repositories.graph_repo import GraphRepository
from app.repositories.identity_repo import IdentityRepository
from app.repositories.job_repo import JobRepository
from app.services.admin_service import AdminService
from app.services.analytics_service import AnalyticsService
from app.services.bank_service import BankService
from app.services.dataset_service import DatasetService
from app.services.demo_service import DemoService
from app.services.fraud_service import FraudService
from app.services.graph_service import GraphService
from app.services.ingest_service import IngestService
from app.services.query_service import QueryService
from app.services.resolution_service import ResolutionService


# --- Process singletons --------------------------------------------------
@lru_cache(maxsize=1)
def get_graph_repo() -> GraphRepository:
    return GraphRepository()


@lru_cache(maxsize=1)
def get_keyholder() -> KeyHolder:
    return KeyHolder()


@lru_cache(maxsize=1)
def get_accountant() -> PrivacyAccountant:
    return PrivacyAccountant()


@lru_cache(maxsize=1)
def get_dp_mechanism() -> DPMechanism:
    return build_dp_mechanism(settings.dp_backend)


def get_he_backend() -> HEBackend:
    return get_keyholder().backend


# --- Session passthrough -------------------------------------------------
async def session_dep() -> AsyncIterator[AsyncSession]:
    async for session in get_session():
        yield session


# --- Repositories (per-request) -----------------------------------------
def get_bank_repo(session: AsyncSession = Depends(session_dep)) -> BankRepository:
    return BankRepository(session)


def get_contribution_repo(
    session: AsyncSession = Depends(session_dep),
) -> ContributionRepository:
    return ContributionRepository(session)


def get_identity_repo(
    session: AsyncSession = Depends(session_dep),
) -> IdentityRepository:
    return IdentityRepository(session)


def get_edge_repo(session: AsyncSession = Depends(session_dep)) -> EdgeRepository:
    return EdgeRepository(session)


def get_budget_repo(session: AsyncSession = Depends(session_dep)) -> BudgetRepository:
    return BudgetRepository(session)


def get_audit_repo(session: AsyncSession = Depends(session_dep)) -> AuditRepository:
    return AuditRepository(session)


def get_job_repo(session: AsyncSession = Depends(session_dep)) -> JobRepository:
    return JobRepository(session)


# --- Services (per-request, engines injected) ---------------------------
def get_bank_service(
    bank_repo: BankRepository = Depends(get_bank_repo),
) -> BankService:
    return BankService(bank_repo)


def get_ingest_service(
    bank_repo: BankRepository = Depends(get_bank_repo),
    contribution_repo: ContributionRepository = Depends(get_contribution_repo),
    identity_repo: IdentityRepository = Depends(get_identity_repo),
    edge_repo: EdgeRepository = Depends(get_edge_repo),
    graph_repo: GraphRepository = Depends(get_graph_repo),
    he_backend: HEBackend = Depends(get_he_backend),
) -> IngestService:
    return IngestService(
        bank_repo, contribution_repo, identity_repo, edge_repo, graph_repo, he_backend
    )


def get_contribution_service(
    contribution_repo: ContributionRepository = Depends(get_contribution_repo),
) -> ContributionRepository:
    return contribution_repo


def get_resolution_service(
    contribution_repo: ContributionRepository = Depends(get_contribution_repo),
    identity_repo: IdentityRepository = Depends(get_identity_repo),
    edge_repo: EdgeRepository = Depends(get_edge_repo),
    graph_repo: GraphRepository = Depends(get_graph_repo),
) -> ResolutionService:
    return ResolutionService(contribution_repo, identity_repo, edge_repo, graph_repo)


def get_graph_service(
    graph_repo: GraphRepository = Depends(get_graph_repo),
    edge_repo: EdgeRepository = Depends(get_edge_repo),
    identity_repo: IdentityRepository = Depends(get_identity_repo),
    he_backend: HEBackend = Depends(get_he_backend),
) -> GraphService:
    return GraphService(graph_repo, edge_repo, identity_repo, he_backend)


def get_fraud_service(
    job_repo: JobRepository = Depends(get_job_repo),
    identity_repo: IdentityRepository = Depends(get_identity_repo),
    graph_repo: GraphRepository = Depends(get_graph_repo),
    he_backend: HEBackend = Depends(get_he_backend),
) -> FraudService:
    return FraudService(job_repo, identity_repo, graph_repo, he_backend)


def get_query_service(
    identity_repo: IdentityRepository = Depends(get_identity_repo),
    audit_repo: AuditRepository = Depends(get_audit_repo),
    he_backend: HEBackend = Depends(get_he_backend),
) -> QueryService:
    return QueryService(identity_repo, audit_repo, he_backend)


def get_analytics_service(
    identity_repo: IdentityRepository = Depends(get_identity_repo),
    job_repo: JobRepository = Depends(get_job_repo),
    bank_repo: BankRepository = Depends(get_bank_repo),
    budget_repo: BudgetRepository = Depends(get_budget_repo),
    audit_repo: AuditRepository = Depends(get_audit_repo),
    dp_mechanism: DPMechanism = Depends(get_dp_mechanism),
    accountant: PrivacyAccountant = Depends(get_accountant),
) -> AnalyticsService:
    return AnalyticsService(
        identity_repo,
        job_repo,
        bank_repo,
        budget_repo,
        audit_repo,
        dp_mechanism,
        accountant,
    )


def get_dataset_service(
    bank_service: BankService = Depends(get_bank_service),
    ingest_service: IngestService = Depends(get_ingest_service),
    resolution_service: ResolutionService = Depends(get_resolution_service),
) -> DatasetService:
    return DatasetService(bank_service, ingest_service, resolution_service)


def get_admin_service(
    graph_repo: GraphRepository = Depends(get_graph_repo),
    keyholder: KeyHolder = Depends(get_keyholder),
) -> AdminService:
    return AdminService(graph_repo, keyholder)


def get_demo_service(
    dataset_service: DatasetService = Depends(get_dataset_service),
    fraud_service: FraudService = Depends(get_fraud_service),
    analytics_service: AnalyticsService = Depends(get_analytics_service),
    bank_repo: BankRepository = Depends(get_bank_repo),
    identity_repo: IdentityRepository = Depends(get_identity_repo),
) -> DemoService:
    return DemoService(
        dataset_service, fraud_service, analytics_service, bank_repo, identity_repo
    )


__all__ = [
    "get_graph_repo",
    "get_keyholder",
    "get_he_backend",
    "get_dp_mechanism",
    "get_accountant",
    "get_bank_service",
    "get_ingest_service",
    "get_contribution_service",
    "get_resolution_service",
    "get_graph_service",
    "get_fraud_service",
    "get_query_service",
    "get_analytics_service",
    "get_dataset_service",
    "get_admin_service",
    "get_demo_service",
]
