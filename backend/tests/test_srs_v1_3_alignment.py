from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuthToken, IngestionDiagnostic, Job, ResearchEvent, ResearchRun, Run
from app.jobs.api import JobQueue
from app.main import app
from app.platform.api import AuthService, EmailSender
from app.tracing.api import RunAssembler


async def _new_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


@pytest.mark.asyncio
async def test_initial_admin_bootstrap_and_forced_password_change(
    db_session: AsyncSession,
    client: AsyncClient,
) -> None:
    seeded = await AuthService.ensure_initial_admin(
        db_session,
        email="admin@agentshield.dev",
        password="Admin@AgentShield2026!",
        display_name="System Administrator",
    )
    assert seeded is not None
    assert seeded.email == "admin@agentshield.dev"
    assert seeded.role == "admin"
    assert seeded.must_change_password is True
    assert seeded.email_verified_at is not None

    # Second call is a no-op once an Admin exists
    assert (
        await AuthService.ensure_initial_admin(
            db_session,
            email="other-admin@agentshield.dev",
            password="Admin@AgentShield2026!",
            display_name="Other",
        )
        is None
    )

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@agentshield.dev", "password": "Admin@AgentShield2026!"},
    )
    assert login.status_code == 200
    assert login.json()["user"]["must_change_password"] is True
    csrf = login.json()["csrf_token"]

    # Workspace endpoints are blocked with 403 password_change_required until password is changed
    blocked = await client.get("/api/v1/agents")
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "password_change_required"

    # Change password clears must_change_password and unlocks workspace access
    chg = await client.post(
        "/api/v1/auth/change-password",
        headers={"X-CSRF-Token": csrf},
        json={
            "current_password": "Admin@AgentShield2026!",
            "new_password": "NewAdminPassword!2027",
        },
    )
    assert chg.status_code == 200
    assert chg.json()["must_change_password"] is False

    ok_agents = await client.get("/api/v1/agents")
    assert ok_agents.status_code == 200


@pytest.mark.asyncio
async def test_signup_verification_password_reset_admin_invite_and_rate_limit(
    db_session: AsyncSession,
    client: AsyncClient,
) -> None:
    # 1. Self-service sign-up creates unverified 'user' account and logs dev email
    signup_res = await client.post(
        "/api/v1/auth/signup",
        json={
            "email": "alice@example.org",
            "password": "AliceSecretPassword!1",
            "display_name": "Alice Developer",
        },
    )
    assert signup_res.status_code == 201
    assert signup_res.json()["role"] == "user"
    assert signup_res.json()["email_verified_at"] is None
    assert len(EmailSender.dev_outbox) == 1
    verify_token = EmailSender.dev_outbox[-1]["token"]

    # Raw token is never stored in DB (only SHA-256 hash)
    tok_row = await db_session.scalar(select(AuthToken).where(AuthToken.kind == "email_verify"))
    assert tok_row is not None
    assert tok_row.token_hash != verify_token
    assert len(tok_row.token_hash) == 64

    # Login before verification -> 403 email_unverified
    unverified_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.org", "password": "AliceSecretPassword!1"},
    )
    assert unverified_login.status_code == 403
    assert unverified_login.json()["error"]["code"] == "email_unverified"

    # Verify email (single-use)
    ver_ok = await client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert ver_ok.status_code == 200
    assert ver_ok.json()["email_verified_at"] is not None

    ver_replay = await client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert ver_replay.status_code == 400
    assert ver_replay.json()["error"]["code"] == "invalid_or_expired_token"

    # Login succeeds now
    login_ok = await client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.org", "password": "AliceSecretPassword!1"},
    )
    assert login_ok.status_code == 200

    # 2. Password reset invalidates existing sessions and updates password
    rst_req = await client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "alice@example.org"},
    )
    assert rst_req.status_code == 202
    reset_token = EmailSender.dev_outbox[-1]["token"]

    rst_confirm = await client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": reset_token, "new_password": "AliceNewPassword!2"},
    )
    assert rst_confirm.status_code == 200

    # Previous session cookie is now invalidated
    assert (await client.get("/api/v1/auth/me")).status_code == 401

    # 3. Admin invitation flow
    await AuthService.create_user(
        db_session,
        email="root@agentshield.dev",
        password="RootAdminPassword!1",
        display_name="Root Admin",
        role="admin",
    )
    admin_client = await _new_client()
    try:
        adm_login = await admin_client.post(
            "/api/v1/auth/login",
            json={"email": "root@agentshield.dev", "password": "RootAdminPassword!1"},
        )
        adm_csrf = adm_login.json()["csrf_token"]

        inv_res = await admin_client.post(
            "/api/v1/admin/invitations",
            headers={"X-CSRF-Token": adm_csrf},
            json={"email": "bilal-admin@agentshield.dev"},
        )
        assert inv_res.status_code == 201
        invite_token = EmailSender.dev_outbox[-1]["token"]

        acc_res = await admin_client.post(
            "/api/v1/auth/accept-invite",
            json={
                "token": invite_token,
                "display_name": "Bilal Admin",
                "password": "BilalAdminPassword!1",
            },
        )
        assert acc_res.status_code == 201
        assert acc_res.json()["role"] == "admin"
        assert acc_res.json()["email_verified_at"] is not None
    finally:
        await admin_client.aclose()

    # 4. Rate limit on password reset requests (>5 within window -> 429)
    rate_hit = False
    for _ in range(6):
        r = await client.post(
            "/api/v1/auth/password-reset/request",
            json={"email": "someone@example.org"},
        )
        if r.status_code == 429:
            rate_hit = True
            assert r.json()["error"]["code"] == "rate_limited"
            break
    assert rate_hit is True


