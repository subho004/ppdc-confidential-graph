"""Fraud reports and risk propagation."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import get_fraud_service
from app.schemas.consortium import FraudReportCreate, PropagationRunRequest
from app.services.fraud_service import FraudService
from utils.pagination import clamp_page_params
from utils.response import success_response

router = APIRouter(prefix="/api/v1/fraud", tags=["fraud"])


@router.post("/reports")
async def create_report(
    payload: FraudReportCreate,
    service: FraudService = Depends(get_fraud_service),
) -> JSONResponse:
    report = await service.report(payload)
    return success_response(
        data=report.model_dump(), message="Report filed", status_code=201
    )


@router.get("/reports/list")
async def list_reports(
    page: int = 1,
    page_size: int = 20,
    service: FraudService = Depends(get_fraud_service),
) -> JSONResponse:
    result = await service.list_reports(clamp_page_params(page, page_size))
    return success_response(data=result.model_dump(), message="Reports listed")


@router.post("/propagation/run")
async def run_propagation(
    payload: PropagationRunRequest | None = None,
    service: FraudService = Depends(get_fraud_service),
) -> JSONResponse:
    result = await service.run_propagation(payload or PropagationRunRequest())
    return success_response(data=result.model_dump(), message="Propagation complete")


@router.get("/propagation/runs")
async def propagation_runs(
    page: int = 1,
    page_size: int = 20,
    service: FraudService = Depends(get_fraud_service),
) -> JSONResponse:
    result = await service.run_history(clamp_page_params(page, page_size))
    return success_response(data=result.model_dump(), message="Run history")


__all__ = ["router"]
