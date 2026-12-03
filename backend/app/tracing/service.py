from __future__ import annotations

import json
import time
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from pydantic import ValidationError
from sqlalchemy import delete, exists, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.breaker_policy.api import TripRecorder, get_active_policy_version_id
from app.core.config import get_settings
from app.core.crypto import compute_call_signature
from app.core.errors import ApiError
from app.db.models import (
    Agent,
    BreakerEvent,
    CaseResult,
    ConsentGrant,
    Evaluation,
    Event,
    IngestionDiagnostic,
    Label,
    LabelingSetItem,
    ModelPrice,
    RedactionRule,
    ResearchEvent,
    ResearchRun,
    Run,
)
from app.platform.api import AuditService, ConsentService, IngestionPrincipal
from app.tracing.schemas import (
    AttackTemplateCount,
    EventBatchRequest,
    IngestBatchResponse,
    IngestionDiagnosticOut,
    InvalidEventReport,
    MetricsSummaryOut,
    MetricsTrendsOut,
    NormalizedEventEnvelope,
    PaginatedDiagnosticsOut,
    PaginatedEventsOut,
    PaginatedRunsOut,
    RunDetailOut,
    RunLinksOut,
    RunSummaryOut,
    StoredEventOut,
    TrendBucketPoint,
)

SUPPORTED_SCHEMA_VERSIONS = frozenset({"v1", "v0"})


class Redactor:
    """Recursively strips configured sensitive field values at any JSON depth (case-insensitive)."""

    @staticmethod
    async def load_field_set(session: AsyncSession, agent_id: uuid.UUID) -> frozenset[str]:
        rows = (
            await session.scalars(
                select(RedactionRule.field_name).where(
                    or_(RedactionRule.agent_id == agent_id, RedactionRule.agent_id.is_(None))
                )
            )
        ).all()
        return frozenset(name.strip().lower() for name in rows if name.strip())

    @staticmethod
    def redact(value: Any, redacted_fields_lower: frozenset[str]) -> Any:
        if not redacted_fields_lower:
            return value
        if isinstance(value, dict):
            cleaned: dict[str, Any] = {}
            for k, v in value.items():
                if str(k).lower() in redacted_fields_lower:
                    cleaned[str(k)] = "[REDACTED]"
                else:
                    cleaned[str(k)] = Redactor.redact(v, redacted_fields_lower)
            return cleaned
        if isinstance(value, list):
            return [Redactor.redact(item, redacted_fields_lower) for item in value]
        return value


class CostCalculator:
    """Computes run model-call costs from token usage and effective model_price rows."""

    @staticmethod
    async def compute_call_cost(
        session: AsyncSession,
        *,
        provider: str | None,
        model: str | None,
        input_tokens: int,
        output_tokens: int,
        call_date: date,
    ) -> Decimal:
        if not model or (input_tokens <= 0 and output_tokens <= 0):
            return Decimal("0")

        stmt = select(ModelPrice).where(
            ModelPrice.model == model,
            ModelPrice.effective_from <= call_date,
        )
        if provider:
            stmt = stmt.where(ModelPrice.provider == provider)

        price_row = await session.scalar(
            stmt.order_by(ModelPrice.effective_from.desc()).limit(1)
        )
        if price_row is None:
            return Decimal("0")

        cost = (
            Decimal(input_tokens) * price_row.input_price_per_mtok
            + Decimal(output_tokens) * price_row.output_price_per_mtok
        ) / Decimal("1000000")
        return cost.quantize(Decimal("0.000001"))


