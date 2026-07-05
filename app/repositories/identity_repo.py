"""Data access for anonymous identities and their bank links."""

from __future__ import annotations

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.consortium import AnonymousIdentity, IdentityBankLink
from utils.pagination import PageParams


class IdentityRepository:
    """Persistence for :class:`AnonymousIdentity` and its links."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, component_size: int = 1) -> AnonymousIdentity:
        identity = AnonymousIdentity(component_size=component_size)
        self._session.add(identity)
        await self._session.flush()
        return identity

    async def get(self, anonymous_id: str) -> AnonymousIdentity | None:
        return await self._session.get(AnonymousIdentity, anonymous_id)

    async def get_with_links(self, anonymous_id: str) -> AnonymousIdentity | None:
        result = await self._session.execute(
            select(AnonymousIdentity)
            .where(AnonymousIdentity.id == anonymous_id)
            .options(selectinload(AnonymousIdentity.links))
        )
        return result.scalar_one_or_none()

    async def add_link(
        self,
        anonymous_id: str,
        bank_id: str,
        local_ref_token: str,
        batch_id: str | None,
    ) -> IdentityBankLink:
        link = IdentityBankLink(
            anonymous_id=anonymous_id,
            bank_id=bank_id,
            local_ref_token=local_ref_token,
            batch_id=batch_id,
        )
        self._session.add(link)
        await self._session.flush()
        return link

    async def find_link_by_ref(
        self, bank_id: str, local_ref_token: str
    ) -> IdentityBankLink | None:
        result = await self._session.execute(
            select(IdentityBankLink).where(
                IdentityBankLink.bank_id == bank_id,
                IdentityBankLink.local_ref_token == local_ref_token,
            )
        )
        return result.scalar_one_or_none()

    async def list_all(self) -> list[AnonymousIdentity]:
        result = await self._session.execute(select(AnonymousIdentity))
        return list(result.scalars().all())

    async def all_links(self) -> list[IdentityBankLink]:
        result = await self._session.execute(select(IdentityBankLink))
        return list(result.scalars().all())

    async def reassign_links(self, old_id: str, canonical_id: str) -> None:
        await self._session.execute(
            update(IdentityBankLink)
            .where(IdentityBankLink.anonymous_id == old_id)
            .values(anonymous_id=canonical_id)
        )

    async def move_link(
        self, bank_id: str, local_ref_token: str, new_anonymous_id: str
    ) -> bool:
        link = await self.find_link_by_ref(bank_id, local_ref_token)
        if link is None:
            return False
        link.anonymous_id = new_anonymous_id
        await self._session.flush()
        return True

    async def delete_many(self, ids: list[str]) -> None:
        if not ids:
            return
        await self._session.execute(
            delete(AnonymousIdentity).where(AnonymousIdentity.id.in_(ids))
        )
        await self._session.flush()

    async def list_page(self, params: PageParams) -> tuple[list[AnonymousIdentity], int]:
        total = (
            await self._session.scalar(
                select(func.count()).select_from(AnonymousIdentity)
            )
            or 0
        )
        result = await self._session.execute(
            select(AnonymousIdentity)
            .order_by(AnonymousIdentity.created_at.desc())
            .offset(params.offset)
            .limit(params.limit)
        )
        return list(result.scalars().all()), total

    async def set_attributes(
        self,
        anonymous_id: str,
        *,
        risk_ct: bytes | None = None,
        exposure_ct: bytes | None = None,
        component_size: int | None = None,
    ) -> None:
        identity = await self.get(anonymous_id)
        if identity is None:
            return
        if risk_ct is not None:
            identity.risk_ct = risk_ct
        if exposure_ct is not None:
            identity.exposure_ct = exposure_ct
        if component_size is not None:
            identity.component_size = component_size
        await self._session.flush()

    async def count(self) -> int:
        return (
            await self._session.scalar(
                select(func.count()).select_from(AnonymousIdentity)
            )
            or 0
        )


__all__ = ["IdentityRepository"]
