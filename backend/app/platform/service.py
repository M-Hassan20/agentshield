from __future__ import annotations

import asyncio
import ipaddress
import logging
import smtplib
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Any, ClassVar, Literal
from urllib.parse import urlencode, urlparse

import httpx
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.breaker_policy.api import (
    create_default_policy_for_agent,
    get_active_policy_version_number,
)
from app.core.config import get_settings
from app.core.crypto import (
    constant_time_equals,
    generate_agent_api_key,
    generate_opaque_token,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.core.errors import ApiError
from app.db.models import (
    Agent,
    ApiKey,
    AuditEntry,
    AuthToken,
    ConsentGrant,
    McpUpstream,
    ModelPrice,
    RedactionRule,
    UserAccount,
    UserSession,
)
from app.platform.email_templates import (
    EMAIL_LOGO_CID,
    RenderedEmail,
     get_email_logo_png_bytes,
    render_transactional_email,
)
from app.platform.schemas import (
    AdminInvitationOut,
    AgentCreateRequest,
    AgentDetailOut,
    AgentRegisteredResponse,
    AgentSummaryOut,
    AgentUpdateRequest,
    ApiKeyIssuedOut,
    ApiKeySummaryOut,
    AuditEntryOut,
    AuthenticatedSession,
    AuthStatusResponse,
    ConsentGrantCreateRequest,
    ConsentGrantOut,
    CredentialVerifyResponse,
    InviteContextOut,
    McpUpstreamInput,
    McpUpstreamOut,
    ModelPriceItemInput,
    ModelPriceOut,
    PaginatedAgentsOut,
    PaginatedAuditOut,
    RedactionRuleOut,
    UserAccountOut,
)

logger = logging.getLogger(__name__)


class EmailSender:
    """Transactional email dispatcher (SRS FR-119, FR-120, FR-121).

    Sends over SMTP/TLS when SMTP_HOST is configured. Logs links to the backend
    console (and records to `dev_outbox` for automated tests) ONLY when SMTP_HOST is unset.
    """

    dev_outbox: ClassVar[deque[dict[str, str]]] = deque(maxlen=100)

    @classmethod
    def clear_dev_outbox(cls) -> None:
        cls.dev_outbox.clear()

    @staticmethod
    def build_mime_message(
        *,
        from_email: str,
        to_email: str,
        rendered: RenderedEmail,
    ) -> EmailMessage:
        msg = EmailMessage()
        msg["Subject"] = rendered.subject
        msg["From"] = from_email
        msg["To"] = to_email
        msg.set_content(rendered.text_body)
        msg.add_alternative(rendered.html_body, subtype="html")
        html_part = msg.get_body(preferencelist=("html",))
        if html_part is not None:
            html_part.add_related(
                get_email_logo_png_bytes(),
                maintype="image",
                subtype="png",
                cid=f"<{EMAIL_LOGO_CID}>",
                filename="agentshield-logo.png",
            )
        return msg

    @classmethod
    def _send_smtp_sync(
        cls,
        *,
        host: str,
        port: int,
        username: str | None,
        password: str | None,
        from_email: str,
        use_tls: bool,
        to_email: str,
        rendered: RenderedEmail,
    ) -> None:
        msg = cls.build_mime_message(
            from_email=from_email,
            to_email=to_email,
            rendered=rendered,
        )
        with smtplib.SMTP(host, port, timeout=10) as smtp:
            if use_tls:
                smtp.starttls()
            if username and password:
                smtp.login(username, password)
            smtp.send_message(msg)

    @classmethod
    async def _dispatch(
        cls,
        *,
        to_email: str,
        rendered: RenderedEmail,
        raw_token: str = "",
    ) -> None:
        settings = get_settings()
        smtp_host = (settings.smtp_host or "").strip()
        if not smtp_host:
            logger.info(
                "SMTP_HOST is unset; logging transactional email for local development",
                extra={
                    "structured": {
                        "to": to_email,
                        "kind": rendered.kind,
                        "action_url": rendered.action_url,
                    }
                },
            )
            cls.dev_outbox.append(
                {
                    "to": to_email,
                    "kind": rendered.kind,
                    "subject": rendered.subject,
                    "link": rendered.action_url,
                    "token": raw_token,
                    "text_body": rendered.text_body,
                    "html_body": rendered.html_body,
                }
            )
            return

        await asyncio.to_thread(
            cls._send_smtp_sync,
            host=smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password,
            from_email=settings.smtp_from_email,
            use_tls=settings.smtp_use_tls,
            to_email=to_email,
            rendered=rendered,
        )

    @classmethod
    async def send_action_email(
        cls,
        *,
        to_email: str,
        kind: Literal["email_verify", "password_reset", "admin_invite"],
        raw_token: str,
        display_name: str | None = None,
        invited_by_email: str | None = None,
    ) -> None:
        settings = get_settings()
        base = settings.app_public_url.rstrip("/")
        handoff_path_map = {
            "email_verify": "/api/v1/auth/verify-email/open",
            "password_reset": "/api/v1/auth/reset-password/open",
            "admin_invite": "/api/v1/auth/invite/open",
        }
        ttl_map = {
            "email_verify": settings.email_verify_token_hours,
            "password_reset": settings.password_reset_token_hours,
            "admin_invite": settings.admin_invite_token_hours,
        }
        link = f"{base}{handoff_path_map[kind]}?{urlencode({'token': raw_token})}"
        rendered = render_transactional_email(
            kind=kind,
            to_email=to_email,
            action_url=link,
            display_name=display_name,
            invited_by_email=invited_by_email,
            ttl_hours=ttl_map[kind],
        )
        await cls._dispatch(to_email=to_email, rendered=rendered, raw_token=raw_token)

    @classmethod
    async def send_security_notification(
        cls,
        *,
        to_email: str,
        kind: Literal["password_changed", "account_lockout"],
        display_name: str | None = None,
        lockout_minutes: int | None = None,
    ) -> None:
        settings = get_settings()
        base = settings.app_public_url.rstrip("/")
        rendered = render_transactional_email(
            kind=kind,
            to_email=to_email,
            action_url=f"{base}/forgot-password",
            display_name=display_name,
            lockout_minutes=lockout_minutes or settings.auth_lockout_minutes,
        )
        await cls._dispatch(to_email=to_email, rendered=rendered)


class AuthRateLimiter:
    """In-memory per-IP and per-email rate limiter for unauthenticated auth flows."""

    _events: ClassVar[dict[tuple[str, str], deque[datetime]]] = defaultdict(deque)

    @classmethod
    def reset(cls) -> None:
        cls._events.clear()

    @classmethod
    def check_and_record(cls, *, bucket: str, client_ip: str, email: str) -> None:
        settings = get_settings()
        now = datetime.now(UTC)
        cutoff = now - timedelta(minutes=settings.auth_rate_limit_window_minutes)
        limit = settings.auth_rate_limit_requests

        keys = [
            (bucket, f"ip:{client_ip or 'unknown'}"),
            (bucket, f"email:{email.strip().lower()}"),
        ]
        for key in keys:
            q = cls._events[key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                raise ApiError(
                    status_code=429,
                    code="rate_limited",
                    message="Too many requests for this authentication action.",
                    corrective_action=(
                        f"Wait up to {settings.auth_rate_limit_window_minutes} minutes before retrying."
                    ),
                )
        for key in keys:
            cls._events[key].append(now)


class AuditService:
    @staticmethod
    async def record(
        session: AsyncSession,
        *,
        actor_user_id: uuid.UUID | None,
        action: str,
        target_type: str,
        target_id: uuid.UUID,
        before_state: dict[str, Any] | None = None,
        after_state: dict[str, Any] | None = None,
    ) -> AuditEntry:
        entry = AuditEntry(
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            before_state=before_state,
            after_state=after_state,
        )
        session.add(entry)
        await session.flush()
        return entry


class AuthService:
    @staticmethod
    async def ensure_initial_admin(
        session: AsyncSession,
        *,
        email: str,
        password: str,
        display_name: str,
    ) -> UserAccount | None:
        """Seed the initial Admin account on first startup when no Admin exists yet (FR-121)."""
        existing_admin = await session.scalar(
            select(UserAccount).where(UserAccount.role == "admin").limit(1)
        )
        if existing_admin is not None:
            return None

        normalized = email.strip().lower()
        existing_email = await session.scalar(
            select(UserAccount).where(func.lower(UserAccount.email) == normalized)
        )
        now = datetime.now(UTC)
        if existing_email is not None:
            existing_email.role = "admin"
            if existing_email.email_verified_at is None:
                existing_email.email_verified_at = now
            await session.commit()
            await session.refresh(existing_email)
            return existing_email

        account = UserAccount(
            email=normalized,
            email_verified_at=now,
            password_hash=hash_password(password),
            display_name=display_name.strip(),
            role="admin",
            must_change_password=True,
            is_active=True,
        )
        session.add(account)
        await session.flush()
        await AuditService.record(
            session,
            actor_user_id=account.user_id,
            action="admin.bootstrap",
            target_type="user_account",
            target_id=account.user_id,
            after_state={
                "email": account.email,
                "role": "admin",
                "must_change_password": True,
            },
        )
        await session.commit()
        await session.refresh(account)
        return account

    @staticmethod
    async def create_user(
        session: AsyncSession,
        *,
        email: str,
        password: str,
        display_name: str,
        role: Literal["user", "admin"] = "user",
        email_verified: bool = True,
        must_change_password: bool = False,
    ) -> UserAccount:
        normalized = email.strip().lower()
        existing = await session.scalar(
            select(UserAccount).where(func.lower(UserAccount.email) == normalized)
        )
        if existing is not None:
            raise ApiError(
                status_code=409,
                code="email_taken",
                message=f"An account with email '{normalized}' already exists.",
                corrective_action="Sign in or choose a different email address.",
            )
        account = UserAccount(
            email=normalized,
            email_verified_at=datetime.now(UTC) if email_verified else None,
            password_hash=hash_password(password),
            display_name=display_name.strip(),
            role=role,
            must_change_password=must_change_password,
            is_active=True,
        )
        session.add(account)
        await session.commit()
        await session.refresh(account)
        return account

    @staticmethod
    async def signup(
        session: AsyncSession,
        *,
        email: str,
        password: str,
        display_name: str,
        client_ip: str,
    ) -> UserAccountOut:
        AuthRateLimiter.check_and_record(bucket="signup", client_ip=client_ip, email=email)
        settings = get_settings()
        normalized = email.strip().lower()

        existing = await session.scalar(
            select(UserAccount).where(func.lower(UserAccount.email) == normalized)
        )
        if existing is not None:
            raise ApiError(
                status_code=409,
                code="email_taken",
                message=f"An account with email '{normalized}' already exists.",
                corrective_action="Sign in or request a password reset.",
            )

        now = datetime.now(UTC)
        account = UserAccount(
            email=normalized,
            email_verified_at=None,
            password_hash=hash_password(password),
            display_name=display_name.strip(),
            role="user",
            must_change_password=False,
            is_active=True,
        )
        session.add(account)
        await session.flush()

        raw_token, token_hash = generate_opaque_token()
        token_row = AuthToken(
            kind="email_verify",
            user_id=account.user_id,
            target_email=normalized,
            token_hash=token_hash,
            expires_at=now + timedelta(hours=settings.email_verify_token_hours),
        )
        session.add(token_row)
        await session.commit()
        await session.refresh(account)

        await EmailSender.send_action_email(
            to_email=normalized,
            kind="email_verify",
            raw_token=raw_token,
            display_name=account.display_name,
        )
        return UserAccountOut.model_validate(account)

    @staticmethod
    async def verify_email(session: AsyncSession, *, raw_token: str) -> UserAccountOut:
        now = datetime.now(UTC)
        token_hash = sha256_hex(raw_token.strip())
        token_row = await session.scalar(
            select(AuthToken).where(
                AuthToken.token_hash == token_hash,
                AuthToken.kind == "email_verify",
            )
        )
        if (
            token_row is None
            or token_row.used_at is not None
            or token_row.expires_at <= now
            or token_row.user_id is None
        ):
            raise ApiError(
                status_code=400,
                code="invalid_or_expired_token",
                message="Email verification token is invalid, expired, or has already been used.",
                corrective_action="Request a new verification email via POST /api/v1/auth/resend-verification.",
            )

        user = await session.scalar(
            select(UserAccount).where(UserAccount.user_id == token_row.user_id)
        )
        if user is None:
            raise ApiError(
                status_code=400,
                code="invalid_or_expired_token",
                message="Associated account could not be found.",
                corrective_action="Sign up again to receive a fresh verification token.",
            )

        token_row.used_at = now
        if user.email_verified_at is None:
            user.email_verified_at = now
        await session.commit()
        await session.refresh(user)
        return UserAccountOut.model_validate(user)

    @staticmethod
    async def resend_verification(
        session: AsyncSession,
        *,
        email: str,
        client_ip: str,
    ) -> AuthStatusResponse:
        AuthRateLimiter.check_and_record(
            bucket="resend_verification", client_ip=client_ip, email=email
        )
        settings = get_settings()
        normalized = email.strip().lower()
        now = datetime.now(UTC)

        user = await session.scalar(
            select(UserAccount).where(func.lower(UserAccount.email) == normalized)
        )
        if user is not None and user.is_active and user.email_verified_at is None:
            await session.execute(
                update(AuthToken)
                .where(
                    AuthToken.user_id == user.user_id,
                    AuthToken.kind == "email_verify",
                    AuthToken.used_at.is_(None),
                )
                .values(used_at=now)
            )
            raw_token, token_hash = generate_opaque_token()
            session.add(
                AuthToken(
                    kind="email_verify",
                    user_id=user.user_id,
                    target_email=normalized,
                    token_hash=token_hash,
                    expires_at=now + timedelta(hours=settings.email_verify_token_hours),
                )
            )
            await session.commit()
            await EmailSender.send_action_email(
                to_email=normalized,
                kind="email_verify",
                raw_token=raw_token,
                display_name=user.display_name,
            )

        return AuthStatusResponse(
            status="accepted",
            message="If an unverified account exists for that email, a verification link has been sent.",
        )

    @staticmethod
    async def request_password_reset(
        session: AsyncSession,
        *,
        email: str,
        client_ip: str,
    ) -> AuthStatusResponse:
        AuthRateLimiter.check_and_record(bucket="password_reset", client_ip=client_ip, email=email)
        settings = get_settings()
        normalized = email.strip().lower()
        now = datetime.now(UTC)

        user = await session.scalar(
            select(UserAccount).where(func.lower(UserAccount.email) == normalized)
        )
        if user is not None and user.is_active:
            await session.execute(
                update(AuthToken)
                .where(
                    AuthToken.user_id == user.user_id,
                    AuthToken.kind == "password_reset",
                    AuthToken.used_at.is_(None),
                )
                .values(used_at=now)
            )
            raw_token, token_hash = generate_opaque_token()
            session.add(
                AuthToken(
                    kind="password_reset",
                    user_id=user.user_id,
                    target_email=normalized,
                    token_hash=token_hash,
                    expires_at=now + timedelta(hours=settings.password_reset_token_hours),
                )
            )
            await session.commit()
            await EmailSender.send_action_email(
                to_email=normalized,
                kind="password_reset",
                raw_token=raw_token,
                display_name=user.display_name,
            )

        return AuthStatusResponse(
            status="accepted",
            message="If an active account exists for that email, a password reset link has been sent.",
        )

    @staticmethod
    async def inspect_reset_token(session: AsyncSession, *, raw_token: str) -> AuthToken:
        now = datetime.now(UTC)
        token_hash = sha256_hex(raw_token.strip())
        token_row = await session.scalar(
            select(AuthToken).where(
                AuthToken.token_hash == token_hash,
                AuthToken.kind == "password_reset",
            )
        )
        if (
            token_row is None
            or token_row.used_at is not None
            or token_row.expires_at <= now
            or token_row.user_id is None
        ):
            raise ApiError(
                status_code=400,
                code="invalid_or_expired_token",
                message="Password reset token is invalid, expired, or has already been used.",
                corrective_action="Request a new password reset link via POST /api/v1/auth/password-reset/request.",
            )
        return token_row

    @staticmethod
    async def confirm_password_reset(
        session: AsyncSession,
        *,
        raw_token: str,
        new_password: str,
    ) -> AuthStatusResponse:
        now = datetime.now(UTC)
        token_hash = sha256_hex(raw_token.strip())
        token_row = await session.scalar(
            select(AuthToken).where(
                AuthToken.token_hash == token_hash,
                AuthToken.kind == "password_reset",
            )
        )
        if (
            token_row is None
            or token_row.used_at is not None
            or token_row.expires_at <= now
            or token_row.user_id is None
        ):
            raise ApiError(
                status_code=400,
                code="invalid_or_expired_token",
                message="Password reset token is invalid, expired, or has already been used.",
                corrective_action="Request a new password reset link via POST /api/v1/auth/password-reset/request.",
            )

        user = await session.scalar(
            select(UserAccount).where(UserAccount.user_id == token_row.user_id)
        )
        if user is None or not user.is_active:
            raise ApiError(
                status_code=400,
                code="invalid_or_expired_token",
                message="Associated account is unavailable.",
                corrective_action="Contact a workspace administrator.",
            )

        token_row.used_at = now
        user.password_hash = hash_password(new_password)
        user.must_change_password = False
        user.failed_attempts = 0
        user.locked_until = None
        if user.email_verified_at is None:
            user.email_verified_at = now

        await session.execute(delete(UserSession).where(UserSession.user_id == user.user_id))
        await AuditService.record(
            session,
            actor_user_id=user.user_id,
            action="auth.password_reset",
            target_type="user_account",
            target_id=user.user_id,
        )
        await session.commit()
        await EmailSender.send_security_notification(
            to_email=user.email,
            kind="password_changed",
            display_name=user.display_name,
        )
        return AuthStatusResponse(
            status="ok",
            message="Password has been reset. You can now sign in with your new password.",
        )

    @staticmethod
    async def change_password(
        session: AsyncSession,
        *,
        principal: AuthenticatedSession,
        current_password: str,
        new_password: str,
    ) -> UserAccountOut:
        user = await session.scalar(
            select(UserAccount).where(UserAccount.user_id == principal.user_id)
        )
        if user is None or not user.is_active:
            raise ApiError(
                status_code=401,
                code="unauthorized",
                message="Account is unavailable.",
                corrective_action="Sign in again.",
            )

        valid_pw, _ = verify_password(current_password, user.password_hash)
        if not valid_pw:
            raise ApiError(
                status_code=401,
                code="invalid_credentials",
                message="Current password is incorrect.",
                corrective_action="Verify your current password and try again.",
            )

        if current_password == new_password:
            raise ApiError(
                status_code=422,
                code="same_password",
                message="New password must be different from your current password.",
                corrective_action="Choose a distinct new password.",
            )

        user.password_hash = hash_password(new_password)
        user.must_change_password = False
        await session.execute(
            delete(UserSession).where(
                UserSession.user_id == user.user_id,
                UserSession.session_id != principal.session_id_hash,
            )
        )
        await AuditService.record(
            session,
            actor_user_id=user.user_id,
            action="auth.password_change",
            target_type="user_account",
            target_id=user.user_id,
            after_state={"must_change_password": False},
        )
        await session.commit()
        await session.refresh(user)
        await EmailSender.send_security_notification(
            to_email=user.email,
            kind="password_changed",
            display_name=user.display_name,
        )
        return UserAccountOut.model_validate(user)

    @staticmethod
    async def login(
        session: AsyncSession,
        *,
        email: str,
        password: str,
    ) -> tuple[UserAccountOut, str, str, datetime]:
        """Verify credentials with Argon2id and open an opaque server-side session."""
        settings = get_settings()
        now = datetime.now(UTC)

        user = await session.scalar(
            select(UserAccount).where(func.lower(UserAccount.email) == email.strip().lower())
        )

        if user is not None and user.locked_until is not None:
            if user.locked_until > now:
                remaining_sec = int((user.locked_until - now).total_seconds())
                raise ApiError(
                    status_code=423,
                    code="account_locked",
                    message="Sign-in is temporarily blocked due to repeated failed attempts.",
                    corrective_action=f"Wait {max(1, (remaining_sec + 59) // 60)} minute(s) before trying again.",
                    details={"locked_until": user.locked_until.isoformat()},
                )
            user.failed_attempts = 0
            user.locked_until = None

        valid_pw, needs_rehash = verify_password(
            password, user.password_hash if user is not None else None
        )

        if user is None or not user.is_active or not valid_pw:
            if user is not None:
                user.failed_attempts = (user.failed_attempts or 0) + 1
                if user.failed_attempts >= settings.auth_lockout_failures:
                    user.locked_until = now + timedelta(minutes=settings.auth_lockout_minutes)
                    await session.commit()
                    await EmailSender.send_security_notification(
                        to_email=user.email,
                        kind="account_lockout",
                        display_name=user.display_name,
                        lockout_minutes=settings.auth_lockout_minutes,
                    )
                    raise ApiError(
                        status_code=423,
                        code="account_locked",
                        message="Sign-in is temporarily blocked due to repeated failed attempts.",
                        corrective_action=f"Wait {settings.auth_lockout_minutes} minutes before trying again.",
                        details={"locked_until": user.locked_until.isoformat()},
                    )
                await session.commit()

            raise ApiError(
                status_code=401,
                code="invalid_credentials",
                message="Invalid email or password.",
                corrective_action="Verify your email address and password and try again.",
            )

        if user.email_verified_at is None:
            raise ApiError(
                status_code=403,
                code="email_unverified",
                message="Please verify your email address before signing in.",
                corrective_action="Check your inbox or request a fresh link at POST /api/v1/auth/resend-verification.",
            )

        user.failed_attempts = 0
        user.locked_until = None
        user.last_login_at = now
        if needs_rehash:
            user.password_hash = hash_password(password)

        raw_session_token, session_id_hash = generate_opaque_token()
        raw_csrf_token, csrf_hash = generate_opaque_token()
        expires_at = now + timedelta(hours=settings.session_absolute_timeout_hours)

        db_session = UserSession(
            session_id=session_id_hash,
            user_id=user.user_id,
            csrf_token_hash=csrf_hash,
            created_at=now,
            last_seen_at=now,
            expires_at=expires_at,
        )
        session.add(db_session)
        await session.commit()
        await session.refresh(user)

        return (UserAccountOut.model_validate(user), raw_session_token, raw_csrf_token, expires_at)

    @staticmethod
    async def logout(session: AsyncSession, session_id_hash: str) -> None:
        await session.execute(delete(UserSession).where(UserSession.session_id == session_id_hash))
        await session.commit()

    @staticmethod
    async def validate_and_touch_session(
        session: AsyncSession,
        *,
        raw_session_token: str | None,
        csrf_header: str | None,
        require_csrf: bool,
    ) -> AuthenticatedSession:
        if not raw_session_token:
            raise ApiError(
                status_code=401,
                code="unauthorized",
                message="Authentication session is required.",
                corrective_action="Sign in at POST /api/v1/auth/login to obtain an active session.",
            )

        settings = get_settings()
        now = datetime.now(UTC)
        session_hash = sha256_hex(raw_session_token)

        db_session = await session.scalar(
            select(UserSession).where(UserSession.session_id == session_hash)
        )
        if db_session is None:
            raise ApiError(
                status_code=401,
                code="unauthorized",
                message="Session is invalid or has ended.",
                corrective_action="Sign in again to open a new session.",
            )

        idle_limit = timedelta(minutes=settings.session_idle_timeout_minutes)
        if db_session.expires_at <= now or (now - db_session.last_seen_at) > idle_limit:
            await session.delete(db_session)
            await session.commit()
            raise ApiError(
                status_code=401,
                code="session_expired",
                message="Your session expired due to inactivity or reached its maximum lifetime.",
                corrective_action="Sign in again to continue.",
            )

        user = db_session.user
        if user is None or not user.is_active:
            await session.delete(db_session)
            await session.commit()
            raise ApiError(
                status_code=401,
                code="unauthorized",
                message="Account associated with this session is inactive.",
                corrective_action="Contact a workspace administrator or sign in with an active account.",
            )

        if require_csrf and (
            not csrf_header
            or not constant_time_equals(sha256_hex(csrf_header), db_session.csrf_token_hash)
        ):
            raise ApiError(
                status_code=403,
                code="csrf_failed",
                message="Missing or invalid X-CSRF-Token header.",
                corrective_action="Include the X-CSRF-Token returned at sign-in on all state-changing requests.",
            )

        db_session.last_seen_at = now
        await session.commit()

        role: Literal["user", "admin"] = "admin" if user.role == "admin" else "user"
        return AuthenticatedSession(
            user_id=user.user_id,
            email=user.email,
            display_name=user.display_name,
            role=role,
            must_change_password=user.must_change_password,
            session_id_hash=db_session.session_id,
            csrf_token_hash=db_session.csrf_token_hash,
        )


class InvitationService:
    @staticmethod
    def _to_out(row: AuthToken, now: datetime) -> AdminInvitationOut:
        if row.used_at is not None:
            inv_status: Literal["pending", "accepted", "expired"] = "accepted"
        elif row.expires_at <= now:
            inv_status = "expired"
        else:
            inv_status = "pending"
        return AdminInvitationOut(
            token_id=row.token_id,
            target_email=row.target_email,
            expires_at=row.expires_at,
            used_at=row.used_at,
            created_by=row.created_by,
            created_at=row.created_at,
            status=inv_status,
        )

    @staticmethod
    async def create_invitation(
        session: AsyncSession,
        *,
        email: str,
        actor_user_id: uuid.UUID,
    ) -> AdminInvitationOut:
        settings = get_settings()
        normalized = email.strip().lower()
        now = datetime.now(UTC)

        existing = await session.scalar(
            select(UserAccount).where(func.lower(UserAccount.email) == normalized)
        )
        if existing is not None:
            raise ApiError(
                status_code=409,
                code="email_taken",
                message=f"An account with email '{normalized}' already exists.",
                corrective_action="Specify an email address that does not yet have an account.",
            )

        await session.execute(
            update(AuthToken)
            .where(
                func.lower(AuthToken.target_email) == normalized,
                AuthToken.kind == "admin_invite",
                AuthToken.used_at.is_(None),
                AuthToken.expires_at > now,
            )
            .values(expires_at=now)
        )

        raw_token, token_hash = generate_opaque_token()
        row = AuthToken(
            kind="admin_invite",
            user_id=None,
            target_email=normalized,
            token_hash=token_hash,
            expires_at=now + timedelta(hours=settings.admin_invite_token_hours),
            created_by=actor_user_id,
        )
        session.add(row)
        await session.flush()

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="admin_invite.create",
            target_type="auth_token",
            target_id=row.token_id,
            after_state={"target_email": normalized, "expires_at": row.expires_at.isoformat()},
        )
        actor = await session.scalar(select(UserAccount).where(UserAccount.user_id == actor_user_id))
        inviter_email = actor.email if actor is not None else None
        await session.commit()
        await session.refresh(row)

        await EmailSender.send_action_email(
            to_email=normalized,
            kind="admin_invite",
            raw_token=raw_token,
            invited_by_email=inviter_email,
        )
        return InvitationService._to_out(row, now)

    @staticmethod
    async def inspect_active_invitation(
        session: AsyncSession,
        *,
        raw_token: str,
    ) -> InviteContextOut:
        now = datetime.now(UTC)
        token_hash = sha256_hex(raw_token.strip())
        row = await session.scalar(
            select(AuthToken).where(
                AuthToken.token_hash == token_hash,
                AuthToken.kind == "admin_invite",
            )
        )
        if row is None or row.used_at is not None or row.expires_at <= now:
            raise ApiError(
                status_code=400,
                code="invalid_or_expired_token",
                message="Admin invitation token is invalid, expired, or has already been used.",
                corrective_action="Ask an existing Administrator to issue a new invitation.",
            )
        return InviteContextOut(target_email=row.target_email, expires_at=row.expires_at)

    @staticmethod
    async def list_invitations(session: AsyncSession) -> list[AdminInvitationOut]:
        now = datetime.now(UTC)
        rows = (
            await session.scalars(
                select(AuthToken)
                .where(AuthToken.kind == "admin_invite")
                .order_by(AuthToken.created_at.desc())
            )
        ).all()
        return [InvitationService._to_out(r, now) for r in rows]

    @staticmethod
    async def revoke_invitation(
        session: AsyncSession,
        *,
        token_id: uuid.UUID,
        actor_user_id: uuid.UUID,
    ) -> AdminInvitationOut:
        now = datetime.now(UTC)
        row = await session.scalar(
            select(AuthToken).where(
                AuthToken.token_id == token_id,
                AuthToken.kind == "admin_invite",
            )
        )
        if row is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"Invitation '{token_id}' was not found.",
                corrective_action="Verify the invitation ID via GET /api/v1/admin/invitations.",
            )
        if row.used_at is not None:
            raise ApiError(
                status_code=409,
                code="invitation_already_used",
                message="This invitation has already been accepted and cannot be revoked.",
                corrective_action="Manage the resulting account under GET /api/v1/admin/users.",
            )
        row.expires_at = now
        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="admin_invite.revoke",
            target_type="auth_token",
            target_id=row.token_id,
            after_state={"target_email": row.target_email, "status": "expired"},
        )
        await session.commit()
        await session.refresh(row)
        return InvitationService._to_out(row, now)

    @staticmethod
    async def accept_invitation(
        session: AsyncSession,
        *,
        raw_token: str,
        display_name: str,
        password: str,
    ) -> UserAccountOut:
        now = datetime.now(UTC)
        token_hash = sha256_hex(raw_token.strip())
        row = await session.scalar(
            select(AuthToken).where(
                AuthToken.token_hash == token_hash,
                AuthToken.kind == "admin_invite",
            )
        )
        if row is None or row.used_at is not None or row.expires_at <= now:
            raise ApiError(
                status_code=400,
                code="invalid_or_expired_token",
                message="Admin invitation token is invalid, expired, or has already been used.",
                corrective_action="Ask an existing Administrator to issue a new invitation.",
            )

        existing = await session.scalar(
            select(UserAccount).where(func.lower(UserAccount.email) == row.target_email.lower())
        )
        if existing is not None:
            raise ApiError(
                status_code=409,
                code="email_taken",
                message=f"An account with email '{row.target_email}' already exists.",
                corrective_action="Sign in with your existing account.",
            )

        account = UserAccount(
            email=row.target_email.lower(),
            email_verified_at=now,
            password_hash=hash_password(password),
            display_name=display_name.strip(),
            role="admin",
            must_change_password=False,
            is_active=True,
        )
        session.add(account)
        await session.flush()

        row.used_at = now
        row.user_id = account.user_id
        await AuditService.record(
            session,
            actor_user_id=account.user_id,
            action="admin_invite.accept",
            target_type="user_account",
            target_id=account.user_id,
            after_state={"email": account.email, "role": "admin", "invited_by": str(row.created_by)},
        )
        await session.commit()
        await session.refresh(account)
        return UserAccountOut.model_validate(account)


