"""Authorized exact risk lookups (decrypts; access-logged)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import get_query_service
from app.schemas.consortium import RiskQueryRequest
from app.services.query_service import QueryService
from utils.response import success_response

router = APIRouter(prefix="/api/v1/queries", tags=["queries"])


@router.post("/risk")
async def risk_lookup(
    payload: RiskQueryRequest,
    service: QueryService = Depends(get_query_service),
) -> JSONResponse:
    result = await service.risk_lookup(payload)
    return success_response(data=result.model_dump(), message="Risk decrypted")


__all__ = ["router"]
