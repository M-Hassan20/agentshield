from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.breaker_policy.schemas import (
    PaginatedBreakerEventsOut,
    PolicyCreateRequest,
    PolicyVersionOut,
    SignedPolicySnapshotOut,
)
from app.breaker_policy.service import PolicyService, TripRecorder
from app.core.db import get_db_session
from app.core.errors import ApiError
from app.platform.api import (
    AuthenticatedSession,
    IngestionPrincipal,
    require_agent_or_service_principal,
    require_session_user,
)

router = APIRouter()


@router.get(
    "/api/v1/agents/{agent_id}/policies",
    response_model=list[PolicyVersionOut],
    tags=["breaker-policy"],
)
async def list_agent_policies(
    agent_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[PolicyVersionOut]:
    return await PolicyService.list_versions(
        session, agent_id, owner_user_id=principal.user_id
    )


@router.post(
    "/api/v1/agents/{agent_id}/policies",
    response_model=PolicyVersionOut,
    status_code=status.HTTP_201_CREATED,
    tags=["breaker-policy"],
)
async def create_agent_policy(
    agent_id: uuid.UUID,
    payload: PolicyCreateRequest,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> PolicyVersionOut:
    return await PolicyService.save_new_version(
        session,
        agent_id=agent_id,
        payload=payload,
        actor_user_id=principal.user_id,
    )


@router.post(
    "/api/v1/agents/{agent_id}/policies/{version}/restore",
    response_model=PolicyVersionOut,
    status_code=status.HTTP_201_CREATED,
    tags=["breaker-policy"],
)
async def restore_agent_policy(
    agent_id: uuid.UUID,
    version: int,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> PolicyVersionOut:
    return await PolicyService.restore_version(
        session,
        agent_id=agent_id,
        version_to_restore=version,
        actor_user_id=principal.user_id,
    )


@router.get(
    "/api/v1/agents/{agent_id}/policy-snapshot",
    response_model=SignedPolicySnapshotOut,
    tags=["breaker-policy"],
)
async def get_agent_policy_snapshot(
    agent_id: uuid.UUID,
    principal: IngestionPrincipal = Depends(require_agent_or_service_principal),
    session: AsyncSession = Depends(get_db_session),
) -> SignedPolicySnapshotOut:
    if principal.kind == "agent_key" and principal.agent_id != agent_id:
        raise ApiError(
            status_code=403,
            code="forbidden",
            message="Agent API key is not authorized to read another agent's policy snapshot.",
            corrective_action="Request the policy snapshot matching the authenticated agent_id.",
        )
    return await PolicyService.get_active_signed_snapshot(session, agent_id)


@router.get(
    "/api/v1/breaker-events",
    response_model=PaginatedBreakerEventsOut,
    tags=["breaker-policy"],
)
async def list_breaker_events(
    agent_id: uuid.UUID | None = Query(default=None),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedBreakerEventsOut:
    return await TripRecorder.list_trips(
        session,
        owner_user_id=principal.user_id,
        agent_id=agent_id,
        from_time=from_time,
        to_time=to_time,
        page=page,
        size=size,
    )
