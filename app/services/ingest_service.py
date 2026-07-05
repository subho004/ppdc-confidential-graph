"""PSI ingest of a contribution batch (plan §9 banks/contributions).

Each record arrives already locally-tokenized (raw PII rejected by the schema,
invariant I1). Ingest: (1) opens a tracked batch, (2) creates one anonymous
identity per local record with an encrypted zero risk attribute, (3) stores its
field tokens as PSI match material, and (4) records submitted relationships as
edges between the records' anonymous IDs. Cross-bank consolidation happens
later in resolution.
"""

from __future__ import annotations

from app.core.exceptions import BankNotFoundError
from app.core.logging import get_logger
from app.engines.he.base import HEBackend
from app.repositories.bank_repo import BankRepository
from app.repositories.contribution_repo import ContributionRepository
from app.repositories.edge_repo import EdgeRepository
from app.repositories.graph_repo import GraphRepository
from app.repositories.identity_repo import IdentityRepository
from app.schemas.consortium import (
    ContributionCreate,
    ContributionRecord,
    ContributionResponse,
    RelationshipIn,
    SimulatedContributionCreate,
    SimulatedRecord,
)
from utils.hashing import hmac_token

logger = get_logger(__name__)

_PII_FIELDS = ("pan", "aadhaar", "phone", "email", "address")


class IngestService:
    """Ingest tokenized contribution batches into the anonymous store."""

    def __init__(
        self,
        bank_repo: BankRepository,
        contribution_repo: ContributionRepository,
        identity_repo: IdentityRepository,
        edge_repo: EdgeRepository,
        graph_repo: GraphRepository,
        he_backend: HEBackend,
    ) -> None:
        self._banks = bank_repo
        self._contributions = contribution_repo
        self._identities = identity_repo
        self._edges = edge_repo
        self._graph = graph_repo
        self._he = he_backend

    async def ingest_simulated(
        self, bank_id: str, payload: SimulatedContributionCreate
    ) -> ContributionResponse:
        """Tokenize raw records at the bank boundary, then ingest them.

        Simulates a bank submitting from a local source: raw PII is HMAC-tokenized
        in process and discarded — only tokens are persisted (invariant I1).
        """

        records = [self._tokenize(record) for record in payload.records]
        return await self.ingest(
            bank_id, ContributionCreate(source="api", records=records)
        )

    @staticmethod
    def _tokenize(record: SimulatedRecord) -> ContributionRecord:
        field_tokens = {
            field: hmac_token(field, value)
            for field in _PII_FIELDS
            if (value := getattr(record, field))
        }
        relationships = [
            RelationshipIn(
                dst_ref_token=hmac_token("ref", rel.dst_local_ref),
                edge_type=rel.edge_type,
                strength=rel.strength,
            )
            for rel in record.relationships
        ]
        return ContributionRecord(
            ref_token=hmac_token("ref", record.local_ref),
            field_tokens=field_tokens,
            relationships=relationships,
        )

    async def ingest(
        self, bank_id: str, payload: ContributionCreate
    ) -> ContributionResponse:
        bank = await self._banks.get(bank_id)
        if bank is None:
            raise BankNotFoundError(bank_id)

        batch = await self._contributions.create_batch(
            bank_id, payload.source, len(payload.records)
        )
        zero_ct = self._he.encrypt(0.0)

        ref_to_identity: dict[str, str] = {}
        token_rows: list[dict[str, str | None]] = []

        # Pass 1 — create one anonymous identity per local record.
        for record in payload.records:
            link = await self._identities.find_link_by_ref(bank_id, record.ref_token)
            if link is not None:
                ref_to_identity[record.ref_token] = link.anonymous_id
                continue
            identity = await self._identities.create()
            await self._identities.set_attributes(
                identity.id, risk_ct=zero_ct, exposure_ct=zero_ct
            )
            await self._identities.add_link(
                identity.id, bank_id, record.ref_token, batch.id
            )
            self._graph.add_node(identity.id, "Customer")
            ref_to_identity[record.ref_token] = identity.id
            for field, token in record.field_tokens.items():
                token_rows.append(
                    {
                        "bank_id": bank_id,
                        "batch_id": batch.id,
                        "field": field,
                        "token": token,
                        "local_ref_token": record.ref_token,
                    }
                )

        await self._contributions.add_blinded_tokens(token_rows)

        # Pass 2 — edges between records in this batch.
        for record in payload.records:
            src = ref_to_identity.get(record.ref_token)
            if src is None:
                continue
            for rel in record.relationships:
                dst = ref_to_identity.get(rel.dst_ref_token)
                if dst is None or dst == src:
                    continue
                weight_ct = self._he.encrypt(rel.strength)
                edge = await self._edges.create(
                    src,
                    dst,
                    rel.edge_type,
                    rel.strength,
                    weight_ct=weight_ct,
                    batch_id=batch.id,
                )
                self._graph.add_edge(edge)

        await self._contributions.set_batch_status(batch, "ingested")
        logger.info(
            "Ingested batch=%s bank=%s records=%d tokens=%d",
            batch.id,
            bank_id,
            len(payload.records),
            len(token_rows),
        )
        return ContributionResponse(
            batch_id=batch.id,
            bank_id=bank_id,
            record_count=len(payload.records),
            token_count=len(token_rows),
            status="ingested",
        )


__all__ = ["IngestService"]
