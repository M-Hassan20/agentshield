from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AgentShield API"
    app_version: str = "0.2.0"
    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    app_public_url: str = Field(default="http://localhost:5173", alias="APP_PUBLIC_URL")

    database_url: str = Field(
        default="postgresql+asyncpg://agentshield:agentshield_dev_secret_change_me@localhost:5432/agentshield",
        alias="DATABASE_URL",
    )
    db_pool_size: int = Field(default=10, alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=20, alias="DB_MAX_OVERFLOW")

    # Session, Cookie & Auth Security (SDS §5.4.8)
    session_cookie_name: str = Field(default="as_session", alias="SESSION_COOKIE_NAME")
    cookie_secure: bool = Field(default=False, alias="COOKIE_SECURE")
    auth_lockout_failures: int = Field(default=5, ge=1, alias="AUTH_LOCKOUT_FAILURES")
    auth_lockout_minutes: int = Field(default=15, ge=1, alias="AUTH_LOCKOUT_MINUTES")
    session_idle_timeout_minutes: int = Field(default=30, ge=1, alias="SESSION_IDLE_TIMEOUT_MINUTES")
    session_absolute_timeout_hours: int = Field(default=24, ge=1, alias="SESSION_ABSOLUTE_TIMEOUT_HOURS")

    # Token Lifetimes, Consents & Quotas (SRS v1.3 / SDS v1.1 §5.4.8)
    email_verify_token_hours: int = Field(default=24, ge=1, alias="EMAIL_VERIFY_TOKEN_HOURS")
    password_reset_token_hours: int = Field(default=1, ge=1, alias="PASSWORD_RESET_TOKEN_HOURS")
    admin_invite_token_hours: int = Field(default=72, ge=1, alias="ADMIN_INVITE_TOKEN_HOURS")
    support_access_default_days: int = Field(default=7, ge=1, alias="SUPPORT_ACCESS_DEFAULT_DAYS")
    user_judge_quota_calls: int = Field(default=100, ge=0, alias="USER_JUDGE_QUOTA_CALLS")
    user_judge_quota_window_hours: int = Field(
        default=24, ge=1, alias="USER_JUDGE_QUOTA_WINDOW_HOURS"
    )
    auth_rate_limit_requests: int = Field(default=5, ge=1, alias="AUTH_RATE_LIMIT_REQUESTS")
    auth_rate_limit_window_minutes: int = Field(
        default=15, ge=1, alias="AUTH_RATE_LIMIT_WINDOW_MINUTES"
    )

    # Transactional Email / SMTP (console-logs links only when SMTP_HOST is unset)
    smtp_host: str | None = Field(default=None, alias="SMTP_HOST")
    smtp_port: int = Field(default=587, ge=1, le=65535, alias="SMTP_PORT")
    smtp_username: str | None = Field(default=None, alias="SMTP_USERNAME")
    smtp_password: str | None = Field(default=None, alias="SMTP_PASSWORD")
    smtp_from_email: str = Field(default="noreply@agentshield.dev", alias="SMTP_FROM_EMAIL")
    smtp_use_tls: bool = Field(default=True, alias="SMTP_USE_TLS")

    # CORS
    cors_allowed_origins_raw: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ALLOWED_ORIGINS",
    )

    # Interception Service & Cryptographic Secrets
    interception_service_token: str = Field(
        default="as_svc_dev_token_replace_in_production_9f8e7d6c5b4a3210",
        min_length=16,
        alias="INTERCEPTION_SERVICE_TOKEN",
    )
    interception_internal_url: str = Field(
        default="http://localhost:8443",
        alias="INTERCEPTION_INTERNAL_URL",
    )
    policy_signing_private_key_hex: str = Field(
        default="4c0883a69102937d6231471b5dbb6204fe5129617082792ae468d01a3f362318",
        alias="POLICY_SIGNING_PRIVATE_KEY_HEX",
    )

    # Tracing, Ingestion, Retention & Worker Operational Defaults
    run_inactivity_complete_minutes: int = Field(
        default=5, ge=1, alias="RUN_INACTIVITY_COMPLETE_MINUTES"
    )
    event_batch_max_events: int = Field(default=500, ge=1, alias="EVENT_BATCH_MAX_EVENTS")
    event_batch_max_bytes: int = Field(default=1_048_576, ge=1024, alias="EVENT_BATCH_MAX_BYTES")
    payload_view_truncate_bytes: int = Field(
        default=65_536, ge=1024, alias="PAYLOAD_VIEW_TRUNCATE_BYTES"
    )
    retention_days: int = Field(default=0, ge=0, alias="RETENTION_DAYS")
    job_heartbeat_timeout_minutes: int = Field(
        default=15,
        ge=1,
        validation_alias=AliasChoices("JOB_HEARTBEAT_TIMEOUT_MINUTES", "JOB_TIMEOUT_MINUTES"),
    )

    # Upstream MCP Security Allowlists
    allowed_stdio_commands_raw: str = Field(
        default='{"mcp_crm_fixture":["python","-m","agentshield_fixtures.crm"],"mcp_ticketing_fixture":["python","-m","agentshield_fixtures.ticketing"]}',
        alias="ALLOWED_STDIO_COMMANDS",
    )
    allow_private_upstream_hosts: bool = Field(
        default=True,
        alias="ALLOW_PRIVATE_UPSTREAM_HOSTS",
    )

    # Initial Admin Bootstrap (FR-121: seeded on first startup with forced password change)
    bootstrap_admin_email: str | None = Field(
        default="iammhassan1120@gmail.com",
        alias="BOOTSTRAP_ADMIN_EMAIL",
    )
    bootstrap_admin_password: str | None = Field(
        default="Admin@AgentShield2026!",
        alias="BOOTSTRAP_ADMIN_PASSWORD",
    )
    bootstrap_admin_display_name: str = Field(
        default="System Administrator",
        alias="BOOTSTRAP_ADMIN_DISPLAY_NAME",
    )

    @field_validator("policy_signing_private_key_hex")
    @classmethod
    def _validate_ed25519_hex(cls, value: str) -> str:
        raw = bytes.fromhex(value.strip())
        if len(raw) != 32:
            raise ValueError(
                "POLICY_SIGNING_PRIVATE_KEY_HEX must decode to exactly 32 bytes (64 hex chars)."
            )
        return value.strip().lower()

    @property
    def job_timeout_minutes(self) -> int:
        return self.job_heartbeat_timeout_minutes

    @property
    def cors_allowed_origins(self) -> list[str]:
        origins = [item.strip() for item in self.cors_allowed_origins_raw.split(",") if item.strip()]
        if "*" in origins:
            raise ValueError(
                "Wildcard '*' is forbidden in CORS_ALLOWED_ORIGINS when credentials are enabled."
            )
        return origins

    @property
    def allowed_stdio_commands(self) -> dict[str, list[str]]:
        parsed: Any = json.loads(self.allowed_stdio_commands_raw)
        if not isinstance(parsed, dict):
            raise ValueError(
                "ALLOWED_STDIO_COMMANDS must be a JSON object mapping command_key to argv list."
            )
        return {str(k): [str(arg) for arg in v] for k, v in parsed.items() if isinstance(v, list)}

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
