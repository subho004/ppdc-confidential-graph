"""SQLAlchemy ORM models for the anonymous consortium store (plan §8).

Every column is PII-free (invariant I1): only HMAC/blinded tokens, anonymous
UUIDs, ciphertext blobs, and bookkeeping. All models live in this single
module because ``app/`` uses namespace packages (no ``__init__.py``); importing
it registers everything on ``Base.metadata``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def _uuid() -> str:
    return str(uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Bank(Base):
    __tablename__ = "banks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=_now, server_default=func.now())

    batches: Mapped[list[ContributionBatch]] = relationship(
        back_populates="bank", cascade="all, delete-orphan"
    )

    __table_args__ = (UniqueConstraint("code", name="uq_banks_code"),)


class ContributionBatch(Base):
    __tablename__ = "contribution_batches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    bank_id: Mapped[str] = mapped_column(
        ForeignKey("banks.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(16), default="api")  # seed | api
    record_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="received")
    created_at: Mapped[datetime] = mapped_column(default=_now, server_default=func.now())

    bank: Mapped[Bank] = relationship(back_populates="batches")

    __table_args__ = (Index("ix_contribution_batches_bank_id", "bank_id"),)


class AnonymousIdentity(Base):
    __tablename__ = "anonymous_identities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    component_size: Mapped[int] = mapped_column(Integer, default=1)
    risk_ct: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    exposure_ct: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=_now, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        default=_now, onupdate=_now, server_default=func.now()
    )

    links: Mapped[list[IdentityBankLink]] = relationship(
        back_populates="identity", cascade="all, delete-orphan"
    )


class IdentityBankLink(Base):
    __tablename__ = "identity_bank_links"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    anonymous_id: Mapped[str] = mapped_column(
        ForeignKey("anonymous_identities.id", ondelete="CASCADE"), nullable=False
    )
    bank_id: Mapped[str] = mapped_column(
        ForeignKey("banks.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[str | None] = mapped_column(
        ForeignKey("contribution_batches.id", ondelete="CASCADE"), nullable=True
    )
    local_ref_token: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=_now, server_default=func.now())

    identity: Mapped[AnonymousIdentity] = relationship(back_populates="links")

    __table_args__ = (
        Index("ix_identity_bank_links_anonymous_id", "anonymous_id"),
        Index("ix_identity_bank_links_bank_id", "bank_id"),
        UniqueConstraint(
            "bank_id", "local_ref_token", name="uq_identity_bank_links_bank_ref"
        ),
    )


class BlindedToken(Base):
    """PSI match material: deterministic tokens, deduped per (bank, field)."""

    __tablename__ = "blinded_tokens"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    bank_id: Mapped[str] = mapped_column(
        ForeignKey("banks.id", ondelete="CASCADE"), nullable=False
    )
    batch_id: Mapped[str | None] = mapped_column(
        ForeignKey("contribution_batches.id", ondelete="CASCADE"), nullable=True
    )
    field: Mapped[str] = mapped_column(String(32), nullable=False)
    token: Mapped[str] = mapped_column(String(128), nullable=False)
    local_ref_token: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=_now, server_default=func.now())

    __table_args__ = (
        Index("ix_blinded_tokens_token", "token"),
        UniqueConstraint(
            "bank_id",
            "field",
            "token",
            "local_ref_token",
            name="uq_blinded_tokens_bank_field_token",
        ),
    )


class EdgeRecord(Base):
    """Relational source of truth for the in-memory graph."""

    __tablename__ = "edge_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    src_id: Mapped[str] = mapped_column(String(64), nullable=False)
    dst_id: Mapped[str] = mapped_column(String(64), nullable=False)
    edge_type: Mapped[str] = mapped_column(String(32), nullable=False)
    relationship_strength: Mapped[float] = mapped_column(Float, default=1.0)
    weight_ct: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    batch_id: Mapped[str | None] = mapped_column(
        ForeignKey("contribution_batches.id", ondelete="CASCADE"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(default=_now, server_default=func.now())

    __table_args__ = (
        Index("ix_edge_records_src_id", "src_id"),
        Index("ix_edge_records_dst_id", "dst_id"),
        Index("ix_edge_records_batch_id", "batch_id"),
    )


class FraudReport(Base):
    __tablename__ = "fraud_reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    anonymous_id: Mapped[str] = mapped_column(String(36), nullable=False)
    report_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reported_by_bank: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=_now, server_default=func.now())

    __table_args__ = (Index("ix_fraud_reports_anonymous_id", "anonymous_id"),)


class PropagationRun(Base):
    __tablename__ = "propagation_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    algorithm: Mapped[str] = mapped_column(String(48), nullable=False)
    params_json: Mapped[str] = mapped_column(String(1024), default="{}")
    seed_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="completed")
    metrics_json: Mapped[str] = mapped_column(String(4096), default="{}")
    started_at: Mapped[datetime] = mapped_column(default=_now, server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(nullable=True)


class PipelineJob(Base):
    __tablename__ = "pipeline_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    stage: Mapped[str] = mapped_column(String(48), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="completed")
    metrics_json: Mapped[str] = mapped_column(String(4096), default="{}")
    started_at: Mapped[datetime] = mapped_column(default=_now, server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(nullable=True)


class PrivacyBudget(Base):
    """Persisted per-consumer privacy ledger (invariant I3)."""

    __tablename__ = "privacy_budget"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    consumer: Mapped[str] = mapped_column(String(64), nullable=False)
    rho_spent: Mapped[float] = mapped_column(Float, default=0.0)
    epsilon_cap: Mapped[float] = mapped_column(Float, default=5.0)
    delta: Mapped[float] = mapped_column(Float, default=1e-6)
    updated_at: Mapped[datetime] = mapped_column(
        default=_now, onupdate=_now, server_default=func.now()
    )

    __table_args__ = (UniqueConstraint("consumer", name="uq_privacy_budget_consumer"),)


class AuditEntry(Base):
    """Audit log for decrypt / exact-query / prune actions (no PII)."""

    __tablename__ = "audit_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    consumer: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=_now, server_default=func.now())


__all__ = [
    "Bank",
    "ContributionBatch",
    "AnonymousIdentity",
    "IdentityBankLink",
    "BlindedToken",
    "EdgeRecord",
    "FraudReport",
    "PropagationRun",
    "PipelineJob",
    "PrivacyBudget",
    "AuditEntry",
]
