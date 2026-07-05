"""Data access for contribution batches and blinded PSI tokens.

Every data addition is a tracked batch so additions are auditable and
idempotent; blinded tokens dedupe deterministically per (bank, field, token).
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.consortium import BlindedToken, ContributionBatch
from utils.pagination import PageParams


class ContributionRepository:
    """Persistence for batches and their blinded tokens."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_batch(
        self, bank_id: str, source: str, record_count: int
    ) -> ContributionBatch:
        batch = ContributionBatch(
            bank_id=bank_id,
            source=source,
            record_count=record_count,
            status="received",
        )
        self._session.add(batch)
        await self._session.flush()
        return batch

    async def get_batch(self, batch_id: str) -> ContributionBatch | None:
        return await self._session.get(ContributionBatch, batch_id)

    async def set_batch_status(self, batch: ContributionBatch, status: str) -> None:
        batch.status = status
        await self._session.flush()

    async def list_batches(
        self, bank_id: str, params: PageParams
    ) -> tuple[list[ContributionBatch], int]:
        base = select(ContributionBatch).where(ContributionBatch.bank_id == bank_id)
        total = (
            await self._session.scalar(
                select(func.count()).select_from(base.subquery())
            )
            or 0
        )
        result = await self._session.execute(
            base.order_by(ContributionBatch.created_at.desc())
            .offset(params.offset)
            .limit(params.limit)
        )
        return list(result.scalars().all()), total

    async def add_blinded_tokens(
        self, rows: list[dict[str, str | None]]
    ) -> int:
        """Bulk-insert blinded tokens, ignoring deterministic duplicates."""

        if not rows:
            return 0
        stmt = sqlite_insert(BlindedToken).values(rows)
        stmt = stmt.on_conflict_do_nothing(
            index_elements=["bank_id", "field", "token", "local_ref_token"]
        )
        await self._session.execute(stmt)
        return len(rows)

    async def all_tokens(self) -> list[BlindedToken]:
        result = await self._session.execute(select(BlindedToken))
        return list(result.scalars().all())

    async def tokens_for_batches(self, batch_ids: list[str]) -> list[BlindedToken]:
        if not batch_ids:
            return []
        result = await self._session.execute(
            select(BlindedToken).where(BlindedToken.batch_id.in_(batch_ids))
        )
        return list(result.scalars().all())


__all__ = ["ContributionRepository"]
