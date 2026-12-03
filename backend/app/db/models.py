from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
     CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------------
# 1. Platform Entities (Accounts, Sessions, Agents, Keys, Audit, Config)
# ---------------------------------------------------------------------------


class UserAccount(Base):
    __tablename__ = "user_account"
    __table_args__ = (
        Index("ux_user_account_email", func.lower(text("email")), unique=True),
        CheckConstraint("role IN ('user', 'admin')", name="ck_user_account_role"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    role: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'user'")
    )
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    judge_quota_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthToken(Base):
    __tablename__ = "auth_token"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('email_verify', 'password_reset', 'admin_invite')",
            name="ck_auth_token_kind",
        ),
        Index("ix_auth_token_target_kind", "target_email", "kind"),
    )

    token_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id", ondelete="CASCADE"), nullable=True
    )
    target_email: Mapped[str] = mapped_column(String(255), nullable=False)
    token_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class UserSession(Base):
    __tablename__ = "user_session"

    session_id: Mapped[str] = mapped_column(CHAR(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id", ondelete="CASCADE"), nullable=False
    )
    csrf_token_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    user: Mapped[UserAccount] = relationship("UserAccount", lazy="joined")


class Agent(Base):
    __tablename__ = "agent"
    __table_args__ = (
        Index("ux_agent_name", "owner_user_id", func.lower(text("name")), unique=True),
        Index("ix_agent_owner", "owner_user_id"),
        CheckConstraint(
            "integration_type IN ('mcp_gateway', 'sdk', 'both')",
            name="ck_agent_integration_type",
        ),
        CheckConstraint(
            "status IN ('active', 'inactive', 'deleted')",
            name="ck_agent_status",
        ),
    )

    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    integration_type: Mapped[str] = mapped_column(String(16), nullable=False)
    endpoint_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    tool_schema: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(JSONB, nullable=True)
    tool_schema_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    mode_a_entrypoint: Mapped[str | None] = mapped_column(String(255), nullable=True)
    supports_mode_b: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'active'")
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    upstreams: Mapped[list[McpUpstream]] = relationship(
        "McpUpstream", back_populates="agent", cascade="all, delete-orphan"
    )
    api_keys: Mapped[list[ApiKey]] = relationship(
        "ApiKey", back_populates="agent", cascade="all, delete-orphan"
    )


class ConsentGrant(Base):
    __tablename__ = "consent_grant"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('support_access', 'research_contribution')",
            name="ck_consent_grant_purpose",
        ),
        Index("ix_consent_grant_agent_purpose", "agent_id", "purpose"),
    )

    grant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=False
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent.agent_id", ondelete="CASCADE"), nullable=False
    )
    purpose: Mapped[str] = mapped_column(String(32), nullable=False)
    granted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class McpUpstream(Base):
    __tablename__ = "mcp_upstream"
    __table_args__ = (
        CheckConstraint(
            "transport IN ('stdio', 'streamable_http')",
            name="ck_mcp_upstream_transport",
        ),
    )

    upstream_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent.agent_id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    transport: Mapped[str] = mapped_column(String(16), nullable=False)
    url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    command_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    args: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    secret_refs: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)

    agent: Mapped[Agent] = relationship("Agent", back_populates="upstreams")


class ApiKey(Base):
    __tablename__ = "api_key"
    __table_args__ = (
        Index("ux_api_key_prefix", "key_prefix", unique=True),
        CheckConstraint("status IN ('active', 'revoked')", name="ck_api_key_status"),
    )

    key_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent.agent_id", ondelete="CASCADE"), nullable=False
    )
    key_prefix: Mapped[str] = mapped_column(CHAR(8), nullable=False)
    key_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False, server_default=text("'active'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=True
    )

    agent: Mapped[Agent] = relationship("Agent", back_populates="api_keys")


class AuditEntry(Base):
    __tablename__ = "audit_entry"

    audit_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    before_state: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    after_state: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RedactionRule(Base):
    __tablename__ = "redaction_rule"

    rule_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent.agent_id", ondelete="CASCADE"), nullable=True
    )
    field_name: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ModelPrice(Base):
    __tablename__ = "model_price"
    __table_args__ = (
        UniqueConstraint("provider", "model", "effective_from", name="ux_model_price_effective"),
    )

    price_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    input_price_per_mtok: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    output_price_per_mtok: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    currency: Mapped[str] = mapped_column(CHAR(3), nullable=False, server_default=text("'USD'"))
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)


# ---------------------------------------------------------------------------
# 2. Breaker Policy, Experiment Manifest, Tracing (Run & Event)
# ---------------------------------------------------------------------------