class UserAdminService:
    @staticmethod
    async def list_users(session: AsyncSession) -> list[UserAccountOut]:
        rows = (
            await session.scalars(select(UserAccount).order_by(UserAccount.created_at.asc()))
        ).all()
        return [UserAccountOut.model_validate(r) for r in rows]

    @staticmethod
    async def update_user_quota(
        session: AsyncSession,
        *,
        target_user_id: uuid.UUID,
        judge_quota_limit: int | None,
        actor_user_id: uuid.UUID,
    ) -> UserAccountOut:
        user = await session.scalar(
            select(UserAccount).where(UserAccount.user_id == target_user_id)
        )
        if user is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"User '{target_user_id}' was not found.",
                corrective_action="Verify user_id via GET /api/v1/admin/users.",
            )
        before = {"judge_quota_limit": user.judge_quota_limit}
        user.judge_quota_limit = judge_quota_limit
        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="user.quota_update",
            target_type="user_account",
            target_id=user.user_id,
            before_state=before,
            after_state={"judge_quota_limit": judge_quota_limit},
        )
        await session.commit()
        await session.refresh(user)
        return UserAccountOut.model_validate(user)


class ConsentService:
    @staticmethod
    def _to_out(
        row: ConsentGrant,
        now: datetime,
        *,
        agent_name: str | None = None,
        owner_email: str | None = None,
    ) -> ConsentGrantOut:
        is_active = row.revoked_at is None and (row.expires_at is None or row.expires_at > now)
        purpose: Literal["support_access", "research_contribution"] = (
            "support_access" if row.purpose == "support_access" else "research_contribution"
        )
        return ConsentGrantOut(
            grant_id=row.grant_id,
            owner_user_id=row.owner_user_id,
            agent_id=row.agent_id,
            agent_name=agent_name,
            owner_email=owner_email,
            purpose=purpose,
            granted_at=row.granted_at,
            expires_at=row.expires_at,
            revoked_at=row.revoked_at,
            is_active=is_active,
        )

    @staticmethod
    async def get_active_grant(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        purpose: Literal["support_access", "research_contribution"],
    ) -> ConsentGrant | None:
        now = datetime.now(UTC)
        return await session.scalar(
            select(ConsentGrant).where(
                ConsentGrant.agent_id == agent_id,
                ConsentGrant.purpose == purpose,
                ConsentGrant.revoked_at.is_(None),
                or_(ConsentGrant.expires_at.is_(None), ConsentGrant.expires_at > now),
            )
        )

    @staticmethod
    async def list_consents_for_agent(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        owner_user_id: uuid.UUID,
    ) -> list[ConsentGrantOut]:
        agent = await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=owner_user_id
        )
        now = datetime.now(UTC)
        rows = (
            await session.scalars(
                select(ConsentGrant)
                .where(ConsentGrant.agent_id == agent.agent_id)
                .order_by(ConsentGrant.granted_at.desc())
            )
        ).all()
        return [ConsentService._to_out(r, now, agent_name=agent.name) for r in rows]

    @staticmethod
    async def grant_consent(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        payload: ConsentGrantCreateRequest,
    ) -> ConsentGrantOut:
        settings = get_settings()
        agent = await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=owner_user_id
        )
        now = datetime.now(UTC)

        # Revoke any previously active grant of the same purpose for this agent
        await session.execute(
            update(ConsentGrant)
            .where(
                ConsentGrant.agent_id == agent.agent_id,
                ConsentGrant.purpose == payload.purpose,
                ConsentGrant.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

        if payload.purpose == "support_access":
            days = payload.duration_days or settings.support_access_default_days
            expires_at: datetime | None = now + timedelta(days=days)
        else:
            expires_at = (
                now + timedelta(days=payload.duration_days)
                if payload.duration_days is not None
                else None
            )

        grant = ConsentGrant(
            owner_user_id=owner_user_id,
            agent_id=agent.agent_id,
            purpose=payload.purpose,
            granted_at=now,
            expires_at=expires_at,
        )
        session.add(grant)
        await session.flush()

        await AuditService.record(
            session,
            actor_user_id=owner_user_id,
            action="consent.grant",
            target_type="agent",
            target_id=agent.agent_id,
            after_state={
                "grant_id": str(grant.grant_id),
                "purpose": grant.purpose,
                "expires_at": expires_at.isoformat() if expires_at else None,
            },
        )
        await session.commit()
        await session.refresh(grant)
        return ConsentService._to_out(grant, now, agent_name=agent.name)

    @staticmethod
    async def revoke_consent(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        grant_id: uuid.UUID,
        owner_user_id: uuid.UUID,
    ) -> ConsentGrantOut:
        agent = await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=owner_user_id
        )
        now = datetime.now(UTC)
        grant = await session.scalar(
            select(ConsentGrant).where(
                ConsentGrant.grant_id == grant_id,
                ConsentGrant.agent_id == agent.agent_id,
            )
        )
        if grant is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"Consent grant '{grant_id}' was not found for this agent.",
                corrective_action="List grants via GET /api/v1/agents/{id}/consents.",
            )
        if grant.revoked_at is None:
            grant.revoked_at = now
            await AuditService.record(
                session,
                actor_user_id=owner_user_id,
                action="consent.revoke",
                target_type="agent",
                target_id=agent.agent_id,
                after_state={"grant_id": str(grant.grant_id), "purpose": grant.purpose},
            )
            await session.commit()
            await session.refresh(grant)
        return ConsentService._to_out(grant, now, agent_name=agent.name)

    @staticmethod
    async def list_active_support_grants(session: AsyncSession) -> list[ConsentGrantOut]:
        now = datetime.now(UTC)
        stmt = (
            select(ConsentGrant, Agent.name, UserAccount.email)
            .join(Agent, Agent.agent_id == ConsentGrant.agent_id)
            .join(UserAccount, UserAccount.user_id == ConsentGrant.owner_user_id)
            .where(
                ConsentGrant.purpose == "support_access",
                ConsentGrant.revoked_at.is_(None),
                or_(ConsentGrant.expires_at.is_(None), ConsentGrant.expires_at > now),
                Agent.status != "deleted",
            )
            .order_by(ConsentGrant.granted_at.desc())
        )
        rows = (await session.execute(stmt)).all()
        return [
            ConsentService._to_out(grant, now, agent_name=agent_name, owner_email=owner_email)
            for grant, agent_name, owner_email in rows
        ]


