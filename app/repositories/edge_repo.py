"""Data access for edge records (the graph's relational source of truth)."""

from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.consortium import EdgeRecord
from utils.pagination import PageParams


class EdgeRepository:
    """Persistence for :class:`EdgeRecord` rows."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        src_id: str,
        dst_id: str,
        edge_type: str,
        relationship_strength: float,
        *,
        weight_ct: bytes | None = None,
        batch_id: str | None = None,
    ) -> EdgeRecord:
        edge = EdgeRecord(
            src_id=src_id,
            dst_id=dst_id,
            edge_type=edge_type,
            relationship_strength=relationship_strength,
            weight_ct=weight_ct,
            batch_id=batch_id,
        )
        self._session.add(edge)
        await self._session.flush()
        return edge

    async def get(self, edge_id: str) -> EdgeRecord | None:
        return await self._session.get(EdgeRecord, edge_id)

    async def delete(self, edge: EdgeRecord) -> None:
        await self._session.delete(edge)
        await self._session.flush()

    async def list_all(self) -> list[EdgeRecord]:
        result = await self._session.execute(select(EdgeRecord))
        return list(result.scalars().all())

    async def list_page(self, params: PageParams) -> tuple[list[EdgeRecord], int]:
        total = (
            await self._session.scalar(select(func.count()).select_from(EdgeRecord))
            or 0
        )
        result = await self._session.execute(
            select(EdgeRecord)
            .order_by(EdgeRecord.created_at.desc())
            .offset(params.offset)
            .limit(params.limit)
        )
        return list(result.scalars().all()), total

    async def reassign_endpoint(self, old_id: str, canonical_id: str) -> None:
        await self._session.execute(
            update(EdgeRecord)
            .where(EdgeRecord.src_id == old_id)
            .values(src_id=canonical_id)
        )
        await self._session.execute(
            update(EdgeRecord)
            .where(EdgeRecord.dst_id == old_id)
            .values(dst_id=canonical_id)
        )

    async def counts_by_type(self) -> dict[str, int]:
        result = await self._session.execute(
            select(EdgeRecord.edge_type, func.count()).group_by(EdgeRecord.edge_type)
        )
        return {row[0]: int(row[1]) for row in result.all()}

    async def count(self) -> int:
        return (
            await self._session.scalar(select(func.count()).select_from(EdgeRecord))
            or 0
        )


__all__ = ["EdgeRepository"]
