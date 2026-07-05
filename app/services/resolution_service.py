"""Cross-bank entity resolution via PSI + union-find (plan §6.1).

Groups local records that share an identifier (PSI over the persisted blinded
tokens), consolidates them with union-find, and merges each connected component
into a single canonical anonymous identity: links are repointed, edges are
rewritten, redundant identities are deleted, and the graph is rehydrated. The
run is idempotent and incremental — re-running only merges what is newly
linkable.
"""

from __future__ import annotations

from app.core.exceptions import EntityNotFoundError
from app.core.logging import get_logger
from app.engines.psi.base import PsiItem
from app.engines.psi.ecdh import EcdhPsiEngine
from app.engines.psi.hmac_simple import HmacPsiEngine
from app.engines.resolution.union_find import UnionFind
from app.repositories.contribution_repo import ContributionRepository
from app.repositories.edge_repo import EdgeRepository
from app.repositories.graph_repo import GraphRepository
from app.repositories.identity_repo import IdentityRepository
from app.schemas.consortium import (
    EntityMergeRequest,
    EntityResolveRequest,
    EntityResponse,
    EntitySplitRequest,
    ResolutionResponse,
)
from utils.pagination import Page, PageParams, build_page

logger = get_logger(__name__)


class ResolutionService:
    """Consolidate anonymous identities across banks."""

    def __init__(
        self,
        contribution_repo: ContributionRepository,
        identity_repo: IdentityRepository,
        edge_repo: EdgeRepository,
        graph_repo: GraphRepository,
    ) -> None:
        self._contributions = contribution_repo
        self._identities = identity_repo
        self._edges = edge_repo
        self._graph = graph_repo

    async def resolve(self, request: EntityResolveRequest) -> ResolutionResponse:
        engine = EcdhPsiEngine() if request.psi_engine == "ecdh" else HmacPsiEngine()

        # Map (bank, local_ref_token) -> current anonymous id.
        links = await self._identities.all_links()
        ref_to_identity = {(lk.bank_id, lk.local_ref_token): lk.anonymous_id for lk in links}

        # Build per-bank PSI parties; the ref is the *current* anonymous id so a
        # match means "merge these identities".
        tokens = await self._contributions.all_tokens()
        parties: dict[str, list[PsiItem]] = {}
        for tok in tokens:
            anon = ref_to_identity.get((tok.bank_id, tok.local_ref_token))
            if anon is None:
                continue
            parties.setdefault(tok.bank_id, []).append(
                PsiItem(ref=anon, token=tok.token)
            )

        uf = UnionFind()
        for identity in await self._identities.list_all():
            uf.add(identity.id)
        groups = engine.intersect(parties)
        for group in groups:
            uf.union_group(group)

        merged = await self._apply_merges(uf)

        # Rehydrate the in-memory graph from the now-canonical relational state.
        identities = await self._identities.list_all()
        edges = await self._edges.list_all()
        self._graph.rehydrate(identities, edges)

        logger.info(
            "Resolution complete: engine=%s components_merged=%d entities=%d",
            engine.name,
            merged,
            len(identities),
        )
        return ResolutionResponse(
            entities_total=len(identities),
            components_merged=merged,
            links_processed=len(links),
            psi_engine=engine.name,
        )

    async def list_entities(self, params: PageParams) -> Page[dict[str, object]]:
        identities, total = await self._identities.list_page(params)
        items = [
            EntityResponse.from_identity(i).model_dump() for i in identities
        ]
        return build_page(items, total, params)

    async def profile(self, anonymous_id: str) -> dict[str, object]:
        identity = await self._identities.get_with_links(anonymous_id)
        if identity is None:
            raise EntityNotFoundError(anonymous_id)
        bank_ids = {lk.bank_id for lk in identity.links}
        return {
            "id": identity.id,
            "component_size": identity.component_size,
            "bank_count": len(bank_ids),
            "link_count": len(identity.links),
            "has_encrypted_risk": identity.risk_ct is not None,
            "created_at": identity.created_at.isoformat(),
        }

    async def merge(
        self, anonymous_id: str, request: EntityMergeRequest
    ) -> ResolutionResponse:
        """Analyst correction: fold ``other_id`` into ``anonymous_id``."""

        canonical = await self._identities.get(anonymous_id)
        other = await self._identities.get(request.other_id)
        if canonical is None:
            raise EntityNotFoundError(anonymous_id)
        if other is None:
            raise EntityNotFoundError(request.other_id)
        await self._identities.reassign_links(other.id, canonical.id)
        await self._edges.reassign_endpoint(other.id, canonical.id)
        await self._identities.delete_many([other.id])
        await self._identities.set_attributes(
            canonical.id, component_size=canonical.component_size + other.component_size
        )
        await self._rehydrate()
        return ResolutionResponse(
            entities_total=await self._identities.count(),
            components_merged=1,
            links_processed=0,
            psi_engine="manual-merge",
        )

    async def split(
        self, anonymous_id: str, request: EntitySplitRequest
    ) -> ResolutionResponse:
        """Analyst correction: detach one bank link into a fresh identity."""

        identity = await self._identities.get(anonymous_id)
        if identity is None:
            raise EntityNotFoundError(anonymous_id)
        new_identity = await self._identities.create()
        moved = await self._identities.move_link(
            request.bank_id, request.local_ref_token, new_identity.id
        )
        if not moved:
            await self._identities.delete_many([new_identity.id])
            raise EntityNotFoundError(request.local_ref_token)
        await self._identities.set_attributes(
            anonymous_id, component_size=max(1, identity.component_size - 1)
        )
        await self._rehydrate()
        return ResolutionResponse(
            entities_total=await self._identities.count(),
            components_merged=0,
            links_processed=1,
            psi_engine="manual-split",
        )

    async def _rehydrate(self) -> None:
        identities = await self._identities.list_all()
        edges = await self._edges.list_all()
        self._graph.rehydrate(identities, edges)

    async def _apply_merges(self, uf: UnionFind) -> int:
        """Repoint links/edges to a canonical id per component; prune the rest."""

        merged_components = 0
        for component in uf.components():
            if len(component) < 2:
                continue
            canonical = min(component)  # stable, deterministic choice
            others = [cid for cid in component if cid != canonical]
            for old_id in others:
                await self._identities.reassign_links(old_id, canonical)
                await self._edges.reassign_endpoint(old_id, canonical)
            await self._identities.delete_many(others)
            await self._identities.set_attributes(
                canonical, component_size=len(component)
            )
            merged_components += 1
        return merged_components


__all__ = ["ResolutionService"]