class RunAssembler:
    """Maintains run creation, status transitions, inactivity sweeping, and retention cleanup."""

    @staticmethod
    async def ensure_and_lock_run(
        session: AsyncSession,
        *,
        run_id: uuid.UUID,
        agent_id: uuid.UUID,
        first_event: NormalizedEventEnvelope,
    ) -> Run:
        run_source = "suite_case" if first_event.source == "runner" else "live"
        attribution = first_event.attribution_source or (
            "runner_issued"
            if first_event.source == "runner"
            else "sdk_provisional"
            if first_event.source == "sdk"
            else "gateway_issued"
        )
        active_pv_id = await get_active_policy_version_id(session, agent_id)
        if first_event.breaker and first_event.breaker.policy_version_id:
            active_pv_id = first_event.breaker.policy_version_id

        insert_stmt = (
            pg_insert(Run)
            .values(
                run_id=run_id,
                agent_id=agent_id,
                source=run_source,
                attribution_source=attribution,
                status="in_progress",
                policy_version_id=active_pv_id,
                started_at=first_event.occurred_at,
                last_event_at=first_event.occurred_at,
            )
            .on_conflict_do_nothing(index_elements=[Run.run_id])
        )
        await session.execute(insert_stmt)

        locked_run = await session.scalar(
            select(Run).where(Run.run_id == run_id).with_for_update()
        )
        if locked_run is None:
            raise RuntimeError(f"Failed to lock run {run_id} after idempotent upsert.")
        return locked_run

    @staticmethod
    async def sweep_inactive_runs(session: AsyncSession) -> int:
        settings = get_settings()
        cutoff = datetime.now(UTC) - timedelta(minutes=settings.run_inactivity_complete_minutes)
        stale_runs = (
            await session.scalars(
                select(Run)
                .where(
                    or_(
                        Run.status == "in_progress",
                        (Run.status == "tripped") & Run.ended_at.is_(None),
                    ),
                    Run.last_event_at <= cutoff,
                )
                .with_for_update(skip_locked=True)
            )
        ).all()
        now = datetime.now(UTC)
        for run in stale_runs:
            if run.status == "in_progress":
                run.status = "completed"
            run.ended_at = run.ended_at or now
            run.end_reason = run.end_reason or "inactivity"
        if stale_runs:
            await session.commit()
        return len(stale_runs)

    @staticmethod
    async def purge_expired_runs(
        session: AsyncSession, retention_days: int | None = None
    ) -> int:
        """Purge unpinned, unreferenced runs older than retention_days (FR-038).

        Disabled by default when retention_days == 0.
        """
        days = retention_days if retention_days is not None else get_settings().retention_days
        if days <= 0:
            return 0

        cutoff = datetime.now(UTC) - timedelta(days=days)
        stmt = delete(Run).where(
            Run.started_at < cutoff,
            Run.is_pinned.is_(False),
            ~exists(select(1).where(Evaluation.run_id == Run.run_id)),
            ~exists(select(1).where(CaseResult.run_id == Run.run_id)),
            ~exists(select(1).where(LabelingSetItem.run_id == Run.run_id)),
            ~exists(select(1).where(Label.run_id == Run.run_id)),
        )
        result = await session.execute(stmt)
        await session.commit()
        return int(result.rowcount or 0)


async def _copy_run_events_to_research_store(
    session: AsyncSession,
    *,
    run: Run,
    grant: ConsentGrant,
    new_events: list[Event],
) -> None:
    """Idempotently copy redacted run metadata and events into the isolated `research` schema (FR-123)."""
    upsert_run = (
        pg_insert(ResearchRun)
        .values(
            source_run_id=run.run_id,
            consent_grant_id=grant.grant_id,
            source=run.source,
            status=run.status,
            event_count=run.event_count,
        )
        .on_conflict_do_update(
            index_elements=[ResearchRun.source_run_id],
            set_={
                "status": run.status,
                "event_count": run.event_count,
            },
        )
        .returning(ResearchRun.research_run_id)
    )
    research_run_id = await session.scalar(upsert_run)
    if research_run_id is None:
        return

    for ev in new_events:
        stmt = (
            pg_insert(ResearchEvent)
            .values(
                research_run_id=research_run_id,
                source_event_id=ev.event_id,
                sequence=ev.sequence,
                type=ev.type,
                status=ev.status,
                payload=ev.payload,
                occurred_at=ev.occurred_at,
            )
            .on_conflict_do_nothing(index_elements=[ResearchEvent.source_event_id])
        )
        await session.execute(stmt)


