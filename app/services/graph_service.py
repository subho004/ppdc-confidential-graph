"""Graph reads, edge operations, and rebuild (plan §9 graph)."""

from __future__ import annotations

from app.core.exceptions import EdgeNotFoundError, NodeNotFoundError
from app.core.logging import get_logger
from app.engines.graph.base import EDGE_TYPE_ATTR, NODE_TYPE_ATTR, STRENGTH_ATTR
from app.engines.he.base import HEBackend
from app.repositories.edge_repo import EdgeRepository
from app.repositories.graph_repo import GraphRepository
from app.repositories.identity_repo import IdentityRepository
from app.schemas.consortium import (
    EdgeAddRequest,
    EdgeResponse,
    GraphEdge,
    GraphNode,
    GraphStatsResponse,
    NeighborhoodResponse,
)

logger = get_logger(__name__)


class GraphService:
    """Query and mutate the anonymous relationship graph."""

    def __init__(
        self,
        graph_repo: GraphRepository,
        edge_repo: EdgeRepository,
        identity_repo: IdentityRepository,
        he_backend: HEBackend,
    ) -> None:
        self._graph = graph_repo
        self._edges = edge_repo
        self._identities = identity_repo
        self._he = he_backend

    def stats(self) -> GraphStatsResponse:
        s = self._graph.stats()
        return GraphStatsResponse(
            nodes=s.nodes,
            edges=s.edges,
            node_types=s.node_types,
            edge_types=s.edge_types,
        )

    def neighborhood(self, node_id: str, hops: int) -> NeighborhoodResponse:
        if node_id not in self._graph.graph:
            raise NodeNotFoundError(node_id)
        sub = self._graph.neighborhood(node_id, hops)
        nodes = [
            GraphNode(id=str(n), node_type=str(d.get(NODE_TYPE_ATTR, "Unknown")))
            for n, d in sub.nodes(data=True)
        ]
        edges = [
            GraphEdge(
                id=str(k),
                source=str(u),
                target=str(v),
                edge_type=str(d.get(EDGE_TYPE_ATTR, "shares")),
                relationship_strength=float(d.get(STRENGTH_ATTR, 0.0)),
            )
            for u, v, k, d in sub.edges(keys=True, data=True)
        ]
        return NeighborhoodResponse(
            center=node_id, hops=hops, nodes=nodes, edges=edges
        )

    async def add_edge(self, payload: EdgeAddRequest) -> EdgeResponse:
        for endpoint in (payload.src_id, payload.dst_id):
            if await self._identities.get(endpoint) is None:
                raise NodeNotFoundError(endpoint)
        weight_ct = self._he.encrypt(payload.relationship_strength)
        edge = await self._edges.create(
            payload.src_id,
            payload.dst_id,
            payload.edge_type,
            payload.relationship_strength,
            weight_ct=weight_ct,
        )
        self._graph.add_edge(edge)
        logger.info("Edge added id=%s type=%s", edge.id, edge.edge_type)
        return EdgeResponse(
            id=edge.id,
            src_id=edge.src_id,
            dst_id=edge.dst_id,
            edge_type=edge.edge_type,
            relationship_strength=edge.relationship_strength,
        )

    async def remove_edge(self, edge_id: str) -> None:
        edge = await self._edges.get(edge_id)
        if edge is None:
            raise EdgeNotFoundError(edge_id)
        await self._edges.delete(edge)
        self._graph.remove_edge_by_key(edge_id)
        logger.info("Edge removed id=%s", edge_id)

    async def rebuild(self) -> GraphStatsResponse:
        identities = await self._identities.list_all()
        edges = await self._edges.list_all()
        self._graph.rehydrate(identities, edges)
        logger.info("Graph rebuilt from SQLite")
        return self.stats()


__all__ = ["GraphService"]
