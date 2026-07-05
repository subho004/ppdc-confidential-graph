"""Typed CSV/JSON read/write helpers for the file-based seed datasets.

Datasets live as plain files (plan §10) so they can be diffed, edited,
version-pinned, and re-seeded after a prune. These helpers keep IO in one
place; they are pure (no DB, no HTTP).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> int:
    """Write ``rows`` to ``path`` as CSV; return the number of rows written."""

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})
    return len(rows)


def read_csv(path: Path) -> list[dict[str, str]]:
    """Read a CSV file into a list of string-keyed dict rows."""

    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write_json(path: Path, content: Any) -> None:  # noqa: ANN401
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(content, fh, ensure_ascii=False, indent=2)


def read_json(path: Path) -> Any:  # noqa: ANN401
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def count_rows(path: Path) -> int:
    """Count data rows (excluding header) without loading the whole file."""

    if not path.exists():
        return 0
    if path.suffix == ".json":
        data = read_json(path)
        return len(data) if isinstance(data, list) else 1
    with path.open(encoding="utf-8") as fh:
        return max(0, sum(1 for _ in fh) - 1)


__all__ = ["write_csv", "read_csv", "write_json", "read_json", "count_rows"]
