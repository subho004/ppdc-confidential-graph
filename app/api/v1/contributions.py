"""Contribution batch status lookups."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import get_contribution_repo
from app.core.exceptions import NotFoundError
from app.repositories.contribution_repo import ContributionRepository
from app.schemas.consortium import BatchStatusResponse
from utils.response import success_response

router = APIRouter(prefix="/api/v1/contributions", tags=["contributions"])


@router.get("/{batch_id}/status")
async def batch_status(
    batch_id: str,
    repo: ContributionRepository = Depends(get_contribution_repo),
) -> JSONResponse:
    batch = await repo.get_batch(batch_id)
    if batch is None:
        raise NotFoundError(f"Batch '{batch_id}' not found")
    return success_response(
        data=BatchStatusResponse.model_validate(batch).model_dump(),
        message="Batch status",
    )


__all__ = ["router"]
