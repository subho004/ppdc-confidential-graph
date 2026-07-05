"""Disjoint-set union (union-find) for near-linear entity consolidation.

All links — exact (PSI) and fuzzy (LSH) — are unioned here. Each resulting
connected component is one real-world entity and receives a single anonymous
global ID upstream (plan §6.1). Path compression + union-by-rank give
effectively O(α(n)) amortized operations.
"""

from __future__ import annotations

from collections.abc import Iterable


class UnionFind:
    """Disjoint-set forest over hashable string elements."""

    def __init__(self) -> None:
        self._parent: dict[str, str] = {}
        self._rank: dict[str, int] = {}

    def add(self, item: str) -> None:
        if item not in self._parent:
            self._parent[item] = item
            self._rank[item] = 0

    def find(self, item: str) -> str:
        self.add(item)
        root = item
        while self._parent[root] != root:
            root = self._parent[root]
        # Path compression.
        while self._parent[item] != root:
            self._parent[item], item = root, self._parent[item]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self._rank[ra] < self._rank[rb]:
            ra, rb = rb, ra
        self._parent[rb] = ra
        if self._rank[ra] == self._rank[rb]:
            self._rank[ra] += 1

    def union_pairs(self, pairs: Iterable[tuple[str, str]]) -> None:
        for a, b in pairs:
            self.union(a, b)

    def union_group(self, items: Iterable[str]) -> None:
        """Union every item in a group to the first (PSI emits groups)."""

        it = iter(items)
        first = next(it, None)
        if first is None:
            return
        for item in it:
            self.union(first, item)

    def components(self) -> list[list[str]]:
        """Return all connected components as lists of members."""

        groups: dict[str, list[str]] = {}
        for item in self._parent:
            groups.setdefault(self.find(item), []).append(item)
        return list(groups.values())


__all__ = ["UnionFind"]
