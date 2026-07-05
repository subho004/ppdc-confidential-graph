"""Administrative lifecycle: prune, snapshot, restore."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends
from fastapi.responses import JSONResponse

from app.api.deps import get_admin_service
from app.schemas.consortium import PruneRequest
from app.services.admin_service import AdminService
from utils.response import success_response

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.post("/prune")
async def prune(
    payload: PruneRequest | None = None,
    service: AdminService = Depends(get_admin_service),
) -> JSONResponse:
    result = await service.prune(payload or PruneRequest())
    return success_response(data=result.model_dump(), message="Pruned")


@router.post("/snapshot")
async def snapshot(
    service: AdminService = Depends(get_admin_service),
) -> JSONResponse:
    result = service.snapshot()
    return success_response(data=result.model_dump(), message="Snapshot")


@router.post("/restore")
async def restore(
    snapshot_name: str = Body(..., embed=True),
    service: AdminService = Depends(get_admin_service),
) -> JSONResponse:
    result = await service.restore(snapshot_name)
    return success_response(data=result.model_dump(), message="Restore")


__all__ = ["router"]
