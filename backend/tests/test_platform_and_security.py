from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import derive_ed25519_public_key_bytes, verify_ed25519_jcs
from app.db.models import ApiKey
from app.platform.api import AuthService


async def _create_and_login_operator(
    db_session: AsyncSession,
    client: AsyncClient,
    email: str = "hassan@agentshield.dev",
    password: str = "StrongPass!2026",
) -> str:
    await AuthService.create_user(
        db_session,
        email=email,
        password=password,
        display_name="M. Hassan",
    )
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "as_session" in resp.cookies
    return str(body["csrf_token"])


@pytest.mark.asyncio
async def test_unauthenticated_endpoint_sweep_returns_401(client: AsyncClient) -> None:
    health = await client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    protected_gets = [
        "/api/v1/auth/me",
        "/api/v1/agents",
        "/api/v1/runs",
        "/api/v1/metrics/summary",
        "/api/v1/metrics/trends",
        "/api/v1/breaker-events",
        "/api/v1/model-prices",
        f"/api/v1/jobs/{uuid.uuid4()}",
    ]
    for path in protected_gets:
        res = await client.get(path)
        assert res.status_code == 401, f"Expected 401 on {path}, got {res.status_code}"
        err = res.json()["error"]
        assert err["code"] == "unauthorized"
        assert err["corrective_action"]

    ingest_unauth = await client.post(
        "/api/v1/ingest/events", json={"schema_version": "v1", "events": []}
    )
    assert ingest_unauth.status_code == 401

    verify_unauth = await client.post(
        "/internal/v1/credentials/verify", json={"api_key": "as_123456789012"}
    )
    assert verify_unauth.status_code == 401


