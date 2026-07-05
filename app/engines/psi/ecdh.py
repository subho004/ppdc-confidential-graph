"""Double-blinded Diffie-Hellman PSI (the algorithmically strong adapter).

Mirrors the OpenMined ECDH-PSI design using a prime-order multiplicative
group (RFC 3526 MODP) instead of an elliptic curve — the security property
we demonstrate is identical: scalar exponentiation **commutes**, so

    (H(x)^a)^b == (H(x)^b)^a

Each party blinds its tokens with its *own* secret exponent; the coordinator
then re-blinds every party's points with the other parties' secrets. Two items
end up at the same group element iff their underlying tokens were equal — and
no party ever needs a shared key, nor does the coordinator see a raw value.

This is an honest in-process *simulation*: in a real deployment each party
would run :meth:`blind` locally and only emit points. The strong-vs-simple
seam (§5) is exactly this adapter vs :class:`HmacPsiEngine`.
"""

from __future__ import annotations

import hashlib

from app.engines.psi.base import PsiItem

# RFC 3526 2048-bit MODP group prime. (p-1)/2 is prime, so squaring a hash maps
# any token into the prime-order subgroup of quadratic residues.
_P = int(
    "FFFFFFFFFFFFFFFFC90FDAA22168C234C4C6628B80DC1CD1"
    "29024E088A67CC74020BBEA63B139B22514A08798E3404DD"
    "EF9519B3CD3A431B302B0A6DF25F14374FE1356D6D51C245"
    "E485B576625E7EC6F44C42E9A637ED6B0BFF5CB6F406B7ED"
    "EE386BFB5A899FA5AE9F24117C4B1FE649286651ECE45B3D"
    "C2007CB8A163BF0598DA48361C55D39A69163FA8FD24CF5F"
    "83655D23DCA3AD961C62F356208552BB9ED529077096966D"
    "670C354E4ABC9804F1746C08CA18217C32905E462E36CE3B"
    "E39E772C180E86039B2783A2EC07A28FB5C55DF06F4C52C9"
    "DE2BCBF6955817183995497CEA956AE515D2261898FA0510"
    "15728E5A8AACAA68FFFFFFFFFFFFFFFF",
    16,
)


def _hash_to_group(token: str) -> int:
    """Map a token into the prime-order subgroup (QR mod p)."""

    digest = hashlib.sha256(token.encode("utf-8")).digest()
    h = int.from_bytes(digest, "big") % _P
    if h < 2:
        h += 2
    return pow(h, 2, _P)  # square → quadratic residue (subgroup element)


def _derive_secret(party_id: str) -> int:
    """Deterministically derive a party's secret exponent.

    Deterministic only so the in-process simulation is reproducible; in a real
    deployment each party would draw a fresh random scalar and keep it private.
    """

    digest = hashlib.sha256(f"psi-secret:{party_id}".encode()).digest()
    secret = int.from_bytes(digest, "big") % (_P - 2)
    return secret + 1  # ensure 1 <= secret <= p-2


class EcdhPsiEngine:
    """Commutative double-blinded DH PSI over an RFC 3526 MODP group."""

    name = "ecdh"

    def blind(self, token: str, party_id: str) -> int:
        """Local blinding: H(token)^(party secret). Done party-side."""

        return pow(_hash_to_group(token), _derive_secret(party_id), _P)

    def intersect(self, party_items: dict[str, list[PsiItem]]) -> list[list[str]]:
        party_ids = sorted(party_items)
        # Product of every party's secret — the canonical comparable exponent.
        # Each party first blinds with its own secret (locally); the coordinator
        # re-blinds with the remaining secrets. Order is irrelevant (commutes).
        buckets: dict[int, list[str]] = {}
        for owner, items in party_items.items():
            others = [pid for pid in party_ids if pid != owner]
            for item in items:
                point = self.blind(item.token, owner)
                for pid in others:
                    point = pow(point, _derive_secret(pid), _P)
                buckets.setdefault(point, []).append(item.ref)
        return [refs for refs in buckets.values() if len(refs) > 1]


__all__ = ["EcdhPsiEngine"]
