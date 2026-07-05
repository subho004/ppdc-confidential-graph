"""Regenerate the file-based seed datasets (plan §10.3 A).

Run: ``uv run python scripts/regenerate_datasets.py``
Adjust scale by editing the constants below.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT_DIR))

from app.core.config import settings  # noqa: E402
from app.core.logging import get_logger  # noqa: E402
from demo.synthetic_generator import generate_datasets  # noqa: E402

logger = get_logger(__name__)

BANKS = 5
CUSTOMERS = 2000
SEED = 7


def main() -> None:
    start = time.perf_counter()
    logger.info("Regenerating datasets banks=%d customers=%d seed=%d", BANKS, CUSTOMERS, SEED)
    settings.ensure_dirs()
    counts = generate_datasets(
        banks=BANKS,
        customers=CUSTOMERS,
        seed=SEED,
        out_dir=settings.path(settings.datasets_dir),
    )
    logger.info("Done in %.3fs: %s", time.perf_counter() - start, counts)


if __name__ == "__main__":
    main()
