"""Personalized PageRank fraud-proximity engine (plan §6.4).

Seed vector = flagged fraud nodes; the walk teleports back to the seeds with
damping ``alpha``. The stationary distribution scores how strongly each node is
connected to known fraud. Edge ``relationship_strength`` is the transition
weight.
"""

from __future__ import annotations

import networkx as nx

from app.engines.graph.base import STRENGTH_ATTR


class PageRankPropagation:
    """Personalized PageRank over the anonymous relationship graph."""

    name = "personalized_pagerank"

    def propagate(
        self,
        graph: nx.MultiDiGraph,
        seeds: dict[str, float],
        **params: float,
    ) -> dict[str, float]:
        if graph.number_of_nodes() == 0:
            return {}
        alpha = float(params.get("damping", 0.85))
        # Restrict the personalization vector to nodes present in the graph.
        personalization = {n: s for n, s in seeds.items() if n in graph and s > 0}
        if not personalization:
            return dict.fromkeys(graph.nodes(), 0.0)
        try:
            scores = nx.pagerank(
                graph,
                alpha=alpha,
                personalization=personalization,
                weight=STRENGTH_ATTR,
            )
        except nx.PowerIterationFailedConvergence:
            scores = nx.pagerank(
                graph,
                alpha=alpha,
                personalization=personalization,
                weight=STRENGTH_ATTR,
                max_iter=500,
                tol=1e-4,
            )
        return {str(n): float(v) for n, v in scores.items()}


__all__ = ["PageRankPropagation"]
