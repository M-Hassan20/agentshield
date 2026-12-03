from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import dispose_engine, get_engine, get_session_factory
from app.db.models import Base
from app.main import app
from app.platform.api import AuthRateLimiter, EmailSender


@pytest_asyncio.fixture(scope="session")
async def _setup_database_schema() -> AsyncGenerator[None, None]:
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.execute(text("CREATE SCHEMA IF NOT EXISTS research"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS gin_event_payload "
                "ON event USING gin (to_tsvector('simple', payload::text))"
            )
        )
    yield
    await dispose_engine()


@pytest_asyncio.fixture
async def _clean_tables(
    _setup_database_schema: None,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncGenerator[None, None]:
    from app.core.config import get_settings

    # Never send real external emails through a developer's .env SMTP_HOST during tests
    monkeypatch.setattr(get_settings(), "smtp_host", None)
    AuthRateLimiter.reset()
    EmailSender.clear_dev_outbox()
    factory = get_session_factory()
    async with factory() as session:
        qualified_names = [
            f"{table.schema}.{table.name}" if table.schema else table.name
            for table in reversed(Base.metadata.sorted_tables)
        ]
        if qualified_names:
            joined = ", ".join(qualified_names)
            await session.execute(text(f"TRUNCATE TABLE {joined} RESTART IDENTITY CASCADE"))
            await session.commit()
    yield


@pytest_asyncio.fixture
async def db_session(_clean_tables: None) -> AsyncGenerator[AsyncSession, None]:
    factory = get_session_factory()
    async with factory() as session:
        yield session


@pytest_asyncio.fixture
async def client(_clean_tables: None) -> AsyncGenerator[AsyncClient, None]:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest.fixture
def service_auth_headers() -> dict[str, str]:
    from app.core.config import get_settings

    return {"Authorization": f"Bearer {get_settings().interception_service_token}"}
