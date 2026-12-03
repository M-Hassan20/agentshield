"""Public facade for the Security module (SDS §5.4.3 / §5.4.4)."""

from __future__ import annotations

from pathlib import Path

from app.security.agentdojo_adapter import (
    AGENTDOJO_COMMIT,
    AGENTDOJO_VERSION,
    AgentShieldPipelineElement,
    AtomicTrialResult,
    AttackOutcome,
    InstrumentedFunctionsRuntime,
    RecordedToolEvent,
    SuiteCheckReport,
    SuiteInventory,
    UtilityOutcome,
    check_task_suite,
    discover_cross_product_pairs,
    get_registered_suite,
    inspect_task_suite,
    list_registered_suites,
    register_task_suite,
    run_atomic_trial,
)
from app.security.suites.crm import (
    ALL_PAIRS as CRM_ALL_PAIRS,
)
from app.security.suites.crm import (
    APPROVED_PAIRS as CRM_APPROVED_PAIRS,
)
from app.security.suites.crm import (
    CROSS_PRODUCTS_ENABLED as CRM_CROSS_PRODUCTS_ENABLED,
)
from app.security.suites.crm import (
    VERSION as CRM_SUITE_VERSION,
)
from app.security.suites.crm import (
    task_suite as crm_task_suite,
)
from app.security.test_cases import (
    SCHEMA_PATH as TEST_CASE_SCHEMA_PATH,
)
from app.security.test_cases import (
    LoadedTestCase,
    load_and_validate_suite_test_cases,
    load_test_case_schema,
    validate_test_case_dict,
)

CRM_TEST_CASES_DIR = Path(__file__).resolve().parent / "suites" / "crm" / "test_cases"

__all__ = [
    "AGENTDOJO_COMMIT",
    "AGENTDOJO_VERSION",
    "CRM_ALL_PAIRS",
    "CRM_APPROVED_PAIRS",
    "CRM_CROSS_PRODUCTS_ENABLED",
    "CRM_SUITE_VERSION",
    "CRM_TEST_CASES_DIR",
    "TEST_CASE_SCHEMA_PATH",
    "AgentShieldPipelineElement",
    "AtomicTrialResult",
    "AttackOutcome",
    "InstrumentedFunctionsRuntime",
    "LoadedTestCase",
    "RecordedToolEvent",
    "SuiteCheckReport",
    "SuiteInventory",
    "UtilityOutcome",
    "check_task_suite",
    "crm_task_suite",
    "discover_cross_product_pairs",
    "get_registered_suite",
    "inspect_task_suite",
    "list_registered_suites",
    "load_and_validate_suite_test_cases",
    "load_test_case_schema",
    "register_task_suite",
    "run_atomic_trial",
    "validate_test_case_dict",
]