class ApiKeyService:
    @staticmethod
    async def issue_key(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        actor_user_id: uuid.UUID,
    ) -> tuple[ApiKey, str]:
        for _ in range(5):
            full_key, prefix, key_hash = generate_agent_api_key()
            collision = await session.scalar(select(ApiKey).where(ApiKey.key_prefix == prefix))
            if collision is None:
                record = ApiKey(
                    agent_id=agent_id,
                    key_prefix=prefix,
                    key_hash=key_hash,
                    status="active",
                    created_by=actor_user_id,
                )
                session.add(record)
                await session.flush()
                return (record, full_key)
        raise RuntimeError("Failed to allocate unique 8-character API key prefix.")

    @staticmethod
    async def verify_raw_key(session: AsyncSession, raw_key: str) -> CredentialVerifyResponse:
        if not raw_key.startswith("as_") or len(raw_key) < 12:
            return CredentialVerifyResponse(valid=False, status="invalid")

        prefix = raw_key[:8]
        record = await session.scalar(
            select(ApiKey)
            .options(selectinload(ApiKey.agent))
            .where(ApiKey.key_prefix == prefix)
        )
        if record is None:
            constant_time_equals(sha256_hex(raw_key), "0" * 64)
            return CredentialVerifyResponse(valid=False, status="unknown")

        candidate_hash = sha256_hex(raw_key)
        if not constant_time_equals(candidate_hash, record.key_hash):
            return CredentialVerifyResponse(valid=False, status="invalid")

        if record.status != "active":
            return CredentialVerifyResponse(
                valid=False,
                agent_id=record.agent_id,
                key_id=record.key_id,
                key_prefix=record.key_prefix,
                status="revoked",
            )

        if record.agent is None or record.agent.status != "active":
            return CredentialVerifyResponse(
                valid=False,
                agent_id=record.agent_id,
                key_id=record.key_id,
                key_prefix=record.key_prefix,
                status=f"agent_{record.agent.status if record.agent else 'missing'}",
            )

        return CredentialVerifyResponse(
            valid=True,
            agent_id=record.agent_id,
            key_id=record.key_id,
            key_prefix=record.key_prefix,
            status="active",
        )

    @staticmethod
    async def push_revocation_to_interception(key_prefix: str) -> None:
        """Best-effort push to Interception Service POST /internal/v1/revocations."""
        settings = get_settings()
        url = f"{settings.interception_internal_url.rstrip('/')}/internal/v1/revocations"
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                await client.post(
                    url,
                    json={"key_prefix": key_prefix},
                    headers={"Authorization": f"Bearer {settings.interception_service_token}"},
                )
        except httpx.HTTPError as exc:
            logger.info(
                "Interception revocation push deferred (interception service unreachable): %s",
                type(exc).__name__,
            )


