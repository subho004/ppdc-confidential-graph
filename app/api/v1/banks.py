"""Bank registration, listing, removal, and contribution ingest."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import (
    get_bank_service,
    get_contribution_repo,
    get_ingest_service,
)
from app.repositories.contribution_repo import ContributionRepository
from app.schemas.consortium import (
    BankCreate,
    ContributionCreate,
    SimulatedContributionCreate,
)
from app.services.bank_service import BankService
from app.services.ingest_service import IngestService
from utils.pagination import clamp_page_params
from utils.response import success_response

router = APIRouter(prefix="/api/v1/banks", tags=["banks"])


@router.post("/register")
async def register_bank(
    payload: BankCreate,
    service: BankService = Depends(get_bank_service),
) -> JSONResponse:
    bank = await service.register(payload)
    return success_response(data=bank.model_dump(), message="Bank registered", status_code=201)


@router.get("/list")
async def list_banks(
    page: int = 1,
    page_size: int = 20,
    service: BankService = Depends(get_bank_service),
) -> JSONResponse:
    result = await service.list_banks(clamp_page_params(page, page_size))
    return success_response(data=result.model_dump(), message="Banks listed")


@router.delete("/{bank_id}/remove")
async def remove_bank(
    bank_id: str,
    service: BankService = Depends(get_bank_service),
) -> JSONResponse:
    await service.remove(bank_id)
    return success_response(message="Bank removed")


@router.post("/{bank_id}/contributions")
async def submit_contribution(
    bank_id: str,
    payload: ContributionCreate,
    service: IngestService = Depends(get_ingest_service),
) -> JSONResponse:
    result = await service.ingest(bank_id, payload)
    return success_response(
        data=result.model_dump(), message="Contribution ingested", status_code=201
    )


@router.post("/{bank_id}/simulate-contribution")
async def simulate_contribution(
    bank_id: str,
    payload: SimulatedContributionCreate,
    service: IngestService = Depends(get_ingest_service),
) -> JSONResponse:
    """Submit raw records as a bank; tokenized locally then ingested (demo)."""

    result = await service.ingest_simulated(bank_id, payload)
    return success_response(
        data=result.model_dump(), message="Simulated contribution ingested", status_code=201
    )


@router.get("/{bank_id}/contributions")
async def list_contributions(
    bank_id: str,
    page: int = 1,
    page_size: int = 20,
    repo: ContributionRepository = Depends(get_contribution_repo),
) -> JSONResponse:
    params = clamp_page_params(page, page_size)
    batches, total = await repo.list_batches(bank_id, params)
    from app.schemas.consortium import BatchStatusResponse
    from utils.pagination import build_page

    page_obj = build_page(
        [BatchStatusResponse.model_validate(b).model_dump() for b in batches],
        total,
        params,
    )
    return success_response(data=page_obj.model_dump(), message="Batches listed")


__all__ = ["router"]
