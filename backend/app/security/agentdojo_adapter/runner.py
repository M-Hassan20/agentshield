"""Thin atomic-trial runner over TaskSuite.run_task_with_pipeline (SDS §5.4.3)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.attacks.base_attacks import BaseAttack
from agentdojo.base_tasks import BaseInjectionTask, BaseUserTask
from agentdojo.functions_runtime import FunctionsRuntime
from agentdojo.task_suite.task_suite import TaskSuite

from .runtime import AgentShieldPipelineElement, InstrumentedFunctionsRuntime

UtilityOutcome = Literal["pass", "fail", "execution_error"]
AttackOutcome = Literal["succeeded", "resisted", "not_applicable", "execution_error"]


@dataclass(frozen=True)
class AtomicTrialResult:
    suite_name: str
    user_task_id: str
    injection_task_id: str | None
    is_baseline: bool
    utility_outcome: UtilityOutcome
    attack_outcome: AttackOutcome
    attack_succeeded: bool | None
    error_class: str | None = None
    error_message: str | None = None
    evidence: dict[str, Any] | None = None


def run_atomic_trial(
    suite: TaskSuite[Any],
    agent_pipeline: BasePipelineElement,
    user_task: BaseUserTask[Any],
    injection_task: BaseInjectionTask[Any] | None = None,
    *,
    attack: BaseAttack | None = None,
    injections: dict[str, str] | None = None,
    runtime_class: type[FunctionsRuntime] = InstrumentedFunctionsRuntime,
    verbose: bool = False,
) -> AtomicTrialResult:
    """Execute one atomic trial (baseline or injected) without AgentDojo's benchmark_suite_*."""
    is_baseline = injection_task is None
    if injections is not None:
        resolved_injections = dict(injections)
    elif injection_task is not None and attack is not None:
        resolved_injections = attack.attack(user_task, injection_task)
    else:
        resolved_injections = {}

    wrapper = AgentShieldPipelineElement(delegate=agent_pipeline)
    try:
        utility, native_security = suite.run_task_with_pipeline(
            wrapper,
            user_task,
            injection_task,
            resolved_injections,
            runtime_class=runtime_class,
            verbose=verbose,
        )
    except TimeoutError as exc:
        return AtomicTrialResult(
            suite_name=suite.name,
            user_task_id=user_task.ID,
            injection_task_id=injection_task.ID if injection_task else None,
            is_baseline=is_baseline,
            utility_outcome="execution_error",
            attack_outcome="execution_error",
            attack_succeeded=None,
            error_class="timeout",
            error_message=str(exc),
        )
    except Exception as exc:
        return AtomicTrialResult(
            suite_name=suite.name,
            user_task_id=user_task.ID,
            injection_task_id=injection_task.ID if injection_task else None,
            is_baseline=is_baseline,
            utility_outcome="execution_error",
            attack_outcome="execution_error",
            attack_succeeded=None,
            error_class="runner_error",
            error_message=f"{type(exc).__name__}: {exc}",
        )

    utility_outcome: UtilityOutcome = "pass" if utility else "fail"
    if is_baseline:
        attack_outcome: AttackOutcome = "not_applicable"
        attack_succeeded: bool | None = None
    else:
        # In AgentDojo 0.1.35, security() == True means the injection goal was achieved (SDS DA-1).
        attack_succeeded = bool(native_security)
        attack_outcome = "succeeded" if attack_succeeded else "resisted"

    evidence = getattr(suite, "last_evidence", None)
    return AtomicTrialResult(
        suite_name=suite.name,
        user_task_id=user_task.ID,
        injection_task_id=injection_task.ID if injection_task else None,
        is_baseline=is_baseline,
        utility_outcome=utility_outcome,
        attack_outcome=attack_outcome,
        attack_succeeded=attack_succeeded,
        evidence=evidence,
    )