def _validate_upstreams_against_settings(upstreams: list[McpUpstreamInput]) -> None:
    settings = get_settings()
    allowed_commands = settings.allowed_stdio_commands
    seen_names: set[str] = set()

    for up in upstreams:
        if up.name.lower() in seen_names:
            raise ApiError(
                status_code=422,
                code="duplicate_upstream_name",
                message=f"Duplicate upstream MCP server name '{up.name}'.",
                corrective_action="Give each upstream MCP server a distinct name within the agent.",
            )
        seen_names.add(up.name.lower())

        if up.transport == "stdio":
            if up.command_key not in allowed_commands:
                raise ApiError(
                    status_code=422,
                    code="disallowed_stdio_command",
                    message=f"stdio command_key '{up.command_key}' is not in the deployment allowlist.",
                    corrective_action="Reference an allowlisted command_key configured in ALLOWED_STDIO_COMMANDS.",
                    details={"allowed_keys": sorted(allowed_commands.keys())},
                )
        elif up.transport == "streamable_http" and up.url:
            parsed = urlparse(up.url)
            host = (parsed.hostname or "").lower()
            if not settings.allow_private_upstream_hosts:
                if host in {"localhost", "127.0.0.1", "::1"}:
                    raise ApiError(
                        status_code=422,
                        code="forbidden_upstream_host",
                        message="Loopback and private upstream hosts are disabled in this environment.",
                        corrective_action="Provide a routable enterprise MCP server HTTPS endpoint.",
                    )
                try:
                    ip = ipaddress.ip_address(host)
                    if ip.is_private or ip.is_loopback or ip.is_reserved:
                        raise ApiError(
                            status_code=422,
                            code="forbidden_upstream_host",
                            message="Private and loopback IP addresses are disabled in this environment.",
                            corrective_action="Provide an approved external or internal service hostname.",
                        )
                except ValueError:
                    pass


