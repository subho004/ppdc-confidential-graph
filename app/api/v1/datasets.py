"""Synthetic dataset generation, listing, and seeding."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import get_dataset_service
from app.schemas.consortium import DatasetGenerateRequest
from app.services.dataset_service import DatasetService
from utils.response import success_response

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])


@router.post("/generate")
async def generate_datasets(
    payload: DatasetGenerateRequest | None = None,
    service: DatasetService = Depends(get_dataset_service),
) -> JSONResponse:
    result = service.generate(payload or DatasetGenerateRequest())
    return success_response(data=result.model_dump(), message="Datasets generated")


@router.get("/list")
async def list_datasets(
    service: DatasetService = Depends(get_dataset_service),
) -> JSONResponse:
    result = service.list_files()
    return success_response(data=result.model_dump(), message="Datasets listed")


@router.post("/seed")
async def seed_datasets(
    service: DatasetService = Depends(get_dataset_service),
) -> JSONResponse:
    result = await service.seed()
    return success_response(data=result.model_dump(), message="Seed complete")


__all__ = ["router"]
