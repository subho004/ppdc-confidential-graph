"""Data access for propagation runs, pipeline jobs, and fraud reports."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.consortium import FraudReport, PipelineJob, PropagationRun
from utils.pagination import PageParams


def _now() -> datetime:
    return datetime.now(timezone.utc)


class JobRepository:
    """Persistence for run/job tracking and fraud reports."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_run(
        self, algorithm: str, params_json: str, seed_count: int, metrics_json: str
    ) -> PropagationRun:
        run = PropagationRun(
            algorithm=algorithm,
            params_json=params_json,
            seed_count=seed_count,
            metrics_json=metrics_json,
            status="completed",
            finished_at=_now(),
        )
        self._session.add(run)
        await self._session.flush()
        return run

    async def list_runs(self, params: PageParams) -> tuple[list[PropagationRun], int]:
        total = (
            await self._session.scalar(select(func.count()).select_from(PropagationRun))
            or 0
        )
        result = await self._session.execute(
            select(PropagationRun)
            .order_by(PropagationRun.started_at.desc())
            .offset(params.offset)
            .limit(params.limit)
        )
        return list(result.scalars().all()), total

    async def create_job(self, stage: str, status: str, metrics_json: str) -> PipelineJob:
        job = PipelineJob(
            stage=stage, status=status, metrics_json=metrics_json, finished_at=_now()
        )
        self._session.add(job)
        await self._session.flush()
        return job

    async def create_report(
        self, anonymous_id: str, report_type: str, reported_by_bank: str | None
    ) -> FraudReport:
        report = FraudReport(
            anonymous_id=anonymous_id,
            report_type=report_type,
            reported_by_bank=reported_by_bank,
        )
        self._session.add(report)
        await self._session.flush()
        return report

    async def list_reports(self, params: PageParams) -> tuple[list[FraudReport], int]:
        total = (
            await self._session.scalar(select(func.count()).select_from(FraudReport))
            or 0
        )
        result = await self._session.execute(
            select(FraudReport)
            .order_by(FraudReport.created_at.desc())
            .offset(params.offset)
            .limit(params.limit)
        )
        return list(result.scalars().all()), total

    async def all_reports(self) -> list[FraudReport]:
        result = await self._session.execute(select(FraudReport))
        return list(result.scalars().all())


__all__ = ["JobRepository"]
