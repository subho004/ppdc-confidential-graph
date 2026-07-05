"""One-click demo pipeline."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import get_demo_service
from app.schemas.consortium import DatasetGenerateRequest
from app.services.demo_service import DemoService
from utils.response import success_response

router = APIRouter(prefix="/api/v1/demo", tags=["demo"])


@router.post("/run")
async def run_demo(
    payload: DatasetGenerateRequest | None = None,
    service: DemoService = Depends(get_demo_service),
) -> JSONResponse:
    result = await service.run(payload or DatasetGenerateRequest())
    return success_response(data=result.model_dump(), message="Demo complete")


__all__ = ["router"]