@pytest.mark.asyncio
async def test_rbac_and_multi_tenant_isolation_plus_consents_and_diagnostics(
    db_session: AsyncSession,
) -> None:
    user_a = await AuthService.create_user(
        db_session,
        email="user-a@example.org",
        password="PasswordUserA!123",
        display_name="User A",
        role="user",
    )
    await AuthService.create_user(
        db_session,
        email="user-b@example.org",
        password="PasswordUserB!123",
        display_name="User B",
        role="user",
    )
    await AuthService.create_user(
        db_session,
        email="admin@agentshield.dev",
        password="PasswordAdmin!123",
        display_name="Admin",
        role="admin",
    )

    client_a = await _new_client()
    client_b = await _new_client()
    client_admin = await _new_client()
    try:
        csrf_a = (
            await client_a.post(
                "/api/v1/auth/login",
                json={"email": "user-a@example.org", "password": "PasswordUserA!123"},
            )
        ).json()["csrf_token"]
        csrf_b = (
            await client_b.post(
                "/api/v1/auth/login",
                json={"email": "user-b@example.org", "password": "PasswordUserB!123"},
            )
        ).json()["csrf_token"]
        csrf_admin = (
            await client_admin.post(
                "/api/v1/auth/login",
                json={"email": "admin@agentshield.dev", "password": "PasswordAdmin!123"},
            )
        ).json()["csrf_token"]

        # RBAC: User gets 403 on Admin routes and PUT /api/v1/model-prices, 200 on GET /api/v1/model-prices
        assert (await client_a.get("/api/v1/model-prices")).status_code == 200
        put_prices_user = await client_a.put(
            "/api/v1/model-prices",
            headers={"X-CSRF-Token": csrf_a},
            json={
                "prices": [
                    {
                        "provider": "openai",
                        "model": "gpt-4.1-mini",
                        "input_price_per_mtok": "0.400000",
                        "output_price_per_mtok": "1.600000",
                        "currency": "USD",
                        "effective_from": "2026-01-01",
                    }
                ]
            },
        )
        assert put_prices_user.status_code == 403
        assert (await client_a.get("/api/v1/admin/users")).status_code == 403
        assert (await client_a.get("/api/v1/admin/diagnostics")).status_code == 403

        # Admin can update user quota
        quota_res = await client_admin.patch(
            f"/api/v1/admin/users/{user_a.user_id}/quota",
            headers={"X-CSRF-Token": csrf_admin},
            json={"judge_quota_limit": 250},
        )
        assert quota_res.status_code == 200
        assert quota_res.json()["judge_quota_limit"] == 250

        # Per-owner agent name uniqueness: User A and User B can both register 'crm-agent'
        reg_a = await client_a.post(
            "/api/v1/agents",
            headers={"X-CSRF-Token": csrf_a},
            json={"name": "crm-agent", "integration_type": "both"},
        )
        reg_b = await client_b.post(
            "/api/v1/agents",
            headers={"X-CSRF-Token": csrf_b},
            json={"name": "crm-agent", "integration_type": "sdk"},
        )
        assert reg_a.status_code == 201
        assert reg_b.status_code == 201
        agent_a_id = reg_a.json()["agent"]["agent_id"]
        api_key_a = reg_a.json()["api_key"]

        # User B accessing User A's agent or policies -> 404 (not 403, preventing enumeration)
        assert (await client_b.get(f"/api/v1/agents/{agent_a_id}")).status_code == 404
        assert (await client_b.get(f"/api/v1/agents/{agent_a_id}/policies")).status_code == 404
        assert (await client_b.get(f"/api/v1/agents/{agent_a_id}/audit")).status_code == 404

        # Non-disableable call_cap check (FR-113)
        disable_cap = await client_a.post(
            f"/api/v1/agents/{agent_a_id}/policies",
            headers={"X-CSRF-Token": csrf_a},
            json={
                "rules": {"call_cap": {"enabled": False, "limit": 200}},
                "blocked_tools": [],
                "fail_mode": "closed",
            },
        )
        assert disable_cap.status_code == 422
        assert disable_cap.json()["error"]["code"] == "call_cap_non_disableable"

        # Enable redaction rule + research_contribution consent on Agent A
        await client_a.post(
            f"/api/v1/agents/{agent_a_id}/redaction-rules",
            headers={"X-CSRF-Token": csrf_a},
            json={"field_name": "secret_token"},
        )
        research_grant = await client_a.post(
            f"/api/v1/agents/{agent_a_id}/consents",
            headers={"X-CSRF-Token": csrf_a},
            json={"purpose": "research_contribution"},
        )
        assert research_grant.status_code == 201
        research_grant_id = research_grant.json()["grant_id"]

        # Ingest a run with a non-numeric breaker_trip (blocked_tools) + secret_token field
        run_a_id = str(uuid.uuid4())
        ev1_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        ing = await client_a.post(
            "/api/v1/ingest/events",
            headers={"Authorization": f"Bearer {api_key_a}"},
            json={
                "schema_version": "v1",
                "dropped_events": 2,
                "events": [
                    {
                        "event_id": ev1_id,
                        "run_id": run_a_id,
                        "source": "gateway",
                        "type": "breaker_trip",
                        "status": "blocked",
                        "sender_sequence": 1,
                        "occurred_at": now.isoformat(),
                        "breaker": {
                            "rule": "blocked_tools",
                            "detail": "delete_customer",
                            "step": 1,
                            "enforcement_point": "gateway",
                        },
                        "payload": {"secret_token": "super-sensitive-123", "note": "safe"},
                    }
                ],
            },
        )
        assert ing.status_code == 200
        assert ing.json()["stored"] == 1

        # Cross-tenant run/event isolation: User B gets 404 and 0 runs
        assert (await client_b.get(f"/api/v1/runs/{run_a_id}")).status_code == 404
        assert (await client_b.get(f"/api/v1/runs/{run_a_id}/events")).status_code == 404
        assert (await client_b.get(f"/api/v1/events/{ev1_id}/payload")).status_code == 404
        assert (await client_b.get("/api/v1/runs")).json()["total"] == 0

        # Non-numeric breaker trip recorded with limit_value=None, observed_value=None, detail='delete_customer'
        trips_a = (await client_a.get("/api/v1/breaker-events")).json()["items"]
        assert len(trips_a) == 1
        assert trips_a[0]["limit_value"] is None
        assert trips_a[0]["observed_value"] is None
        assert trips_a[0]["detail"] == "delete_customer"

        # Research store received redacted copy (never unredacted secret_token)
        r_runs = (await db_session.scalars(select(ResearchRun))).all()
        r_events = (await db_session.scalars(select(ResearchEvent))).all()
        assert len(r_runs) == 1
        assert len(r_events) == 1
        assert r_events[0].payload["secret_token"] == "[REDACTED]"

        # Revoking research_contribution leaves already-copied research rows intact, stops future copies
        await client_a.post(
            f"/api/v1/agents/{agent_a_id}/consents/{research_grant_id}/revoke",
            headers={"X-CSRF-Token": csrf_a},
        )
        run_a2_id = str(uuid.uuid4())
        await client_a.post(
            "/api/v1/ingest/events",
            headers={"Authorization": f"Bearer {api_key_a}"},
            json={
                "schema_version": "v1",
                "events": [
                    {
                        "event_id": str(uuid.uuid4()),
                        "run_id": run_a2_id,
                        "source": "sdk",
                        "type": "run_start",
                        "sender_sequence": 1,
                        "occurred_at": now.isoformat(),
                        "payload": {},
                    }
                ],
            },
        )
        assert len((await db_session.scalars(select(ResearchRun))).all()) == 1

        # Admin cannot view User A's runs without support_access grant -> 404
        assert (
            await client_admin.get(f"/api/v1/admin/support/agents/{agent_a_id}/runs")
        ).status_code == 404

        # User A grants support_access -> Admin view succeeds & writes audit entry -> Revoke ends access immediately
        sup_grant = await client_a.post(
            f"/api/v1/agents/{agent_a_id}/consents",
            headers={"X-CSRF-Token": csrf_a},
            json={"purpose": "support_access", "duration_days": 7},
        )
        sup_grant_id = sup_grant.json()["grant_id"]

        adm_runs = await client_admin.get(f"/api/v1/admin/support/agents/{agent_a_id}/runs")
        assert adm_runs.status_code == 200
        assert adm_runs.json()["total"] == 2

        audit_a = (await client_a.get(f"/api/v1/agents/{agent_a_id}/audit")).json()["items"]
        assert any(a["action"] == "support.view_runs" for a in audit_a)

        await client_a.post(
            f"/api/v1/agents/{agent_a_id}/consents/{sup_grant_id}/revoke",
            headers={"X-CSRF-Token": csrf_a},
        )
        assert (
            await client_admin.get(f"/api/v1/admin/support/agents/{agent_a_id}/runs")
        ).status_code == 404

        # Operational diagnostics recorded per batch without payloads
        diag_res = await client_admin.get("/api/v1/admin/diagnostics")
        assert diag_res.status_code == 200
        assert diag_res.json()["total"] == 2
        assert diag_res.json()["items"][1]["dropped_count"] == 2
        diag_rows = (await db_session.scalars(select(IngestionDiagnostic))).all()
        assert len(diag_rows) == 2
    finally:
        await client_a.aclose()
        await client_b.aclose()
        await client_admin.aclose()


