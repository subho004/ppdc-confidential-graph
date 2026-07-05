"""Lightweight timing helper for instrumenting expensive operations."""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from logging import Logger


@contextmanager
def log_duration(logger: Logger, label: str) -> Iterator[None]:
    """Log the wall-clock duration of the wrapped block.

    Logs start and end; on exception logs the elapsed time with a trace and
    re-raises so callers still see failures.
    """

    start = time.perf_counter()
    logger.info("%s started", label)
    try:
        yield
    except Exception:
        logger.exception("%s failed after %.3fs", label, time.perf_counter() - start)
        raise
    else:
        logger.info("%s completed in %.3fs", label, time.perf_counter() - start)


__all__ = ["log_duration"]
