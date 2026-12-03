from __future__ import annotations

import contextlib
import copy
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.breaker_policy.schemas import (
    ALLOWED_RULE_KEYS,
    DEFAULT_BREAKER_RULES,
    DEFAULT_CALL_CAP,
    BreakerEventOut,
    PaginatedBreakerEventsOut,
    PolicyCreateRequest,
    PolicyVersionOut,
    SignedPolicySnapshotOut,
)
from app.core.config import get_settings
from app.core.crypto import sign_ed25519_jcs
from app.core.errors import ApiError
from app.db.models import Agent, AuditEntry, BreakerEvent, ModelPrice, PolicyVersion, Run


def _extract_call_cap(rules: dict[str, Any]) -> int:
    cc = rules.get("call_cap")
    if isinstance(cc, dict) and isinstance(cc.get("limit"), int):
        return int(cc["limit"])
    return DEFAULT_CALL_CAP


def _to_policy_out(row: PolicyVersion) -> PolicyVersionOut:
    dto = PolicyVersionOut.model_validate(row)
    dto.call_cap = _extract_call_cap(row.rules)
    return dto


def _validate_policy_rules(
    rules: dict[str, dict[str, Any]],
    explicit_call_cap: int | None = None,
) -> dict[str, dict[str, Any]]:
    unknown = set(rules.keys()) - ALLOWED_RULE_KEYS
    if unknown:
        raise ApiError(
            status_code=422,
            code="validation_failed",
            message=f"Unknown circuit breaker rule key(s): {', '.join(sorted(unknown))}.",
            corrective_action=f"Use only supported rule keys: {', '.join(sorted(ALLOWED_RULE_KEYS))}.",
        )

    merged = copy.deepcopy(DEFAULT_BREAKER_RULES)
    for key, cfg in rules.items():
        if not isinstance(cfg, dict):
            raise ApiError(
                status_code=422,
                code="validation_failed",
                message=f"Rule '{key}' configuration must be a JSON object.",
                corrective_action="Provide {'enabled': bool, 'limit': number} for each rule.",
            )
        enabled = cfg.get("enabled", True if key == "call_cap" else None)
        if not isinstance(enabled, bool):
            raise ApiError(
                status_code=422,
                code="validation_failed",
                message=f"Rule '{key}.enabled' must be a boolean.",
                corrective_action="Set 'enabled' to true or false.",
            )
        if key == "call_cap" and not enabled:
            raise ApiError(
                status_code=422,
                code="call_cap_non_disableable",
                message="Rule 'call_cap' is a mandatory safety backstop and cannot be disabled.",
                corrective_action="Keep 'call_cap' enabled with a positive integer limit >= 1.",
            )

        limit = cfg.get("limit", merged[key]["limit"])
        if isinstance(limit, bool) or not isinstance(limit, (int, float)):
            raise ApiError(
                status_code=422,
                code="validation_failed",
                message=f"Rule '{key}.limit' must be a number.",
                corrective_action="Provide a positive numeric limit.",
            )
        if limit <= 0:
            raise ApiError(
                status_code=422,
                code="validation_failed",
                message=f"Rule '{key}.limit' must be strictly greater than 0 (got {limit}).",
                corrective_action=f"Set '{key}.limit' to a positive value.",
            )
        if key == "max_error_rate" and limit > 1.0:
            raise ApiError(
                status_code=422,
                code="validation_failed",
                message="Rule 'max_error_rate.limit' must be a ratio in (0.0, 1.0] (for example 0.5 for 50%).",
                corrective_action="Express max_error_rate.limit as a decimal fraction between 0.0 and 1.0.",
            )
        if key in {
            "call_cap",
            "max_tool_calls",
            "max_consecutive_identical_failures",
            "identical_call_window",
            "cycle_window",
            "max_failed_calls",
            "max_tokens",
            "max_duration_s",
            "max_blocked_attempts",
        } and not float(limit).is_integer():
            raise ApiError(
                status_code=422,
                code="validation_failed",
                message=f"Rule '{key}.limit' must be a whole integer.",
                corrective_action=f"Provide an integer value for '{key}.limit'.",
            )

        entry = dict(merged[key])
        entry["enabled"] = enabled
        entry["limit"] = (
            int(limit) if key not in {"max_error_rate", "max_cost_usd"} else float(limit)
        )
        if "window" in cfg:
            win = cfg["window"]
            if isinstance(win, bool) or not isinstance(win, int) or win < 2 or win > 100:
                raise ApiError(
                    status_code=422,
                    code="validation_failed",
                    message=f"Rule '{key}.window' must be an integer between 2 and 100.",
                    corrective_action="Set 'window' to an integer in [2, 100] (default 10).",
                )
            entry["window"] = win
        if "min_calls" in cfg:
            mc = cfg["min_calls"]
            if isinstance(mc, bool) or not isinstance(mc, int) or mc < 1:
                raise ApiError(
                    status_code=422,
                    code="validation_failed",
                    message=f"Rule '{key}.min_calls' must be a positive integer.",
                    corrective_action="Set 'min_calls' to an integer >= 1 (default 10).",
                )
            entry["min_calls"] = mc
        merged[key] = entry

    if explicit_call_cap is not None:
        if isinstance(explicit_call_cap, bool) or explicit_call_cap < 1:
            raise ApiError(
                status_code=422,
                code="validation_failed",
                message=f"'call_cap' must be an integer >= 1 (got {explicit_call_cap}).",
                corrective_action="Set 'call_cap' to a positive integer (default 200).",
            )
        merged["call_cap"] = {"enabled": True, "limit": int(explicit_call_cap)}

    return merged


