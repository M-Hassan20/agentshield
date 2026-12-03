from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.models import Job
from app.jobs.schemas import JobStatusOut


class JobQueue:
    """PostgreSQL-backed queue using SELECT ... FOR UPDATE SKIP LOCKED."""

    @staticmethod
    async def enqueue(
        session: AsyncSession,
        *,
        kind: str,
        payload: dict[str, Any],
        owner_user_id: uuid.UUID | None = None,
        priority: int = 100,
        run_after: datetime | None = None,
        commit: bool = True,
    ) -> Job:
        now = datetime.now(UTC)
        stored_payload = dict(payload)
        if owner_user_id is not None and "owner_user_id" not in stored_payload:
            stored_payload["owner_user_id"] = str(owner_user_id)

        job = Job(
            kind=kind,
            payload=stored_payload,
            status="queued",
            priority=priority,
            attempts=0,
            created_at=now,
            run_after=run_after or now,
        )
        session.add(job)
        await session.flush()
        if commit:
            await session.commit()
            await session.refresh(job)
        return job

    @staticmethod
    async def claim_next(session: AsyncSession, *, worker_id: str) -> Job | None:
        now = datetime.now(UTC)
        job = await session.scalar(
            select(Job)
            .where(Job.status == "queued", Job.run_after <= now)
            .order_by(Job.priority.asc(), Job.run_after.asc())
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if job is None:
            return None

        job.status = "running"
        job.attempts = (job.attempts or 0) + 1
        job.locked_by = worker_id
        job.started_at = now
        job.heartbeat_at = now
        await session.commit()
        await session.refresh(job)
        return job

    @staticmethod
    async def heartbeat(session: AsyncSession, *, job_id: uuid.UUID, worker_id: str) -> None:
        job = await session.scalar(
            select(Job).where(Job.job_id == job_id, Job.locked_by == worker_id).with_for_update()
        )
        if job is not None and job.status == "running":
            job.heartbeat_at = datetime.now(UTC)
            await session.commit()

    @staticmethod
    async def complete(session: AsyncSession, *, job_id: uuid.UUID) -> None:
        job = await session.scalar(select(Job).where(Job.job_id == job_id).with_for_update())
        if job is not None and job.status == "running":
            job.status = "succeeded"
            job.finished_at = datetime.now(UTC)
            await session.commit()

    @staticmethod
    async def fail(session: AsyncSession, *, job_id: uuid.UUID, error: str) -> None:
        job = await session.scalar(select(Job).where(Job.job_id == job_id).with_for_update())
        if job is not None and job.status in {"queued", "running"}:
            job.status = "failed"
            job.error = error[:4000]
            job.finished_at = datetime.now(UTC)
            await session.commit()

    @staticmethod
    async def reap_timeouts(
        session: AsyncSession, *, timeout_minutes: int | None = None
    ) -> int:
        """Mark running jobs with stale heartbeats as timed_out (NFR-025).

        Queued jobs that have not started are never timed out.
        """
        minutes = (
            timeout_minutes
            if timeout_minutes is not None
            else get_settings().job_heartbeat_timeout_minutes
        )
        now = datetime.now(UTC)
        cutoff = now - timedelta(minutes=minutes)
        last_activity = func.coalesce(Job.heartbeat_at, Job.started_at, Job.created_at)
        stuck_jobs = (
            await session.scalars(
                select(Job)
                .where(Job.status == "running", last_activity <= cutoff)
                .with_for_update(skip_locked=True)
            )
        ).all()

        for job in stuck_jobs:
            job.status = "timed_out"
            job.finished_at = now
            job.error = f"Job timed out after {minutes} minute(s) without a worker heartbeat."

        if stuck_jobs:
            await session.commit()
        return len(stuck_jobs)

    @staticmethod
    async def get_job_or_404(
        session: AsyncSession,
        job_id: uuid.UUID,
        *,
        caller_user_id: uuid.UUID | None = None,
        is_admin: bool = False,
    ) -> JobStatusOut:
        job = await session.scalar(select(Job).where(Job.job_id == job_id))
        if job is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"Job '{job_id}' was not found.",
                corrective_action="Verify the job_id returned when the background task was queued.",
            )

        if not is_admin and caller_user_id is not None and isinstance(job.payload, dict):
            owner_ref = job.payload.get("owner_user_id") or job.payload.get("requested_by")
            if owner_ref is not None and str(owner_ref) != str(caller_user_id):
                raise ApiError(
                    status_code=404,
                    code="not_found",
                    message=f"Job '{job_id}' was not found.",
                    corrective_action="Verify the job_id returned when the background task was queued.",
                )
        return JobStatusOut.model_validate(job)
