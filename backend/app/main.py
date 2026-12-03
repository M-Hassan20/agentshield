from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.breaker_policy.api import get_router as get_breaker_policy_router
from app.core.config import get_settings
from app.core.db import dispose_engine, get_db_session, get_session_factory
from app.core.errors import ApiError, register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx
from app.jobs.api import get_router as get_jobs_router
from app.platform.api import AuthService
from app.platform.api import get_router as get_platform_router
from app.tracing.api import get_router as get_tracing_router

logger = logging.getLogger(__name__)


async def _maybe_bootstrap_operator() -> None:
    settings = get_settings()
    email = (settings.bootstrap_admin_email or "").strip()
    password = settings.bootstrap_admin_password or ""
    if not email or not password:
        return
    factory = get_session_factory()
    async with factory() as session:
        seeded = await AuthService.ensure_initial_admin(
            session,
            email=email,
            password=password,
            display_name=settings.bootstrap_admin_display_name,
        )
        if seeded is not None:
            logger.info(
                "Seeded initial Admin account on first startup",
                extra={"structured": {"email": seeded.email, "must_change_password": True}},
            )


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level)
    await _maybe_bootstrap_operator()
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()

    # Disable public interactive OpenAPI docs in production by default (OWASP API8)
    docs_url = None if settings.is_production else "/docs"
    redoc_url = None if settings.is_production else "/redoc"
    openapi_url = None if settings.is_production else "/openapi.json"

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )

    register_exception_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "X-API-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Content-Disposition"],
    )

    @app.middleware("http")
    async def security_and_correlation_middleware(request: Request, call_next) -> Response:  # type: ignore[no-untyped-def]
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        token = request_id_ctx.set(req_id)
        try:
            response: Response = await call_next(request)
        finally:
            request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if request.url.path.startswith("/api/") or request.url.path.startswith("/internal/"):
            response.headers.setdefault("Cache-Control", "no-store")
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response

    @app.get("/api/v1/health", tags=["health"])
    async def health_check(session: AsyncSession = Depends(get_db_session)) -> dict[str, str]:
        try:
            await session.execute(text("SELECT 1"))
        except Exception as exc:
            raise ApiError(
                status_code=503,
                code="dependency_unavailable",
                message="Database health check failed.",
                corrective_action="Verify PostgreSQL connectivity and container health.",
            ) from exc
        return {"status": "ok", "database": "ok", "version": settings.app_version}

    # Mount domain routers strictly through their module facades
    app.include_router(get_platform_router())
    app.include_router(get_breaker_policy_router())
    app.include_router(get_tracing_router())
    app.include_router(get_jobs_router())

    return app


app = create_app()
