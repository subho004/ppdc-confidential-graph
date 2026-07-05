"""Weighted BFS risk-diffusion engine (plan §6.4).

Risk spreads outward from each seed, decaying multiplicatively by edge
``relationship_strength`` and a per-hop ``distance_decay``, bounded by
``max_hops``. A node accumulates the strongest contribution reaching it. This
yields explainable, bounded-radius alerts and drives the hop-by-hop demo
animation. Per-scenario decay profiles let callers tune reach.
"""

from __future__ import annotations

from collections import deque

import networkx as nx

from app.engines.graph.base import STRENGTH_ATTR


class DiffusionPropagation:
    """Bounded, decaying breadth-first risk diffusion from seeds."""

    name = "weighted_diffusion"

    def propagate(
        self,
        graph: nx.MultiDiGraph,
        seeds: dict[str, float],
        **params: float,
    ) -> dict[str, float]:
        decay = float(params.get("decay", 0.6))
        max_hops = int(params.get("max_hops", 4))
        if graph.number_of_nodes() == 0:
            return {}

        undirected = graph.to_undirected(as_view=True)
        scores: dict[str, float] = dict.fromkeys((str(n) for n in graph.nodes()), 0.0)

        for seed, seed_score in seeds.items():
            if seed not in graph or seed_score <= 0:
                continue
            self._diffuse_from(undirected, seed, seed_score, decay, max_hops, scores)
        return scores

    @staticmethod
    def _edge_strength(undirected: nx.Graph, u: str, v: str) -> float:
        """Strongest parallel edge between two nodes (multigraph-aware)."""

        data = undirected.get_edge_data(u, v)
        if not data:
            return 0.0
        return max(float(d.get(STRENGTH_ATTR, 0.0)) for d in data.values())

    def _diffuse_from(
        self,
        undirected: nx.Graph,
        seed: str,
        seed_score: float,
        decay: float,
        max_hops: int,
        scores: dict[str, float],
    ) -> None:
        # BFS carrying the best risk reaching each node from this seed.
        best: dict[str, float] = {seed: seed_score}
        queue: deque[tuple[str, int, float]] = deque([(seed, 0, seed_score)])
        while queue:
            node, hop, carried = queue.popleft()
            scores[node] = max(scores.get(node, 0.0), carried)
            if hop >= max_hops:
                continue
            for nbr in undirected.neighbors(node):
                strength = self._edge_strength(undirected, node, nbr)
                propagated = carried * strength * decay
                if propagated <= 1e-6:
                    continue
                if propagated > best.get(nbr, 0.0):
                    best[nbr] = propagated
                    queue.append((nbr, hop + 1, propagated))


__all__ = ["DiffusionPropagation"]
