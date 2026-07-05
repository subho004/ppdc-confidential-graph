"""Plaintext "null" HE adapter — no real encryption.

Used for fast tests and as the last-resort fallback when no HE wheel is
available (§13.5). It honours the :class:`HEBackend` contract exactly (same
serialized-bytes interface, same arithmetic results) so swapping it in never
changes service behaviour — only the privacy guarantee. NOT for production.
"""

from __future__ import annotations

import struct
from collections.abc import Iterable

from app.engines.he.base import Ciphertext


class NullHEBackend:
    """Stores the float in cleartext; arithmetic is performed in the open."""

    name = "null"

    def encrypt(self, value: float) -> Ciphertext:
        return struct.pack("<d", float(value))

    def decrypt(self, ct: Ciphertext) -> float:
        return struct.unpack("<d", ct)[0]

    def add(self, a: Ciphertext, b: Ciphertext) -> Ciphertext:
        return self.encrypt(self.decrypt(a) + self.decrypt(b))

    def mul_plain(self, ct: Ciphertext, scalar: float) -> Ciphertext:
        return self.encrypt(self.decrypt(ct) * scalar)

    def encrypt_zero(self) -> Ciphertext:
        return self.encrypt(0.0)

    def sum(self, cts: Iterable[Ciphertext]) -> Ciphertext:
        return self.encrypt(sum(self.decrypt(ct) for ct in cts))


__all__ = ["NullHEBackend"]