@pytest.mark.asyncio
async def test_login_lockout_and_csrf_protection(
    db_session: AsyncSession, client: AsyncClient
) -> None:
    await AuthService.create_user(
        db_session,
        email="bilal@agentshield.dev",
        password="ValidPassword!42",
        display_name="Bilal Yousuf",
    )

    # 4 consecutive wrong passwords -> 401 generic error
    for _ in range(4):
        bad = await client.post(
            "/api/v1/auth/login",
            json={"email": "BILAL@AGENTSHIELD.DEV", "password": "WrongPassword!"},
        )
        assert bad.status_code == 401
        assert bad.json()["error"]["code"] == "invalid_credentials"

    # 5th failure triggers 423 account_locked
    fifth = await client.post(
        "/api/v1/auth/login",
        json={"email": "bilal@agentshield.dev", "password": "WrongPassword!"},
    )
    assert fifth.status_code == 423
    assert fifth.json()["error"]["code"] == "account_locked"

    # Even the CORRECT password is refused while locked
    locked_valid = await client.post(
        "/api/v1/auth/login",
        json={"email": "bilal@agentshield.dev", "password": "ValidPassword!42"},
    )
    assert locked_valid.status_code == 423

    # Sign in with a fresh operator and verify CSRF enforcement on state-changing routes
    csrf = await _create_and_login_operator(
        db_session, client, email="usama@agentshield.dev"
    )

    no_csrf = await client.post(
        "/api/v1/agents",
        json={"name": "csrf-test-agent", "integration_type": "sdk"},
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "csrf_failed"

    # Mass assignment / unknown field rejected by StrictRequestModel (extra="forbid")
    mass_assign = await client.post(
        "/api/v1/agents",
        headers={"X-CSRF-Token": csrf},
        json={"name": "clean-agent", "integration_type": "sdk", "is_admin": True},
    )
    assert mass_assign.status_code == 422
    assert mass_assign.json()["error"]["code"] == "validation_failed"


@pytest.mark.asyncio
async def test_agent_lifecycle_keys_bola_ssrf_and_audit(
    db_session: AsyncSession,
    client: AsyncClient,
    service_auth_headers: dict[str, str],
) -> None:
    csrf = await _create_and_login_operator(db_session, client)

    # SSRF cloud metadata IP is rejected on streamable_http upstream
    ssrf_res = await client.post(
        "/api/v1/agents",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "ssrf-agent",
            "integration_type": "mcp_gateway",
            "upstreams": [
                {
                    "name": "meta",
                    "transport": "streamable_http",
                    "url": "http://169.254.169.254/latest/meta-data/",
                }
            ],
        },
    )
    assert ssrf_res.status_code == 422

    # Unallowlisted stdio command_key is rejected
    bad_stdio = await client.post(
        "/api/v1/agents",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "bad-stdio-agent",
            "integration_type": "mcp_gateway",
            "upstreams": [
                {"name": "shell", "transport": "stdio", "command_key": "rm_rf_root"}
            ],
        },
    )
    assert bad_stdio.status_code == 422
    assert bad_stdio.json()["error"]["code"] == "disallowed_stdio_command"

    # Valid registration creates agent, signed PolicyVersion v1, and one-time API key
    reg_a = await client.post(
        "/api/v1/agents",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "crm-support-agent",
            "description": "CRM support assistant",
            "integration_type": "both",
            "upstreams": [
                {
                    "name": "crm",
                    "transport": "stdio",
                    "command_key": "mcp_crm_fixture",
                }
            ],
        },
    )
    assert reg_a.status_code == 201
    data_a = reg_a.json()
    agent_a_id = data_a["agent"]["agent_id"]
    raw_key_a = data_a["api_key"]
    assert raw_key_a.startswith("as_")
    assert data_a["agent"]["active_policy_version"] == 1

    # Duplicate name (case-insensitive) -> 409 agent_name_taken
    dup = await client.post(
        "/api/v1/agents",
        headers={"X-CSRF-Token": csrf},
        json={"name": "CRM-SUPPORT-AGENT", "integration_type": "sdk"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "agent_name_taken"

    # Inspect DB directly: raw key is NEVER stored, only 64-char SHA-256 hex
    stored_key_row = await db_session.scalar(
        select(ApiKey).where(ApiKey.agent_id == uuid.UUID(agent_a_id))
    )
    assert stored_key_row is not None
    assert stored_key_row.key_hash != raw_key_a
    assert len(stored_key_row.key_hash) == 64

    # GET agent detail never returns full api_key again
    detail_res = await client.get(f"/api/v1/agents/{agent_a_id}")
    assert detail_res.status_code == 200
    assert raw_key_a not in detail_res.text

    # Internal credential verification succeeds with service token
    ver_ok = await client.post(
        "/internal/v1/credentials/verify",
        headers=service_auth_headers,
        json={"api_key": raw_key_a},
    )
    assert ver_ok.status_code == 200
    assert ver_ok.json()["valid"] is True
    assert ver_ok.json()["agent_id"] == agent_a_id

    # Register Agent B and test OWASP API1 BOLA on policy-snapshot
    reg_b = await client.post(
        "/api/v1/agents",
        headers={"X-CSRF-Token": csrf},
        json={"name": "order-ops-agent", "integration_type": "sdk"},
    )
    assert reg_b.status_code == 201
    agent_b_id = reg_b.json()["agent"]["agent_id"]

    # Agent A reading its own signed policy snapshot succeeds & Ed25519 signature verifies
    own_snap = await client.get(
        f"/api/v1/agents/{agent_a_id}/policy-snapshot",
        headers={"Authorization": f"Bearer {raw_key_a}"},
    )
    assert own_snap.status_code == 200
    pub_bytes = derive_ed25519_public_key_bytes(get_settings().policy_signing_private_key_hex)
    assert (
        verify_ed25519_jcs(
            own_snap.json()["snapshot"],
            own_snap.json()["signature"],
            pub_bytes,
        )
        is True
    )

    # Agent A attempting to read Agent B's policy snapshot -> 403 forbidden (BOLA)
    cross_snap = await client.get(
        f"/api/v1/agents/{agent_b_id}/policy-snapshot",
        headers={"Authorization": f"Bearer {raw_key_a}"},
    )
    assert cross_snap.status_code == 403

    # Revoke Agent A's key -> verify fails immediately
    key_id_a = data_a["agent"]["keys"][0]["key_id"]
    rev_res = await client.post(
        f"/api/v1/agents/{agent_a_id}/keys/{key_id_a}/revoke",
        headers={"X-CSRF-Token": csrf},
    )
    assert rev_res.status_code == 200
    assert rev_res.json()["status"] == "revoked"

    ver_revoked = await client.post(
        "/internal/v1/credentials/verify",
        headers=service_auth_headers,
        json={"api_key": raw_key_a},
    )
    assert ver_revoked.json()["valid"] is False
    assert ver_revoked.json()["status"] == "revoked"

    # Delete without confirm=true -> 400 confirmation_required
    del_no_confirm = await client.delete(
        f"/api/v1/agents/{agent_b_id}",
        headers={"X-CSRF-Token": csrf},
    )
    assert del_no_confirm.status_code == 400
    assert del_no_confirm.json()["error"]["code"] == "confirmation_required"

    # Delete with confirm=true -> 204, audit record retained
    del_ok = await client.delete(
        f"/api/v1/agents/{agent_b_id}?confirm=true",
        headers={"X-CSRF-Token": csrf},
    )
    assert del_ok.status_code == 204

    audit_res = await client.get(f"/api/v1/agents/{agent_a_id}/audit")
    assert audit_res.status_code == 200
    actions = [item["action"] for item in audit_res.json()["items"]]
    assert "agent.create" in actions
    assert "key.revoke" in actions
