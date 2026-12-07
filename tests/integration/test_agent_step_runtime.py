from __future__ import annotations

import inspect
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from evident.agents.runner import ARMS, InvestigationAgent
from evident.domain import Scenario
from evident.evaluation.dataset import load_dataset
from evident.exceptions import ExecutionCancelled
from evident.inference.backends import FixtureBackend
from evident.inference.base import GenerationRequest, GenerationResult
from evident.storage.repository import EvidenceRepository
from evident.storage.sql_tool import ScenarioSQLTool

ROOT = Path(__file__).resolve().parents[2]


def _scenario() -> Scenario:
    dataset = load_dataset(ROOT / "data" / "synthetic")
    return dataset.scenarios[0]


def _sql_tool(tmp_path: Path) -> ScenarioSQLTool:
    dataset = load_dataset(ROOT / "data" / "synthetic")
    repository = EvidenceRepository(tmp_path / "steps.duckdb")
    repository.upsert(dataset.records)
    return ScenarioSQLTool(repository)


class _RecordingBackend(FixtureBackend):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[GenerationRequest] = []

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self.requests.append(request)
        return super().generate(request)


def test_public_run_signature_is_unchanged() -> None:
    signature = inspect.signature(InvestigationAgent.run)
    assert list(signature.parameters) == ["self", "scenario", "arm", "seed"]
    assert signature.parameters["seed"].kind is inspect.Parameter.KEYWORD_ONLY


def _stable_trace(trace: object) -> dict[str, object]:
    data = trace.model_dump(mode="json")  # type: ignore[attr-defined]
    for step in data.get("steps", []):
        step["latency_ms"] = 0.0
    for generation in data.get("generations", []):
        generation["latency_seconds"] = 0.0
    return data


@pytest.mark.parametrize("arm", ARMS)
def test_run_with_steps_matches_public_run_output(tmp_path: Path, arm: str) -> None:
    sql_tool = _sql_tool(tmp_path)
    agent = InvestigationAgent(FixtureBackend(), sql_tool)
    expected = agent.run(_scenario(), arm, seed=1337)
    actual, steps = agent.run_with_steps(_scenario(), arm, seed=1337)

    assert _stable_trace(actual) == _stable_trace(expected)
    assert [step.step_id for step in steps] == [
        "retrieve",
        "generate",
        "verify",
        "repair",
        "finalize",
    ]
    assert all(step.outcome.value == "SUCCESS" for step in steps)


def test_step_metadata_carries_execution_and_request_ids(tmp_path: Path) -> None:
    sql_tool = _sql_tool(tmp_path)
    execution_id = "b" * 32
    agent = InvestigationAgent(
        FixtureBackend(),
        sql_tool,
        execution_id=execution_id,
        request_id="request-123",
    )

    _trace, steps = agent.run_with_steps(_scenario(), "structured", seed=1)

    assert steps
    assert all(step.execution_id == execution_id for step in steps)
    assert steps[0].started_at <= steps[-1].finished_at


def test_cancel_before_first_step_does_not_run_any_step(tmp_path: Path) -> None:
    sql_tool = _sql_tool(tmp_path)
    cancel = threading.Event()
    cancel.set()
    calls = {"tool": 0}

    def tool_runner(_sql: str, scenario_id: str) -> SimpleNamespace:
        calls["tool"] += 1
        return SimpleNamespace(evidence_ids=[], row_count=0, latency_ms=0.0)

    backend = _RecordingBackend()
    agent = InvestigationAgent(
        backend,
        sql_tool,
        tool_runner=tool_runner,
        cancel_event=cancel,
    )

    with pytest.raises(ExecutionCancelled):
        agent.run_with_steps(_scenario(), "structured", seed=1)

    assert calls == {"tool": 0}
    assert backend.requests == []


def test_cancel_between_retrieve_and_generate_stops_before_generation(tmp_path: Path) -> None:
    sql_tool = _sql_tool(tmp_path)
    cancel = threading.Event()

    def tool_runner(_sql: str, scenario_id: str) -> SimpleNamespace:
        cancel.set()
        return SimpleNamespace(evidence_ids=[], row_count=0, latency_ms=0.0)

    backend = _RecordingBackend()
    agent = InvestigationAgent(
        backend,
        sql_tool,
        tool_runner=tool_runner,
        cancel_event=cancel,
    )

    with pytest.raises(ExecutionCancelled):
        agent.run_with_steps(_scenario(), "structured", seed=1)

    assert backend.requests == []


def test_deadline_before_first_step_is_not_reported_as_completion(tmp_path: Path) -> None:
    import time

    sql_tool = _sql_tool(tmp_path)
    agent = InvestigationAgent(
        FixtureBackend(),
        sql_tool,
        deadline_mono=time.monotonic() - 1.0,
    )

    with pytest.raises(TimeoutError):
        agent.run_with_steps(_scenario(), "structured", seed=1)
