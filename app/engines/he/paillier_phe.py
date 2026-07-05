"""Paillier additive-HE adapter (Data61 ``phe``).

Paillier is additively homomorphic and supports multiplication by a plaintext
scalar — exactly the operation set the propagation engine needs (§6.3). It is
the stable fallback when the CKKS (TenSEAL) wheel is unavailable, which is the
case on Python 3.14 today. Ciphertexts serialize as compact JSON
``{"c": <int-as-str>, "e": <exponent>}`` for the SQLite blob columns.
"""

from __future__ import annotations

import json
from collections.abc import Iterable

from phe import EncryptedNumber, PaillierPrivateKey, PaillierPublicKey

from app.engines.he.base import Ciphertext


class PaillierHEBackend:
    """Additive HE backed by ``phe`` Paillier keys held by the key-holder."""

    name = "paillier"

    def __init__(
        self, public_key: PaillierPublicKey, private_key: PaillierPrivateKey | None
    ) -> None:
        self._pub = public_key
        self._priv = private_key

    def _dump(self, enc: EncryptedNumber) -> Ciphertext:
        return json.dumps({"c": str(enc.ciphertext(False)), "e": enc.exponent}).encode()

    def _load(self, ct: Ciphertext) -> EncryptedNumber:
        obj = json.loads(ct.decode())
        return EncryptedNumber(self._pub, int(obj["c"]), int(obj["e"]))

    def encrypt(self, value: float) -> Ciphertext:
        return self._dump(self._pub.encrypt(float(value)))

    def decrypt(self, ct: Ciphertext) -> float:
        if self._priv is None:
            raise RuntimeError("Paillier private key not available in this process")
        return float(self._priv.decrypt(self._load(ct)))

    def add(self, a: Ciphertext, b: Ciphertext) -> Ciphertext:
        return self._dump(self._load(a) + self._load(b))

    def mul_plain(self, ct: Ciphertext, scalar: float) -> Ciphertext:
        return self._dump(self._load(ct) * float(scalar))

    def encrypt_zero(self) -> Ciphertext:
        return self.encrypt(0.0)

    def sum(self, cts: Iterable[Ciphertext]) -> Ciphertext:
        acc: EncryptedNumber | None = None
        for ct in cts:
            enc = self._load(ct)
            acc = enc if acc is None else acc + enc
        return self._dump(acc) if acc is not None else self.encrypt_zero()


__all__ = ["PaillierHEBackend"]