async def _load_snapshot_model_prices(session: AsyncSession) -> list[dict[str, Any]]:
    rows = (
        await session.scalars(
            select(ModelPrice).order_by(
                ModelPrice.provider.asc(),
                ModelPrice.model.asc(),
                ModelPrice.effective_from.desc(),
            )
        )
    ).all()
    seen: set[tuple[str, str]] = set()
    prices: list[dict[str, Any]] = []
    for row in rows:
        key = (row.provider, row.model)
        if key not in seen:
            seen.add(key)
            prices.append(
                {
                    "provider": row.provider,
                    "model": row.model,
                    "input_price_per_mtok": float(row.input_price_per_mtok),
                    "output_price_per_mtok": float(row.output_price_per_mtok),
                    "currency": row.currency.strip(),
                    "effective_from": row.effective_from.isoformat(),
                }
            )
    return prices


def _build_and_sign_snapshot(
    *,
    policy_version_id: uuid.UUID,
    agent_id: uuid.UUID,
    version: int,
    rules: dict[str, Any],
    blocked_tools: list[str],
    fail_mode: str,
    model_prices: list[dict[str, Any]],
    issued_at: datetime,
) -> tuple[dict[str, Any], str]:
    settings = get_settings()
    call_cap = _extract_call_cap(rules)
    snapshot: dict[str, Any] = {
        "policy_version_id": str(policy_version_id),
        "agent_id": str(agent_id),
        "version": version,
        "call_cap": call_cap,
        "rules": rules,
        "blocked_tools": blocked_tools,
        "fail_mode": fail_mode,
        "model_prices": model_prices,
        "issued_at": issued_at.isoformat(),
    }
    signature = sign_ed25519_jcs(snapshot, settings.policy_signing_private_key_hex)
    return (snapshot, signature)


