"""Differentially-private analytics with budget accounting (plan §6.5, §9).

Shared analytics always pass through DP. Each released query is checked against
the consumer's zCDP budget *before* release; if it would exceed the cap the
query is refused (invariant I3 → 429). Allowed queries debit the persisted
ledger and return Laplace-noised aggregates. The true counts are computed
internally (authorized) and never leave un-noised.
"""

from __future__ import annotations

from app.core.exceptions import PrivacyBudgetExhaustedError
from app.core.logging import get_logger
from app.engines.dp.accountant import PrivacyAccountant
from app.engines.dp.base import DPMechanism
from app.repositories.audit_repo import AuditRepository
from app.repositories.bank_repo import BankRepository
from app.repositories.budget_repo import BudgetRepository
from app.repositories.identity_repo import IdentityRepository
from app.repositories.job_repo import JobRepository
from app.schemas.consortium import (
    AnalyticsSummaryResponse,
    BudgetStatusResponse,
    RegionStat,
    RegionStatsResponse,
)
from app.core.config import settings

logger = get_logger(__name__)


class AnalyticsService:
    """DP-protected consortium analytics."""

    def __init__(
        self,
        identity_repo: IdentityRepository,
        job_repo: JobRepository,
        bank_repo: BankRepository,
        budget_repo: BudgetRepository,
        audit_repo: AuditRepository,
        dp_mechanism: DPMechanism,
        accountant: PrivacyAccountant,
    ) -> None:
        self._identities = identity_repo
        self._jobs = job_repo
        self._banks = bank_repo
        self._budget = budget_repo
        self._audit = audit_repo
        self._dp = dp_mechanism
        self._accountant = accountant

    async def _spend(self, consumer: str, epsilon: float) -> float:
        """Check + debit the budget; raise if it would be exceeded."""

        budget = await self._budget.get_or_create(consumer)
        decision = self._accountant.evaluate(
            rho_spent=budget.rho_spent,
            epsilon_query=epsilon,
            epsilon_cap=budget.epsilon_cap,
            delta=budget.delta,
        )
        if not decision.allowed:
            logger.warning("Budget exhausted for consumer=%s", consumer)
            raise PrivacyBudgetExhaustedError(consumer)
        await self._budget.debit(consumer, decision.rho_cost)
        await self._audit.record("dp-query", consumer=consumer)
        return decision.remaining_epsilon

    async def summary(self, consumer: str) -> AnalyticsSummaryResponse:
        epsilon = settings.dp_default_epsilon
        remaining = await self._spend(consumer, epsilon)

        total = await self._identities.count()
        flagged = len(await self._jobs.all_reports())
        return AnalyticsSummaryResponse(
            consumer=consumer,
            total_entities_noisy=round(
                self._dp.laplace(float(total), sensitivity=1.0, epsilon=epsilon), 2
            ),
            flagged_entities_noisy=round(
                self._dp.laplace(float(flagged), sensitivity=1.0, epsilon=epsilon), 2
            ),
            epsilon_spent_query=epsilon,
            epsilon_remaining=round(remaining, 4),
            mechanism=self._dp.name,
        )

    async def regions(self, consumer: str) -> RegionStatsResponse:
        epsilon = settings.dp_default_epsilon
        remaining = await self._spend(consumer, epsilon)

        reports = await self._jobs.all_reports()
        flagged_ids = {r.anonymous_id for r in reports}
        links = await self._identities.all_links()
        banks = {b.id: b.code for b in await self._banks.list_active()}

        per_bank: dict[str, set[str]] = {}
        for link in links:
            if link.anonymous_id in flagged_ids:
                per_bank.setdefault(link.bank_id, set()).add(link.anonymous_id)

        region_stats = [
            RegionStat(
                region=banks.get(bank_id, bank_id),
                flagged_count_noisy=round(
                    self._dp.laplace(float(len(ids)), sensitivity=1.0, epsilon=epsilon),
                    2,
                ),
            )
            for bank_id, ids in sorted(per_bank.items())
        ]
        return RegionStatsResponse(
            consumer=consumer,
            regions=region_stats,
            epsilon_remaining=round(remaining, 4),
        )

    async def budget_status(self, consumer: str) -> BudgetStatusResponse:
        budget = await self._budget.get_or_create(consumer)
        epsilon_spent = self._accountant.epsilon_for_rho(
            budget.rho_spent, budget.delta
        )
        return BudgetStatusResponse(
            consumer=consumer,
            rho_spent=round(budget.rho_spent, 6),
            epsilon_spent=round(epsilon_spent, 4),
            epsilon_cap=budget.epsilon_cap,
            epsilon_remaining=round(max(0.0, budget.epsilon_cap - epsilon_spent), 4),
            delta=budget.delta,
        )


__all__ = ["AnalyticsService"]
