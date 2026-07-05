"""Authorized exact risk lookup (plan §9 queries).

This is the *operational* path: an authorized consumer gets the exact decrypted
risk for one entity. Decryption happens only here, only in the key-holder
backend, and every call is written to the audit log (invariant I4).
"""

from __future__ import annotations

from app.core.exceptions import EntityNotFoundError
from app.core.logging import get_logger
from app.engines.he.base import HEBackend
from app.repositories.audit_repo import AuditRepository
from app.repositories.identity_repo import IdentityRepository
from app.schemas.consortium import RiskQueryRequest, RiskQueryResponse

logger = get_logger(__name__)


class QueryService:
    """Exact, access-logged per-entity risk decryption."""

    def __init__(
        self,
        identity_repo: IdentityRepository,
        audit_repo: AuditRepository,
        he_backend: HEBackend,
    ) -> None:
        self._identities = identity_repo
        self._audit = audit_repo
        self._he = he_backend

    async def risk_lookup(self, request: RiskQueryRequest) -> RiskQueryResponse:
        identity = await self._identities.get(request.anonymous_id)
        if identity is None:
            raise EntityNotFoundError(request.anonymous_id)

        risk = self._he.decrypt(identity.risk_ct) if identity.risk_ct else 0.0
        exposure = (
            self._he.decrypt(identity.exposure_ct) if identity.exposure_ct else 0.0
        )
        await self._audit.record(
            "exact-query",
            consumer=request.consumer,
            target_ref=request.anonymous_id,
        )
        logger.info(
            "Authorized risk lookup entity=%s consumer=%s",
            request.anonymous_id,
            request.consumer,
        )
        return RiskQueryResponse(
            anonymous_id=request.anonymous_id,
            risk_score=round(max(0.0, risk), 6),
            exposure=round(max(0.0, exposure), 6),
            decrypted=True,
        )


__all__ = ["QueryService"]
