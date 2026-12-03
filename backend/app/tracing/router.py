from __future__ import annotations

import json
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db_session
from app.core.errors import ApiError
from app.platform.api import (
    AuthenticatedSession,
    IngestionPrincipal,
    require_admin_user,
    require_agent_or_service_principal,
    require_session_user,
)
from app.tracing.schemas import (
    EventBatchRequest,
    IngestBatchResponse,
    MetricsSummaryOut,
    MetricsTrendsOut,
    PaginatedDiagnosticsOut,
    PaginatedEventsOut,
    PaginatedRunsOut,
    RunDetailOut,
    RunPinUpdateRequest,
    RunSummaryOut,
)
from app.tracing.service import IngestionService, TraceQueryService

router = APIRouter()


@router.post(
    "/api/v1/ingest/events",
    response_model=IngestBatchResponse,
    tags=["tracing"],
)
async def ingest_events(
    request: Request,
    principal: IngestionPrincipal = Depends(require_agent_or_service_principal),
    session: AsyncSession = Depends(get_db_session),
) -> IngestBatchResponse:
    settings = get_settings()
    raw_body = await request.body()
    if len(raw_body) > settings.event_batch_max_bytes:
        raise ApiError(
            status_code=413,
            code="batch_too_large",
            message=f"Batch body size ({len(raw_body)} bytes) exceeds {settings.event_batch_max_bytes} bytes.",
            corrective_action=f"Split event payloads into batches under {settings.event_batch_max_bytes} bytes.",
        )

    try:
        parsed_json = json.loads(raw_body)
    except ValueError as exc:
        raise ApiError(
            status_code=400,
            code="invalid_input",
            message="Request body is not valid UTF-8 JSON.",
            corrective_action="Serialize the event batch as valid JSON before submitting.",
        ) from exc

    try:
        batch = EventBatchRequest.model_validate(parsed_json)
    except ValidationError as exc:
        raise ApiError(
            status_code=422,
            code="validation_failed",
            message="Event batch envelope failed validation.",
            corrective_action="Provide {'schema_version': 'v1', 'events': [...]} with no extra envelope keys.",
            details=[
                {"field": ".".join(str(p) for p in e.get("loc", [])), "reason": e.get("msg")}
                for e in exc.errors()
            ],
        ) from exc

    return await IngestionService.ingest_batch(session, batch=batch, principal=principal)


@router.get("/api/v1/runs", response_model=PaginatedRunsOut, tags=["tracing"])
async def list_runs(
    agent_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    q: str | None = Query(default=None, max_length=256),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedRunsOut:
    return await TraceQueryService.list_runs(
        session,
        owner_user_id=principal.user_id,
        agent_id=agent_id,
        status_filter=status_filter,
        from_time=from_time,
        to_time=to_time,
        text_query=q,
        page=page,
        size=size,
    )


@router.get("/api/v1/runs/{run_id}", response_model=RunDetailOut, tags=["tracing"])
async def get_run(
    run_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> RunDetailOut:
    return await TraceQueryService.get_run_detail(
        session, run_id=run_id, owner_user_id=principal.user_id
    )


@router.patch("/api/v1/runs/{run_id}", response_model=RunSummaryOut, tags=["tracing"])
async def update_run_pin(
    run_id: uuid.UUID,
    payload: RunPinUpdateRequest,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> RunSummaryOut:
    return await TraceQueryService.set_run_pinned(
        session,
        run_id=run_id,
        owner_user_id=principal.user_id,
        is_pinned=payload.is_pinned,
    )


@router.get("/api/v1/runs/{run_id}/events", response_model=PaginatedEventsOut, tags=["tracing"])
async def list_run_events(
    run_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=200, ge=1, le=1000),
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedEventsOut:
    return await TraceQueryService.list_run_events(
        session,
        run_id=run_id,
        owner_user_id=principal.user_id,
        page=page,
        size=size,
    )


@router.get("/api/v1/events/{event_id}/payload", tags=["tracing"])
async def download_event_payload(
    event_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    payload = await TraceQueryService.get_full_event_payload(
        session, event_id=event_id, owner_user_id=principal.user_id
    )
    return JSONResponse(
        content=payload,
        headers={
            "Content-Disposition": f'attachment; filename="event-{event_id}-payload.json"'
        },
    )


@router.get("/api/v1/runs/{run_id}/export", tags=["tracing"])
async def export_run(
    run_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    exported = await TraceQueryService.export_run_json(
        session, run_id=run_id, owner_user_id=principal.user_id
    )
    return JSONResponse(
        content=exported,
        headers={"Content-Disposition": f'attachment; filename="run-{run_id}-trace.json"'},
    )


@router.get("/api/v1/metrics/summary", response_model=MetricsSummaryOut, tags=["monitoring"])
async def get_metrics_summary(
    agent_id: uuid.UUID | None = Query(default=None),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> MetricsSummaryOut:
    return await TraceQueryService.get_metrics_summary(
        session,
        owner_user_id=principal.user_id,
        agent_id=agent_id,
        from_time=from_time,
        to_time=to_time,
    )


@router.get("/api/v1/metrics/trends", response_model=MetricsTrendsOut, tags=["monitoring"])
async def get_metrics_trends(
    agent_id: uuid.UUID | None = Query(default=None),
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    bucket: str = Query(default="hour"),
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> MetricsTrendsOut:
    return await TraceQueryService.get_metrics_trends(
        session,
        owner_user_id=principal.user_id,
        agent_id=agent_id,
        from_time=from_time,
        to_time=to_time,
        bucket=bucket,
    )


# ---------------------------------------------------------------------------
# Admin Support Views (Consent-Gated + Audited) & Operational Diagnostics
# ---------------------------------------------------------------------------


@router.get(
    "/api/v1/admin/support/agents/{agent_id}/runs",
    response_model=PaginatedRunsOut,
    tags=["admin", "tracing"],
)
async def admin_list_support_runs(
    agent_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    admin: AuthenticatedSession = Depends(require_admin_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedRunsOut:
    return await TraceQueryService.admin_list_support_runs(
        session,
        agent_id=agent_id,
        admin_user_id=admin.user_id,
        page=page,
        size=size,
    )


@router.get(
    "/api/v1/admin/support/agents/{agent_id}/runs/{run_id}/events",
    response_model=PaginatedEventsOut,
    tags=["admin", "tracing"],
)
async def admin_list_support_run_events(
    agent_id: uuid.UUID,
    run_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=200, ge=1, le=1000),
    admin: AuthenticatedSession = Depends(require_admin_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedEventsOut:
    return await TraceQueryService.admin_list_support_run_events(
        session,
        agent_id=agent_id,
        run_id=run_id,
        admin_user_id=admin.user_id,
        page=page,
        size=size,
    )


@router.get(
    "/api/v1/admin/diagnostics",
    response_model=PaginatedDiagnosticsOut,
    tags=["admin", "diagnostics"],
)
async def admin_list_diagnostics(
    from_time: datetime | None = Query(default=None, alias="from"),
    to_time: datetime | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    _admin: AuthenticatedSession = Depends(require_admin_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedDiagnosticsOut:
    return await TraceQueryService.list_diagnostics(
        session,
        from_time=from_time,
        to_time=to_time,
        page=page,
        size=size,
    )
