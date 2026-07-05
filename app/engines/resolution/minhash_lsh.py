"""Fuzzy record linkage via MinHash + LSH banding (plan §6.1, Stage B).

Real fraud uses near-duplicates ("Jon Smith" vs "John Smith", address typos).
We shingle normalized text into k-grams, estimate Jaccard similarity with
MinHash signatures (mmh3-seeded permutations), and use LSH banding so only
within-bucket pairs are ever compared — keeping linkage sub-quadratic instead
of O(n²).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import mmh3

_MAX_HASH = (1 << 32) - 1


@dataclass(frozen=True, slots=True)
class LshRecord:
    """A fuzzy-match candidate: a ref and its normalized blocking text."""

    ref: str
    text: str


def _shingles(text: str, k: int = 3) -> set[str]:
    text = f"  {text.strip()}  "
    if len(text) <= k:
        return {text}
    return {text[i : i + k] for i in range(len(text) - k + 1)}


class MinHashLsh:
    """MinHash signatures + LSH banding producing scored candidate pairs."""

    def __init__(
        self, num_perm: int = 128, bands: int = 32, threshold: float = 0.5
    ) -> None:
        if num_perm % bands != 0:
            raise ValueError("num_perm must be divisible by bands")
        self._num_perm = num_perm
        self._bands = bands
        self._rows = num_perm // bands
        self._threshold = threshold

    def signature(self, text: str) -> tuple[int, ...]:
        """MinHash signature: per-permutation minimum shingle hash."""

        shingles = _shingles(text)
        sig: list[int] = []
        for seed in range(self._num_perm):
            sig.append(min(mmh3.hash(s, seed, signed=False) for s in shingles))
        return tuple(sig)

    @staticmethod
    def _estimate_jaccard(a: tuple[int, ...], b: tuple[int, ...]) -> float:
        equal = sum(1 for x, y in zip(a, b, strict=True) if x == y)
        return equal / len(a)

    def candidate_pairs(self, records: Iterable[LshRecord]) -> list[tuple[str, str]]:
        """Return ref pairs whose estimated Jaccard meets the threshold."""

        recs = [r for r in records if r.text.strip()]
        sigs = {r.ref: self.signature(r.text) for r in recs}

        # LSH banding: group refs sharing an identical band-slice into buckets.
        buckets: dict[tuple[int, int], list[str]] = {}
        for ref, sig in sigs.items():
            for band in range(self._bands):
                start = band * self._rows
                band_key = hash(sig[start : start + self._rows])
                buckets.setdefault((band, band_key), []).append(ref)

        seen: set[tuple[str, str]] = set()
        matches: list[tuple[str, str]] = []
        for members in buckets.values():
            for i in range(len(members)):
                for j in range(i + 1, len(members)):
                    pair = tuple(sorted((members[i], members[j])))
                    if pair in seen:
                        continue
                    seen.add(pair)  # type: ignore[arg-type]
                    if self._estimate_jaccard(sigs[pair[0]], sigs[pair[1]]) >= (
                        self._threshold
                    ):
                        matches.append((pair[0], pair[1]))  # type: ignore[index]
        return matches


__all__ = ["MinHashLsh", "LshRecord"]
