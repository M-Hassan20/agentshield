from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import signal
import socket
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import dispose_engine, get_session_factory
from app.core.logging import configure_logging
from app.jobs.api import JobQueue
from app.tracing.api import RunAssembler

logger = logging.getLogger(__name__)

JobHandler = Callable[[AsyncSession, dict[str, Any]], Awaitable[None]]


async def _handle_run_sweeper(session: AsyncSession, _payload: dict[str, Any]) -> None:
    swept = await RunAssembler.sweep_inactive_runs(session)
    logger.info("Run inactivity sweeper completed", extra={"structured": {"swept_runs": swept}})


async def _handle_retention(session: AsyncSession, payload: dict[str, Any]) -> None:
    days = int(payload["retention_days"]) if "retention_days" in payload else None
    purged = await RunAssembler.purge_expired_runs(session, retention_days=days)
    logger.info("Retention job completed", extra={"structured": {"purged_runs": purged}})


JOB_HANDLERS: dict[str, JobHandler] = {
    "run_sweeper": _handle_run_sweeper,
    "retention": _handle_retention,
}


async def process_one_job(worker_id: str) -> bool:
    factory = get_session_factory()
    async with factory() as session:
        job = await JobQueue.claim_next(session, worker_id=worker_id)
        if job is None:
            return False

    handler = JOB_HANDLERS.get(job.kind)
    async with factory() as exec_session:
        if handler is None:
            await JobQueue.fail(
                exec_session,
                job_id=job.job_id,
                error=f"No registered worker handler for job kind '{job.kind}'.",
            )
            return True

        try:
            await handler(exec_session, job.payload)
            await JobQueue.complete(exec_session, job_id=job.job_id)
        except Exception as exc:
            logger.exception("Background job %s (%s) failed", job.job_id, job.kind, exc_info=exc)
            await JobQueue.fail(exec_session, job_id=job.job_id, error=str(exc))
    return True


async def run_worker_loop(stop_event: asyncio.Event) -> None:
    worker_id = f"{socket.gethostname()}-{os.getpid()}"
    factory = get_session_factory()
    logger.info("AgentShield background worker started", extra={"structured": {"worker_id": worker_id}})

    last_maintenance = 0.0
    loop = asyncio.get_running_loop()

    while not stop_event.is_set():
        now = loop.time()
        if now - last_maintenance >= 15.0:
            async with factory() as maint_session:
                await JobQueue.reap_timeouts(maint_session)
                await RunAssembler.sweep_inactive_runs(maint_session)
            last_maintenance = now

        processed = await process_one_job(worker_id)
        if not processed:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop_event.wait(), timeout=1.5)

    await dispose_engine()
    logger.info("AgentShield background worker stopped", extra={"structured": {"worker_id": worker_id}})


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    stop_event = asyncio.Event()

    def _signal_handler(*_args: object) -> None:
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(ValueError):
            signal.signal(sig, _signal_handler)

    asyncio.run(run_worker_loop(stop_event))


if __name__ == "__main__":
    main()
