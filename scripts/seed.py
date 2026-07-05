"""Seed the consortium store from ``demo/datasets/`` (plan §10.3 A).

Run: ``uv run python scripts/seed.py``
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT_DIR))

from app.core.logging import get_logger  # noqa: E402
from demo.seed_data import run_seed  # noqa: E402

logger = get_logger(__name__)


def main() -> None:
    start = time.perf_counter()
    logger.info("Seeding from demo/datasets/")
    result = asyncio.run(run_seed())
    logger.info("Seed complete in %.3fs: %s", time.perf_counter() - start, result.model_dump())


if __name__ == "__main__":
    main()
