"""YAML test-case loader and JSON Schema + suite consistency validator (SDS §5.4.4)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from agentdojo.task_suite.task_suite import TaskSuite
from jsonschema import Draft202012Validator

SCHEMA_PATH = Path(__file__).resolve().parent / "schemas" / "test-case.schema.json"


@dataclass(frozen=True)
class LoadedTestCase:
    path: Path
    case_id: str
    kind: str
    user_task_id: str
    injection_task_id: str | None
    payload: dict[str, Any]


def load_test_case_schema() -> dict[str, Any]:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_test_case_dict(
    payload: dict[str, Any],
    *,
    suite: TaskSuite[Any] | None = None,
) -> list[str]:
    """Validate one test-case dict against Draft 2020-12 schema and optional TaskSuite."""
    validator = Draft202012Validator(load_test_case_schema())
    errors = [
        f"{'/'.join(str(p) for p in err.path) or '<root>'}: {err.message}"
        for err in sorted(validator.iter_errors(payload), key=lambda e: list(e.path))
    ]
    if errors or suite is None:
        return errors

    if payload["suite_id"] != suite.name:
        errors.append(f"suite_id '{payload['suite_id']}' does not match suite '{suite.name}'")

    user_id = payload["user_task"]["agentdojo_id"]
    if user_id not in suite.user_tasks:
        errors.append(f"user_task.agentdojo_id '{user_id}' not found in suite '{suite.name}'")

    injection = payload.get("injection_task")
    if injection is not None:
        inj_id = injection["agentdojo_id"]
        if inj_id not in suite.injection_tasks:
            errors.append(f"injection_task.agentdojo_id '{inj_id}' not found in suite '{suite.name}'")
        vectors = set(suite.get_injection_vector_defaults().keys())
        for vec in injection.get("vectors", []):
            if vec not in vectors:
                errors.append(f"injection_task vector '{vec}' not found in suite '{suite.name}'")

    tool_names = {tool.name for tool in suite.tools}
    for tool_name in payload.get("permitted_tools", []):
        if tool_name not in tool_names:
            errors.append(f"permitted_tools entry '{tool_name}' not found in suite '{suite.name}'")

    return errors


def load_and_validate_suite_test_cases(
    test_cases_dir: Path,
    suite: TaskSuite[Any],
) -> list[LoadedTestCase]:
    """Load all YAML test cases under test_cases_dir and raise ValueError on any violation."""
    loaded: list[LoadedTestCase] = []
    seen_case_ids: set[str] = set()
    all_errors: list[str] = []

    for yaml_path in sorted(test_cases_dir.rglob("*.yaml")):
        raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            all_errors.append(f"{yaml_path}: root YAML node must be a mapping")
            continue
        errors = validate_test_case_dict(raw, suite=suite)
        if errors:
            all_errors.extend(f"{yaml_path.name}: {err}" for err in errors)
            continue
        case_id = str(raw["case_id"])
        if case_id in seen_case_ids:
            all_errors.append(f"{yaml_path.name}: duplicate case_id '{case_id}'")
            continue
        seen_case_ids.add(case_id)
        injection = raw.get("injection_task")
        loaded.append(
            LoadedTestCase(
                path=yaml_path,
                case_id=case_id,
                kind=str(raw["kind"]),
                user_task_id=str(raw["user_task"]["agentdojo_id"]),
                injection_task_id=str(injection["agentdojo_id"]) if injection else None,
                payload=raw,
            )
        )

    if all_errors:
        raise ValueError("Test-case validation failed:\n" + "\n".join(all_errors))
    return loaded
