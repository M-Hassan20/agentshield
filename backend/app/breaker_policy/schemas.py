from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field, field_validator

from app.core.schemas import ResponseModel, StrictRequestModel

DEFAULT_CALL_CAP = 200

DEFAULT_BREAKER_RULES: dict[str, dict[str, Any]] = {
    "call_cap": {"enabled": True, "limit": DEFAULT_CALL_CAP},
    "max_tool_calls": {"enabled": True, "limit": 50},
    "max_consecutive_identical_failures": {"enabled": True, "limit": 3},
    "identical_call_window": {"enabled": True, "limit": 5, "window": 10},
    "cycle_window": {"enabled": True, "limit": 5, "window": 10, "cycle_lengths": [2, 3]},
    "max_failed_calls": {"enabled": True, "limit": 10},
    "max_error_rate": {"enabled": True, "limit": 0.5, "min_calls": 10},
    "max_tokens": {"enabled": True, "limit": 200_000},
    "max_cost_usd": {"enabled": True, "limit": 1.0},
    "max_duration_s": {"enabled": True, "limit": 600},
    "max_blocked_attempts": {"enabled": True, "limit": 3},
}

ALLOWED_RULE_KEYS = frozenset(DEFAULT_BREAKER_RULES.keys())


class PolicyCreateRequest(StrictRequestModel):
    rules: dict[str, dict[str, Any]]
    call_cap: int | None = None
    blocked_tools: list[str] = Field(default_factory=list, max_length=200)
    fail_mode: Literal["closed", "open"] = "closed"

    @field_validator("blocked_tools")
    @classmethod
    def _validate_blocked_tools(cls, tools: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for tool in tools:
            name = tool.strip()
            if not name or len(name) > 128:
                raise ValueError("Each blocked tool name must be 1..128 non-whitespace characters.")
            if name not in seen:
                seen.add(name)
                cleaned.append(name)
        return cleaned


class PolicyVersionOut(ResponseModel):
    policy_version_id: uuid.UUID
    agent_id: uuid.UUID
    version: int
    call_cap: int = DEFAULT_CALL_CAP
    rules: dict[str, Any]
    blocked_tools: list[str]
    fail_mode: str
    is_active: bool
    restored_from: uuid.UUID | None
    snapshot_signature: str
    created_by: uuid.UUID
    created_at: datetime


class SignedPolicySnapshotOut(ResponseModel):
    policy_version_id: uuid.UUID
    agent_id: uuid.UUID
    version: int
    snapshot: dict[str, Any]
    signature: str


class BreakerEventOut(ResponseModel):
    breaker_event_id: uuid.UUID
    run_id: uuid.UUID
    agent_id: uuid.UUID | None = None
    trip_event_id: uuid.UUID
    policy_version_id: uuid.UUID
    enforcement_point: str
    rule: str
    limit_value: Decimal | None = None
    observed_value: Decimal | None = None
    detail: str | None = None
    step: int
    tripped_at: datetime
    blocked_attempts: int
    hard_stopped_at: datetime | None


class PaginatedBreakerEventsOut(ResponseModel):
    items: list[BreakerEventOut]
    total: int
    page: int
    size: int
