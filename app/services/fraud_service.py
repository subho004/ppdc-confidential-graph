"""Fraud reporting and risk propagation (plan §6.4, §9 fraud).

Reports seed the propagation engines. A run computes per-node fraud-proximity
scores over the anonymous graph and writes the results back as **encrypted**
risk attributes on each identity (invariant I4 — only the key-holder can later
decrypt them via an authorized query).
"""

from __future__ import annotations

import json

from app.core.exceptions import EntityNotFoundError
from app.core.logging import get_logger
from app.engines.graph.diffusion import DiffusionPropagation
from app.engines.graph.pagerank import PageRankPropagation
from app.engines.he.base import HEBackend
from app.repositories.graph_repo import GraphRepository
from app.repositories.identity_repo import IdentityRepository
from app.repositories.job_repo import JobRepository
from app.schemas.consortium import (
    FraudReportCreate,
    FraudReportResponse,
    PropagationRunRequest,
    PropagationRunResponse,
    ScoredNode,
)
from utils.pagination import Page, PageParams, build_page

logger = get_logger(__name__)


class FraudService:
    """Flag entities and propagate risk across the graph."""

    def __init__(
        self,
        job_repo: JobRepository,
        identity_repo: IdentityRepository,
        graph_repo: GraphRepository,
        he_backend: HEBackend,
    ) -> None:
        self._jobs = job_repo
        self._identities = identity_repo
        self._graph = graph_repo
        self._he = he_backend

    async def report(self, payload: FraudReportCreate) -> FraudReportResponse:
        if await self._identities.get(payload.anonymous_id) is None:
            raise EntityNotFoundError(payload.anonymous_id)
        report = await self._jobs.create_report(
            payload.anonymous_id, payload.report_type, payload.reported_by_bank
        )
        logger.info(
            "Fraud report id=%s type=%s", report.id, payload.report_type
        )
        return FraudReportResponse.model_validate(report)

    async def list_reports(self, params: PageParams) -> Page[FraudReportResponse]:
        reports, total = await self._jobs.list_reports(params)
        return build_page(
            [FraudReportResponse.model_validate(r) for r in reports], total, params
        )

    async def run_propagation(
        self, request: PropagationRunRequest
    ) -> PropagationRunResponse:
        reports = await self._jobs.all_reports()
        seeds = {r.anonymous_id: 1.0 for r in reports}

        graph = self._graph.graph
        if request.algorithm == "pagerank":
            engine: PageRankPropagation | DiffusionPropagation = PageRankPropagation()
            scores = engine.propagate(graph, seeds, damping=request.damping)
        else:
            engine = DiffusionPropagation()
            scores = engine.propagate(
                graph, seeds, decay=request.decay, max_hops=request.max_hops
            )

        await self._persist_encrypted_scores(scores)

        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        top = [
            ScoredNode(node_id=n, score=round(s, 6))
            for n, s in ranked[: request.top_k]
            if s > 0
        ]
        params_json = json.dumps(
            {
                "algorithm": request.algorithm,
                "damping": request.damping,
                "decay": request.decay,
                "max_hops": request.max_hops,
            }
        )
        metrics_json = json.dumps(
            {"scored_nodes": sum(1 for s in scores.values() if s > 0)}
        )
        run = await self._jobs.create_run(
            engine.name, params_json, len(seeds), metrics_json
        )
        logger.info(
            "Propagation run=%s engine=%s seeds=%d", run.id, engine.name, len(seeds)
        )
        return PropagationRunResponse(
            run_id=run.id,
            algorithm=engine.name,
            seed_count=len(seeds),
            scored_nodes=sum(1 for s in scores.values() if s > 0),
            top=top,
        )

    async def run_history(self, params: PageParams) -> Page[dict[str, object]]:
        runs, total = await self._jobs.list_runs(params)
        items: list[dict[str, object]] = [
            {
                "id": r.id,
                "algorithm": r.algorithm,
                "seed_count": r.seed_count,
                "params": json.loads(r.params_json),
                "metrics": json.loads(r.metrics_json),
                "started_at": r.started_at.isoformat(),
            }
            for r in runs
        ]
        return build_page(items, total, params)

    async def _persist_encrypted_scores(self, scores: dict[str, float]) -> None:
        """Store each node's risk as an HE ciphertext (only key-holder decrypts)."""

        for node_id, score in scores.items():
            if score <= 0:
                continue
            if await self._identities.get(node_id) is None:
                continue
            await self._identities.set_attributes(
                node_id, risk_ct=self._he.encrypt(float(score))
            )


__all__ = ["FraudService"]