@pytest.mark.asyncio
async def test_retention_pinning_tripped_sweeper_and_heartbeat_job_timeouts(
    db_session: AsyncSession,
    client: AsyncClient,
) -> None:
    user = await AuthService.create_user(
        db_session,
        email="owner@agentshield.dev",
        password="OwnerPassword!123",
        display_name="Owner",
    )
    other = await AuthService.create_user(
        db_session,
        email="other@agentshield.dev",
        password="OtherPassword!123",
        display_name="Other",
    )
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "owner@agentshield.dev", "password": "OwnerPassword!123"},
    )
    csrf = login.json()["csrf_token"]
    reg = await client.post(
        "/api/v1/agents",
        headers={"X-CSRF-Token": csrf},
        json={"name": "retention-agent", "integration_type": "sdk"},
    )
    agent_id = uuid.UUID(reg.json()["agent"]["agent_id"])

    old_time = datetime.now(UTC) - timedelta(days=30)
    pinned_run = Run(
        run_id=uuid.uuid4(),
        agent_id=agent_id,
        source="live",
        attribution_source="sdk_provisional",
        status="completed",
        is_pinned=False,
        started_at=old_time,
        ended_at=old_time + timedelta(seconds=5),
        last_event_at=old_time + timedelta(seconds=5),
    )
    unpinned_run = Run(
        run_id=uuid.uuid4(),
        agent_id=agent_id,
        source="live",
        attribution_source="sdk_provisional",
        status="completed",
        is_pinned=False,
        started_at=old_time,
        ended_at=old_time + timedelta(seconds=5),
        last_event_at=old_time + timedelta(seconds=5),
    )
    tripped_open_run = Run(
        run_id=uuid.uuid4(),
        agent_id=agent_id,
        source="live",
        attribution_source="gateway_issued",
        status="tripped",
        started_at=datetime.now(UTC) - timedelta(minutes=12),
        ended_at=None,
        last_event_at=datetime.now(UTC) - timedelta(minutes=8),
    )
    db_session.add_all([pinned_run, unpinned_run, tripped_open_run])
    await db_session.commit()

    # Pin via API
    pin_res = await client.patch(
        f"/api/v1/runs/{pinned_run.run_id}",
        headers={"X-CSRF-Token": csrf},
        json={"is_pinned": True},
    )
    assert pin_res.status_code == 200
    assert pin_res.json()["is_pinned"] is True

    # Default retention_days == 0 purges nothing
    assert await RunAssembler.purge_expired_runs(db_session) == 0

    # Explicit retention_days=7 purges unpinned_run while keeping pinned_run
    assert await RunAssembler.purge_expired_runs(db_session, retention_days=7) == 1
    assert await db_session.scalar(select(Run).where(Run.run_id == pinned_run.run_id)) is not None
    assert await db_session.scalar(select(Run).where(Run.run_id == unpinned_run.run_id)) is None

    # Inactivity sweeper closes ended_at on tripped_open_run while keeping status='tripped'
    swept = await RunAssembler.sweep_inactive_runs(db_session)
    assert swept == 1
    await db_session.refresh(tripped_open_run)
    assert tripped_open_run.status == "tripped"
    assert tripped_open_run.ended_at is not None
    assert tripped_open_run.end_reason == "inactivity"

    # Heartbeat-only timeout reaper: queued old job & active-heartbeat running job survive; stale-heartbeat running job times out
    now = datetime.now(UTC)
    queued_old = Job(
        kind="suite_run",
        payload={"owner_user_id": str(other.user_id)},
        status="queued",
        created_at=now - timedelta(hours=2),
        run_after=now - timedelta(hours=2),
    )
    running_healthy = Job(
        kind="suite_run",
        payload={"owner_user_id": str(user.user_id)},
        status="running",
        created_at=now - timedelta(hours=2),
        started_at=now - timedelta(hours=2),
        heartbeat_at=now - timedelta(minutes=2),
        run_after=now - timedelta(hours=2),
    )
    running_stale = Job(
        kind="evaluation",
        payload={"owner_user_id": str(user.user_id)},
        status="running",
        created_at=now - timedelta(minutes=30),
        started_at=now - timedelta(minutes=30),
        heartbeat_at=now - timedelta(minutes=20),
        run_after=now - timedelta(minutes=30),
    )
    db_session.add_all([queued_old, running_healthy, running_stale])
    await db_session.commit()

    reaped = await JobQueue.reap_timeouts(db_session, timeout_minutes=15)
    assert reaped == 1
    await db_session.refresh(queued_old)
    await db_session.refresh(running_healthy)
    await db_session.refresh(running_stale)
    assert queued_old.status == "queued"
    assert running_healthy.status == "running"
    assert running_stale.status == "timed_out"

    # Job visibility isolation: Owner cannot view Other's job -> 404
    assert (await client.get(f"/api/v1/jobs/{queued_old.job_id}")).status_code == 404
    assert (await client.get(f"/api/v1/jobs/{running_healthy.job_id}")).status_code == 200