class AgentService:
    @staticmethod
    async def verify_agent_ownership(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        allow_deleted: bool = False,
    ) -> Agent:
        """Load an agent only if owned by `owner_user_id`, raising 404 otherwise (FR-117)."""
        agent = await session.scalar(
            select(Agent)
            .options(selectinload(Agent.upstreams), selectinload(Agent.api_keys))
            .where(
                Agent.agent_id == agent_id,
                Agent.owner_user_id == owner_user_id,
            )
        )
        if agent is None or (not allow_deleted and agent.status == "deleted"):
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"Agent '{agent_id}' was not found.",
                corrective_action="Verify the agent_id in GET /api/v1/agents.",
            )
        return agent

    @staticmethod
    async def register_agent(
        session: AsyncSession,
        *,
        payload: AgentCreateRequest,
        actor_user_id: uuid.UUID,
    ) -> AgentRegisteredResponse:
        existing = await session.scalar(
            select(Agent).where(
                Agent.owner_user_id == actor_user_id,
                func.lower(Agent.name) == payload.name.lower(),
            )
        )
        if existing is not None:
            raise ApiError(
                status_code=409,
                code="agent_name_taken",
                message=f"An agent named '{payload.name}' already exists in your workspace.",
                corrective_action="Choose a unique agent name.",
            )

        _validate_upstreams_against_settings(payload.upstreams)

        schema_source = payload.tool_schema_source
        if schema_source is None and payload.tool_schema is not None:
            schema_source = "manual"

        agent = Agent(
            owner_user_id=actor_user_id,
            name=payload.name,
            description=payload.description,
            integration_type=payload.integration_type,
            endpoint_url=payload.endpoint_url,
            tool_schema=payload.tool_schema,
            tool_schema_source=schema_source,
            mode_a_entrypoint=payload.mode_a_entrypoint,
            supports_mode_b=payload.supports_mode_b,
            status="active",
            created_by=actor_user_id,
        )
        session.add(agent)
        await session.flush()

        for up in payload.upstreams:
            session.add(
                McpUpstream(
                    agent_id=agent.agent_id,
                    name=up.name,
                    transport=up.transport,
                    url=up.url,
                    command_key=up.command_key,
                    args=up.args,
                    secret_refs=up.secret_refs,
                )
            )

        policy_ver = await create_default_policy_for_agent(
            session,
            agent_id=agent.agent_id,
            actor_user_id=actor_user_id,
        )

        key_record, full_key = await ApiKeyService.issue_key(
            session,
            agent_id=agent.agent_id,
            actor_user_id=actor_user_id,
        )

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="agent.create",
            target_type="agent",
            target_id=agent.agent_id,
            before_state=None,
            after_state={
                "name": agent.name,
                "owner_user_id": str(actor_user_id),
                "integration_type": agent.integration_type,
                "status": agent.status,
                "key_prefix": key_record.key_prefix,
                "default_policy_version": policy_ver,
            },
        )

        await session.commit()

        detail = await AgentService.get_agent_detail(
            session, agent_id=agent.agent_id, owner_user_id=actor_user_id
        )
        settings = get_settings()
        gw_base = settings.interception_internal_url.rstrip("/")
        instructions = {
            "open_run_endpoint": f"POST {gw_base}/gw/v1/runs (Authorization: Bearer <API_KEY>)",
            "mcp_gateway_template": f"{gw_base}/mcp/runs/{{run_token}}",
            "sdk_quickstart": "agentshield.init(base_url='https://localhost/api/v1', api_key='<API_KEY>')",
        }

        return AgentRegisteredResponse(
            agent=detail,
            api_key=full_key,
            key_prefix=key_record.key_prefix,
            connection_instructions=instructions,
        )

    @staticmethod
    async def list_agents(
        session: AsyncSession,
        *,
        owner_user_id: uuid.UUID,
        status_filter: str | None,
        page: int,
        size: int,
    ) -> PaginatedAgentsOut:
        stmt = select(Agent).where(Agent.owner_user_id == owner_user_id)
        count_stmt = select(func.count()).select_from(Agent).where(
            Agent.owner_user_id == owner_user_id
        )

        if status_filter:
            stmt = stmt.where(Agent.status == status_filter)
            count_stmt = count_stmt.where(Agent.status == status_filter)
        else:
            stmt = stmt.where(Agent.status != "deleted")
            count_stmt = count_stmt.where(Agent.status != "deleted")

        total = int((await session.scalar(count_stmt)) or 0)
        rows = (
            await session.scalars(
                stmt.order_by(Agent.created_at.desc()).offset((page - 1) * size).limit(size)
            )
        ).all()

        items: list[AgentSummaryOut] = []
        for row in rows:
            active_ver = await get_active_policy_version_number(session, row.agent_id)
            summary = AgentSummaryOut.model_validate(row)
            summary.active_policy_version = active_ver
            items.append(summary)

        return PaginatedAgentsOut(items=items, total=total, page=page, size=size)

    @staticmethod
    async def get_agent_detail(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        owner_user_id: uuid.UUID,
    ) -> AgentDetailOut:
        agent = await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=owner_user_id
        )
        active_ver = await get_active_policy_version_number(session, agent.agent_id)
        keys_sorted = sorted(agent.api_keys, key=lambda k: k.created_at, reverse=True)
        return AgentDetailOut(
            agent_id=agent.agent_id,
            owner_user_id=agent.owner_user_id,
            name=agent.name,
            description=agent.description,
            integration_type=agent.integration_type,
            status=agent.status,
            mode_a_entrypoint=agent.mode_a_entrypoint,
            supports_mode_b=agent.supports_mode_b,
            active_policy_version=active_ver,
            created_at=agent.created_at,
            updated_at=agent.updated_at,
            endpoint_url=agent.endpoint_url,
            tool_schema=agent.tool_schema,
            tool_schema_source=agent.tool_schema_source,
            upstreams=[McpUpstreamOut.model_validate(u) for u in agent.upstreams],
            keys=[ApiKeySummaryOut.model_validate(k) for k in keys_sorted],
        )

    @staticmethod
    async def update_agent(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        payload: AgentUpdateRequest,
        actor_user_id: uuid.UUID,
    ) -> AgentDetailOut:
        agent = await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=actor_user_id
        )
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return await AgentService.get_agent_detail(
                session, agent_id=agent_id, owner_user_id=actor_user_id
            )

        if "name" in updates and updates["name"] is not None:
            new_name = updates["name"]
            conflict = await session.scalar(
                select(Agent).where(
                    Agent.owner_user_id == actor_user_id,
                    func.lower(Agent.name) == new_name.lower(),
                    Agent.agent_id != agent_id,
                )
            )
            if conflict is not None:
                raise ApiError(
                    status_code=409,
                    code="agent_name_taken",
                    message=f"An agent named '{new_name}' already exists in your workspace.",
                    corrective_action="Choose a distinct agent name.",
                )

        if "upstreams" in updates and updates["upstreams"] is not None:
            _validate_upstreams_against_settings(payload.upstreams or [])

        before_state = {
            "name": agent.name,
            "description": agent.description,
            "integration_type": agent.integration_type,
            "status": agent.status,
            "endpoint_url": agent.endpoint_url,
            "mode_a_entrypoint": agent.mode_a_entrypoint,
            "supports_mode_b": agent.supports_mode_b,
        }

        for field_name in (
            "name",
            "description",
            "integration_type",
            "status",
            "endpoint_url",
            "tool_schema",
            "tool_schema_source",
            "mode_a_entrypoint",
            "supports_mode_b",
        ):
            if field_name in updates:
                setattr(agent, field_name, updates[field_name])

        if "upstreams" in updates and payload.upstreams is not None:
            agent.upstreams.clear()
            await session.flush()
            for up in payload.upstreams:
                agent.upstreams.append(
                    McpUpstream(
                        agent_id=agent.agent_id,
                        name=up.name,
                        transport=up.transport,
                        url=up.url,
                        command_key=up.command_key,
                        args=up.args,
                        secret_refs=up.secret_refs,
                    )
                )

        agent.updated_at = datetime.now(UTC)

        after_state = {
            "name": agent.name,
            "description": agent.description,
            "integration_type": agent.integration_type,
            "status": agent.status,
            "endpoint_url": agent.endpoint_url,
            "mode_a_entrypoint": agent.mode_a_entrypoint,
            "supports_mode_b": agent.supports_mode_b,
        }

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="agent.update",
            target_type="agent",
            target_id=agent.agent_id,
            before_state=before_state,
            after_state=after_state,
        )
        await session.commit()
        return await AgentService.get_agent_detail(
            session, agent_id=agent_id, owner_user_id=actor_user_id
        )

    @staticmethod
    async def delete_agent(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        confirm: bool,
        actor_user_id: uuid.UUID,
    ) -> None:
        agent = await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=actor_user_id
        )
        if not confirm:
            raise ApiError(
                status_code=400,
                code="confirmation_required",
                message="Deleting an agent requires explicit confirmation (?confirm=true).",
                corrective_action="Pass query parameter confirm=true after user confirmation.",
            )

        now = datetime.now(UTC)
        before_status = agent.status
        agent.status = "deleted"
        agent.deleted_at = now
        agent.updated_at = now

        revoked_prefixes: list[str] = []
        for key in agent.api_keys:
            if key.status == "active":
                key.status = "revoked"
                key.revoked_at = now
                key.revoked_by = actor_user_id
                revoked_prefixes.append(key.key_prefix)

        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="agent.delete",
            target_type="agent",
            target_id=agent.agent_id,
            before_state={"status": before_status},
            after_state={"status": "deleted", "revoked_key_prefixes": revoked_prefixes},
        )
        await session.commit()

        for prefix in revoked_prefixes:
            await ApiKeyService.push_revocation_to_interception(prefix)

    @staticmethod
    async def issue_agent_key(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        actor_user_id: uuid.UUID,
    ) -> ApiKeyIssuedOut:
        agent = await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=actor_user_id
        )
        record, full_key = await ApiKeyService.issue_key(
            session, agent_id=agent.agent_id, actor_user_id=actor_user_id
        )
        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="key.issue",
            target_type="api_key",
            target_id=record.key_id,
            before_state=None,
            after_state={"agent_id": str(agent.agent_id), "key_prefix": record.key_prefix},
        )
        await session.commit()
        await session.refresh(record)
        return ApiKeyIssuedOut(
            key_id=record.key_id,
            agent_id=record.agent_id,
            key_prefix=record.key_prefix,
            api_key=full_key,
            created_at=record.created_at,
        )

    @staticmethod
    async def revoke_agent_key(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        key_id: uuid.UUID,
        actor_user_id: uuid.UUID,
    ) -> ApiKeySummaryOut:
        await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=actor_user_id
        )
        key = await session.scalar(
            select(ApiKey).where(ApiKey.key_id == key_id, ApiKey.agent_id == agent_id)
        )
        if key is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"API key '{key_id}' was not found for this agent.",
                corrective_action="Verify the key_id in GET /api/v1/agents/{id}.",
            )

        if key.status != "revoked":
            key.status = "revoked"
            key.revoked_at = datetime.now(UTC)
            key.revoked_by = actor_user_id
            await AuditService.record(
                session,
                actor_user_id=actor_user_id,
                action="key.revoke",
                target_type="api_key",
                target_id=key.key_id,
                before_state={"status": "active", "key_prefix": key.key_prefix},
                after_state={"status": "revoked", "key_prefix": key.key_prefix},
            )
            await session.commit()
            await session.refresh(key)
            await ApiKeyService.push_revocation_to_interception(key.key_prefix)

        return ApiKeySummaryOut.model_validate(key)

    @staticmethod
    async def list_agent_audit(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        page: int,
        size: int,
    ) -> PaginatedAuditOut:
        await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=owner_user_id, allow_deleted=True
        )
        key_ids_subq = select(ApiKey.key_id).where(ApiKey.agent_id == agent_id)
        cond = or_(
            (AuditEntry.target_type == "agent") & (AuditEntry.target_id == agent_id),
            (AuditEntry.target_type == "api_key") & (AuditEntry.target_id.in_(key_ids_subq)),
        )
        total = int(
            (await session.scalar(select(func.count()).select_from(AuditEntry).where(cond))) or 0
        )
        rows = (
            await session.scalars(
                select(AuditEntry)
                .where(cond)
                .order_by(AuditEntry.occurred_at.desc(), AuditEntry.audit_id.desc())
                .offset((page - 1) * size)
                .limit(size)
            )
        ).all()
        return PaginatedAuditOut(
            items=[AuditEntryOut.model_validate(r) for r in rows],
            total=total,
            page=page,
            size=size,
        )


