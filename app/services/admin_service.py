"""Administrative lifecycle: prune, snapshot, restore (plan §10.3).

The store is disposable; the dataset files are the durable seed. Prune drops and
recreates every table, clears the in-memory graph, resets the privacy ledger,
and writes an audit row. ``reset_keys`` additionally rotates HE keys (any prior
ciphertext becomes undecryptable — only do this with a full re-seed).
"""

from __future__ import annotations

import shutil
from datetime import datetime, timezone

from app.core.config import settings
from app.core.logging import get_logger
from app.db.database import create_all, drop_all, session_factory
from app.engines.he.keyholder import KeyHolder
from app.repositories.audit_repo import AuditRepository
from app.repositories.edge_repo import EdgeRepository
from app.repositories.identity_repo import IdentityRepository
from app.repositories.graph_repo import GraphRepository
from app.schemas.consortium import (
    AdminActionResponse,
    PruneRequest,
    SnapshotResponse,
)

logger = get_logger(__name__)


class AdminService:
    """Prune / snapshot / restore the consortium store."""

    def __init__(self, graph_repo: GraphRepository, keyholder: KeyHolder) -> None:
        self._graph = graph_repo
        self._keyholder = keyholder

    async def prune(self, request: PruneRequest) -> AdminActionResponse:
        await drop_all()
        await create_all()
        self._graph.clear()
        if request.reset_keys:
            self._keyholder.reset_keys()
        async with session_factory() as session:
            await AuditRepository(session).record("prune")
            await session.commit()
        detail = "All data pruned; graph cleared" + (
            "; HE keys rotated" if request.reset_keys else ""
        )
        logger.warning("Prune executed (reset_keys=%s)", request.reset_keys)
        return AdminActionResponse(action="prune", detail=detail)

    async def rebuild_graph(self) -> AdminActionResponse:
        async with session_factory() as session:
            identities = await IdentityRepository(session).list_all()
            edges = await EdgeRepository(session).list_all()
        self._graph.rehydrate(identities, edges)
        return AdminActionResponse(
            action="rebuild",
            detail=f"Graph rebuilt: {self._graph.graph.number_of_nodes()} nodes",
        )

    def snapshot(self) -> SnapshotResponse:
        db_path = settings.path(settings.database_url.split("///")[-1])
        if ":memory:" in settings.database_url or not db_path.exists():
            return SnapshotResponse(
                snapshot="", detail="No file-backed database to snapshot"
            )
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dest = settings.path(settings.snapshots_dir) / f"snapshot_{stamp}.db"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(db_path, dest)
        logger.info("Snapshot written to %s", dest)
        return SnapshotResponse(snapshot=dest.name, detail=f"Snapshot saved: {dest.name}")

    async def restore(self, snapshot_name: str) -> AdminActionResponse:
        src = settings.path(settings.snapshots_dir) / snapshot_name
        db_path = settings.path(settings.database_url.split("///")[-1])
        if not src.exists():
            return AdminActionResponse(
                action="restore", detail=f"Snapshot '{snapshot_name}' not found"
            )
        shutil.copy2(src, db_path)
        await self.rebuild_graph()
        logger.warning("Restored snapshot %s (restart recommended)", snapshot_name)
        return AdminActionResponse(
            action="restore",
            detail=f"Restored {snapshot_name}; restart recommended for full effect",
        )


__all__ = ["AdminService"]
