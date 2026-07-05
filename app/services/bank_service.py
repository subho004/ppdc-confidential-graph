"""Bank registration and lifecycle."""

from __future__ import annotations

from app.core.exceptions import BankAlreadyExistsError, BankNotFoundError
from app.core.logging import get_logger
from app.repositories.bank_repo import BankRepository
from app.schemas.consortium import BankCreate, BankResponse
from utils.pagination import Page, PageParams, build_page

logger = get_logger(__name__)


class BankService:
    """Use-cases for participating banks."""

    def __init__(self, bank_repo: BankRepository) -> None:
        self._banks = bank_repo

    async def register(self, payload: BankCreate) -> BankResponse:
        existing = await self._banks.get_by_code(payload.code)
        if existing is not None:
            raise BankAlreadyExistsError(payload.code)
        bank = await self._banks.create(payload.name, payload.code)
        logger.info("Registered bank code=%s", payload.code)
        return BankResponse.model_validate(bank)

    async def list_banks(self, params: PageParams) -> Page[BankResponse]:
        banks, total = await self._banks.list_page(params)
        return build_page(
            [BankResponse.model_validate(b) for b in banks], total, params
        )

    async def remove(self, bank_id: str) -> None:
        bank = await self._banks.get(bank_id)
        if bank is None:
            raise BankNotFoundError(bank_id)
        await self._banks.delete(bank)
        logger.info("Removed bank id=%s (cascaded data)", bank_id)


__all__ = ["BankService"]