@pytest.mark.asyncio
async def test_html_email_templates_cid_logo_and_cookie_invite_handoff(
    db_session: AsyncSession,
) -> None:
    from app.platform.email_templates import EMAIL_LOGO_CID, render_transactional_email

    # 1. Verify all 5 templates render clean HTML with CID logo and without header badge pills
    for kind in ("email_verify", "admin_invite", "password_reset", "password_changed", "account_lockout"):
        rendered = render_transactional_email(
            kind=kind,
            to_email="operator@agentshield.dev",
            action_url="http://localhost:5173/accept-invite",
            display_name="Operator",
            invited_by_email="admin@agentshield.dev",
        )
        assert f"cid:{EMAIL_LOGO_CID}" in rendered.html_body
        assert "#0B1324" in rendered.html_body
        assert "#0D9488" in rendered.html_body
        assert "Security Alert" not in rendered.html_body
        msg = EmailSender.build_mime_message(
            from_email="noreply@agentshield.dev",
            to_email="operator@agentshield.dev",
            rendered=rendered,
        )
        raw_mime = msg.as_bytes()
        assert b"Content-ID: <agentshield_logo>" in raw_mime
        assert b"image/png" in raw_mime

    # 2. End-to-end Admin Invitation handoff via HttpOnly cookie (zero token in redirect URL or POST body)
    await AuthService.create_user(
        db_session,
        email="lead-admin@agentshield.dev",
        password="LeadAdminPassword!1",
        display_name="Lead Admin",
        role="admin",
    )
    admin_client = await _new_client()
    invitee_client = await _new_client()
    try:
        login_res = await admin_client.post(
            "/api/v1/auth/login",
            json={"email": "lead-admin@agentshield.dev", "password": "LeadAdminPassword!1"},
        )
        csrf = login_res.json()["csrf_token"]

        EmailSender.clear_dev_outbox()
        inv_res = await admin_client.post(
            "/api/v1/admin/invitations",
            headers={"X-CSRF-Token": csrf},
            json={"email": "new-admin@agentshield.dev"},
        )
        assert inv_res.status_code == 201
        outbox_entry = EmailSender.dev_outbox[-1]
        assert outbox_entry["kind"] == "admin_invite"
        assert "lead-admin@agentshield.dev" in outbox_entry["html_body"]
        raw_token = outbox_entry["token"]

        # Clicking email link hits /api/v1/auth/invite/open -> 303 to clean /accept-invite (no token in URL!)
        open_res = await invitee_client.get(
            f"/api/v1/auth/invite/open?token={raw_token}",
            follow_redirects=False,
        )
        assert open_res.status_code == 303
        assert open_res.headers["location"].endswith("/accept-invite")
        assert "token=" not in open_res.headers["location"]
        assert "as_invite_token" in open_res.cookies

        # Frontend /accept-invite reads pre-filled email from HttpOnly cookie context
        ctx_res = await invitee_client.get("/api/v1/auth/invite/context")
        assert ctx_res.status_code == 200
        assert ctx_res.json()["target_email"] == "new-admin@agentshield.dev"

        # Submitting username + password without token in JSON body succeeds via HttpOnly cookie
        accept_res = await invitee_client.post(
            "/api/v1/auth/accept-invite",
            json={
                "display_name": "New Admin",
                "password": "StrongAdminPassword!9",
            },
        )
        assert accept_res.status_code == 201
        assert accept_res.json()["email"] == "new-admin@agentshield.dev"
        assert accept_res.json()["role"] == "admin"

        # 3. 5 failed logins dispatch account_lockout notification email
        EmailSender.clear_dev_outbox()
        for _ in range(5):
            await invitee_client.post(
                "/api/v1/auth/login",
                json={"email": "new-admin@agentshield.dev", "password": "WrongPassword!"},
            )
        assert any(item["kind"] == "account_lockout" for item in EmailSender.dev_outbox)
    finally:
        await admin_client.aclose()
        await invitee_client.aclose()
