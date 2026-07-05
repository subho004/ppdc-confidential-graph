"""Pydantic request/response DTOs for the consortium API (plan §9).

Suffixed by purpose (`*Create` / `*Request` / `*Response`). Ingest schemas
reject anything that looks like raw PII (invariant I1) so only tokenized
records can enter the consortium.
"""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_PAN = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
_LONG_DIGITS = re.compile(r"\d{6,}")


def _looks_like_raw_pii(value: str) -> bool:
    """Heuristic: reject emails, PAN shapes, and long digit runs as raw PII."""

    return bool(_EMAIL.search(value) or _PAN.match(value) or _LONG_DIGITS.search(value))


class _ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Banks ---------------------------------------------------------------
class BankCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    code: str = Field(min_length=1, max_length=32)


class BankResponse(_ORMModel):
    id: str
    name: str
    code: str
    is_active: bool
    created_at: datetime


# --- Contributions -------------------------------------------------------
class RelationshipIn(BaseModel):
    dst_ref_token: str = Field(min_length=8, max_length=128)
    edge_type: str = Field(default="shares", max_length=32)
    strength: float = Field(default=1.0, ge=0.0, le=1.0)


class ContributionRecord(BaseModel):
    """One locally-tokenized record. All values must be opaque tokens."""

    ref_token: str = Field(min_length=8, max_length=128)
    field_tokens: dict[str, str] = Field(default_factory=dict)
    relationships: list[RelationshipIn] = Field(default_factory=list)

    @field_validator("field_tokens")
    @classmethod
    def _reject_raw_pii(cls, value: dict[str, str]) -> dict[str, str]:
        for field, token in value.items():
            if _HEX64.match(token):
                continue  # a proper 64-char hex HMAC token
            if _looks_like_raw_pii(token):
                raise ValueError(
                    f"field '{field}' looks like raw PII; submit HMAC tokens only"
                )
            raise ValueError(f"field '{field}' must be a 64-char hex HMAC token")
        return value


class ContributionCreate(BaseModel):
    source: str = Field(default="api", pattern="^(api|seed)$")
    records: list[ContributionRecord] = Field(min_length=1)


class SimulatedRelationship(BaseModel):
    """A relationship to another local ref in the same simulated batch."""

    dst_local_ref: str = Field(min_length=1, max_length=128)
    edge_type: str = Field(default="shares", max_length=32)
    strength: float = Field(default=1.0, ge=0.0, le=1.0)


class SimulatedRecord(BaseModel):
    """A raw record submitted *as a bank* — tokenized at the bank boundary.

    This models the bank's local tokenization step (the same one seeding does):
    raw field values are HMAC-tokenized server-side and the raw values are never
    stored (invariant I1). It exists so the dashboard can simulate each bank as
    a distinct input source without auth.
    """

    local_ref: str = Field(min_length=1, max_length=128)
    pan: str | None = None
    aadhaar: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    relationships: list[SimulatedRelationship] = Field(default_factory=list)


class SimulatedContributionCreate(BaseModel):
    records: list[SimulatedRecord] = Field(min_length=1, max_length=2000)


class ContributionResponse(BaseModel):
    batch_id: str
    bank_id: str
    record_count: int
    token_count: int
    status: str


class BatchStatusResponse(_ORMModel):
    id: str
    bank_id: str
    source: str
    record_count: int
    status: str
    created_at: datetime


# --- Entities ------------------------------------------------------------
class EntityResolveRequest(BaseModel):
    use_fuzzy: bool = True
    psi_engine: str = Field(default="ecdh", pattern="^(ecdh|hmac)$")


class ResolutionResponse(BaseModel):
    entities_total: int
    components_merged: int
    links_processed: int
    psi_engine: str


class EntityResponse(_ORMModel):
    id: str
    component_size: int
    has_encrypted_risk: bool
    created_at: datetime

    @classmethod
    def from_identity(cls, identity: object) -> "EntityResponse":
        return cls(
            id=getattr(identity, "id"),
            component_size=getattr(identity, "component_size"),
            has_encrypted_risk=getattr(identity, "risk_ct") is not None,
            created_at=getattr(identity, "created_at"),
        )