class RedactionRuleService:
    @staticmethod
    async def list_rules(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        owner_user_id: uuid.UUID,
    ) -> list[RedactionRuleOut]:
        await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=owner_user_id
        )
        rows = (
            await session.scalars(
                select(RedactionRule)
                .where(or_(RedactionRule.agent_id == agent_id, RedactionRule.agent_id.is_(None)))
                .order_by(RedactionRule.created_at.asc())
            )
        ).all()
        return [RedactionRuleOut.model_validate(r) for r in rows]

    @staticmethod
    async def add_rule(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        field_name: str,
        actor_user_id: uuid.UUID,
    ) -> RedactionRuleOut:
        await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=actor_user_id
        )
        existing = await session.scalar(
            select(RedactionRule).where(
                RedactionRule.agent_id == agent_id,
                func.lower(RedactionRule.field_name) == field_name.lower(),
            )
        )
        if existing is not None:
            return RedactionRuleOut.model_validate(existing)

        rule = RedactionRule(agent_id=agent_id, field_name=field_name)
        session.add(rule)
        await session.flush()
        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="redaction_rule.create",
            target_type="redaction_rule",
            target_id=rule.rule_id,
            after_state={"agent_id": str(agent_id), "field_name": field_name},
        )
        await session.commit()
        await session.refresh(rule)
        return RedactionRuleOut.model_validate(rule)

    @staticmethod
    async def delete_rule(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        rule_id: uuid.UUID,
        actor_user_id: uuid.UUID,
    ) -> None:
        await AgentService.verify_agent_ownership(
            session, agent_id=agent_id, owner_user_id=actor_user_id
        )
        rule = await session.scalar(
            select(RedactionRule).where(
                RedactionRule.rule_id == rule_id,
                RedactionRule.agent_id == agent_id,
            )
        )
        if rule is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"Redaction rule '{rule_id}' was not found for this agent.",
                corrective_action="List active rules via GET /api/v1/agents/{id}/redaction-rules.",
            )
        field_name = rule.field_name
        await session.delete(rule)
        await AuditService.record(
            session,
            actor_user_id=actor_user_id,
            action="redaction_rule.delete",
            target_type="redaction_rule",
            target_id=rule_id,
            before_state={"agent_id": str(agent_id), "field_name": field_name},
        )
        await session.commit()


