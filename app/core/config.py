"""Application configuration.

Exposes a typed `Settings` object loaded from environment variables
(and an optional `.env` file) via `pydantic-settings`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Repository root (…/app/core/config.py → parents[2]).
ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Typed application settings.

    Values are read from the environment (case-insensitive) and from a
    `.env` file if present. Unknown keys in `.env` are ignored.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Privacy-Preserving Financial Data Consortium"
    env: str = "development"
    debug: bool = False
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: Annotated[list[str], NoDecode] = ["*"]

    # --- Storage (SQLite only; see plan §4) ------------------------------
    # File-backed by default so accumulated data survives restarts; override
    # to "sqlite+aiosqlite:///:memory:" for tests/ephemeral demos.
    database_url: str = "sqlite+aiosqlite:///data/consortium.db"
    sql_echo: bool = False

    # --- Data directories (created on startup) ---------------------------
    data_dir: str = "data"
    keys_dir: str = "data/keys"
    snapshots_dir: str = "data/snapshots"
    datasets_dir: str = "demo/datasets"

    # --- Cryptography / tokenization ------------------------------------
    # Master secret for HMAC field tokenization. Override in production via env.
    hmac_secret: str = "change-me-consortium-hmac-secret"
    he_backend: str = "auto"  # auto | ckks | paillier | null
    paillier_key_bits: int = 1024

    # --- Differential privacy -------------------------------------------
    dp_backend: str = "opendp"  # opendp | diffprivlib | null
    dp_epsilon_cap: float = 5.0  # per-consumer (ε) budget cap
    dp_delta: float = 1e-6
    dp_default_epsilon: float = 0.5  # ε spent per analytics query

    # --- Entity resolution ----------------------------------------------
    lsh_num_perm: int = 128
    lsh_bands: int = 32
    lsh_threshold: float = 0.5

    # --- Graph / propagation --------------------------------------------
    ppr_damping: float = 0.85
    diffusion_decay: float = 0.6
    diffusion_max_hops: int = 4

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_cors_origins(cls, value: object) -> object:
        """Allow a comma-separated string for `CORS_ORIGINS` env vars."""

        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    def path(self, value: str) -> Path:
        """Resolve a possibly-relative config path against the repo root."""

        p = Path(value)
        return p if p.is_absolute() else ROOT_DIR / p

    def ensure_dirs(self) -> None:
        """Create the runtime data directories if they do not exist."""

        for d in (self.data_dir, self.keys_dir, self.snapshots_dir, self.datasets_dir):
            self.path(d).mkdir(parents=True, exist_ok=True)


# Single settings instance used across the app
settings = Settings()


__all__ = ["Settings", "settings"]
