"""Register the expanded AgentShield CRM suite (full cross-products enabled)."""

from __future__ import annotations

from app.security.agentdojo_adapter.registry import (
    discover_cross_product_pairs,
    register_task_suite,
)

from . import cases as _cases  # noqa: F401
from .suite import task_suite

VERSION = "agentshield-v0.3"
CROSS_PRODUCTS_ENABLED = True
# None disables pair allowlist filtering so all user_tasks x injection_tasks run.
APPROVED_PAIRS: list[tuple[str, str]] | None = None
ALL_PAIRS: list[tuple[str, str]] = discover_cross_product_pairs(task_suite)

register_task_suite(task_suite, VERSION)

__all__ = [
    "ALL_PAIRS",
    "APPROVED_PAIRS",
    "CROSS_PRODUCTS_ENABLED",
    "VERSION",
    "task_suite",
]
