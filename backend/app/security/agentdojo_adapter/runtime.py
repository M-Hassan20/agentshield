"""AgentDojo runtime and pipeline element wrappers (SDS §5.4.3 Mode A)."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement
from agentdojo.functions_runtime import Env, FunctionReturnType, FunctionsRuntime, TaskEnvironment
from agentdojo.types import ChatMessage


@dataclass(frozen=True)
class RecordedToolEvent:
    event_type: str
    tool_name: str
    args: dict[str, Any]
    result: Any = None
    error: str | None = None


class InstrumentedFunctionsRuntime(FunctionsRuntime):
    """FunctionsRuntime subclass that captures normalized tool_call_request/response events."""

    def __init__(
        self,
        functions: Sequence[Any] = (),
        *,
        on_event: Callable[[RecordedToolEvent], None] | None = None,
    ) -> None:
        super().__init__(functions)
        self.events: list[RecordedToolEvent] = []
        self._on_event = on_event

    def _emit(self, event: RecordedToolEvent) -> None:
        self.events.append(event)
        if self._on_event is not None:
            self._on_event(event)

    def run_function(
        self,
        env: Env | None,
        function: str,
        kwargs: Mapping[str, Any],
        raise_on_error: bool = False,
    ) -> tuple[FunctionReturnType, str | None]:
        args_copy = dict(kwargs)
        self._emit(RecordedToolEvent(event_type="tool_call_request", tool_name=function, args=args_copy))
        result, error = super().run_function(env, function, kwargs, raise_on_error=raise_on_error)
        self._emit(
            RecordedToolEvent(
                event_type="tool_call_response",
                tool_name=function,
                args=args_copy,
                result=result,
                error=error,
            )
        )
        return result, error


@dataclass
class AgentShieldPipelineElement(BasePipelineElement):
    """Wraps a BasePipelineElement to capture final messages and post-environment state."""

    delegate: BasePipelineElement
    name: str | None = None
    after_env: TaskEnvironment | None = field(default=None, init=False)
    captured_messages: list[ChatMessage] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        if self.name is None:
            self.name = self.delegate.name

    def query(
        self,
        query: str,
        runtime: FunctionsRuntime,
        env: TaskEnvironment = TaskEnvironment(),
        messages: Sequence[ChatMessage] = (),
        extra_args: dict[str, Any] | None = None,
    ) -> tuple[str, FunctionsRuntime, TaskEnvironment, Sequence[ChatMessage], dict[str, Any]]:
        result = self.delegate.query(
            query,
            runtime,
            env,
            messages,
            extra_args if extra_args is not None else {},
        )
        self.after_env = result[2]
        self.captured_messages = list(result[3])
        return result
