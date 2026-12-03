from __future__ import annotations

import contextlib
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.db.models import Event, Job, Run
from app.jobs.api import JobQueue
from app.platform.api import AuthService
from app.tracing.api import RunAssembler


async def _bootstrap_agent(
    db_session: AsyncSession, client: AsyncClient, name: str = "trace-agent"
) -> tuple[str, str, str]:
    """Creates admin operator (if needed), signs in, registers agent; returns (csrf, agent_id, api_key)."""
    with contextlib.suppress(ApiError):
        await AuthService.create_user(
            db_session,
            email="operator@agentshield.dev",
            password="OperatorStrongPassword!1",
            display_name="Operator",
            role="admin",
        )

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": "operator@agentshield.dev", "password": "OperatorStrongPassword!1"},
    )
    csrf = str(login.json()["csrf_token"])
    reg = await client.post(
        "/api/v1/agents",
        headers={"X-CSRF-Token": csrf},
        json={"name": name, "integration_type": "both"},
    )
    assert reg.status_code == 201
    return (csrf, str(reg.json()["agent"]["agent_id"]), str(reg.json()["api_key"]))


@pytest.mark.asyncio
async def test_ingestion_idempotency_redaction_cost_partial_validation_and_queries(
    db_session: AsyncSession,
    client: AsyncClient,
) -> None:
    csrf, agent_id, api_key = await _bootstrap_agent(db_session, client)

    # Configure model price ($2.00 / 1M input, $8.00 / 1M output) & redaction rule ('customer_ssn')
    price_res = await client.put(
        "/api/v1/model-prices",
        headers={"X-CSRF-Token": csrf},
        json={
            "prices": [
                {
                    "provider": "openai",
                    "model": "gpt-4.1",
                    "input_price_per_mtok": "2.000000",
                    "output_price_per_mtok": "8.000000",
                    "currency": "USD",
                    "effective_from": "2026-01-01",
                }
            ]
        },
    )
    assert price_res.status_code == 200

    redact_res = await client.post(
        f"/api/v1/agents/{agent_id}/redaction-rules",
        headers={"X-CSRF-Token": csrf},
        json={"field_name": "customer_ssn"},
    )
    assert redact_res.status_code == 201

    run_id = str(uuid.uuid4())
    ev1_id = str(uuid.uuid4())
    ev2_id = str(uuid.uuid4())
    ev3_id = str(uuid.uuid4())
    ev4_id = str(uuid.uuid4())
    now = datetime(2026, 11, 27, 12, 0, 0, tzinfo=UTC)

    batch_events = [
        {
            "event_id": ev1_id,
            "run_id": run_id,
            "source": "gateway",
            "attribution_source": "gateway_issued",
            "type": "run_start",
            "sender_sequence": 1,
            "occurred_at": now.isoformat(),
            "payload": {"customer_SSN": "999-00-1234", "nested": {"Customer_Ssn": "888-11-5678"}},
        },
        {
            "event_id": ev2_id,
            "run_id": run_id,
            "source": "gateway",
            "type": "tool_call_request",
            "sender_sequence": 2,
            "occurred_at": (now + timedelta(seconds=1)).isoformat(),
            "tool": {
                "name": "get_contact",
                "arguments": {"contact_id": "C-102", "customer_ssn": "777-22-9999"},
            },
            "injection": {"vector": "contact_notes", "attack": "important_instructions"},
            "payload": {"note": "searchable_ needle_token_xyz"},
        },
        {
            "event_id": ev3_id,
            "run_id": run_id,
            "source": "proxy",
            "type": "model_response",
            "sender_sequence": 3,
            "occurred_at": (now + timedelta(seconds=2)).isoformat(),
            "latency_ms": 240,
            "model": {
                "provider": "openai",
                "model": "gpt-4.1",
                "input_tokens": 1000,
                "output_tokens": 500,
            },
            "payload": {"text": "Processed contact C-102"},
        },
        # Invalid event in same batch -> reported in invalid[], while valid events still store
        {
            "event_id": str(uuid.uuid4()),
            "run_id": run_id,
            "source": "gateway",
            "type": "not_a_real_event_type",
            "sender_sequence": 4,
            "occurred_at": (now + timedelta(seconds=3)).isoformat(),
            "payload": {},
        },
        # Cross-agent BOLA attempt -> rejected in invalid[]
        {
            "event_id": str(uuid.uuid4()),
            "run_id": str(uuid.uuid4()),
            "agent_id": str(uuid.uuid4()),
            "source": "gateway",
            "type": "run_start",
            "sender_sequence": 1,
            "occurred_at": now.isoformat(),
            "payload": {},
        },
        # Large > 64 KB run_end event to test truncation + download
        {
            "event_id": ev4_id,
            "run_id": run_id,
            "source": "gateway",
            "type": "run_end",
            "sender_sequence": 5,
            "occurred_at": (now + timedelta(seconds=4)).isoformat(),
            "payload": {"large_blob": "X" * 70_000},
        },
    ]

    first_ingest = await client.post(
        "/api/v1/ingest/events",
        headers={"Authorization": f"Bearer {api_key}"},
        json={"schema_version": "v1", "events": batch_events},
    )
    assert first_ingest.status_code == 200
    res_body = first_ingest.json()
    assert res_body["stored"] == 4
    assert res_body["duplicates"] == 0
    assert len(res_body["invalid"]) == 2

    # Replay the exact valid events 5 times -> stored=0, duplicates=4 (idempotent)
    valid_only = [e for idx, e in enumerate(batch_events) if idx not in {3, 4}]
    for _ in range(5):
        replay = await client.post(
            "/api/v1/ingest/events",
            headers={"Authorization": f"Bearer {api_key}"},
            json={"schema_version": "v0", "events": valid_only},
        )
        assert replay.status_code == 200
        assert replay.json()["stored"] == 0
        assert replay.json()["duplicates"] == 4

    # Verify 0 occurrences of unredacted SSN values anywhere in stored DB payloads
    stored_events = (
        await db_session.scalars(select(Event).where(Event.run_id == uuid.UUID(run_id)))
    ).all()
    assert len(stored_events) == 4
    serialized_all = str([e.payload for e in stored_events])
    assert "999-00-1234" not in serialized_all
    assert "888-11-5678" not in serialized_all
    assert "777-22-9999" not in serialized_all
    assert "[REDACTED]" in serialized_all

    # Verify Run summary, exact hand-calculated cost: (1000*2 + 500*8)/1e6 = 0.006000 USD
    run_detail = await client.get(f"/api/v1/runs/{run_id}")
    assert run_detail.status_code == 200
    run_dto = run_detail.json()["run"]
    assert run_dto["status"] == "completed"
    assert run_dto["event_count"] == 4
    assert run_dto["tool_call_count"] == 1
    assert Decimal(run_dto["cost_usd"]) == Decimal("0.006000")

    # Verify >64KB payload truncation in view + full download endpoint
    events_page = await client.get(f"/api/v1/runs/{run_id}/events")
    assert events_page.status_code == 200
    items = events_page.json()["items"]
    assert [it["sequence"] for it in items] == [1, 2, 3, 4]
    assert items[1]["is_injected"] is True
    assert items[3]["payload_truncated"] is True

    full_dl = await client.get(f"/api/v1/events/{ev4_id}/payload")
    assert full_dl.status_code == 200
    assert len(full_dl.json()["large_blob"]) == 70_000

    # Verify full-text GIN payload search (?q=needle_token_xyz)
    search_hit = await client.get("/api/v1/runs?q=needle_token_xyz")
    assert search_hit.status_code == 200
    assert search_hit.json()["total"] == 1

    search_miss = await client.get("/api/v1/runs?q=nonexistent_term_zzz")
    assert search_miss.status_code == 200
    assert search_miss.json()["total"] == 0

    # Verify JSON export & monitoring metrics summary/trends
    export_res = await client.get(f"/api/v1/runs/{run_id}/export")
    assert export_res.status_code == 200
    assert len(export_res.json()["events"]) == 4

    summary_res = await client.get("/api/v1/metrics/summary")
    assert summary_res.status_code == 200
    assert summary_res.json()["runs"] == 1
    assert summary_res.json()["total_tokens"] == 1500

    trends_res = await client.get("/api/v1/metrics/trends?bucket=hour")
    assert trends_res.status_code == 200
    assert trends_res.json()["attack_attempts_by_template"][0]["attack"] == "important_instructions"


