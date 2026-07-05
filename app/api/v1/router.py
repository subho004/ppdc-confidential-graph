"""Aggregate API router.

Collects all v1 feature routers into a single router that the app
factory mounts in `main.py`.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.admin import router as admin_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.banks import router as banks_router
from app.api.v1.contributions import router as contributions_router
from app.api.v1.datasets import router as datasets_router
from app.api.v1.demo import router as demo_router
from app.api.v1.entities import router as entities_router
from app.api.v1.fraud import router as fraud_router
from app.api.v1.graph import router as graph_router
from app.api.v1.health import router as health_router
from app.api.v1.queries import router as queries_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(banks_router)
api_router.include_router(contributions_router)
api_router.include_router(entities_router)
api_router.include_router(graph_router)
api_router.include_router(fraud_router)
api_router.include_router(queries_router)
api_router.include_router(analytics_router)
api_router.include_router(datasets_router)
api_router.include_router(admin_router)
api_router.include_router(demo_router)