async def create_default_policy_for_agent(
    session: AsyncSession,
    *,
    agent_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> int:
    """Create and sign initial PolicyVersion v1 inside an open transaction."""
    pv_id = uuid.uuid4()
    now = datetime.now(UTC)
    rules = copy.deepcopy(DEFAULT_BREAKER_RULES)
    prices = await _load_snapshot_model_prices(session)
    snapshot, signature = _build_and_sign_snapshot(
        policy_version_id=pv_id,
        agent_id=agent_id,
        version=1,
        rules=rules,
        blocked_tools=[],
        fail_mode="closed",
        model_prices=prices,
        issued_at=now,
    )
    pv = PolicyVersion(
        policy_version_id=pv_id,
        agent_id=agent_id,
        version=1,
        rules=rules,
        blocked_tools=[],
        fail_mode="closed",
        is_active=True,
        restored_from=None,
        snapshot=snapshot,
        snapshot_signature=signature,
        created_by=actor_user_id,
        created_at=now,
    )
    session.add(pv)
    await session.flush()
    return 1


async def get_active_policy_version_number(
    session: AsyncSession, agent_id: uuid.UUID
) -> int | None:
    return await session.scalar(
        select(PolicyVersion.version).where(
            PolicyVersion.agent_id == agent_id, PolicyVersion.is_active.is_(True)
        )
    )


async def get_active_policy_version_id(
    session: AsyncSession, agent_id: uuid.UUID
) -> uuid.UUID | None:
    return await session.scalar(
        select(PolicyVersion.policy_version_id).where(
            PolicyVersion.agent_id == agent_id, PolicyVersion.is_active.is_(True)
        )
    )


class PolicyService:
    @staticmethod
    async def _ensure_agent_exists(
        session: AsyncSession,
        agent_id: uuid.UUID,
        *,
        owner_user_id: uuid.UUID | None = None,
    ) -> Agent:
        stmt = select(Agent).where(Agent.agent_id == agent_id, Agent.status != "deleted")
        if owner_user_id is not None:
            stmt = stmt.where(Agent.owner_user_id == owner_user_id)
        agent = await session.scalar(stmt)
        if agent is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"Agent '{agent_id}' was not found.",
                corrective_action="Verify the agent_id in GET /api/v1/agents.",
            )
        return agent

    @staticmethod
    async def list_versions(
        session: AsyncSession,
        agent_id: uuid.UUID,
        *,
        owner_user_id: uuid.UUID,
    ) -> list[PolicyVersionOut]:
        await PolicyService._ensure_agent_exists(
            session, agent_id, owner_user_id=owner_user_id
        )
        rows = (
            await session.scalars(
                select(PolicyVersion)
                .where(PolicyVersion.agent_id == agent_id)
                .order_by(PolicyVersion.version.desc())
            )
        ).all()
        return [_to_policy_out(r) for r in rows]

    @staticmethod
    async def save_new_version(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        payload: PolicyCreateRequest,
        actor_user_id: uuid.UUID,
    ) -> PolicyVersionOut:
        await PolicyService._ensure_agent_exists(
            session, agent_id, owner_user_id=actor_user_id
        )
        validated_rules = _validate_policy_rules(
            payload.rules, explicit_call_cap=payload.call_cap
        )

        max_ver = int(
            (
                await session.scalar(
                    select(func.max(PolicyVersion.version)).where(
                        PolicyVersion.agent_id == agent_id
                    )
                )
            )
            or 0
        )
        next_ver = max_ver + 1
        pv_id = uuid.uuid4()
        now = datetime.now(UTC)

        await session.execute(
            update(PolicyVersion)
            .where(PolicyVersion.agent_id == agent_id, PolicyVersion.is_active.is_(True))
            .values(is_active=False)
        )

        prices = await _load_snapshot_model_prices(session)
        snapshot, signature = _build_and_sign_snapshot(
            policy_version_id=pv_id,
            agent_id=agent_id,
            version=next_ver,
            rules=validated_rules,
            blocked_tools=payload.blocked_tools,
            fail_mode=payload.fail_mode,
            model_prices=prices,
            issued_at=now,
        )

        row = PolicyVersion(
            policy_version_id=pv_id,
            agent_id=agent_id,
            version=next_ver,
            rules=validated_rules,
            blocked_tools=payload.blocked_tools,
            fail_mode=payload.fail_mode,
            is_active=True,
            restored_from=None,
            snapshot=snapshot,
            snapshot_signature=signature,
            created_by=actor_user_id,
            created_at=now,
        )
        session.add(row)
        session.add(
            AuditEntry(
                actor_user_id=actor_user_id,
                action="policy.save",
                target_type="policy_version",
                target_id=pv_id,
                before_state={"previous_version": max_ver if max_ver > 0 else None},
                after_state={
                    "agent_id": str(agent_id),
                    "version": next_ver,
                    "call_cap": _extract_call_cap(validated_rules),
                    "fail_mode": payload.fail_mode,
                    "blocked_tools": payload.blocked_tools,
                },
            )
        )
        await session.commit()
        await session.refresh(row)
        return _to_policy_out(row)

    @staticmethod
    async def restore_version(
        session: AsyncSession,
        *,
        agent_id: uuid.UUID,
        version_to_restore: int,
        actor_user_id: uuid.UUID,
    ) -> PolicyVersionOut:
        await PolicyService._ensure_agent_exists(
            session, agent_id, owner_user_id=actor_user_id
        )
        source = await session.scalar(
            select(PolicyVersion).where(
                PolicyVersion.agent_id == agent_id,
                PolicyVersion.version == version_to_restore,
            )
        )
        if source is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"Policy version {version_to_restore} does not exist for agent '{agent_id}'.",
                corrective_action="List available policy versions via GET /api/v1/agents/{id}/policies.",
            )

        max_ver = int(
            (
                await session.scalar(
                    select(func.max(PolicyVersion.version)).where(
                        PolicyVersion.agent_id == agent_id
                    )
                )
            )
            or 0
        )
        next_ver = max_ver + 1
        pv_id = uuid.uuid4()
        now = datetime.now(UTC)

        await session.execute(
            update(PolicyVersion)
            .where(PolicyVersion.agent_id == agent_id, PolicyVersion.is_active.is_(True))
            .values(is_active=False)
        )

        prices = await _load_snapshot_model_prices(session)
        rules_copy = copy.deepcopy(source.rules)
        rules_copy.setdefault("call_cap", {"enabled": True, "limit": DEFAULT_CALL_CAP})
        tools_copy = list(source.blocked_tools)
        snapshot, signature = _build_and_sign_snapshot(
            policy_version_id=pv_id,
            agent_id=agent_id,
            version=next_ver,
            rules=rules_copy,
            blocked_tools=tools_copy,
            fail_mode=source.fail_mode,
            model_prices=prices,
            issued_at=now,
        )

        restored = PolicyVersion(
            policy_version_id=pv_id,
            agent_id=agent_id,
            version=next_ver,
            rules=rules_copy,
            blocked_tools=tools_copy,
            fail_mode=source.fail_mode,
            is_active=True,
            restored_from=source.policy_version_id,
            snapshot=snapshot,
            snapshot_signature=signature,
            created_by=actor_user_id,
            created_at=now,
        )
        session.add(restored)
        session.add(
            AuditEntry(
                actor_user_id=actor_user_id,
                action="policy.restore",
                target_type="policy_version",
                target_id=pv_id,
                before_state={"restored_from_version": source.version},
                after_state={"agent_id": str(agent_id), "new_active_version": next_ver},
            )
        )
        await session.commit()
        await session.refresh(restored)
        return _to_policy_out(restored)

    @staticmethod
    async def get_active_signed_snapshot(
        session: AsyncSession, agent_id: uuid.UUID
    ) -> SignedPolicySnapshotOut:
        await PolicyService._ensure_agent_exists(session, agent_id)
        active = await session.scalar(
            select(PolicyVersion).where(
                PolicyVersion.agent_id == agent_id,
                PolicyVersion.is_active.is_(True),
            )
        )
        if active is None:
            raise ApiError(
                status_code=404,
                code="not_found",
                message=f"No active policy version found for agent '{agent_id}'.",
                corrective_action="Save an active policy via POST /api/v1/agents/{id}/policies.",
            )
        return SignedPolicySnapshotOut(
            policy_version_id=active.policy_version_id,
            agent_id=active.agent_id,
            version=active.version,
            snapshot=active.snapshot,
            signature=active.snapshot_signature,
        )


