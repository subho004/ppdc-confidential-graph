"""One-click demo pipeline (plan §1, §9 demo/run).

Executes the full consortium loop end to end: generate → seed → resolve →
graph → encrypt → flag → propagate → DP analytics → validate. Ground-truth
labels are used **only** here for seeding known fraud and reporting metrics
(invariant I2); they never enter the production code path.
"""

from __future__ import annotations

from app.core.config import settings
from app.core.logging import get_logger
from app.repositories.bank_repo import BankRepository
from app.repositories.identity_repo import IdentityRepository
from app.schemas.consortium import (
    DatasetGenerateRequest,
    DemoRunResponse,
    FraudReportCreate,
    PropagationRunRequest,
)
from app.services.analytics_service import AnalyticsService
from app.services.dataset_service import DatasetService
from app.services.fraud_service import FraudService
from utils.csvio import read_json
from utils.hashing import hmac_token

logger = get_logger(__name__)


class DemoService:
    """Orchestrate the full demonstration scenario."""

    def __init__(
        self,
        dataset_service: DatasetService,
        fraud_service: FraudService,
        analytics_service: AnalyticsService,
        bank_repo: BankRepository,
        identity_repo: IdentityRepository,
    ) -> None:
        self._datasets = dataset_service
        self._fraud = fraud_service
        self._analytics = analytics_service
        self._banks = bank_repo
        self._identities = identity_repo

    async def run(self, request: DatasetGenerateRequest) -> DemoRunResponse:
        self._datasets.generate(request)
        seed = await self._datasets.seed()

        truth_ids, seed_ids = await self._seed_fraud_from_ground_truth()

        propagation = await self._fraud.run_propagation(
            PropagationRunRequest(algorithm="diffusion", top_k=50)
        )
        analytics = await self._analytics.summary("demo")

        from demo.validation import evaluate

        top_ids = [n.node_id for n in propagation.top]
        metrics = evaluate(top_ids, truth_ids, seed_ids)

        logger.info(
            "Demo run complete entities=%d seeds=%d truth=%d",
            seed.entities_total,
            len(seed_ids),
            len(truth_ids),
        )
        return DemoRunResponse(
            banks=seed.banks_loaded,
            records=seed.records_loaded,
            entities=seed.entities_total,
            edges=seed.edges_loaded,
            propagation_run_id=propagation.run_id,
            flagged_top=propagation.top[:20],
            analytics=analytics,
            validation=metrics,
        )

    async def _seed_fraud_from_ground_truth(self) -> tuple[set[str], set[str]]:
        """Map planted labels to anonymous IDs and flag the seed entities."""

        path = settings.path(settings.datasets_dir) / "ground_truth.json"
        if not path.exists():
            return set(), set()
        truth = read_json(path)
        entries = truth.get("fraud_entities", []) if isinstance(truth, dict) else []

        code_to_id = {b.code: b.id for b in await self._banks.list_active()}
        truth_ids: set[str] = set()
        seed_ids: set[str] = set()
        for entry in entries:
            bank_id = code_to_id.get(entry.get("bank_code"))
            if bank_id is None:
                continue
            ref_token = hmac_token("ref", entry.get("local_ref", ""))
            link = await self._identities.find_link_by_ref(bank_id, ref_token)
            if link is None:
                continue
            truth_ids.add(link.anonymous_id)
            if entry.get("is_seed"):
                seed_ids.add(link.anonymous_id)
                await self._fraud.report(
                    FraudReportCreate(
                        anonymous_id=link.anonymous_id,
                        report_type=entry.get("scenario", "Fraud"),
                    )
                )
        return truth_ids, seed_ids


__all__ = ["DemoService"]
