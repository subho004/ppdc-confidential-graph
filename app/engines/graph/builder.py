"""Pure graph construction from anonymous identities + edge records.

The builder turns the relational source of truth into a NetworkX
``MultiDiGraph``. It is pure — it takes plain tuples/dataclasses, never ORM
sessions — so it is trivially testable and reused by both startup rehydration
and incremental rebuilds.
"""

from __future__ import annotations

from dataclasses import dataclass

import networkx as nx

from app.engines.graph.base import (
    EDGE_TYPE_ATTR,
    NODE_TYPE_ATTR,
    STRENGTH_ATTR,
)


@dataclass(frozen=True, slots=True)
class NodeSpec:
    node_id: str
    node_type: str = "Customer"


@dataclass(frozen=True, slots=True)
class EdgeSpec:
    edge_id: str
    src_id: str
    dst_id: str
    edge_type: str
    relationship_strength: float


def build_graph(nodes: list[NodeSpec], edges: list[EdgeSpec]) -> nx.MultiDiGraph:
    """Assemble a directed multigraph of anonymous nodes and typed edges."""

    graph: nx.MultiDiGraph = nx.MultiDiGraph()
    for node in nodes:
        graph.add_node(node.node_id, **{NODE_TYPE_ATTR: node.node_type})
    for edge in edges:
        # Tolerate edges that reference attribute nodes not in the node list.
        for endpoint in (edge.src_id, edge.dst_id):
            if endpoint not in graph:
                graph.add_node(endpoint, **{NODE_TYPE_ATTR: "Attribute"})
        graph.add_edge(
            edge.src_id,
            edge.dst_id,
            key=edge.edge_id,
            **{
                EDGE_TYPE_ATTR: edge.edge_type,
                STRENGTH_ATTR: float(edge.relationship_strength),
            },
        )
    return graph


def neighborhood(
    graph: nx.MultiDiGraph, node_id: str, hops: int = 1
) -> nx.MultiDiGraph:
    """Return the bounded k-hop subgraph around ``node_id`` (undirected reach)."""

    if node_id not in graph:
        return nx.MultiDiGraph()
    undirected = graph.to_undirected(as_view=True)
    reachable = {node_id}
    frontier = {node_id}
    for _ in range(max(0, hops)):
        nxt: set[str] = set()
        for n in frontier:
            nxt.update(undirected.neighbors(n))
        frontier = nxt - reachable
        reachable.update(frontier)
        if not frontier:
            break
    return graph.subgraph(reachable).copy()


__all__ = ["NodeSpec", "EdgeSpec", "build_graph", "neighborhood"]
