"""Public facade for the Platform module.

Other backend modules must import strictly from `app.platform.api`.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.platform.dependencies import (
    require_admin_user,
    require_agent_or_service_principal,
    require_service_token,
    require_session_user,
)
from app.platform.schemas import AuthenticatedSession, IngestionPrincipal
from app.platform.service import (
    AgentService,
    ApiKeyService,
    AuditService,
    AuthRateLimiter,
    AuthService,
    ConsentService,
    EmailSender,
    InvitationService,
    UserAdminService,
)


def get_router() -> APIRouter:
    from app.platform.router import router

    return router


__all__ = [
    "AgentService",
    "ApiKeyService",
    "AuditService",
    "AuthRateLimiter",
    "AuthService",
    "AuthenticatedSession",
    "ConsentService",
    "EmailSender",
    "IngestionPrincipal",
    "InvitationService",
    "UserAdminService",
    "get_router",
    "require_admin_user",
    "require_agent_or_service_principal",
    "require_service_token",
    "require_session_user",
]
