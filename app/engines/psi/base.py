"""Private Set Intersection (PSI) engine interface.

PSI lets parties discover which records refer to the same real-world
identifier **without** revealing the underlying value. Both adapters here
consume already-tokenized items (raw PII never reaches the coordinator —
invariant I1) and emit groups of refs that share an identifier; union-find
(see ``engines.resolution.union_find``) then consolidates them into a single
anonymous entity.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class PsiItem:
    """One contributed identifier: which ref owns it, and its token."""

    ref: str  # opaque bank-local reference (e.g. "BANKA:cust-123:pan")
    token: str  # deterministic HMAC token of the normalized value


@runtime_checkable
class PSIEngine(Protocol):
    """Find groups of refs whose tokens correspond to the same value."""

    name: str

    def intersect(self, party_items: dict[str, list[PsiItem]]) -> list[list[str]]:
        """Return groups of refs that share an identifier across parties."""
        ...


def group_by_key(
    party_items: dict[str, list[PsiItem]],
    key_fn: "Keyer",
) -> list[list[str]]:
    """Shared grouping: bucket every item by a comparable key, keep collisions.

    Only buckets with >1 ref produce a match group, so singletons (no link)
    are dropped. This is the common tail of every PSI adapter — they differ
    only in how a token is turned into a comparable key.
    """

    buckets: dict[str, list[str]] = {}
    for items in party_items.values():
        for item in items:
            buckets.setdefault(key_fn(item.token), []).append(item.ref)
    return [refs for refs in buckets.values() if len(refs) > 1]


class Keyer(Protocol):
    def __call__(self, token: str) -> str: ...


__all__ = ["PsiItem", "PSIEngine", "group_by_key", "Keyer"]
