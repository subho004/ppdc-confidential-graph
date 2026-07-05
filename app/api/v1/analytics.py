"""Differentially-private analytics and budget status."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import get_analytics_service
from app.services.analytics_service import AnalyticsService
from utils.response import success_response

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


@router.get("/summary")
async def analytics_summary(
    consumer: str = "analyst",
    service: AnalyticsService = Depends(get_analytics_service),
) -> JSONResponse:
    result = await service.summary(consumer)
    return success_response(data=result.model_dump(), message="DP summary")


@router.get("/regions")
async def analytics_regions(
    consumer: str = "analyst",
    service: AnalyticsService = Depends(get_analytics_service),
) -> JSONResponse:
    result = await service.regions(consumer)
    return success_response(data=result.model_dump(), message="DP regional stats")


@router.get("/budget/status")
async def budget_status(
    consumer: str = "analyst",
    service: AnalyticsService = Depends(get_analytics_service),
) -> JSONResponse:
    result = await service.budget_status(consumer)
    return success_response(data=result.model_dump(), message="Budget status")


__all__ = ["router"]
