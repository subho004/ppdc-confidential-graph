"""Persisted privacy-budget ledger (invariant I3).

The authoritative ρ-spent figure lives here so a budget survives restarts. The
accountant computes; this repo stores and debits.
"""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.consortium import PrivacyBudget


class BudgetRepository:
    """Persistence for per-consumer privacy budgets."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create(self, consumer: str) -> PrivacyBudget:
        result = await self._session.execute(
            select(PrivacyBudget).where(PrivacyBudget.consumer == consumer)
        )
        budget = result.scalar_one_or_none()
        if budget is None:
            budget = PrivacyBudget(
                consumer=consumer,
                rho_spent=0.0,
                epsilon_cap=settings.dp_epsilon_cap,
                delta=settings.dp_delta,
            )
            self._session.add(budget)
            await self._session.flush()
        return budget

    async def debit(self, consumer: str, rho_cost: float) -> PrivacyBudget:
        budget = await self.get_or_create(consumer)
        budget.rho_spent += rho_cost
        await self._session.flush()
        return budget

    async def list_all(self) -> list[PrivacyBudget]:
        result = await self._session.execute(select(PrivacyBudget))
        return list(result.scalars().all())

    async def reset_all(self) -> None:
        await self._session.execute(update(PrivacyBudget).values(rho_spent=0.0))
        await self._session.flush()


__all__ = ["BudgetRepository"]