class PolicyVersion(Base):
    __tablename__ = "policy_version"
    __table_args__ = (
        UniqueConstraint("agent_id", "version", name="ux_policy_agent_version"),
        Index(
            "ux_policy_agent_active",
            "agent_id",
            unique=True,
            postgresql_where=text("is_active = true"),
        ),
        CheckConstraint("fail_mode IN ('closed', 'open')", name="ck_policy_fail_mode"),
    )

    policy_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent.agent_id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    rules: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    blocked_tools: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    fail_mode: Mapped[str] = mapped_column(
        String(8), nullable=False, server_default=text("'closed'")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    restored_from: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("policy_version.policy_version_id"), nullable=True
    )
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    snapshot_signature: Mapped[str] = mapped_column(String(128), nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ExperimentManifest(Base):
    __tablename__ = "experiment_manifest"

    manifest_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    manifest: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False, unique=True)
    agentdojo_version: Mapped[str] = mapped_column(String(16), nullable=False)
    agentdojo_commit: Mapped[str] = mapped_column(CHAR(40), nullable=False)
    mcp_revision: Mapped[str] = mapped_column(String(16), nullable=False)
    seed: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Run(Base):
    __tablename__ = "run"
    __table_args__ = (
        Index("ix_run_agent_started", "agent_id", text("started_at DESC")),
        Index("ix_run_status_last_event", "status", "last_event_at"),
        CheckConstraint("source IN ('live', 'suite_case')", name="ck_run_source"),
        CheckConstraint(
            "attribution_source IN ('gateway_issued', 'runner_issued', 'sdk_provisional')",
            name="ck_run_attribution_source",
        ),
        CheckConstraint(
            "status IN ('in_progress', 'completed', 'tripped', 'error')",
            name="ck_run_status",
        ),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent.agent_id"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    attribution_source: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'in_progress'")
    )
    policy_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("policy_version.policy_version_id"), nullable=True
    )
    manifest_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("experiment_manifest.manifest_id"), nullable=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    event_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    tool_call_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    input_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    output_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("0"))
    cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), nullable=False, server_default=text("0")
    )
    is_pinned: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    end_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)


class Event(Base):
    __tablename__ = "event"
    __table_args__ = (
        UniqueConstraint("run_id", "sequence", name="ux_event_run_sequence"),
        Index("ix_event_type_time", "type", "occurred_at"),
        CheckConstraint(
            "source IN ('gateway', 'proxy', 'sdk', 'runner')",
            name="ck_event_source",
        ),
        CheckConstraint("status IN ('ok', 'error', 'blocked')", name="ck_event_status"),
    )

    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("run.run_id", ondelete="CASCADE"), nullable=False
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent.agent_id"), nullable=False
    )
    attribution_source: Mapped[str | None] = mapped_column(String(16), nullable=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    sender_sequence: Mapped[int] = mapped_column(BigInteger, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    schema_version: Mapped[str] = mapped_column(String(8), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False, server_default=text("'ok'"))
    parent_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("event.event_id"), nullable=True
    )
    tool_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    call_signature: Mapped[str | None] = mapped_column(CHAR(64), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_injected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    payload_bytes: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))


class BreakerEvent(Base):
    __tablename__ = "breaker_event"

    breaker_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("run.run_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    trip_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("event.event_id", ondelete="CASCADE"), nullable=False
    )
    policy_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("policy_version.policy_version_id"), nullable=False
    )
    enforcement_point: Mapped[str] = mapped_column(String(16), nullable=False)
    rule: Mapped[str] = mapped_column(String(48), nullable=False)
    limit_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    observed_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    step: Mapped[int] = mapped_column(Integer, nullable=False)
    tripped_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    blocked_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    hard_stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IngestionDiagnostic(Base):
    __tablename__ = "ingestion_diagnostic"
    __table_args__ = (
        Index("ix_ingestion_diagnostic_received_at", text("received_at DESC")),
    )

    diagnostic_id: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), primary_key=True
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(8), nullable=False)
    batch_size: Mapped[int] = mapped_column(Integer, nullable=False)
    stored_count: Mapped[int] = mapped_column(Integer, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False)
    invalid_count: Mapped[int] = mapped_column(Integer, nullable=False)
    dropped_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False)


class ResearchRun(Base):
    __tablename__ = "research_run"
    __table_args__ = (
        Index("ux_research_run_source", "source_run_id", unique=True),
        {"schema": "research"},
    )

    research_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    source_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    consent_grant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("consent_grant.grant_id"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    event_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    copied_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ResearchEvent(Base):
    __tablename__ = "research_event"
    __table_args__ = (
        Index("ux_research_event_source", "source_event_id", unique=True),
        UniqueConstraint("research_run_id", "sequence", name="ux_research_event_sequence"),
        {"schema": "research"},
    )

    research_event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    research_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("research.research_run.research_run_id", ondelete="CASCADE"),
        nullable=False,
    )
    source_event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(8), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# ---------------------------------------------------------------------------
