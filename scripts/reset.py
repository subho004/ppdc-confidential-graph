"""Prune all consortium data (plan §10.3 A).

Run: ``uv run python scripts/reset.py``
Set ``RESET_KEYS = True`` to also rotate HE keys (then re-seed).
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT_DIR))

from app.api.deps import get_graph_repo, get_keyholder  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.logging import get_logger  # noqa: E402
from app.schemas.consortium import PruneRequest  # noqa: E402
from app.services.admin_service import AdminService  # noqa: E402

logger = get_logger(__name__)

RESET_KEYS = False


async def _run() -> None:
    settings.ensure_dirs()
    service = AdminService(get_graph_repo(), get_keyholder())
    result = await service.prune(PruneRequest(reset_keys=RESET_KEYS))
    logger.info("Prune result: %s", result.model_dump())


def main() -> None:
    start = time.perf_counter()
    logger.info("Resetting consortium store (reset_keys=%s)", RESET_KEYS)
    asyncio.run(_run())
    logger.info("Reset complete in %.3fs", time.perf_counter() - start)


if __name__ == "__main__":
    main()
