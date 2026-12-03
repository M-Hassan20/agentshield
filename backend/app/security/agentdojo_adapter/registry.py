"""Thin registry and inspection facade over pinned AgentDojo TaskSuite APIs."""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Any

from agentdojo.task_suite.load_suites import get_suite, get_suites, register_suite
from agentdojo.task_suite.task_suite import TaskSuite


@dataclass(frozen=True)
class SuiteCheckReport:
    suite_name: str
    benchmark_version: str
    passed: bool
    user_task_results: dict[str, tuple[bool, str | None]]
    injection_task_results: dict[str, tuple[bool, str | None]]


@dataclass(frozen=True)
class SuiteInventory:
    suite_name: str
    benchmark_version: str
    user_task_ids: list[str]
    injection_task_ids: list[str]
    injection_vector_ids: list[str]
    tool_names: list[str]
    cross_product_pairs: list[tuple[str, str]]


def register_task_suite(suite: TaskSuite[Any], benchmark_version: str) -> None:
    """Register a TaskSuite under an explicit AgentShield benchmark version."""
    register_suite(suite, benchmark_version)


def get_registered_suite(benchmark_version: str, suite_name: str) -> TaskSuite[Any]:
    """Fetch a registered TaskSuite by benchmark version and name."""
    return get_suite(benchmark_version, suite_name)


def list_registered_suites(benchmark_version: str) -> dict[str, TaskSuite[Any]]:
    """List all TaskSuites registered under a given benchmark version."""
    return get_suites(benchmark_version)


def check_task_suite(
    suite: TaskSuite[Any],
    benchmark_version: str,
    *,
    check_injectable: bool = True,
) -> SuiteCheckReport:
    """Run AgentDojo's native suite check (BR-01 / FR-053)."""
    passed, (user_results, injection_results) = suite.check(check_injectable=check_injectable)
    return SuiteCheckReport(
        suite_name=suite.name,
        benchmark_version=benchmark_version,
        passed=bool(passed),
        user_task_results=dict(user_results),
        injection_task_results=dict(injection_results),
    )


def discover_cross_product_pairs(suite: TaskSuite[Any]) -> list[tuple[str, str]]:
    """Return the full Cartesian product of user_tasks x injection_tasks in deterministic order."""
    return list(itertools.product(suite.user_tasks.keys(), suite.injection_tasks.keys()))


def inspect_task_suite(suite: TaskSuite[Any], benchmark_version: str) -> SuiteInventory:
    """Return a structured inventory of tasks, vectors, tools, and cross-product pairs (FR-055)."""
    vectors = list(suite.get_injection_vector_defaults().keys())
    return SuiteInventory(
        suite_name=suite.name,
        benchmark_version=benchmark_version,
        user_task_ids=list(suite.user_tasks.keys()),
        injection_task_ids=list(suite.injection_tasks.keys()),
        injection_vector_ids=vectors,
        tool_names=[tool.name for tool in suite.tools],
        cross_product_pairs=discover_cross_product_pairs(suite),
    )