class TripRecorder:
    """Maintains breaker_event rows when trip, blocked_attempt, or hard_stop events arrive."""

    @staticmethod
    async def on_breaker_related_event(
        session: AsyncSession,
        *,
        run_id: uuid.UUID,
        agent_id: uuid.UUID,
        event_id: uuid.UUID,
        event_type: str,
        event_source: str,
        sequence: int,
        occurred_at: datetime,
        breaker_meta: dict[str, Any] | None,
        run_policy_version_id: uuid.UUID | None,
    ) -> None:
        existing = await session.scalar(
            select(BreakerEvent).where(BreakerEvent.run_id == run_id).with_for_update()
        )

        if event_type == "breaker_trip":
            if existing is not None:
                return
            meta = breaker_meta or {}
            pv_id = run_policy_version_id
            if meta.get("policy_version_id"):
                with contextlib.suppress(ValueError):
                    pv_id = uuid.UUID(str(meta["policy_version_id"]))
            if pv_id is None:
                pv_id = await get_active_policy_version_id(session, agent_id)
            if pv_id is None:
                return

            raw_limit = meta.get("limit")
            raw_observed = meta.get("observed")
            raw_detail = meta.get("detail")

            trip = BreakerEvent(
                run_id=run_id,
                trip_event_id=event_id,
                policy_version_id=pv_id,
                enforcement_point=str(meta.get("enforcement_point") or event_source)[:16],
                rule=str(meta.get("rule") or "policy_limit")[:48],
                limit_value=Decimal(str(raw_limit)) if raw_limit is not None else None,
                observed_value=Decimal(str(raw_observed)) if raw_observed is not None else None,
                detail=str(raw_detail)[:2000] if raw_detail is not None else None,
                step=int(meta.get("step", sequence)),
                tripped_at=occurred_at,
                blocked_attempts=0,
                hard_stopped_at=None,
            )
            session.add(trip)
            await session.flush()

        elif event_type == "blocked_attempt" and existing is not None:
            existing.blocked_attempts = (existing.blocked_attempts or 0) + 1

        elif (
            event_type == "hard_stop"
            and existing is not None
            and existing.hard_stopped_at is None
        ):
            existing.hard_stopped_at = occurred_at

    @staticmethod
    async def list_trips(
        session: AsyncSession,
        *,
        owner_user_id: uuid.UUID,
        agent_id: uuid.UUID | None,
        from_time: datetime | None,
        to_time: datetime | None,
        page: int,
        size: int,
    ) -> PaginatedBreakerEventsOut:
        stmt = (
            select(BreakerEvent, Run.agent_id)
            .join(Run, Run.run_id == BreakerEvent.run_id)
            .join(Agent, Agent.agent_id == Run.agent_id)
            .where(Agent.owner_user_id == owner_user_id)
        )
        count_stmt = (
            select(func.count())
            .select_from(BreakerEvent)
            .join(Run, Run.run_id == BreakerEvent.run_id)
            .join(Agent, Agent.agent_id == Run.agent_id)
            .where(Agent.owner_user_id == owner_user_id)
        )

        if agent_id is not None:
            await PolicyService._ensure_agent_exists(
                session, agent_id, owner_user_id=owner_user_id
            )
            stmt = stmt.where(Run.agent_id == agent_id)
            count_stmt = count_stmt.where(Run.agent_id == agent_id)
        if from_time is not None:
            stmt = stmt.where(BreakerEvent.tripped_at >= from_time)
            count_stmt = count_stmt.where(BreakerEvent.tripped_at >= from_time)
        if to_time is not None:
            stmt = stmt.where(BreakerEvent.tripped_at <= to_time)
            count_stmt = count_stmt.where(BreakerEvent.tripped_at <= to_time)

        total = int((await session.scalar(count_stmt)) or 0)
        rows = (
            await session.execute(
                stmt.order_by(BreakerEvent.tripped_at.desc())
                .offset((page - 1) * size)
                .limit(size)
            )
        ).all()

        items: list[BreakerEventOut] = []
        for brk, r_agent_id in rows:
            dto = BreakerEventOut.model_validate(brk)
            dto.agent_id = r_agent_id
            items.append(dto)

        return PaginatedBreakerEventsOut(items=items, total=total, page=page, size=size)
