"""HE key-holder: owns secret key material and constructs the HE backend.

The key-holder is the *only* component that can decrypt (invariant I4). Keys
are persisted to ``data/keys/`` and reloaded on startup so ciphertexts stored
in SQLite remain decryptable across restarts. Keys are never serialized into
domain tables or API responses.

Backend selection (``settings.he_backend``):

* ``auto``     — CKKS if a TenSEAL wheel is present, else Paillier, else null.
* ``ckks``     — force CKKS (errors if unavailable).
* ``paillier`` — force Paillier.
* ``null``     — force the plaintext adapter (tests / no-privacy mode).
"""

from __future__ import annotations

import json
from pathlib import Path

from phe import PaillierPrivateKey, PaillierPublicKey, paillier

from app.core.config import settings
from app.core.logging import get_logger
from app.engines.he.base import HEBackend
from app.engines.he.ckks_tenseal import CKKS_AVAILABLE
from app.engines.he.null import NullHEBackend
from app.engines.he.paillier_phe import PaillierHEBackend

logger = get_logger(__name__)


class KeyHolder:
    """Loads/creates HE keys and exposes a ready :class:`HEBackend`."""

    def __init__(self) -> None:
        self._backend: HEBackend | None = None

    @property
    def backend(self) -> HEBackend:
        if self._backend is None:
            self.load_or_create()
        assert self._backend is not None
        return self._backend

    @property
    def backend_name(self) -> str:
        return self.backend.name

    def _keys_dir(self) -> Path:
        d = settings.path(settings.keys_dir)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _resolve_choice(self) -> str:
        choice = settings.he_backend.lower()
        if choice == "auto":
            if CKKS_AVAILABLE:
                return "ckks"
            return "paillier"
        return choice

    def load_or_create(self) -> HEBackend:
        """Initialize the backend, loading persisted keys or creating new ones."""

        choice = self._resolve_choice()
        if choice == "null":
            self._backend = NullHEBackend()
        elif choice == "ckks":
            self._backend = self._load_or_create_ckks()
        elif choice == "paillier":
            self._backend = self._load_or_create_paillier()
        else:
            raise ValueError(f"Unknown he_backend: {choice}")
        logger.info("HE backend initialized: %s", self._backend.name)
        return self._backend

    def reset_keys(self) -> HEBackend:
        """Rotate key material (old ciphertexts become undecryptable)."""

        for name in ("paillier_pub.json", "paillier_priv.json", "ckks_context.bin"):
            target = self._keys_dir() / name
            target.unlink(missing_ok=True)
        logger.warning("HE keys rotated; prior ciphertexts are now undecryptable")
        return self.load_or_create()

    # --- Paillier ----------------------------------------------------------
    def _load_or_create_paillier(self) -> HEBackend:
        pub_path = self._keys_dir() / "paillier_pub.json"
        priv_path = self._keys_dir() / "paillier_priv.json"
        if pub_path.exists() and priv_path.exists():
            pub = PaillierPublicKey(int(json.loads(pub_path.read_text())["n"]))
            priv_obj = json.loads(priv_path.read_text())
            priv = PaillierPrivateKey(pub, int(priv_obj["p"]), int(priv_obj["q"]))
            return PaillierHEBackend(pub, priv)
        pub, priv = paillier.generate_paillier_keypair(
            n_length=settings.paillier_key_bits
        )
        pub_path.write_text(json.dumps({"n": str(pub.n)}))
        priv_path.write_text(json.dumps({"p": str(priv.p), "q": str(priv.q)}))
        logger.info("Generated new Paillier keypair (%d bits)", settings.paillier_key_bits)
        return PaillierHEBackend(pub, priv)

    # --- CKKS --------------------------------------------------------------
    def _load_or_create_ckks(self) -> HEBackend:
        from app.engines.he.ckks_tenseal import CkksHEBackend, build_context

        ctx_path = self._keys_dir() / "ckks_context.bin"
        import tenseal as ts  # type: ignore[import-not-found]

        if ctx_path.exists():
            context = ts.context_from(ctx_path.read_bytes())
        else:
            context = build_context()
            ctx_path.write_bytes(context.serialize(save_secret_key=True))
            logger.info("Generated new CKKS context")
        return CkksHEBackend(context)


__all__ = ["KeyHolder"]
