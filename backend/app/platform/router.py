from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db_session
from app.core.errors import ApiError
from app.db.models import UserAccount
from app.platform.dependencies import (
    require_admin_user,
    require_service_token,
    require_session_user,
)
from app.platform.schemas import (
    AcceptInviteRequest,
    AdminInvitationCreateRequest,
    AdminInvitationOut,
    AdminQuotaUpdateRequest,
    AgentCreateRequest,
    AgentDetailOut,
    AgentRegisteredResponse,
    AgentUpdateRequest,
    ApiKeyIssuedOut,
    ApiKeySummaryOut,
    AuthenticatedSession,
    AuthStatusResponse,
    ChangePasswordRequest,
    ConsentGrantCreateRequest,
    ConsentGrantOut,
    CredentialVerifyRequest,
    CredentialVerifyResponse,
    InviteContextOut,
    LoginRequest,
    LoginResponse,
    ModelPriceBatchPutRequest,
    ModelPriceOut,
    PaginatedAgentsOut,
    PaginatedAuditOut,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    RedactionRuleCreateRequest,
    RedactionRuleOut,
    ResendVerificationRequest,
    SignupRequest,
    UserAccountOut,
    VerifyEmailRequest,
)
from app.platform.service import (
    AgentService,
    ApiKeyService,
    AuthService,
    ConsentService,
    InvitationService,
    ModelPriceService,
    RedactionRuleService,
    UserAdminService,
)

router = APIRouter()


