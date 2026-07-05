"""In-memory graph singleton, rehydrated from SQLite (plan §8.2).

The NetworkX ``MultiDiGraph`` is *derived* state — the relational tables are
the source of truth. This repo holds the live graph for the process and is
rebuilt on startup and after a prune. It is a process singleton (one graph per
app) rather than a per-request object, so it is constructed once and injected.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import networkx as nx

from app.engines.graph.base import EDGE_TYPE_ATTR, NODE_TYPE_ATTR, STRENGTH_ATTR
from app.engines.graph.builder import EdgeSpec, NodeSpec, build_graph, neighborhood


class _HasId(Protocol):
    id: str


class _EdgeRow(Protocol):
    id: str
    src_id: str
    dst_id: str
    edge_type: str
    relationship_strength: float


@dataclass(frozen=True, slots=True)
class GraphStats:
    nodes: int
    edges: int
    node_types: dict[str, int]
    edge_types: dict[str, int]


class GraphRepository:
    """Process-wide holder for the anonymous relationship graph."""

    def __init__(self) -> None:
        self._graph: nx.MultiDiGraph = nx.MultiDiGraph()

    @property
    def graph(self) -> nx.MultiDiGraph:
        return self._graph

    def rehydrate(
        self, identities: Sequence[_HasId], edges: Sequence[_EdgeRow]
    ) -> None:
        """Rebuild the graph from identity + edge rows (source of truth)."""

        nodes = [NodeSpec(node_id=i.id, node_type="Customer") for i in identities]
        edge_specs = [
            EdgeSpec(
                edge_id=e.id,
                src_id=e.src_id,
                dst_id=e.dst_id,
                edge_type=e.edge_type,
                relationship_strength=e.relationship_strength,
            )
            for e in edges
        ]
        self._graph = build_graph(nodes, edge_specs)

    def clear(self) -> None:
        self._graph = nx.MultiDiGraph()

    def add_node(self, node_id: str, node_type: str = "Customer") -> None:
        self._graph.add_node(node_id, **{NODE_TYPE_ATTR: node_type})

    def add_edge(self, edge: _EdgeRow) -> None:
        for endpoint in (edge.src_id, edge.dst_id):
            if endpoint not in self._graph:
                self._graph.add_node(endpoint, **{NODE_TYPE_ATTR: "Attribute"})
        self._graph.add_edge(
            edge.src_id,
            edge.dst_id,
            key=edge.id,
            **{
                EDGE_TYPE_ATTR: edge.edge_type,
                STRENGTH_ATTR: float(edge.relationship_strength),
            },
        )

    def remove_edge_by_key(self, edge_id: str) -> bool:
        for u, v, k in list(self._graph.edges(keys=True)):
            if k == edge_id:
                self._graph.remove_edge(u, v, key=k)
                return True
        return False

    def neighborhood(self, node_id: str, hops: int = 1) -> nx.MultiDiGraph:
        return neighborhood(self._graph, node_id, hops)

    def stats(self) -> GraphStats:
        node_types: dict[str, int] = {}
        for _, data in self._graph.nodes(data=True):
            t = str(data.get(NODE_TYPE_ATTR, "Unknown"))
            node_types[t] = node_types.get(t, 0) + 1
        edge_types: dict[str, int] = {}
        for _, _, data in self._graph.edges(data=True):
            t = str(data.get(EDGE_TYPE_ATTR, "Unknown"))
            edge_types[t] = edge_types.get(t, 0) + 1
        return GraphStats(
            nodes=self._graph.number_of_nodes(),
            edges=self._graph.number_of_edges(),
            node_types=node_types,
            edge_types=edge_types,
        )


__all__ = ["GraphRepository", "GraphStats"]
