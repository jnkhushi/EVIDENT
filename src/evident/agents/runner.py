from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from typing import Any, Literal

from evident.agents.steps import (
    RunContext,
    StepOrchestrator,
    StepResult,
    default_steps,
)
from evident.domain import InvestigationTrace, Scenario
from evident.inference.base import InferenceBackend
from evident.inference.structured import StructuredGenerator
from evident.storage.sql_tool import ScenarioSQLTool

Arm = Literal["baseline", "structured", "coverage", "coverage_verification"]
ARMS: tuple[Arm, ...] = ("baseline", "structured", "coverage", "coverage_verification")


class InvestigationAgent:
    def __init__(
        self,
        backend: InferenceBackend,
        sql_tool: ScenarioSQLTool,
        *,
        max_tokens: int = 768,
        max_repairs: int = 2,
        tool_runner: Callable[[str, str], Any] | None = None,
        cancel_event: threading.Event | None = None,
        execution_id: str | None = None,
        request_id: str = "",
        deadline_mono: float | None = None,
    ) -> None:
        if max_repairs < 0:
            raise ValueError("max_repairs cannot be negative")
        self.backend = backend
        self.sql_tool = sql_tool
        self.max_tokens = max_tokens
        self.max_repairs = max_repairs
        self.tool_runner = tool_runner or sql_tool.run
        self.cancel_event = cancel_event
        self.execution_id = execution_id
        self.request_id = request_id
        self.deadline_mono = deadline_mono
        self.structured_generator = StructuredGenerator(backend)

    def run(
        self,
        scenario: Scenario,
        arm: Arm,
        *,
        seed: int = 1337,
    ) -> InvestigationTrace:
        """Run one investigation with the historical public contract."""
        trace, _steps = self.run_with_steps(scenario, arm, seed=seed)
        return trace

    def run_with_steps(
        self,
        scenario: Scenario,
        arm: Arm,
        *,
        seed: int = 1337,
    ) -> tuple[InvestigationTrace, list[StepResult]]:
        """Run one investigation and expose redacted step metadata.

        This is the observability/test seam. Existing callers should keep using
        ``run``; the trace shape and behavior are identical.
        """
        if arm not in ARMS:
            raise ValueError(f"unknown experiment arm: {arm}")
        context = RunContext(
            execution_id=self.execution_id or uuid.uuid4().hex,
            request_id=self.request_id,
            scenario=scenario,
            arm=arm,
            seed=seed,
            tool_runner=self.tool_runner,
            repository=self.sql_tool.repository,
            structured_generator=self.structured_generator,
            max_tokens=self.max_tokens,
            max_repairs=self.max_repairs,
            cancel_event=self.cancel_event,
            deadline_mono=self.deadline_mono,
        )
        StepOrchestrator(default_steps()).run(context)
        assert context.trace is not None
        return context.trace, list(context.step_results)


__all__ = ["ARMS", "Arm", "InvestigationAgent"]