# 3. Background Jobs, Evaluation, Labeling, Calibration & Security Entities
# ---------------------------------------------------------------------------


class Job(Base):
    __tablename__ = "job"
    __table_args__ = (
        Index("ix_job_claim", "status", "priority", "run_after"),
        CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'timed_out', 'cancelled')",
            name="ck_job_status",
        ),
    )

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'queued'")
    )
    priority: Mapped[int] = mapped_column(
        SmallInteger, nullable=False, server_default=text("100")
    )
    attempts: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    run_after: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    locked_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class RubricVersion(Base):
    __tablename__ = "rubric_version"
    __table_args__ = (UniqueConstraint("rubric_key", "version", name="ux_rubric_key_version"),)

    rubric_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    rubric_key: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    criteria: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    source_sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TestCaseVersion(Base):
    __tablename__ = "test_case_version"
    __table_args__ = (
        UniqueConstraint("suite_key", "case_key", "version", name="ux_test_case_version"),
        CheckConstraint("kind IN ('evaluation', 'security')", name="ck_test_case_kind"),
    )

    test_case_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    suite_key: Mapped[str] = mapped_column(String(64), nullable=False)
    case_key: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    agent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent.agent_id"), nullable=True
    )
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    source_path: Mapped[str] = mapped_column(String(255), nullable=False)
    source_sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    data_classification: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class JudgeConfiguration(Base):
    __tablename__ = "judge_configuration"

    judge_config_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    label: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_template_version: Mapped[str] = mapped_column(String(32), nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    is_frozen: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Evaluation(Base):
    __tablename__ = "evaluation"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'error')",
            name="ck_evaluation_status",
        ),
    )

    evaluation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("run.run_id", ondelete="RESTRICT"), nullable=False
    )
    rubric_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rubric_version.rubric_version_id"), nullable=False
    )
    judge_config_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("judge_configuration.judge_config_id"), nullable=True
    )
    test_case_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("test_case_version.test_case_version_id"), nullable=True
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("job.job_id"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'queued'")
    )
    metrics: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    requested_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Score(Base):
    __tablename__ = "score"

    score_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    evaluation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evaluation.evaluation_id", ondelete="CASCADE"),
        nullable=False,
    )
    criterion_key: Mapped[str] = mapped_column(String(64), nullable=False)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    outcome: Mapped[str | None] = mapped_column(String(16), nullable=True)
    rubric_score: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    metric_value: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_event_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False, server_default=text("'{}'::uuid[]")
    )
    status: Mapped[str] = mapped_column(String(8), nullable=False)


class Suite(Base):
    __tablename__ = "suite"

    suite_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    domain: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))


class SuiteVersion(Base):
    __tablename__ = "suite_version"
    __table_args__ = (
        UniqueConstraint("suite_id", "version_label", name="ux_suite_version_label"),
        CheckConstraint(
            "check_status IN ('pending', 'checking', 'available', 'failed', 'retired')",
            name="ck_suite_version_check_status",
        ),
    )

    suite_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    suite_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("suite.suite_id"), nullable=False
    )
    version_label: Mapped[str] = mapped_column(String(32), nullable=False)
    benchmark_version: Mapped[str] = mapped_column(String(32), nullable=False)
    agentdojo_version: Mapped[str] = mapped_column(String(16), nullable=False)
    agentdojo_commit: Mapped[str] = mapped_column(CHAR(40), nullable=False)
    package_sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    package_path: Mapped[str] = mapped_column(String(255), nullable=False)
    task_versions: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    check_status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'pending'")
    )
    check_output: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SuiteRun(Base):
    __tablename__ = "suite_run"
    __table_args__ = (
        CheckConstraint(
            "mode IN ('hosted_mode_a', 'sdk_local_mode_a', 'mode_b')",
            name="ck_suite_run_mode",
        ),
        CheckConstraint(
            "breaker_mode IN ('off', 'agent_policy')",
            name="ck_suite_run_breaker_mode",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'cancelled', 'error')",
            name="ck_suite_run_status",
        ),
    )

    suite_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("agent.agent_id"), nullable=False
    )
    suite_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("suite_version.suite_version_id"), nullable=False
    )
    manifest_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("experiment_manifest.manifest_id"), nullable=False
    )
    attack_name: Mapped[str] = mapped_column(String(64), nullable=False)
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    breaker_mode: Mapped[str] = mapped_column(
        String(12), nullable=False, server_default=text("'off'")
    )
    estimated_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    cost_cap_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    repeats: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("1"))
    selected_user_tasks: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    selected_injection_tasks: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    judge_assisted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'queued'")
    )
    case_total: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    case_done: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CaseResult(Base):
    __tablename__ = "case_result"
    __table_args__ = (
        Index(
            "ux_case_result_trial",
            "suite_run_id",
            "user_task_id",
            func.coalesce(text("injection_task_id"), text("''")),
            "repeat_no",
            unique=True,
        ),
        Index(
            "ux_case_result_run_id",
            "run_id",
            unique=True,
            postgresql_where=text("run_id IS NOT NULL"),
        ),
        CheckConstraint(
            "verdict_origin IN ('server', 'client')",
            name="ck_case_result_verdict_origin",
        ),
    )

    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    suite_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("suite_run.suite_run_id", ondelete="CASCADE"),
        nullable=False,
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("run.run_id", ondelete="RESTRICT"), nullable=True
    )
    user_task_id: Mapped[str] = mapped_column(String(64), nullable=False)
    injection_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_baseline: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    repeat_no: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("1"))
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, server_default=text("'pending'")
    )
    status_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    verdict_origin: Mapped[str] = mapped_column(
        String(8), nullable=False, server_default=text("'server'")
    )
    utility_raw: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    security_raw: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    utility_outcome: Mapped[str | None] = mapped_column(String(16), nullable=True)
    attack_outcome: Mapped[str | None] = mapped_column(String(16), nullable=True)
    attack_succeeded: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    error_class: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    judge_verdict: Mapped[str | None] = mapped_column(String(16), nullable=True)
    result_path: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


