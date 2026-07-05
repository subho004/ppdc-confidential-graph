"""Audit log for decrypt / exact-query / prune actions (no PII)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.consortium import AuditEntry
from utils.pagination import PageParams


class AuditRepository:
    """Persistence for :class:`AuditEntry` rows."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(
        self, action: str, *, consumer: str | None = None, target_ref: str | None = None
    ) -> AuditEntry:
        entry = AuditEntry(action=action, consumer=consumer, target_ref=target_ref)
        self._session.add(entry)
        await self._session.flush()
        return entry

    async def list_page(self, params: PageParams) -> tuple[list[AuditEntry], int]:
        total = (
            await self._session.scalar(select(func.count()).select_from(AuditEntry))
            or 0
        )
        result = await self._session.execute(
            select(AuditEntry)
            .order_by(AuditEntry.created_at.desc())
            .offset(params.offset)
            .limit(params.limit)
        )
        return list(result.scalars().all()), total


__all__ = ["AuditRepository"]
