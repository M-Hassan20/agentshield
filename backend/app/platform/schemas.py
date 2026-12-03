from __future__ import annotations

import ipaddress
import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator, model_validator

from app.core.schemas import ResponseModel, StrictRequestModel

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_and_validate_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned or len(cleaned) > 255 or not _EMAIL_RE.match(cleaned):
        raise ValueError("Must be a valid email address.")
    return cleaned


@dataclass(frozen=True, slots=True)
class AuthenticatedSession:
    user_id: uuid.UUID
    email: str
    display_name: str
    role: Literal["user", "admin"]
    must_change_password: bool
    session_id_hash: str
    csrf_token_hash: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


@dataclass(frozen=True, slots=True)
class IngestionPrincipal:
    kind: Literal["agent_key", "service_token"]
    agent_id: uuid.UUID | None = None
    key_id: uuid.UUID | None = None
    key_prefix: str | None = None


# ---------------------------------------------------------------------------
# Auth, Account, Invitation & Admin Schemas
# ---------------------------------------------------------------------------


class LoginRequest(StrictRequestModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        return _normalize_and_validate_email(v)


class SignupRequest(StrictRequestModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=256)
    display_name: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        return _normalize_and_validate_email(v)


class VerifyEmailRequest(StrictRequestModel):
    token: str = Field(min_length=16, max_length=256)


class ResendVerificationRequest(StrictRequestModel):
    email: str = Field(min_length=3, max_length=255)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        return _normalize_and_validate_email(v)


class PasswordResetRequest(StrictRequestModel):
    email: str = Field(min_length=3, max_length=255)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        return _normalize_and_validate_email(v)


class PasswordResetConfirmRequest(StrictRequestModel):
    token: str | None = Field(default=None, min_length=16, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


class ChangePasswordRequest(StrictRequestModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


class AcceptInviteRequest(StrictRequestModel):
    token: str | None = Field(default=None, min_length=16, max_length=256)
    display_name: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=8, max_length=256)


class InviteContextOut(ResponseModel):
    target_email: str
    expires_at: datetime


class AuthStatusResponse(ResponseModel):
    status: str
    message: str


class UserAccountOut(ResponseModel):
    user_id: uuid.UUID
    email: str
    display_name: str
    role: Literal["user", "admin"]
    email_verified_at: datetime | None
    must_change_password: bool
    judge_quota_limit: int | None
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class LoginResponse(ResponseModel):
    user: UserAccountOut
    csrf_token: str
    expires_at: datetime


class AdminInvitationCreateRequest(StrictRequestModel):
    email: str = Field(min_length=3, max_length=255)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        return _normalize_and_validate_email(v)


class AdminInvitationOut(ResponseModel):
    token_id: uuid.UUID
    target_email: str
    expires_at: datetime
    used_at: datetime | None
    created_by: uuid.UUID | None
    created_at: datetime
    status: Literal["pending", "accepted", "expired"]


class AdminQuotaUpdateRequest(StrictRequestModel):
    judge_quota_limit: int | None = Field(default=None, ge=0)


# ---------------------------------------------------------------------------
# Consent Grants & Support Access Schemas
# ---------------------------------------------------------------------------


class ConsentGrantCreateRequest(StrictRequestModel):
    purpose: Literal["support_access", "research_contribution"]
    duration_days: int | None = Field(default=None, ge=1, le=365)


class ConsentGrantOut(ResponseModel):
    grant_id: uuid.UUID
    owner_user_id: uuid.UUID
    agent_id: uuid.UUID
    agent_name: str | None = None
    owner_email: str | None = None
    purpose: Literal["support_access", "research_contribution"]
    granted_at: datetime
    expires_at: datetime | None
    revoked_at: datetime | None
    is_active: bool


# ---------------------------------------------------------------------------
# Agent, Upstream, API Key & Audit Schemas
# ---------------------------------------------------------------------------


class McpUpstreamInput(StrictRequestModel):
    name: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    transport: Literal["stdio", "streamable_http"]
    url: str | None = Field(default=None, max_length=512)
    command_key: str | None = Field(default=None, max_length=64)
    args: list[str] | None = Field(default=None, max_length=32)
    secret_refs: list[str] | None = Field(default=None, max_length=32)

    @model_validator(mode="after")
    def _validate_transport_fields(self) -> McpUpstreamInput:
        if self.transport == "stdio":
            if not self.command_key:
                raise ValueError("command_key is required when transport is 'stdio'.")
            if self.url is not None:
                raise ValueError("url must be omitted when transport is 'stdio'.")
        else:
            if not self.url:
                raise ValueError("url is required when transport is 'streamable_http'.")
            if self.command_key is not None:
                raise ValueError("command_key must be omitted when transport is 'streamable_http'.")
            parsed = urlparse(self.url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise ValueError("streamable_http url must be a valid http:// or https:// URL.")
            try:
                ip = ipaddress.ip_address(parsed.hostname)
                if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
                    raise ValueError("Link-local, metadata, and unspecified IP addresses are forbidden.")
            except ValueError as err:
                if "forbidden" in str(err):
                    raise
        return self


class McpUpstreamOut(ResponseModel):
    upstream_id: uuid.UUID
    name: str
    transport: str
    url: str | None
    command_key: str | None
    args: list[str] | None
    secret_refs: list[str] | None


class AgentCreateRequest(StrictRequestModel):
    name: str = Field(min_length=2, max_length=100, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._ -]*$")
    description: str | None = Field(default=None, max_length=2000)
    integration_type: Literal["mcp_gateway", "sdk", "both"]
    endpoint_url: str | None = Field(default=None, max_length=512)
    upstreams: list[McpUpstreamInput] = Field(default_factory=list, max_length=16)
    tool_schema: dict[str, Any] | list[dict[str, Any]] | None = None
    tool_schema_source: Literal["manual", "discovered"] | None = None
    mode_a_entrypoint: str | None = Field(default=None, max_length=255)
    supports_mode_b: bool = False


class AgentUpdateRequest(StrictRequestModel):
    name: str | None = Field(default=None, min_length=2, max_length=100, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._ -]*$")
    description: str | None = Field(default=None, max_length=2000)
    integration_type: Literal["mcp_gateway", "sdk", "both"] | None = None
    status: Literal["active", "inactive"] | None = None
    endpoint_url: str | None = Field(default=None, max_length=512)
    upstreams: list[McpUpstreamInput] | None = Field(default=None, max_length=16)
    tool_schema: dict[str, Any] | list[dict[str, Any]] | None = None
    tool_schema_source: Literal["manual", "discovered"] | None = None
    mode_a_entrypoint: str | None = Field(default=None, max_length=255)
    supports_mode_b: bool | None = None


class ApiKeySummaryOut(ResponseModel):
    key_id: uuid.UUID
    agent_id: uuid.UUID
    key_prefix: str
    status: str
    created_at: datetime
    created_by: uuid.UUID
    revoked_at: datetime | None
    revoked_by: uuid.UUID | None


class ApiKeyIssuedOut(ResponseModel):
    key_id: uuid.UUID
    agent_id: uuid.UUID
    key_prefix: str
    api_key: str
    created_at: datetime


class AgentSummaryOut(ResponseModel):
    agent_id: uuid.UUID
    owner_user_id: uuid.UUID
    name: str
    description: str | None
    integration_type: str
    status: str
    mode_a_entrypoint: str | None
    supports_mode_b: bool
    active_policy_version: int | None = None
    created_at: datetime
    updated_at: datetime


class AgentDetailOut(AgentSummaryOut):
    endpoint_url: str | None
    tool_schema: dict[str, Any] | list[Any] | None
    tool_schema_source: str | None
    upstreams: list[McpUpstreamOut]
    keys: list[ApiKeySummaryOut]


class AgentRegisteredResponse(ResponseModel):
    agent: AgentDetailOut
    api_key: str
    key_prefix: str
    connection_instructions: dict[str, str]


class PaginatedAgentsOut(ResponseModel):
    items: list[AgentSummaryOut]
    total: int
    page: int
    size: int


class AuditEntryOut(ResponseModel):
    audit_id: int
    actor_user_id: uuid.UUID | None
    action: str
    target_type: str
    target_id: uuid.UUID
    before_state: dict[str, Any] | None
    after_state: dict[str, Any] | None
    occurred_at: datetime


class PaginatedAuditOut(ResponseModel):
    items: list[AuditEntryOut]
    total: int
    page: int
    size: int


# ---------------------------------------------------------------------------
# Redaction Rules, Model Prices & Internal Credential Verification
# ---------------------------------------------------------------------------


class RedactionRuleCreateRequest(StrictRequestModel):
    field_name: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_.-]+$")


class RedactionRuleOut(ResponseModel):
    rule_id: uuid.UUID
    agent_id: uuid.UUID | None
    field_name: str
    created_at: datetime


class ModelPriceItemInput(StrictRequestModel):
    provider: str = Field(min_length=1, max_length=32)
    model: str = Field(min_length=1, max_length=128)
    input_price_per_mtok: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=6)
    output_price_per_mtok: Decimal = Field(ge=Decimal("0"), max_digits=12, decimal_places=6)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    effective_from: date

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, v: str) -> str:
        return v.upper()


class ModelPriceBatchPutRequest(StrictRequestModel):
    prices: list[ModelPriceItemInput] = Field(min_length=1, max_length=200)


class ModelPriceOut(ResponseModel):
    price_id: uuid.UUID
    provider: str
    model: str
    input_price_per_mtok: Decimal
    output_price_per_mtok: Decimal
    currency: str
    effective_from: date


class CredentialVerifyRequest(StrictRequestModel):
    api_key: str = Field(min_length=12, max_length=128)


class CredentialVerifyResponse(ResponseModel):
    valid: bool
    agent_id: uuid.UUID | None = None
    key_id: uuid.UUID | None = None
    key_prefix: str | None = None
    status: str