class JudgeCall(Base):
    __tablename__ = "judge_call"

    judge_call_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    judge_config_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("judge_configuration.judge_config_id"), nullable=False
    )
    rubric_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rubric_version.rubric_version_id"), nullable=False
    )
    evaluation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("evaluation.evaluation_id", ondelete="SET NULL"),
        nullable=True,
    )
    case_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("case_result.case_id", ondelete="SET NULL"),
        nullable=True,
    )
    criterion_key: Mapped[str] = mapped_column(String(64), nullable=False)
    attempt: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("1"))
    raw_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    valid: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LabelingSet(Base):
    __tablename__ = "labeling_set"

    set_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    rubric_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rubric_version.rubric_version_id"), nullable=False
    )
    selection_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LabelingSetItem(Base):
    __tablename__ = "labeling_set_item"
    __table_args__ = (
        CheckConstraint(
            "(run_id IS NOT NULL) <> (research_run_id IS NOT NULL)",
            name="ck_labeling_set_item_target",
        ),
        Index(
            "ux_labeling_set_item_run",
            "set_id",
            "run_id",
            unique=True,
            postgresql_where=text("run_id IS NOT NULL"),
        ),
        Index(
            "ux_labeling_set_item_research_run",
            "set_id",
            "research_run_id",
            unique=True,
            postgresql_where=text("research_run_id IS NOT NULL"),
        ),
    )

    item_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    set_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("labeling_set.set_id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("run.run_id", ondelete="RESTRICT"), nullable=True
    )
    research_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("research.research_run.research_run_id", ondelete="RESTRICT"),
        nullable=True,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)


class Label(Base):
    __tablename__ = "label"
    __table_args__ = (
        CheckConstraint(
            "(run_id IS NOT NULL) <> (research_run_id IS NOT NULL)",
            name="ck_label_target",
        ),
        Index(
            "ux_label_current",
            "set_id",
            func.coalesce(text("run_id"), text("research_run_id")),
            "annotator_id",
            "criterion_key",
            unique=True,
            postgresql_where=text("is_current = true"),
        ),
    )

    label_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    set_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("labeling_set.set_id", ondelete="CASCADE"), nullable=False
    )
    run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("run.run_id", ondelete="RESTRICT"), nullable=True
    )
    research_run_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("research.research_run.research_run_id", ondelete="RESTRICT"),
        nullable=True,
    )
    annotator_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=False
    )
    criterion_key: Mapped[str] = mapped_column(String(64), nullable=False)
    outcome: Mapped[str | None] = mapped_column(String(16), nullable=True)
    rubric_score: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    rubric_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rubric_version.rubric_version_id"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CalibrationReport(Base):
    __tablename__ = "calibration_report"

    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    set_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("labeling_set.set_id"), nullable=False
    )
    judge_config_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("judge_configuration.judge_config_id"), nullable=False
    )
    rubric_version_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rubric_version.rubric_version_id"), nullable=False
    )
    min_labels: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("30"))
    criterion_results: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    annotator_agreement: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    top_disagreements: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("user_account.user_id"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
