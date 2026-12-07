from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from evident.agents.steps import (
    RunContext,
    Step,
    StepOrchestrator,
    StepOutcome,
    default_steps,
)
from evident.domain import Scenario
from evident.exceptions import ExecutionCancelled, QueryPolicyError
from evident.inference.backends import FixtureBackend
from evident.inference.structured import StructuredGenerator
from evident.storage.repository import EvidenceRepository


def _scenario() -> Scenario:
    return Scenario(
        scenario_id="step-scenario",
        domain="security",
        question="What happened?",
        expected_answer="a scheduled task",
        claims=[
            {
                "claim_id": "C1",
                "text": "A scheduled task was created.",
                "supporting_evidence_ids": ["ev-1"],
            }
        ],
        required_claim_ids=["C1"],
        retrieval_sql="SELECT * FROM evidence ORDER BY timestamp",
    )


@pytest.fixture
def context(tmp_path: Path) -> Iterator[RunContext]:
    repository = EvidenceRepository(tmp_path / "steps.duckdb")
    context = RunContext(
        execution_id="a" * 32,
        request_id="request-1",
        scenario=_scenario(),
        arm="structured",
        seed=1337,
        tool_runner=lambda _sql, scenario_id: None,
        repository=repository,
        structured_generator=StructuredGenerator(FixtureBackend()),
        max_tokens=768,
        max_repairs=2,
    )
    yield context
    repository.close()


class _RecordingStep(Step):
    def __init__(self, step_id: str, name: str, order: list[str]) -> None:
        self.step_id = step_id
        self.name = name
        self.order = order

    def execute(self, context: RunContext) -> None:
        self.order.append(self.step_id)


class _FailingStep(Step):
    step_id = "fail"
    name = "Fail"

    def execute(self, context: RunContext) -> None:
        raise QueryPolicyError("denied")


def test_step_records_success_metadata_in_order(context: RunContext) -> None:
    order: list[str] = []
    steps = [
        _RecordingStep("first", "First", order),
        _RecordingStep("second", "Second", order),
    ]

    results = StepOrchestrator(steps).run(context)

    assert order == ["first", "second"]
    assert [result.step_id for result in results] == ["first", "second"]
    assert all(result.execution_id == "a" * 32 for result in results)
    assert all(result.outcome is StepOutcome.SUCCESS for result in results)
    assert all(result.duration_ms >= 0.0 for result in results)


def test_step_failure_is_recorded_and_propagated(context: RunContext) -> None:
    with pytest.raises(QueryPolicyError):
        StepOrchestrator([_FailingStep()]).run(context)

    assert len(context.step_results) == 1
    result = context.step_results[0]
    assert result.outcome is StepOutcome.FAILED
    assert result.error == "QueryPolicyError"


def test_default_step_order_is_deterministic(context: RunContext) -> None:
    assert [step.step_id for step in default_steps()] == [
        "retrieve",
        "generate",
        "verify",
        "repair",
        "finalize",
    ]


def test_context_cancel_and_deadline_are_cooperative(context: RunContext) -> None:
    import threading

    cancel = threading.Event()
    cancel.set()
    context.cancel_event = cancel
    with pytest.raises(ExecutionCancelled):
        context.check_cancelled()

    context.cancel_event = None
    context.deadline_mono = time.monotonic() - 1.0
    with pytest.raises(TimeoutError):
        context.check_deadline()