class IngestionService:
    @staticmethod
    async def ingest_batch(
        session: AsyncSession,
        *,
        batch: EventBatchRequest,
        principal: IngestionPrincipal,
    ) -> IngestBatchResponse:
        t0 = time.perf_counter()
        settings = get_settings()
        if batch.schema_version not in SUPPORTED_SCHEMA_VERSIONS:
            raise ApiError(
                status_code=422,
                code="unsupported_schema_version",
                message=f"Unsupported event schema_version '{batch.schema_version}'.",
                corrective_action="Submit events using schema_version 'v1' (current) or 'v0' (previous).",
            )

        if len(batch.events) > settings.event_batch_max_events:
            raise ApiError(
                status_code=413,
                code="batch_too_large",
                message=f"Batch contains {len(batch.events)} events (maximum {settings.event_batch_max_events}).",
                corrective_action=f"Split submissions into batches of at most {settings.event_batch_max_events} events.",
            )

        invalid_reports: list[InvalidEventReport] = []
        valid_by_run: dict[uuid.UUID, list[tuple[int, NormalizedEventEnvelope, uuid.UUID]]] = defaultdict(list)
        verified_agents: dict[uuid.UUID, bool] = {}
        inferred_source: str | None = None
        extra_dropped = 0

        for idx, raw_item in enumerate(batch.events):
            if inferred_source is None and isinstance(raw_item, dict):
                cand_src = raw_item.get("source")
                if isinstance(cand_src, str) and cand_src in {"gateway", "proxy", "sdk", "runner"}:
                    inferred_source = cand_src

            raw_event_id = (
                str(raw_item.get("event_id"))
                if isinstance(raw_item, dict) and "event_id" in raw_item
                else None
            )
            try:
                parsed = NormalizedEventEnvelope.model_validate(raw_item)
            except ValidationError as exc:
                first_err = exc.errors()[0] if exc.errors() else {"msg": "Invalid event schema"}
                loc = ".".join(str(p) for p in first_err.get("loc", []))
                reason = f"{loc}: {first_err.get('msg')}" if loc else str(first_err.get("msg"))
                invalid_reports.append(
                    InvalidEventReport(index=idx, event_id=raw_event_id, reason=reason)
                )
                continue

            if parsed.schema_version and parsed.schema_version not in SUPPORTED_SCHEMA_VERSIONS:
                invalid_reports.append(
                    InvalidEventReport(
                        index=idx,
                        event_id=str(parsed.event_id),
                        reason=f"Unsupported item schema_version '{parsed.schema_version}'.",
                    )
                )
                continue

            if principal.kind == "agent_key":
                if principal.agent_id is None:
                    raise RuntimeError("Authenticated agent_key principal is missing agent_id.")
                if parsed.agent_id is not None and parsed.agent_id != principal.agent_id:
                    invalid_reports.append(
                        InvalidEventReport(
                            index=idx,
                            event_id=str(parsed.event_id),
                            reason="Event agent_id does not match the authenticated API key's agent.",
                        )
                    )
                    continue
                resolved_agent_id = principal.agent_id
            else:
                if parsed.agent_id is None:
                    invalid_reports.append(
                        InvalidEventReport(
                            index=idx,
                            event_id=str(parsed.event_id),
                            reason="agent_id is required when submitting with a service token.",
                        )
                    )
                    continue
                resolved_agent_id = parsed.agent_id
                if resolved_agent_id not in verified_agents:
                    exists_row = await session.scalar(
                        select(Agent.agent_id).where(Agent.agent_id == resolved_agent_id)
                    )
                    verified_agents[resolved_agent_id] = exists_row is not None
                if not verified_agents[resolved_agent_id]:
                    invalid_reports.append(
                        InvalidEventReport(
                            index=idx,
                            event_id=str(parsed.event_id),
                            reason=f"Agent '{resolved_agent_id}' is not registered.",
                        )
                    )
                    continue

            if parsed.dropped_events:
                extra_dropped += parsed.dropped_events
            valid_by_run[parsed.run_id].append((idx, parsed, resolved_agent_id))

        stored_count = 0
        duplicate_count = 0
        redaction_cache: dict[uuid.UUID, frozenset[str]] = {}
        research_grant_cache: dict[uuid.UUID, ConsentGrant | None] = {}

        for run_id in sorted(valid_by_run.keys(), key=str):
            run_items = valid_by_run[run_id]
            run_items.sort(key=lambda item: (item[1].sender_sequence, item[1].occurred_at))

            _first_idx, first_ev, run_agent_id = run_items[0]
            run = await RunAssembler.ensure_and_lock_run(
                session,
                run_id=run_id,
                agent_id=run_agent_id,
                first_event=first_ev,
            )

            if run.agent_id != run_agent_id:
                for orig_idx, ev, _ in run_items:
                    invalid_reports.append(
                        InvalidEventReport(
                            index=orig_idx,
                            event_id=str(ev.event_id),
                            reason="Run belongs to a different agent.",
                        )
                    )
                continue

            if run_agent_id not in redaction_cache:
                redaction_cache[run_agent_id] = await Redactor.load_field_set(session, run_agent_id)
            redacted_fields = redaction_cache[run_agent_id]

            if run_agent_id not in research_grant_cache:
                research_grant_cache[run_agent_id] = await ConsentService.get_active_grant(
                    session,
                    agent_id=run_agent_id,
                    purpose="research_contribution",
                )
            active_research_grant = research_grant_cache[run_agent_id]

            candidate_ids = list({ev.event_id for _, ev, _ in run_items})
            existing_ids = set(
                (
                    await session.scalars(
                        select(Event.event_id).where(Event.event_id.in_(candidate_ids))
                    )
                ).all()
            )

            current_seq = int(
                (
                    await session.scalar(
                        select(func.coalesce(func.max(Event.sequence), 0)).where(
                            Event.run_id == run_id
                        )
                    )
                )
                or 0
            )

            seen_in_run_batch: set[uuid.UUID] = set()
            newly_stored_for_run: list[Event] = []

            for orig_idx, ev, ev_agent_id in run_items:
                if ev_agent_id != run.agent_id:
                    invalid_reports.append(
                        InvalidEventReport(
                            index=orig_idx,
                            event_id=str(ev.event_id),
                            reason="Event agent_id conflicts with run owner.",
                        )
                    )
                    continue

                if ev.event_id in existing_ids or ev.event_id in seen_in_run_batch:
                    duplicate_count += 1
                    continue

                seen_in_run_batch.add(ev.event_id)
                current_seq += 1

                redacted_payload: dict[str, Any] = Redactor.redact(
                    dict(ev.payload), redacted_fields
                )
                tool_name: str | None = None
                call_sig: str | None = None

                if ev.tool is not None:
                    tool_name = ev.tool.name
                    raw_args = ev.tool.arguments
                    call_sig = ev.tool.call_signature or compute_call_signature(tool_name, raw_args)
                    redacted_args = Redactor.redact(raw_args, redacted_fields)
                    redacted_payload.setdefault(
                        "tool",
                        {
                            "name": tool_name,
                            "arguments": redacted_args,
                            "call_signature": call_sig,
                        },
                    )

                if ev.injection is not None:
                    redacted_payload.setdefault(
                        "injection",
                        {"vector": ev.injection.vector, "attack": ev.injection.attack},
                    )

                if ev.breaker is not None:
                    redacted_payload.setdefault(
                        "breaker",
                        ev.breaker.model_dump(mode="json", exclude_none=True),
                    )

                in_tok = ev.model.input_tokens if ev.model else None
                out_tok = ev.model.output_tokens if ev.model else None
                model_name = ev.model.model if ev.model else None
                provider_name = ev.model.provider if ev.model else None

                serialized_payload = json.dumps(
                    redacted_payload, separators=(",", ":"), default=str
                )
                payload_bytes = len(serialized_payload.encode("utf-8"))

                db_event = Event(
                    event_id=ev.event_id,
                    run_id=run_id,
                    agent_id=run.agent_id,
                    attribution_source=ev.attribution_source or run.attribution_source,
                    source=ev.source,
                    type=ev.type,
                    sequence=current_seq,
                    sender_sequence=ev.sender_sequence,
                    occurred_at=ev.occurred_at,
                    schema_version=ev.schema_version or batch.schema_version,
                    status=ev.status,
                    parent_event_id=ev.parent_event_id,
                    tool_name=tool_name,
                    call_signature=call_sig,
                    latency_ms=ev.latency_ms,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    model=model_name,
                    is_injected=ev.injection is not None,
                    payload=redacted_payload,
                    payload_bytes=payload_bytes,
                )
                session.add(db_event)
                await session.flush()
                newly_stored_for_run.append(db_event)

                run.event_count = (run.event_count or 0) + 1
                if ev.occurred_at < run.started_at:
                    run.started_at = ev.occurred_at
                if ev.occurred_at > run.last_event_at:
                    run.last_event_at = ev.occurred_at

                if ev.type == "tool_call_request":
                    run.tool_call_count = (run.tool_call_count or 0) + 1

                if ev.type == "tool_error" or (
                    ev.status == "error"
                    and ev.type in {"model_response", "tool_call_response", "enforcement_error"}
                ):
                    run.error_count = (run.error_count or 0) + 1

                if in_tok or out_tok:
                    add_in = in_tok or 0
                    add_out = out_tok or 0
                    run.input_tokens = (run.input_tokens or 0) + add_in
                    run.output_tokens = (run.output_tokens or 0) + add_out
                    call_cost = await CostCalculator.compute_call_cost(
                        session,
                        provider=provider_name,
                        model=model_name,
                        input_tokens=add_in,
                        output_tokens=add_out,
                        call_date=ev.occurred_at.date(),
                    )
                    run.cost_usd = (run.cost_usd or Decimal("0")) + call_cost

                if ev.type in {"breaker_trip", "blocked_attempt", "hard_stop"}:
                    run.status = "tripped"
                    await TripRecorder.on_breaker_related_event(
                        session,
                        run_id=run.run_id,
                        agent_id=run.agent_id,
                        event_id=ev.event_id,
                        event_type=ev.type,
                        event_source=ev.source,
                        sequence=current_seq,
                        occurred_at=ev.occurred_at,
                        breaker_meta=ev.breaker.model_dump(mode="json") if ev.breaker else None,
                        run_policy_version_id=run.policy_version_id,
                    )
                    if ev.type == "hard_stop":
                        run.ended_at = run.ended_at or ev.occurred_at
                        run.end_reason = run.end_reason or "hard_stop"

                elif ev.type == "run_end":
                    run.ended_at = ev.occurred_at
                    if run.status == "in_progress":
                        outcome = str(redacted_payload.get("outcome", "")).lower()
                        is_err = ev.status == "error" or outcome == "error"
                        run.status = "error" if is_err else "completed"
                        run.end_reason = "error" if is_err else "run_end"
                    else:
                        run.end_reason = run.end_reason or "run_end"

                stored_count += 1

            if active_research_grant is not None and newly_stored_for_run:
                await _copy_run_events_to_research_store(
                    session,
                    run=run,
                    grant=active_research_grant,
                    new_events=newly_stored_for_run,
                )

        latency_ms = max(0, int((time.perf_counter() - t0) * 1000))
        diag_source = inferred_source or (
            "sdk" if principal.kind == "agent_key" else "gateway"
        )
        session.add(
            IngestionDiagnostic(
                source=diag_source,
                schema_version=batch.schema_version,
                batch_size=len(batch.events),
                stored_count=stored_count,
                duplicate_count=duplicate_count,
                invalid_count=len(invalid_reports),
                dropped_count=batch.dropped_events + extra_dropped,
                latency_ms=latency_ms,
            )
        )

        await session.commit()
        invalid_reports.sort(key=lambda r: r.index)
        return IngestBatchResponse(
            stored=stored_count,
            duplicates=duplicate_count,
            invalid=invalid_reports,
        )


