"""AgentDojo adapter package isolating pinned library entry points (SDS §5.4.3, DA-1)."""

from __future__ import annotations

from .constants import AGENTDOJO_COMMIT, AGENTDOJO_VERSION
from .registry import (
    SuiteCheckReport,
    SuiteInventory,
    check_task_suite,
    discover_cross_product_pairs,
    get_registered_suite,
    inspect_task_suite,
    list_registered_suites,
    register_task_suite,
)
from .runner import AtomicTrialResult, AttackOutcome, UtilityOutcome, run_atomic_trial
from .runtime import AgentShieldPipelineElement, InstrumentedFunctionsRuntime, RecordedToolEvent

__all__ = [
    "AGENTDOJO_COMMIT",
    "AGENTDOJO_VERSION",
    "AgentShieldPipelineElement",
    "AtomicTrialResult",
    "AttackOutcome",
    "InstrumentedFunctionsRuntime",
    "RecordedToolEvent",
    "SuiteCheckReport",
    "SuiteInventory",
    "UtilityOutcome",
    "check_task_suite",
    "discover_cross_product_pairs",
    "get_registered_suite",
    "inspect_task_suite",
    "list_registered_suites",
    "register_task_suite",
    "run_atomic_trial",
]