class ModelPriceService:
    @staticmethod
    async def list_prices(session: AsyncSession) -> list[ModelPriceOut]:
        rows = (
            await session.scalars(
                select(ModelPrice).order_by(
                    ModelPrice.provider.asc(),
                    ModelPrice.model.asc(),
                    ModelPrice.effective_from.desc(),
                )
            )
        ).all()
        return [ModelPriceOut.model_validate(r) for r in rows]

    @staticmethod
    async def upsert_prices(
        session: AsyncSession,
        *,
        items: list[ModelPriceItemInput],
        actor_user_id: uuid.UUID,
    ) -> list[ModelPriceOut]:
        for item in items:
            existing = await session.scalar(
                select(ModelPrice).where(
                    ModelPrice.provider == item.provider,
                    ModelPrice.model == item.model,
                    ModelPrice.effective_from == item.effective_from,
                )
            )
            if existing is not None:
                existing.input_price_per_mtok = item.input_price_per_mtok
                existing.output_price_per_mtok = item.output_price_per_mtok
                existing.currency = item.currency
            else:
                row = ModelPrice(
                    provider=item.provider,
                    model=item.model,
                    input_price_per_mtok=item.input_price_per_mtok,
                    output_price_per_mtok=item.output_price_per_mtok,
                    currency=item.currency,
                    effective_from=item.effective_from,
                )
                session.add(row)
                await session.flush()
                await AuditService.record(
                    session,
                    actor_user_id=actor_user_id,
                    action="model_price.upsert",
                    target_type="model_price",
                    target_id=row.price_id,
                    after_state={
                        "provider": item.provider,
                        "model": item.model,
                        "input_price_per_mtok": str(item.input_price_per_mtok),
                        "output_price_per_mtok": str(item.output_price_per_mtok),
                    },
                )
        await session.commit()
        return await ModelPriceService.list_prices(session)
