"""Data access for participating banks."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.consortium import Bank
from utils.pagination import PageParams


class BankRepository:
    """All persistence for :class:`Bank` rows."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, name: str, code: str) -> Bank:
        bank = Bank(name=name, code=code)
        self._session.add(bank)
        await self._session.flush()
        return bank

    async def get(self, bank_id: str) -> Bank | None:
        return await self._session.get(Bank, bank_id)

    async def get_by_code(self, code: str) -> Bank | None:
        result = await self._session.execute(select(Bank).where(Bank.code == code))
        return result.scalar_one_or_none()

    async def list_page(self, params: PageParams) -> tuple[list[Bank], int]:
        total = await self._session.scalar(select(func.count()).select_from(Bank)) or 0
        result = await self._session.execute(
            select(Bank)
            .order_by(Bank.created_at.desc())
            .offset(params.offset)
            .limit(params.limit)
        )
        return list(result.scalars().all()), total

    async def list_active(self) -> list[Bank]:
        result = await self._session.execute(select(Bank).where(Bank.is_active.is_(True)))
        return list(result.scalars().all())

    async def delete(self, bank: Bank) -> None:
        # FK cascades remove batches, links, tokens, and derived edges.
        await self._session.delete(bank)
        await self._session.flush()


__all__ = ["BankRepository"]