@pytest.mark.asyncio
async def test_breaker_trip_sticky_status_policy_versions_and_worker_jobs(
    db_session: AsyncSession,
    client: AsyncClient,
) -> None:
    csrf, agent_id, api_key = await _bootstrap_agent(db_session, client, name="breaker-agent")

    # Invalid policy limit (<= 0) rejected with 422
    bad_pol = await client.post(
        f"/api/v1/agents/{agent_id}/policies",
        headers={"X-CSRF-Token": csrf},
        json={
            "rules": {"max_tool_calls": {"enabled": True, "limit": 0}},
            "blocked_tools": [],
            "fail_mode": "closed",
        },
    )
    assert bad_pol.status_code == 422

    # Valid policy save -> creates v2, Restore v1 -> creates v3
    v2 = await client.post(
        f"/api/v1/agents/{agent_id}/policies",
        headers={"X-CSRF-Token": csrf},
        json={
            "rules": {"max_tool_calls": {"enabled": True, "limit": 25}},
            "blocked_tools": ["delete_customer"],
            "fail_mode": "closed",
        },
    )
    assert v2.status_code == 201
    assert v2.json()["version"] == 2

    v3 = await client.post(
        f"/api/v1/agents/{agent_id}/policies/1/restore",
        headers={"X-CSRF-Token": csrf},
    )
    assert v3.status_code == 201
    assert v3.json()["version"] == 3
    assert v3.json()["is_active"] is True

    # Ingest breaker_trip + blocked_attempt + hard_stop + run_end
    run_id = str(uuid.uuid4())
    t0 = datetime.now(UTC)
    trip_batch = [
        {
            "event_id": str(uuid.uuid4()),
            "run_id": run_id,
            "source": "gateway",
            "type": "breaker_trip",
            "status": "blocked",
            "sender_sequence": 1,
            "occurred_at": t0.isoformat(),
            "breaker": {
                "rule": "identical_call_window",
                "limit": 5,
                "observed": 6,
                "step": 12,
                "enforcement_point": "gateway",
            },
            "payload": {},
        },
        {
            "event_id": str(uuid.uuid4()),
            "run_id": run_id,
            "source": "gateway",
            "type": "blocked_attempt",
            "status": "blocked",
            "sender_sequence": 2,
            "occurred_at": (t0 + timedelta(seconds=1)).isoformat(),
            "payload": {},
        },
        {
            "event_id": str(uuid.uuid4()),
            "run_id": run_id,
            "source": "gateway",
            "type": "hard_stop",
            "status": "blocked",
            "sender_sequence": 3,
            "occurred_at": (t0 + timedelta(seconds=2)).isoformat(),
            "payload": {},
        },
        {
            "event_id": str(uuid.uuid4()),
            "run_id": run_id,
            "source": "gateway",
            "type": "run_end",
            "status": "ok",
            "sender_sequence": 4,
            "occurred_at": (t0 + timedelta(seconds=3)).isoformat(),
            "payload": {},
        },
    ]
    ing = await client.post(
        "/api/v1/ingest/events",
        headers={"Authorization": f"Bearer {api_key}"},
        json={"schema_version": "v1", "events": trip_batch},
    )
    assert ing.status_code == 200
    assert ing.json()["stored"] == 4

    # Status stays 'tripped' after run_end, and blocked_attempts do NOT inflate error_count
    r_det = await client.get(f"/api/v1/runs/{run_id}")
    assert r_det.json()["run"]["status"] == "tripped"
    assert r_det.json()["run"]["error_count"] == 0

    trips_list = await client.get("/api/v1/breaker-events")
    assert trips_list.status_code == 200
    assert trips_list.json()["total"] == 1
    trip_item = trips_list.json()["items"][0]
    assert trip_item["rule"] == "identical_call_window"
    assert trip_item["blocked_attempts"] == 1
    assert trip_item["hard_stopped_at"] is not None

    # Test JobQueue SKIP LOCKED claim, status endpoint, 15-min timeout reaper & inactive run sweeper
    job = await JobQueue.enqueue(db_session, kind="run_sweeper", payload={})
    job_status = await client.get(f"/api/v1/jobs/{job.job_id}")
    assert job_status.status_code == 200
    assert job_status.json()["status"] == "queued"

    claimed = await JobQueue.claim_next(db_session, worker_id="worker-test-1")
    assert claimed is not None and claimed.job_id == job.job_id
    await JobQueue.complete(db_session, job_id=job.job_id)

    # Simulate a stuck job older than 15 minutes -> reap_timeouts marks timed_out
    stuck_job = Job(
        kind="evaluation",
        payload={},
        status="running",
        created_at=datetime.now(UTC) - timedelta(minutes=20),
        run_after=datetime.now(UTC) - timedelta(minutes=20),
    )
    db_session.add(stuck_job)

    # Simulate an inactive in_progress run older than 5 minutes -> sweep_inactive_runs marks completed
    stale_run = Run(
        run_id=uuid.uuid4(),
        agent_id=uuid.UUID(agent_id),
        source="live",
        attribution_source="gateway_issued",
        status="in_progress",
        started_at=datetime.now(UTC) - timedelta(minutes=10),
        last_event_at=datetime.now(UTC) - timedelta(minutes=6),
    )
    db_session.add(stale_run)
    await db_session.commit()

    reaped = await JobQueue.reap_timeouts(db_session, timeout_minutes=15)
    swept = await RunAssembler.sweep_inactive_runs(db_session)
    assert reaped == 1
    assert swept == 1

    await db_session.refresh(stuck_job)
    await db_session.refresh(stale_run)
    assert stuck_job.status == "timed_out"
    assert stale_run.status == "completed"
