"""Graph engine types and the propagation-engine interface (plan §6.2/§6.4).

Fraud propagation engines (Personalized PageRank, weighted diffusion, and a
future GNN adapter — §13.3) all share one interface: given the anonymous
relationship graph and a seed→score map, return a fraud-proximity score per
node. Output feeds the HE/DP layers before leaving the system.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import networkx as nx

# Heterogeneous node/edge vocabulary for the anonymous graph.
NODE_TYPES = frozenset(
    {"Customer", "Phone", "Email", "Address", "Device", "Business", "Account"}
)
EDGE_TYPES = frozenset(
    {"owns", "uses", "shares", "registered_at", "director_of", "transacted_with"}
)

STRENGTH_ATTR = "relationship_strength"
NODE_TYPE_ATTR = "node_type"
EDGE_TYPE_ATTR = "edge_type"


@runtime_checkable
class PropagationEngine(Protocol):
    """Compute per-node fraud-proximity scores from seeds over the graph."""

    name: str

    def propagate(
        self,
        graph: nx.MultiDiGraph,
        seeds: dict[str, float],
        **params: float,
    ) -> dict[str, float]:
        ...


__all__ = [
    "PropagationEngine",
    "NODE_TYPES",
    "EDGE_TYPES",
    "STRENGTH_ATTR",
    "NODE_TYPE_ATTR",
    "EDGE_TYPE_ATTR",
]
