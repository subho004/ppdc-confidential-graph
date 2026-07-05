"""Trivially-simple PSI adapter: deterministic HMAC tokens as join keys.

Because the contributed tokens are already keyed HMACs of normalized values
(see ``utils.hashing``), equal real-world identifiers yield identical tokens
across banks. Intersection is therefore exact-match grouping on the token
itself — the simplest correct PSI for the demo. The ECDH adapter
(``ecdh.py``) provides the same result without a shared secret.
"""

from __future__ import annotations

from app.engines.psi.base import PsiItem, group_by_key


class HmacPsiEngine:
    """Exact-match PSI over deterministic HMAC tokens."""

    name = "hmac"

    def intersect(self, party_items: dict[str, list[PsiItem]]) -> list[list[str]]:
        return group_by_key(party_items, key_fn=lambda token: token)


__all__ = ["HmacPsiEngine"]