class EntityMergeRequest(BaseModel):
    other_id: str = Field(min_length=8, max_length=64)


class EntitySplitRequest(BaseModel):
    bank_id: str = Field(min_length=8, max_length=64)
    local_ref_token: str = Field(min_length=8, max_length=128)


# --- Graph ---------------------------------------------------------------
class GraphNode(BaseModel):
    id: str
    node_type: str


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    edge_type: str
    relationship_strength: float


class NeighborhoodResponse(BaseModel):
    center: str
    hops: int
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class GraphStatsResponse(BaseModel):
    nodes: int
    edges: int
    node_types: dict[str, int]
    edge_types: dict[str, int]


class EdgeAddRequest(BaseModel):
    src_id: str = Field(min_length=8, max_length=64)
    dst_id: str = Field(min_length=8, max_length=64)
    edge_type: str = Field(default="shares", max_length=32)
    relationship_strength: float = Field(default=1.0, ge=0.0, le=1.0)


class EdgeResponse(BaseModel):
    id: str
    src_id: str
    dst_id: str
    edge_type: str
    relationship_strength: float


# --- Fraud & queries -----------------------------------------------------
class FraudReportCreate(BaseModel):
    anonymous_id: str = Field(min_length=8, max_length=64)
    report_type: str = Field(default="Fraud", max_length=32)
    reported_by_bank: str | None = None


class FraudReportResponse(_ORMModel):
    id: str
    anonymous_id: str
    report_type: str
    reported_by_bank: str | None
    created_at: datetime


class PropagationRunRequest(BaseModel):
    algorithm: str = Field(default="diffusion", pattern="^(pagerank|diffusion)$")
    damping: float = Field(default=0.85, gt=0.0, lt=1.0)
    decay: float = Field(default=0.6, gt=0.0, le=1.0)
    max_hops: int = Field(default=4, ge=1, le=10)
    top_k: int = Field(default=20, ge=1, le=200)


class ScoredNode(BaseModel):
    node_id: str
    score: float


class PropagationRunResponse(BaseModel):
    run_id: str
    algorithm: str
    seed_count: int
    scored_nodes: int
    top: list[ScoredNode]


class RiskQueryRequest(BaseModel):
    anonymous_id: str = Field(min_length=8, max_length=64)
    consumer: str = Field(default="analyst", max_length=64)


class RiskQueryResponse(BaseModel):
    anonymous_id: str
    risk_score: float
    exposure: float
    decrypted: bool


# --- Analytics (DP) ------------------------------------------------------
class AnalyticsSummaryResponse(BaseModel):
    consumer: str
    total_entities_noisy: float
    flagged_entities_noisy: float
    epsilon_spent_query: float
    epsilon_remaining: float
    mechanism: str


class RegionStat(BaseModel):
    region: str
    flagged_count_noisy: float


class RegionStatsResponse(BaseModel):
    consumer: str
    regions: list[RegionStat]
    epsilon_remaining: float


class BudgetStatusResponse(BaseModel):
    consumer: str
    rho_spent: float
    epsilon_spent: float
    epsilon_cap: float
    epsilon_remaining: float
    delta: float


# --- Datasets / admin / demo --------------------------------------------
class DatasetGenerateRequest(BaseModel):
    banks: int = Field(default=5, ge=1, le=50)
    customers: int = Field(default=2000, ge=10, le=50000)
    seed: int = Field(default=7, ge=0)


class DatasetFileInfo(BaseModel):
    name: str
    rows: int


class DatasetListResponse(BaseModel):
    files: list[DatasetFileInfo]


class DatasetSeedResponse(BaseModel):
    banks_loaded: int
    records_loaded: int
    entities_total: int
    edges_loaded: int


class PruneRequest(BaseModel):
    reset_keys: bool = False


class AdminActionResponse(BaseModel):
    action: str
    detail: str


class SnapshotResponse(BaseModel):
    snapshot: str
    detail: str


class DemoRunResponse(BaseModel):
    banks: int
    records: int
    entities: int
    edges: int
    propagation_run_id: str
    flagged_top: list[ScoredNode]
    analytics: AnalyticsSummaryResponse
    validation: dict[str, float]


__all__ = [name for name in dir() if name[0].isupper()]