INVITE_COOKIE_NAME = "as_invite_token"
RESET_COOKIE_NAME = "as_reset_token"


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# ---------------------------------------------------------------------------
# Auth & Account Lifecycle Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/api/v1/auth/signup",
    response_model=UserAccountOut,
    status_code=status.HTTP_201_CREATED,
    tags=["auth"],
)
async def signup(
    payload: SignupRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> UserAccountOut:
    return await AuthService.signup(
        session,
        email=payload.email,
        password=payload.password,
        display_name=payload.display_name,
        client_ip=_client_ip(request),
    )


@router.get("/api/v1/auth/verify-email/open", tags=["auth"])
async def verify_email_open(
    token: str = Query(min_length=16, max_length=256),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    base = get_settings().app_public_url.rstrip("/")
    await AuthService.verify_email(session, raw_token=token)
    return RedirectResponse(url=f"{base}/verify-email", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/api/v1/auth/verify-email", response_model=UserAccountOut, tags=["auth"])
async def verify_email(
    payload: VerifyEmailRequest,
    session: AsyncSession = Depends(get_db_session),
) -> UserAccountOut:
    return await AuthService.verify_email(session, raw_token=payload.token)


@router.post(
    "/api/v1/auth/resend-verification",
    response_model=AuthStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["auth"],
)
async def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> AuthStatusResponse:
    return await AuthService.resend_verification(
        session,
        email=payload.email,
        client_ip=_client_ip(request),
    )


@router.post(
    "/api/v1/auth/password-reset/request",
    response_model=AuthStatusResponse,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["auth"],
)
async def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> AuthStatusResponse:
    return await AuthService.request_password_reset(
        session,
        email=payload.email,
        client_ip=_client_ip(request),
    )


@router.get("/api/v1/auth/reset-password/open", tags=["auth"])
async def open_password_reset_handoff(
    token: str = Query(min_length=16, max_length=256),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    settings = get_settings()
    base = settings.app_public_url.rstrip("/")
    await AuthService.inspect_reset_token(session, raw_token=token)
    redirect = RedirectResponse(url=f"{base}/reset-password", status_code=status.HTTP_303_SEE_OTHER)
    redirect.set_cookie(
        key=RESET_COOKIE_NAME,
        value=token.strip(),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.password_reset_token_hours * 3600,
        path="/api/v1/auth",
    )
    return redirect


@router.post("/api/v1/auth/password-reset/confirm", response_model=AuthStatusResponse, tags=["auth"])
async def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> AuthStatusResponse:
    raw_token = payload.token or request.cookies.get(RESET_COOKIE_NAME)
    if not raw_token:
        raise ApiError(
            status_code=400,
            code="invalid_or_expired_token",
            message="Password reset token is missing or expired.",
            corrective_action="Open the password reset link from your email or request a fresh link.",
        )
    result = await AuthService.confirm_password_reset(
        session,
        raw_token=raw_token,
        new_password=payload.new_password,
    )
    response.delete_cookie(key=RESET_COOKIE_NAME, path="/api/v1/auth")
    return result


@router.post("/api/v1/auth/change-password", response_model=UserAccountOut, tags=["auth"])
async def change_password(
    payload: ChangePasswordRequest,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> UserAccountOut:
    return await AuthService.change_password(
        session,
        principal=principal,
        current_password=payload.current_password,
        new_password=payload.new_password,
    )


@router.get("/api/v1/auth/invite/open", tags=["auth"])
async def open_admin_invitation_handoff(
    token: str = Query(min_length=16, max_length=256),
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    settings = get_settings()
    base = settings.app_public_url.rstrip("/")
    await InvitationService.inspect_active_invitation(session, raw_token=token)
    redirect = RedirectResponse(url=f"{base}/accept-invite", status_code=status.HTTP_303_SEE_OTHER)
    redirect.set_cookie(
        key=INVITE_COOKIE_NAME,
        value=token.strip(),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.admin_invite_token_hours * 3600,
        path="/api/v1/auth",
    )
    return redirect


@router.get("/api/v1/auth/invite/context", response_model=InviteContextOut, tags=["auth"])
async def get_admin_invitation_context(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
) -> InviteContextOut:
    raw_token = request.cookies.get(INVITE_COOKIE_NAME)
    if not raw_token:
        raise ApiError(
            status_code=400,
            code="invalid_or_expired_token",
            message="No active invitation session was found.",
            corrective_action="Open the invitation link sent to your email.",
        )
    return await InvitationService.inspect_active_invitation(session, raw_token=raw_token)


@router.post(
    "/api/v1/auth/accept-invite",
    response_model=UserAccountOut,
    status_code=status.HTTP_201_CREATED,
    tags=["auth"],
)
async def accept_invite(
    payload: AcceptInviteRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> UserAccountOut:
    raw_token = payload.token or request.cookies.get(INVITE_COOKIE_NAME)
    if not raw_token:
        raise ApiError(
            status_code=400,
            code="invalid_or_expired_token",
            message="Admin invitation token is missing or expired.",
            corrective_action="Open the invitation link sent to your email.",
        )
    created = await InvitationService.accept_invitation(
        session,
        raw_token=raw_token,
        display_name=payload.display_name,
        password=payload.password,
    )
    response.delete_cookie(key=INVITE_COOKIE_NAME, path="/api/v1/auth")
    return created


@router.post("/api/v1/auth/login", response_model=LoginResponse, tags=["auth"])
async def login(
    payload: LoginRequest,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> LoginResponse:
    settings = get_settings()
    user_out, raw_session_token, raw_csrf_token, expires_at = await AuthService.login(
        session, email=payload.email, password=payload.password
    )
    max_age = settings.session_absolute_timeout_hours * 3600
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        max_age=max_age,
        path="/",
    )
    return LoginResponse(user=user_out, csrf_token=raw_csrf_token, expires_at=expires_at)


@router.post("/api/v1/auth/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["auth"])
async def logout(
    response: Response,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    settings = get_settings()
    await AuthService.logout(session, principal.session_id_hash)
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/api/v1/auth/me", response_model=UserAccountOut, tags=["auth"])
async def get_current_user(
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> UserAccountOut:
    user = await session.scalar(
        select(UserAccount).where(UserAccount.user_id == principal.user_id)
    )
    return UserAccountOut.model_validate(user)


# ---------------------------------------------------------------------------
# Admin User, Invitation & Support-Grant Endpoints
# ---------------------------------------------------------------------------


@router.get("/api/v1/admin/users", response_model=list[UserAccountOut], tags=["admin"])
async def list_users(
    _admin: AuthenticatedSession = Depends(require_admin_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[UserAccountOut]:
    return await UserAdminService.list_users(session)


@router.patch(
    "/api/v1/admin/users/{user_id}/quota",
    response_model=UserAccountOut,
    tags=["admin"],
)
async def update_user_quota(
    user_id: uuid.UUID,
    payload: AdminQuotaUpdateRequest,
    admin: AuthenticatedSession = Depends(require_admin_user),
    session: AsyncSession = Depends(get_db_session),
) -> UserAccountOut:
    return await UserAdminService.update_user_quota(
        session,
        target_user_id=user_id,
        judge_quota_limit=payload.judge_quota_limit,
        actor_user_id=admin.user_id,
    )


@router.post(
    "/api/v1/admin/invitations",
    response_model=AdminInvitationOut,
    status_code=status.HTTP_201_CREATED,
    tags=["admin"],
)
async def create_admin_invitation(
    payload: AdminInvitationCreateRequest,
    admin: AuthenticatedSession = Depends(require_admin_user),
    session: AsyncSession = Depends(get_db_session),
) -> AdminInvitationOut:
    return await InvitationService.create_invitation(
        session,
        email=payload.email,
        actor_user_id=admin.user_id,
    )


@router.get(
    "/api/v1/admin/invitations",
    response_model=list[AdminInvitationOut],
    tags=["admin"],
)
async def list_admin_invitations(
    _admin: AuthenticatedSession = Depends(require_admin_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[AdminInvitationOut]:
    return await InvitationService.list_invitations(session)


@router.post(
    "/api/v1/admin/invitations/{token_id}/revoke",
    response_model=AdminInvitationOut,
    tags=["admin"],
)
async def revoke_admin_invitation(
    token_id: uuid.UUID,
    admin: AuthenticatedSession = Depends(require_admin_user),
    session: AsyncSession = Depends(get_db_session),
) -> AdminInvitationOut:
    return await InvitationService.revoke_invitation(
        session,
        token_id=token_id,
        actor_user_id=admin.user_id,
    )


@router.get(
    "/api/v1/admin/support/grants",
    response_model=list[ConsentGrantOut],
    tags=["admin", "consents"],
)
async def list_active_support_grants(
    _admin: AuthenticatedSession = Depends(require_admin_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[ConsentGrantOut]:
    return await ConsentService.list_active_support_grants(session)


# ---------------------------------------------------------------------------
# Owner-Scoped Agents, Keys, Audit, Redaction & Consents Endpoints
# ---------------------------------------------------------------------------


@router.get("/api/v1/agents", response_model=PaginatedAgentsOut, tags=["agents"])
async def list_agents(
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedAgentsOut:
    return await AgentService.list_agents(
        session,
        owner_user_id=principal.user_id,
        status_filter=status_filter,
        page=page,
        size=size,
    )


@router.post(
    "/api/v1/agents",
    response_model=AgentRegisteredResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["agents"],
)
async def register_agent(
    payload: AgentCreateRequest,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> AgentRegisteredResponse:
    return await AgentService.register_agent(
        session, payload=payload, actor_user_id=principal.user_id
    )


@router.get("/api/v1/agents/{agent_id}", response_model=AgentDetailOut, tags=["agents"])
async def get_agent(
    agent_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> AgentDetailOut:
    return await AgentService.get_agent_detail(
        session, agent_id=agent_id, owner_user_id=principal.user_id
    )


@router.patch("/api/v1/agents/{agent_id}", response_model=AgentDetailOut, tags=["agents"])
async def update_agent(
    agent_id: uuid.UUID,
    payload: AgentUpdateRequest,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> AgentDetailOut:
    return await AgentService.update_agent(
        session,
        agent_id=agent_id,
        payload=payload,
        actor_user_id=principal.user_id,
    )


@router.delete(
    "/api/v1/agents/{agent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["agents"],
)
async def delete_agent(
    agent_id: uuid.UUID,
    confirm: bool = Query(default=False),
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await AgentService.delete_agent(
        session,
        agent_id=agent_id,
        confirm=confirm,
        actor_user_id=principal.user_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/api/v1/agents/{agent_id}/keys",
    response_model=ApiKeyIssuedOut,
    status_code=status.HTTP_201_CREATED,
    tags=["agents"],
)
async def issue_agent_key(
    agent_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiKeyIssuedOut:
    return await AgentService.issue_agent_key(
        session, agent_id=agent_id, actor_user_id=principal.user_id
    )


@router.post(
    "/api/v1/agents/{agent_id}/keys/{key_id}/revoke",
    response_model=ApiKeySummaryOut,
    tags=["agents"],
)
async def revoke_agent_key(
    agent_id: uuid.UUID,
    key_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiKeySummaryOut:
    return await AgentService.revoke_agent_key(
        session,
        agent_id=agent_id,
        key_id=key_id,
        actor_user_id=principal.user_id,
    )


@router.get("/api/v1/agents/{agent_id}/audit", response_model=PaginatedAuditOut, tags=["agents"])
async def list_agent_audit(
    agent_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=200),
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> PaginatedAuditOut:
    return await AgentService.list_agent_audit(
        session,
        agent_id=agent_id,
        owner_user_id=principal.user_id,
        page=page,
        size=size,
    )


@router.get(
    "/api/v1/agents/{agent_id}/consents",
    response_model=list[ConsentGrantOut],
    tags=["consents"],
)
async def list_agent_consents(
    agent_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[ConsentGrantOut]:
    return await ConsentService.list_consents_for_agent(
        session,
        agent_id=agent_id,
        owner_user_id=principal.user_id,
    )


@router.post(
    "/api/v1/agents/{agent_id}/consents",
    response_model=ConsentGrantOut,
    status_code=status.HTTP_201_CREATED,
    tags=["consents"],
)
async def grant_agent_consent(
    agent_id: uuid.UUID,
    payload: ConsentGrantCreateRequest,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> ConsentGrantOut:
    return await ConsentService.grant_consent(
        session,
        agent_id=agent_id,
        owner_user_id=principal.user_id,
        payload=payload,
    )


@router.post(
    "/api/v1/agents/{agent_id}/consents/{grant_id}/revoke",
    response_model=ConsentGrantOut,
    tags=["consents"],
)
async def revoke_agent_consent(
    agent_id: uuid.UUID,
    grant_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> ConsentGrantOut:
    return await ConsentService.revoke_consent(
        session,
        agent_id=agent_id,
        grant_id=grant_id,
        owner_user_id=principal.user_id,
    )


@router.get(
    "/api/v1/agents/{agent_id}/redaction-rules",
    response_model=list[RedactionRuleOut],
    tags=["redaction"],
)
async def list_redaction_rules(
    agent_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[RedactionRuleOut]:
    return await RedactionRuleService.list_rules(
        session, agent_id=agent_id, owner_user_id=principal.user_id
    )


@router.post(
    "/api/v1/agents/{agent_id}/redaction-rules",
    response_model=RedactionRuleOut,
    status_code=status.HTTP_201_CREATED,
    tags=["redaction"],
)
async def create_redaction_rule(
    agent_id: uuid.UUID,
    payload: RedactionRuleCreateRequest,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> RedactionRuleOut:
    return await RedactionRuleService.add_rule(
        session,
        agent_id=agent_id,
        field_name=payload.field_name,
        actor_user_id=principal.user_id,
    )


@router.delete(
    "/api/v1/agents/{agent_id}/redaction-rules/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["redaction"],
)
async def delete_redaction_rule(
    agent_id: uuid.UUID,
    rule_id: uuid.UUID,
    principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    await RedactionRuleService.delete_rule(
        session,
        agent_id=agent_id,
        rule_id=rule_id,
        actor_user_id=principal.user_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Model Prices (GET: User + Admin; PUT: Admin Only) & Internal Key Verify
# ---------------------------------------------------------------------------


@router.get("/api/v1/model-prices", response_model=list[ModelPriceOut], tags=["pricing"])
async def list_model_prices(
    _principal: AuthenticatedSession = Depends(require_session_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[ModelPriceOut]:
    return await ModelPriceService.list_prices(session)


@router.put("/api/v1/model-prices", response_model=list[ModelPriceOut], tags=["pricing"])
async def put_model_prices(
    payload: ModelPriceBatchPutRequest,
    admin: AuthenticatedSession = Depends(require_admin_user),
    session: AsyncSession = Depends(get_db_session),
) -> list[ModelPriceOut]:
    return await ModelPriceService.upsert_prices(
        session, items=payload.prices, actor_user_id=admin.user_id
    )


@router.post(
    "/internal/v1/credentials/verify",
    response_model=CredentialVerifyResponse,
    dependencies=[Depends(require_service_token)],
    tags=["internal"],
)
async def internal_verify_credential(
    payload: CredentialVerifyRequest,
    session: AsyncSession = Depends(get_db_session),
) -> CredentialVerifyResponse:
    return await ApiKeyService.verify_raw_key(session, payload.api_key)
