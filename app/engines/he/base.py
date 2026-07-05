"""Homomorphic-encryption backend interface (plan §6.3).

Risk attributes (scores, exposures, edge weights) are encrypted and summed /
scaled **on ciphertext**; decryption happens only in the key-holder service
for final authorized values (invariant I4). Ciphertexts cross the boundary as
opaque ``bytes`` so they serialize straight into the SQLite blob columns.

Every adapter supports the operations the propagation engine needs — additive
homomorphism plus plaintext-scalar multiply — which both CKKS and Paillier
provide. The null adapter keeps tests fast and the app bootable when no HE
wheel is available on the platform (§13.5).
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Protocol, runtime_checkable

# A serialized ciphertext. Opaque to everything except the producing backend.
Ciphertext = bytes


@runtime_checkable
class HEBackend(Protocol):
    """Additive HE with plaintext-scalar multiply over serialized ciphertexts."""

    name: str

    def encrypt(self, value: float) -> Ciphertext: ...

    def decrypt(self, ct: Ciphertext) -> float: ...  # key-holder only

    def add(self, a: Ciphertext, b: Ciphertext) -> Ciphertext: ...

    def mul_plain(self, ct: Ciphertext, scalar: float) -> Ciphertext: ...

    def encrypt_zero(self) -> Ciphertext: ...

    def sum(self, cts: Iterable[Ciphertext]) -> Ciphertext:
        """Homomorphic sum of ciphertexts (default: fold ``add``)."""

        acc: Ciphertext | None = None
        for ct in cts:
            acc = ct if acc is None else self.add(acc, ct)
        return acc if acc is not None else self.encrypt_zero()


__all__ = ["HEBackend", "Ciphertext"]
