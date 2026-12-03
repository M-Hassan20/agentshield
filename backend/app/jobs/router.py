from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db_session
from app.jobs.schemas import JobStatusOut
from app.jobs.service import JobQueue
from app.platform.api import AuthenticatedSession, require_session_user

router = APIRouter()


@router.get("/api/v1/jobs/{job_id}", response_model=JobStatusOut, tags=["jobs"])
async def get_job_status(
    job_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> JobStatusOut:
    return await JobQueue.get_job_or_404(
        session,
        job_id,
        caller_user_id=principal.user_id,
        is_admin=principal.is_admin,
    )
