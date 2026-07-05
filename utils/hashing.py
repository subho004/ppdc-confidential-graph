"""Local PII tokenization and normalization helpers.

These are *pure* helpers used by banks to turn raw identifiers into
deterministic, keyed pseudonyms **before** anything leaves the local
boundary. HMAC-SHA256 with per-field domain separation makes tokens
non-reversible by dictionary attack while remaining stable join keys
(invariant I1: no raw PII is ever stored).
"""

from __future__ import annotations

import hashlib
import hmac
import re

from app.core.config import settings

_WS_RE = re.compile(r"\s+")
_NON_DIGIT_RE = re.compile(r"\D+")


def normalize_field(field: str, value: str) -> str:
    """Canonicalize a raw identifier so equal values produce equal tokens.

    Normalization is field-specific: PAN/Aadhaar upper+stripped, phone
    reduced to digits, email lowercased, free text whitespace-collapsed.
    """

    value = value.strip()
    field = field.lower()
    if field in {"pan", "aadhaar"}:
        return value.upper().replace(" ", "")
    if field == "phone":
        digits = _NON_DIGIT_RE.sub("", value)
        return digits[-10:] if len(digits) >= 10 else digits
    if field == "email":
        return value.lower()
    return _WS_RE.sub(" ", value.lower())


def hmac_token(field: str, value: str, *, secret: str | None = None) -> str:
    """Return a domain-separated HMAC-SHA256 token for a normalized value.

    The field name is mixed into the key so the same value under two
    different fields yields different tokens (prevents cross-field linkage).
    """

    key = (secret or settings.hmac_secret).encode("utf-8")
    msg = f"{field.lower()}:{normalize_field(field, value)}".encode()
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def stable_hash(value: str) -> str:
    """Deterministic non-keyed hash, for cache keys / blocking (not PII)."""

    return hashlib.sha256(value.encode("utf-8")).hexdigest()


__all__ = ["normalize_field", "hmac_token", "stable_hash"]
