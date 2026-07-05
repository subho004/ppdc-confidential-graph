"""Cross-bank entity resolution and anonymous-entity reads."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import get_resolution_service
from app.schemas.consortium import (
    EntityMergeRequest,
    EntityResolveRequest,
    EntitySplitRequest,
)
from app.services.resolution_service import ResolutionService
from utils.pagination import clamp_page_params
from utils.response import success_response

router = APIRouter(prefix="/api/v1/entities", tags=["entities"])


@router.post("/resolve")
async def resolve_entities(
    payload: EntityResolveRequest | None = None,
    service: ResolutionService = Depends(get_resolution_service),
) -> JSONResponse:
    result = await service.resolve(payload or EntityResolveRequest())
    return success_response(data=result.model_dump(), message="Resolution complete")


@router.get("/list")
async def list_entities(
    page: int = 1,
    page_size: int = 20,
    service: ResolutionService = Depends(get_resolution_service),
) -> JSONResponse:
    result = await service.list_entities(clamp_page_params(page, page_size))
    return success_response(data=result.model_dump(), message="Entities listed")


@router.get("/{anonymous_id}/profile")
async def entity_profile(
    anonymous_id: str,
    service: ResolutionService = Depends(get_resolution_service),
) -> JSONResponse:
    profile = await service.profile(anonymous_id)
    return success_response(data=profile, message="Entity profile")


@router.post("/{anonymous_id}/merge")
async def merge_entity(
    anonymous_id: str,
    payload: EntityMergeRequest,
    service: ResolutionService = Depends(get_resolution_service),
) -> JSONResponse:
    result = await service.merge(anonymous_id, payload)
    return success_response(data=result.model_dump(), message="Entities merged")


@router.post("/{anonymous_id}/split")
async def split_entity(
    anonymous_id: str,
    payload: EntitySplitRequest,
    service: ResolutionService = Depends(get_resolution_service),
) -> JSONResponse:
    result = await service.split(anonymous_id, payload)
    return success_response(data=result.model_dump(), message="Entity split")


__all__ = ["router"]
