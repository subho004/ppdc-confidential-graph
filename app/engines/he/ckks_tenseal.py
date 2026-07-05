"""CKKS homomorphic-encryption adapter (TenSEAL) — the strong HE path.

CKKS does approximate arithmetic over real numbers (add + plaintext-scalar
multiply), a natural fit for risk scores and edge weights. The TenSEAL import
is **optional-guarded**: there is no wheel for Python 3.14 yet, so when it is
absent ``CKKS_AVAILABLE`` is ``False`` and the key-holder falls back to
Paillier/null (§13.5). When a wheel is present this becomes the default.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from app.engines.he.base import Ciphertext

try:  # pragma: no cover - exercised only where a TenSEAL wheel exists
    import tenseal as ts  # type: ignore[import-not-found]

    CKKS_AVAILABLE = True
except ImportError:  # pragma: no cover
    ts = None  # type: ignore[assignment]
    CKKS_AVAILABLE = False


_GLOBAL_SCALE = 2**40


def build_context() -> Any:
    """Create a CKKS context with secret + Galois keys (key-holder owns it)."""

    if not CKKS_AVAILABLE:
        raise RuntimeError("TenSEAL is not installed; CKKS backend unavailable")
    context = ts.context(  # type: ignore[union-attr]
        ts.SCHEME_TYPE.CKKS,  # type: ignore[union-attr]
        poly_modulus_degree=8192,
        coeff_mod_bit_sizes=[60, 40, 40, 60],
    )
    context.global_scale = _GLOBAL_SCALE
    context.generate_galois_keys()
    return context


class CkksHEBackend:
    """Approximate real-number HE via TenSEAL CKKS."""

    name = "ckks"

    def __init__(self, context: Any) -> None:
        if not CKKS_AVAILABLE:
            raise RuntimeError("TenSEAL is not installed; CKKS backend unavailable")
        self._ctx = context

    def encrypt(self, value: float) -> Ciphertext:
        vec = ts.ckks_vector(self._ctx, [float(value)])  # type: ignore[union-attr]
        return bytes(vec.serialize())

    def _load(self, ct: Ciphertext) -> Any:
        return ts.ckks_vector_from(self._ctx, ct)  # type: ignore[union-attr]

    def decrypt(self, ct: Ciphertext) -> float:
        return float(self._load(ct).decrypt()[0])

    def add(self, a: Ciphertext, b: Ciphertext) -> Ciphertext:
        return bytes((self._load(a) + self._load(b)).serialize())

    def mul_plain(self, ct: Ciphertext, scalar: float) -> Ciphertext:
        return bytes((self._load(ct) * float(scalar)).serialize())

    def encrypt_zero(self) -> Ciphertext:
        return self.encrypt(0.0)

    def sum(self, cts: Iterable[Ciphertext]) -> Ciphertext:
        acc: Any = None
        for ct in cts:
            vec = self._load(ct)
            acc = vec if acc is None else acc + vec
        return bytes(acc.serialize()) if acc is not None else self.encrypt_zero()


__all__ = ["CkksHEBackend", "build_context", "CKKS_AVAILABLE"]
