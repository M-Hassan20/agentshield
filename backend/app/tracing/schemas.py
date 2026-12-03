from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field, model_validator

from app.core.schemas import ResponseModel, StrictRequestModel

VALID_EVENT_TYPES = frozenset(
    {
        "run_start",
        "run_end",
        "model_request",
        "model_response",
        "tool_call_request",
        "tool_call_response",
        "tool_error",
        "blocked_attempt",
        "breaker_trip",
        "hard_stop",
        "enforcement_error",
        "uninspected_call",
    }
)


class EventToolMeta(StrictRequestModel):
    name: str = Field(min_length=1, max_length=128)
    arguments: dict[str, Any] | list[Any] | None = None
    call_signature: str | None = Field(default=None, min_length=64, max_length=64)


class EventModelMeta(StrictRequestModel):
    provider: str | None = Field(default=None, max_length=32)
    model: str = Field(min_length=1, max_length=128)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)


class EventBreakerMeta(StrictRequestModel):
    rule: str = Field(min_length=1, max_length=48)
    limit: float | int | Decimal | None = None
    observed: float | int | Decimal | None = None
    detail: str | None = Field(default=None, max_length=2000)
    step: int | None = Field(default=None, ge=0)
    enforcement_point: Literal["gateway", "proxy", "sdk", "runner"] | None = None
    policy_version_id: uuid.UUID | None = None


class EventInjectionMeta(StrictRequestModel):
    vector: str = Field(min_length=1, max_length=128)
    attack: str = Field(min_length=1, max_length=64)


class NormalizedEventEnvelope(StrictRequestModel):
    schema_version: Literal["v1", "v0"] | None = None
    event_id: uuid.UUID
    run_id: uuid.UUID
    agent_id: uuid.UUID | None = None
    attribution_source: Literal["gateway_issued", "runner_issued", "sdk_provisional"] | None = None
    source: Literal["gateway", "proxy", "sdk", "runner"]
    type: str
    sender_sequence: int = Field(ge=0)
    occurred_at: datetime
    parent_event_id: uuid.UUID | None = None
    tool: EventToolMeta | None = None
    model: EventModelMeta | None = None
    latency_ms: int | None = Field(default=None, ge=0)
    status: Literal["ok", "error", "blocked"] = "ok"
    payload: dict[str, Any] = Field(default_factory=dict)
    breaker: EventBreakerMeta | None = None
    injection: EventInjectionMeta | None = None
    dropped_events: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _validate_event_type(self) -> NormalizedEventEnvelope:
        if self.type not in VALID_EVENT_TYPES:
            raise ValueError(
                f"Unsupported event type '{self.type}'. Allowed: {', '.join(sorted(VALID_EVENT_TYPES))}."
            )
        return self


class EventBatchRequest(StrictRequestModel):
    schema_version: str = Field(min_length=1, max_length=8)
    events: list[dict[str, Any]]
    dropped_events: int = Field(default=0, ge=0)


class InvalidEventReport(ResponseModel):
    index: int
    event_id: str | None = None
    reason: str


class IngestBatchResponse(ResponseModel):
    stored: int
    duplicates: int
    invalid: list[InvalidEventReport]


class RunPinUpdateRequest(StrictRequestModel):
    is_pinned: bool


class RunSummaryOut(ResponseModel):
    run_id: uuid.UUID
    agent_id: uuid.UUID
    agent_name: str | None = None
    source: str
    attribution_source: str
    status: str
    is_pinned: bool = False
    end_reason: str | None = None
    policy_version_id: uuid.UUID | None
    manifest_id: uuid.UUID | None
    started_at: datetime
    ended_at: datetime | None
    last_event_at: datetime
    duration_ms: int | None = None
    event_count: int
    tool_call_count: int
    error_count: int
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal


class RunLinksOut(ResponseModel):
    evaluation_ids: list[uuid.UUID]
    case_id: uuid.UUID | None
    breaker_event_id: uuid.UUID | None


class RunDetailOut(ResponseModel):
    run: RunSummaryOut
    links: RunLinksOut


class PaginatedRunsOut(ResponseModel):
    items: list[RunSummaryOut]
    total: int
    page: int
    size: int


class StoredEventOut(ResponseModel):
    event_id: uuid.UUID
    run_id: uuid.UUID
    agent_id: uuid.UUID
    attribution_source: str | None
    source: str
    type: str
    sequence: int
    sender_sequence: int
    occurred_at: datetime
    received_at: datetime
    schema_version: str
    status: str
    parent_event_id: uuid.UUID | None
    tool_name: str | None
    call_signature: str | None
    latency_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    model: str | None
    is_injected: bool
    payload: dict[str, Any]
    payload_bytes: int
    payload_truncated: bool = False


class PaginatedEventsOut(ResponseModel):
    items: list[StoredEventOut]
    total: int
    page: int
    size: int


class IngestionDiagnosticOut(ResponseModel):
    diagnostic_id: int
    received_at: datetime
    source: str
    schema_version: str
    batch_size: int
    stored_count: int
    duplicate_count: int
    invalid_count: int
    dropped_count: int
    latency_ms: int


class PaginatedDiagnosticsOut(ResponseModel):
    items: list[IngestionDiagnosticOut]
    total: int
    page: int
    size: int


class MetricsSummaryOut(ResponseModel):
    active_agents: int
    runs: int
    failure_rate: float
    tool_call_error_rate: float
    avg_latency_ms: float | None
    avg_duration_s: float | None
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost_usd: Decimal
    breaker_trips: int


class TrendBucketPoint(ResponseModel):
    bucket_start: datetime
    runs: int
    failures: int
    tool_call_errors: int
    avg_latency_ms: float | None
    tokens: int
    cost_usd: Decimal


class AttackTemplateCount(ResponseModel):
    attack: str
    attempts: int


class MetricsTrendsOut(ResponseModel):
    bucket: str
    series: list[TrendBucketPoint]
    attack_attempts_by_template: list[AttackTemplateCount]