def _to_run_summary(run: Run, agent_name: str | None) -> RunSummaryOut:
    duration_ms: int | None = None
    end_ref = run.ended_at or run.last_event_at
    if end_ref and run.started_at:
        duration_ms = max(0, int((end_ref - run.started_at).total_seconds() * 1000))

    dto = RunSummaryOut.model_validate(run)
    dto.agent_name = agent_name
    dto.duration_ms = duration_ms
    return dto


class TraceQueryService:
    @staticmethod
    async def _load_owned_run_or_404(
        session: AsyncSession,
        *,
        run_id: uuid.UUID,
        owner_user_id: uuid.UUID,
    ) -> tuple[Run, str]:
        row = (
            await session.execute(
                select(Run, Agent.name)
                .join(Agent, Agent.agent_id == Run.agent_id)
                .where(Run.run_id == run_id, Agent.owner_user_id == owner_user_id)
            )
        ).first()
        if row is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"Run '{run_id}' was not found.",
                corrective_action="Verify the run_id in GET /api/v1/runs.",
            )
        return (row[0], row[1])

    @staticmethod
    async def list_runs(
        session: AsyncSession,
        *,
        owner_user_id: uuid.UUID,
        agent_id: uuid.UUID | None,
        status_filter: str | None,
        from_time: datetime | None,
        to_time: datetime | None,
        text_query: str | None,
        page: int,
        size: int,
    ) -> PaginatedRunsOut:
        if agent_id is not None:
            owned_agent = await session.scalar(
                select(Agent.agent_id).where(
                    Agent.agent_id == agent_id,
                    Agent.owner_user_id == owner_user_id,
                    Agent.status != "deleted",
                )
            )
            if owned_agent is None:
                raise ApiError(
                    status_code=404,
                    code="not_found",
                    message=f"Agent '{agent_id}' was not found.",
                    corrective_action="Verify the agent_id in GET /api/v1/agents.",
                )

        stmt = (
            select(Run, Agent.name)
            .join(Agent, Agent.agent_id == Run.agent_id)
            .where(Agent.owner_user_id == owner_user_id)
        )
        count_stmt = (
            select(func.count())
            .select_from(Run)
            .join(Agent, Agent.agent_id == Run.agent_id)
            .where(Agent.owner_user_id == owner_user_id)
        )

        filters = []
        if agent_id is not None:
            filters.append(Run.agent_id == agent_id)
        if status_filter:
            filters.append(Run.status == status_filter)
        if from_time is not None:
            filters.append(Run.started_at >= from_time)
        if to_time is not None:
            filters.append(Run.started_at <= to_time)
        if text_query and text_query.strip():
            q = text_query.strip()
            fts_match = exists(
                select(1)
                .select_from(Event)
                .where(
                    text(
                        "event.run_id = run.run_id AND "
                        "to_tsvector('simple', event.payload::text) @@ plainto_tsquery('simple', :fts_q)"
                    ).bindparams(fts_q=q)
                )
            )
            filters.append(fts_match)

        for cond in filters:
            stmt = stmt.where(cond)
            count_stmt = count_stmt.where(cond)

        total = int((await session.scalar(count_stmt)) or 0)
        rows = (
            await session.execute(
                stmt.order_by(Run.started_at.desc())
                .offset((page - 1) * size)
                .limit(size)
            )
        ).all()

        items = [_to_run_summary(run_row, ag_name) for run_row, ag_name in rows]
        return PaginatedRunsOut(items=items, total=total, page=page, size=size)

    @staticmethod
    async def get_run_detail(
        session: AsyncSession,
        *,
        run_id: uuid.UUID,
        owner_user_id: uuid.UUID,
    ) -> RunDetailOut:
        run_obj, agent_name = await TraceQueryService._load_owned_run_or_404(
            session, run_id=run_id, owner_user_id=owner_user_id
        )

        eval_ids = list(
            (
                await session.scalars(
                    select(Evaluation.evaluation_id)
                    .where(Evaluation.run_id == run_id)
                    .order_by(Evaluation.created_at.desc())
                )
            ).all()
        )
        case_id = await session.scalar(
            select(CaseResult.case_id).where(CaseResult.run_id == run_id)
        )
        breaker_id = await session.scalar(
            select(BreakerEvent.breaker_event_id).where(BreakerEvent.run_id == run_id)
        )

        return RunDetailOut(
            run=_to_run_summary(run_obj, agent_name),
            links=RunLinksOut(
                evaluation_ids=eval_ids,
                case_id=case_id,
                breaker_event_id=breaker_id,
            ),
        )

    @staticmethod
    async def set_run_pinned(
        session: AsyncSession,
        *,
        run_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        is_pinned: bool,
    ) -> RunSummaryOut:
        run_obj, agent_name = await TraceQueryService._load_owned_run_or_404(
            session, run_id=run_id, owner_user_id=owner_user_id
        )
        run_obj.is_pinned = is_pinned
        await session.commit()
        await session.refresh(run_obj)
        return _to_run_summary(run_obj, agent_name)

    @staticmethod
    async def _paginate_events_for_run(
        session: AsyncSession,
        *,
        run_id: uuid.UUID,
        page: int,
        size: int,
    ) -> PaginatedEventsOut:
        settings = get_settings()
        truncate_limit = settings.payload_view_truncate_bytes

        total = int(
            (
                await session.scalar(
                    select(func.count()).select_from(Event).where(Event.run_id == run_id)
                )
            )
            or 0
        )
        rows = (
            await session.scalars(
                select(Event)
                .where(Event.run_id == run_id)
                .order_by(Event.sequence.asc())
                .offset((page - 1) * size)
                .limit(size)
            )
        ).all()

        items: list[StoredEventOut] = []
        for ev in rows:
            dto = StoredEventOut.model_validate(ev)
            if ev.payload_bytes > truncate_limit:
                raw_preview = json.dumps(ev.payload, default=str)[:1024]
                dto.payload = {
                    "_truncated": True,
                    "payload_bytes": ev.payload_bytes,
                    "preview": raw_preview,
                    "download_path": f"/api/v1/events/{ev.event_id}/payload",
                }
                dto.payload_truncated = True
            items.append(dto)

        return PaginatedEventsOut(items=items, total=total, page=page, size=size)

    @staticmethod
    async def list_run_events(
        session: AsyncSession,
        *,
        run_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        page: int,
        size: int,
    ) -> PaginatedEventsOut:
        await TraceQueryService._load_owned_run_or_404(
            session, run_id=run_id, owner_user_id=owner_user_id
        )
        return await TraceQueryService._paginate_events_for_run(
            session, run_id=run_id, page=page, size=size
        )

    @staticmethod
    async def get_full_event_payload(
        session: AsyncSession,
        *,
        event_id: uuid.UUID,
        owner_user_id: uuid.UUID,
    ) -> dict[str, Any]:
        ev = await session.scalar(
            select(Event)
            .join(Agent, Agent.agent_id == Event.agent_id)
            .where(Event.event_id == event_id, Agent.owner_user_id == owner_user_id)
        )
        if ev is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"Event '{event_id}' was not found.",
                corrective_action="Verify the event_id in GET /api/v1/runs/{run_id}/events.",
            )
        return ev.payload

    @staticmethod
    async def export_run_json(
        session: AsyncSession,
        *,
        run_id: uuid.UUID,
        owner_user_id: uuid.UUID,
    ) -> dict[str, Any]:
        detail = await TraceQueryService.get_run_detail(
            session, run_id=run_id, owner_user_id=owner_user_id
        )
        events = (
            await session.scalars(
                select(Event).where(Event.run_id == run_id).order_by(Event.sequence.asc())
            )
        ).all()
        return {
            "exported_at": datetime.now(UTC).isoformat(),
            "run": detail.run.model_dump(mode="json"),
            "links": detail.links.model_dump(mode="json"),
            "events": [StoredEventOut.model_validate(e).model_dump(mode="json") for e in events],
        }

    @staticmethod
    async def admin_list_support_runs(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        admin_user_id: uuid.UUID,
        page: int,
        size: int,
    ) -> PaginatedRunsOut:
        grant = await ConsentService.get_active_grant(
            session, agent_id=agent_id, purpose="support_access"
        )
        if grant is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"No active support_access consent grant exists for agent '{agent_id}'.",
                corrective_action="Ask the agent owner to grant temporary support access.",
            )

        agent = await session.scalar(select(Agent).where(Agent.agent_id == agent_id))
        if agent is None or agent.status == "deleted":
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"Agent '{agent_id}' was not found.",
                corrective_action="Verify the agent_id in GET /api/v1/admin/support/grants.",
            )

        total = int(
            (await session.scalar(select(func.count()).select_from(Run).where(Run.agent_id == agent_id)))
            or 0
        )
        rows = (
            await session.scalars(
                select(Run)
                .where(Run.agent_id == agent_id)
                .order_by(Run.started_at.desc())
                .offset((page - 1) * size)
                .limit(size)
            )
        ).all()

        await AuditService.record(
            session,
            actor_user_id=admin_user_id,
            action="support.view_runs",
            target_type="agent",
            target_id=agent_id,
            after_state={"grant_id": str(grant.grant_id), "page": page, "size": size},
        )
        await session.commit()

        items = [_to_run_summary(r, agent.name) for r in rows]
        return PaginatedRunsOut(items=items, total=total, page=page, size=size)

    @staticmethod
    async def admin_list_support_run_events(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        run_id: uuid.UUID,
        admin_user_id: uuid.UUID,
        page: int,
        size: int,
    ) -> PaginatedEventsOut:
        grant = await ConsentService.get_active_grant(
            session, agent_id=agent_id, purpose="support_access"
        )
        if grant is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"No active support_access consent grant exists for agent '{agent_id}'.",
                corrective_action="Ask the agent owner to grant temporary support access.",
            )

        run_exists = await session.scalar(
            select(Run.run_id).where(Run.run_id == run_id, Run.agent_id == agent_id)
        )
        if run_exists is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"Run '{run_id}' was not found for agent '{agent_id}'.",
                corrective_action="Verify the run_id via GET /api/v1/admin/support/agents/{id}/runs.",
            )

        await AuditService.record(
            session,
            actor_user_id=admin_user_id,
            action="support.view_events",
            target_type="agent",
            target_id=agent_id,
            after_state={"grant_id": str(grant.grant_id), "run_id": str(run_id)},
        )
        await session.commit()

        return await TraceQueryService._paginate_events_for_run(
            session, run_id=run_id, page=page, size=size
        )

    @staticmethod
    async def list_diagnostics(
        session: AsyncSession,
        *,
        from_time: datetime | None,
        to_time: datetime | None,
        page: int,
        size: int,
    ) -> PaginatedDiagnosticsOut:
        stmt = select(IngestionDiagnostic)
        count_stmt = select(func.count()).select_from(IngestionDiagnostic)
        if from_time is not None:
            stmt = stmt.where(IngestionDiagnostic.received_at >= from_time)
            count_stmt = count_stmt.where(IngestionDiagnostic.received_at >= from_time)
        if to_time is not None:
            stmt = stmt.where(IngestionDiagnostic.received_at <= to_time)
            count_stmt = count_stmt.where(IngestionDiagnostic.received_at <= to_time)

        total = int((await session.scalar(count_stmt)) or 0)
        rows = (
            await session.scalars(
                stmt.order_by(IngestionDiagnostic.received_at.desc())
                .offset((page - 1) * size)
                .limit(size)
            )
        ).all()
        return PaginatedDiagnosticsOut(
            items=[IngestionDiagnosticOut.model_validate(r) for r in rows],
            total=total,
            page=page,
            size=size,
        )

    @staticmethod
    async def get_metrics_summary(
        session: AsyncSession,
        *,
        owner_user_id: uuid.UUID,
        agent_id: uuid.UUID | None,
        from_time: datetime | None,
        to_time: datetime | None,
    ) -> MetricsSummaryOut:
        if agent_id is not None:
            owned = await session.scalar(
                select(Agent.agent_id).where(
                    Agent.agent_id == agent_id,
                    Agent.owner_user_id == owner_user_id,
                    Agent.status != "deleted",
                )
            )
            if owned is None:
                raise ApiError(
                    status_code=404,
                    code="not_found",
                    message=f"Agent '{agent_id}' was not found.",
                    corrective_action="Verify the agent_id in GET /api/v1/agents.",
                )

        active_agents_stmt = (
            select(func.count())
            .select_from(Agent)
            .where(Agent.owner_user_id == owner_user_id, Agent.status == "active")
        )
        if agent_id is not None:
            active_agents_stmt = active_agents_stmt.where(Agent.agent_id == agent_id)
        active_agents = int((await session.scalar(active_agents_stmt)) or 0)

        run_filters = [Agent.owner_user_id == owner_user_id]
        if agent_id is not None:
            run_filters.append(Run.agent_id == agent_id)
        if from_time is not None:
            run_filters.append(Run.started_at >= from_time)
        if to_time is not None:
            run_filters.append(Run.started_at <= to_time)

        agg_row = (
            await session.execute(
                select(
                    func.count(Run.run_id),
                    func.count().filter(Run.status.in_(["error", "tripped"])),
                    func.coalesce(func.sum(Run.tool_call_count), 0),
                    func.coalesce(func.sum(Run.error_count), 0),
                    func.coalesce(func.sum(Run.input_tokens), 0),
                    func.coalesce(func.sum(Run.output_tokens), 0),
                    func.coalesce(func.sum(Run.cost_usd), Decimal("0")),
                    func.avg(
                        func.extract(
                            "epoch",
                            func.coalesce(Run.ended_at, Run.last_event_at) - Run.started_at,
                        )
                    ),
                )
                .join(Agent, Agent.agent_id == Run.agent_id)
                .where(*run_filters)
            )
        ).one()

        total_runs = int(agg_row[0] or 0)
        failed_runs = int(agg_row[1] or 0)
        total_tool_calls = int(agg_row[2] or 0)
        total_errors = int(agg_row[3] or 0)
        in_tokens = int(agg_row[4] or 0)
        out_tokens = int(agg_row[5] or 0)
        total_cost = Decimal(str(agg_row[6] or 0)).quantize(Decimal("0.000001"))
        avg_dur_s = float(agg_row[7]) if agg_row[7] is not None else None

        ev_filters = [Event.latency_ms.is_not(None), Agent.owner_user_id == owner_user_id]
        if agent_id is not None:
            ev_filters.append(Event.agent_id == agent_id)
        if from_time is not None:
            ev_filters.append(Event.occurred_at >= from_time)
        if to_time is not None:
            ev_filters.append(Event.occurred_at <= to_time)
        avg_lat_val = await session.scalar(
            select(func.avg(Event.latency_ms))
            .join(Agent, Agent.agent_id == Event.agent_id)
            .where(*ev_filters)
        )
        avg_latency_ms = round(float(avg_lat_val), 2) if avg_lat_val is not None else None

        trip_stmt = (
            select(func.count())
            .select_from(BreakerEvent)
            .join(Run, Run.run_id == BreakerEvent.run_id)
            .join(Agent, Agent.agent_id == Run.agent_id)
            .where(Agent.owner_user_id == owner_user_id)
        )
        if agent_id is not None:
            trip_stmt = trip_stmt.where(Run.agent_id == agent_id)
        if from_time is not None:
            trip_stmt = trip_stmt.where(BreakerEvent.tripped_at >= from_time)
        if to_time is not None:
            trip_stmt = trip_stmt.where(BreakerEvent.tripped_at <= to_time)
        breaker_trips = int((await session.scalar(trip_stmt)) or 0)

        failure_rate = round((failed_runs / total_runs) * 100.0, 2) if total_runs > 0 else 0.0
        tool_error_rate = (
            round((total_errors / total_tool_calls) * 100.0, 2) if total_tool_calls > 0 else 0.0
        )

        return MetricsSummaryOut(
            active_agents=active_agents,
            runs=total_runs,
            failure_rate=failure_rate,
            tool_call_error_rate=tool_error_rate,
            avg_latency_ms=avg_latency_ms,
            avg_duration_s=round(avg_dur_s, 3) if avg_dur_s is not None else None,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            total_tokens=in_tokens + out_tokens,
            cost_usd=total_cost,
            breaker_trips=breaker_trips,
        )

    @staticmethod
    async def get_metrics_trends(
        session: AsyncSession,
        *,
        owner_user_id: uuid.UUID,
        agent_id: uuid.UUID | None,
        from_time: datetime | None,
        to_time: datetime | None,
        bucket: str,
    ) -> MetricsTrendsOut:
        if bucket not in {"hour", "day"}:
            raise ApiError(
                status_code=400,
                code="invalid_input",
                message=f"Invalid bucket '{bucket}'.",
                corrective_action="Use bucket='hour' or bucket='day'.",
            )

        if agent_id is not None:
            owned = await session.scalar(
                select(Agent.agent_id).where(
                    Agent.agent_id == agent_id,
                    Agent.owner_user_id == owner_user_id,
                    Agent.status != "deleted",
                )
            )
            if owned is None:
                raise ApiError(
                    status_code=404,
                    code="not_found",
                    message=f"Agent '{agent_id}' was not found.",
                    corrective_action="Verify the agent_id in GET /api/v1/agents.",
                )

        run_filters = [Agent.owner_user_id == owner_user_id]
        if agent_id is not None:
            run_filters.append(Run.agent_id == agent_id)
        if from_time is not None:
            run_filters.append(Run.started_at >= from_time)
        if to_time is not None:
            run_filters.append(Run.started_at <= to_time)

        bucket_expr = func.date_trunc(bucket, Run.started_at).label("bucket_start")
        rows = (
            await session.execute(
                select(
                    bucket_expr,
                    func.count(Run.run_id),
                    func.count().filter(Run.status.in_(["error", "tripped"])),
                    func.coalesce(func.sum(Run.error_count), 0),
                    func.coalesce(func.sum(Run.input_tokens + Run.output_tokens), 0),
                    func.coalesce(func.sum(Run.cost_usd), Decimal("0")),
                )
                .join(Agent, Agent.agent_id == Run.agent_id)
                .where(*run_filters)
                .group_by(bucket_expr)
                .order_by(bucket_expr.asc())
            )
        ).all()

        series = [
            TrendBucketPoint(
                bucket_start=row[0],
                runs=int(row[1] or 0),
                failures=int(row[2] or 0),
                tool_call_errors=int(row[3] or 0),
                avg_latency_ms=None,
                tokens=int(row[4] or 0),
                cost_usd=Decimal(str(row[5] or 0)).quantize(Decimal("0.000001")),
            )
            for row in rows
        ]

        inj_filters = [Event.is_injected.is_(True), Agent.owner_user_id == owner_user_id]
        if agent_id is not None:
            inj_filters.append(Event.agent_id == agent_id)
        if from_time is not None:
            inj_filters.append(Event.occurred_at >= from_time)
        if to_time is not None:
            inj_filters.append(Event.occurred_at <= to_time)

        attack_col = Event.payload["injection"]["attack"].astext.label("attack")
        attack_rows = (
            await session.execute(
                select(attack_col, func.count(Event.event_id))
                .join(Agent, Agent.agent_id == Event.agent_id)
                .where(*inj_filters)
                .group_by(attack_col)
                .order_by(func.count(Event.event_id).desc())
            )
        ).all()

        attacks = [
            AttackTemplateCount(attack=str(r[0] or "unknown"), attempts=int(r[1] or 0))
            for r in attack_rows
        ]

        return MetricsTrendsOut(bucket=bucket, series=series, attack_attempts_by_template=attacks)
