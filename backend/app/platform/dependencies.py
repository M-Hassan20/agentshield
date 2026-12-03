from __future__ import annotations

from fastapi import Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import constant_time_equals
from app.core.db import get_db_session
from app.core.errors import ApiError
from app.platform.schemas import AuthenticatedSession, IngestionPrincipal
from app.platform.service import ApiKeyService, AuthService

_STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_PASSWORD_CHANGE_EXEMPT_PATHS = frozenset(
    {
        "/api/v1/auth/me",
        "/api/v1/auth/logout",
        "/api/v1/auth/change-password",
    }
)


async def require_session_user(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
) -> AuthenticatedSession:
    settings = get_settings()
    raw_cookie = request.cookies.get(settings.session_cookie_name)
    require_csrf = request.method.upper() in _STATE_CHANGING_METHODS
    principal = await AuthService.validate_and_touch_session(
        session,
        raw_session_token=raw_cookie,
        csrf_header=x_csrf_token,
        require_csrf=require_csrf,
    )
    if principal.must_change_password and request.url.path not in _PASSWORD_CHANGE_EXEMPT_PATHS:
        raise ApiError(
            status_code=403,
            code="password_change_required",
            message="You must change your temporary password before accessing the workspace.",
            corrective_action="Submit a new password at POST /api/v1/auth/change-password.",
        )
    return principal


async def require_admin_user(
    principal: AuthenticatedSession = Depends(require_session_user),
) -> AuthenticatedSession:
    if principal.role != "admin":
        raise ApiError(
            status_code=403,
            code="forbidden",
            message="Administrator privileges are required for this operation.",
            corrective_action="Sign in with an Admin account.",
        )
    return principal


def _extract_bearer_token(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


async def require_service_token(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> None:
    settings = get_settings()
    token = _extract_bearer_token(authorization)
    if not token or not constant_time_equals(token, settings.interception_service_token):
        raise ApiError(
            status_code=401,
            code="unauthorized",
            message="Valid internal service token is required.",
            corrective_action="Supply the configured INTERCEPTION_SERVICE_TOKEN in Authorization: Bearer.",
        )


async def require_agent_or_service_principal(
    session: AsyncSession = Depends(get_db_session),
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> IngestionPrincipal:
    """Authenticate either an agent API key (Auth = K) or the Interception Service token (Auth = T)."""
    settings = get_settings()
    bearer = _extract_bearer_token(authorization)

    if bearer and constant_time_equals(bearer, settings.interception_service_token):
        return IngestionPrincipal(kind="service_token")

    candidate_key = bearer or (x_api_key.strip() if x_api_key else None)
    if not candidate_key:
        raise ApiError(
            status_code=401,
            code="unauthorized",
            message="Agent API key or internal service token is required.",
            corrective_action="Provide an active agent API key via 'Authorization: Bearer as_...' or 'X-API-Key'.",
        )

    verification = await ApiKeyService.verify_raw_key(session, candidate_key)
    if not verification.valid or verification.agent_id is None:
        raise ApiError(
            status_code=401,
            code="unauthorized",
            message=f"API key authentication failed (status: {verification.status}).",
            corrective_action="Issue a new active API key for the agent and update client credentials.",
        )

    return IngestionPrincipal(
        kind="agent_key",
        agent_id=verification.agent_id,
        key_id=verification.key_id,
        key_prefix=verification.key_prefix,
    )
