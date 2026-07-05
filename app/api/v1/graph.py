"""Graph reads, edge operations, and rebuild."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.api.deps import get_graph_service
from app.schemas.consortium import EdgeAddRequest
from app.services.graph_service import GraphService
from utils.response import success_response

router = APIRouter(prefix="/api/v1/graph", tags=["graph"])


@router.get("/nodes/{node_id}/neighborhood")
async def node_neighborhood(
    node_id: str,
    hops: int = 1,
    service: GraphService = Depends(get_graph_service),
) -> JSONResponse:
    hops = max(1, min(hops, 4))
    result = service.neighborhood(node_id, hops)
    return success_response(data=result.model_dump(), message="Neighborhood")


@router.get("/stats")
async def graph_stats(
    service: GraphService = Depends(get_graph_service),
) -> JSONResponse:
    return success_response(data=service.stats().model_dump(), message="Graph stats")


@router.post("/edges/add")
async def add_edge(
    payload: EdgeAddRequest,
    service: GraphService = Depends(get_graph_service),
) -> JSONResponse:
    edge = await service.add_edge(payload)
    return success_response(data=edge.model_dump(), message="Edge added", status_code=201)


@router.delete("/edges/{edge_id}/remove")
async def remove_edge(
    edge_id: str,
    service: GraphService = Depends(get_graph_service),
) -> JSONResponse:
    await service.remove_edge(edge_id)
    return success_response(message="Edge removed")


@router.post("/rebuild")
async def rebuild_graph(
    service: GraphService = Depends(get_graph_service),
) -> JSONResponse:
    stats = await service.rebuild()
    return success_response(data=stats.model_dump(), message="Graph rebuilt")


__all__ = ["router"]
