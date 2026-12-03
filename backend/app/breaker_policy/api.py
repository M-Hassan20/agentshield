"""Public facade for the Breaker Policy module.

Other backend modules must import strictly from `app.breaker_policy.api`.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.breaker_policy.service import (
    PolicyService,
    TripRecorder,
    create_default_policy_for_agent,
    get_active_policy_version_id,
    get_active_policy_version_number,
)


def get_router() -> APIRouter:
    from app.breaker_policy.router import router

    return router


__all__ = [
    "PolicyService",
    "TripRecorder",
    "create_default_policy_for_agent",
    "get_active_policy_version_id",
    "get_active_policy_version_number",
    "get_router",
]
