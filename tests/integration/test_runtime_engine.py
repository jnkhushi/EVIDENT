from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from evident.domain import Scenario
from evident.evaluation.dataset import load_dataset
from evident.exceptions import ExecutionCancelled, GenerationError, QueryPolicyError
from evident.inference.backends import FixtureBackend
from evident.observability.traces import TraceStore
from evident.runtime import (
    ExecutionState,
    InvalidTransitionError,
    LifecycleState,
    RuntimeEngine,
    ToolErrorCategory,
    ToolExecutor,
    ToolRegistry,
    ToolSpec,
)
from evident.storage.repository import EvidenceRepository
from evident.storage.sql_tool import ScenarioSQLTool

ROOT = Path(__file__).resolve().parents[2]


class SQLInput(BaseModel):
    sql: str
    scenario_id: str


def _qr():
    from types import SimpleNamespace

    return SimpleNamespace(evidence_ids=[])


def _scenario() -> Scenario:
    return load_dataset(ROOT / "data" / "synthetic").scenarios[0]


def _query_scenario() -> Scenario:
    dataset = load_dataset(ROOT / "data" / "synthetic")
    return next(s for s in dataset.scenarios if s.scenario_id == "sec-credential-task")


def _engine(
    tmp_path: Path, handler, backend=None, trace_store=None, **executor_kwargs
) -> RuntimeEngine:
    dataset = load_dataset(ROOT / "data" / "synthetic")
    repository = EvidenceRepository(tmp_path / "engine.duckdb")
    repository.upsert(dataset.records)
    sql_tool = ScenarioSQLTool(repository)
    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="scenario_sql",
            description="read-only sql",
            input_model=SQLInput,
            handler=handler,
            retryable=False,
        )
    )
    executor = ToolExecutor(registry, **executor_kwargs)
    return RuntimeEngine(backend or FixtureBackend(), sql_tool, executor, trace_store=trace_store)


def test_lifecycle_valid_transitions() -> None:
    state = ExecutionState("x")
    state.transition(LifecycleState.RUNNING)
    state.transition(LifecycleState.WAITING_FOR_TOOL)
    state.transition(LifecycleState.RUNNING)
    state.transition(LifecycleState.COMPLETED)
    assert state.state == LifecycleState.COMPLETED


def test_lifecycle_invalid_transition() -> None:
    state = ExecutionState("x")
    with pytest.raises(InvalidTransitionError):
        state.transition(LifecycleState.COMPLETED)


def test_lifecycle_terminal_is_final() -> None:
    state = ExecutionState("x")
    state.transition(LifecycleState.RUNNING)
    state.transition(LifecycleState.FAILED)
    with pytest.raises(InvalidTransitionError):
        state.transition(LifecycleState.RUNNING)


def test_engine_success_records_trace(tmp_path: Path) -> None:
    dataset = load_dataset(ROOT / "data" / "synthetic")
    repository = EvidenceRepository(tmp_path / "engine.duckdb")
    repository.upsert(dataset.records)
    sql_tool = ScenarioSQLTool(repository)
    engine = _engine(tmp_path, lambda p: sql_tool.run(p.sql, scenario_id=p.scenario_id))
    outcome = engine.run(_scenario(), "structured", seed=1)
    assert outcome.state == LifecycleState.COMPLETED
    assert outcome.result is not None
    assert any(e.tool == "scenario_sql" and e.outcome.value == "SUCCESS" for e in outcome.events)


def test_engine_tool_failure_is_failed(tmp_path: Path) -> None:
    def boom(_p: SQLInput):
        raise QueryPolicyError("denied")

    engine = _engine(tmp_path, boom)
    outcome = engine.run(_scenario(), "structured", seed=1)
    assert outcome.state == LifecycleState.FAILED
    assert outcome.result is None
    assert outcome.events[0].error_category == ToolErrorCategory.PERMANENT


def test_engine_cancellation(tmp_path: Path) -> None:
    engine = _engine(tmp_path, lambda p: {"evidence_ids": []})
    cancel = threading.Event()
    cancel.set()
    outcome = engine.run(_scenario(), "structured", seed=1, cancel_event=cancel)
    assert outcome.state == LifecycleState.CANCELLED


def test_engine_deadline(tmp_path: Path) -> None:
    def slow(_p: SQLInput):
        time.sleep(1.0)
        return {"evidence_ids": []}

    engine = _engine(tmp_path, slow, default_timeout=5.0)
    engine.deadline_seconds = 0.05
    outcome = engine.run(_scenario(), "structured", seed=1)
    assert outcome.state in {LifecycleState.TIMED_OUT, LifecycleState.FAILED}


class _FailingBackend:
    def generate(self, request):  # type: ignore[no-untyped-def]
        raise GenerationError("boom")

    def close(self) -> None:
        return None


def test_engine_timeout_is_reachable(tmp_path: Path) -> None:
    def slow(_p: SQLInput):
        time.sleep(0.3)
        return {"evidence_ids": []}

    engine = _engine(tmp_path, slow, default_timeout=0.05, interrupt_grace=0.0)
    outcome = engine.run(_scenario(), "structured", seed=1)
    assert outcome.state == LifecycleState.TIMED_OUT
    assert outcome.error == "timeout"


def test_engine_cancels_mid_run(tmp_path: Path) -> None:
    cancel = threading.Event()

    def handler(_p: SQLInput):
        cancel.set()
        raise QueryPolicyError("stop")

    engine = _engine(tmp_path, handler)
    outcome = engine.run(_scenario(), "structured", seed=1, cancel_event=cancel)
    assert outcome.state == LifecycleState.CANCELLED


def test_engine_preserves_partial_evidence_on_failure(tmp_path: Path) -> None:
    dataset = load_dataset(ROOT / "data" / "synthetic")
    repository = EvidenceRepository(tmp_path / "partial.duckdb")
    repository.upsert(dataset.records)
    sql_tool = ScenarioSQLTool(repository)
    engine = _engine(tmp_path, lambda p: sql_tool.run(p.sql, scenario_id=p.scenario_id))
    engine.backend = _FailingBackend()  # type: ignore[assignment]
    outcome = engine.run(_scenario(), "structured", seed=1)
    assert outcome.state == LifecycleState.FAILED
    assert outcome.result is None
    assert outcome.partial_evidence_ids


def test_engine_query_loop_uses_same_path(tmp_path: Path) -> None:
    engine = _engine(tmp_path, lambda p: {"evidence_ids": []})
    outcome = engine.run_query_loop(_scenario(), seed=1)
    assert outcome.agent == "query_loop"
    assert outcome.state in {LifecycleState.COMPLETED, LifecycleState.FAILED}


def test_query_loop_cancel_before_first_query(tmp_path: Path) -> None:
    calls = {"n": 0}

    def handler(_p: SQLInput):
        calls["n"] += 1
        return {"evidence_ids": []}

    engine = _engine(tmp_path, handler)
    cancel = threading.Event()
    cancel.set()
    outcome = engine.run_query_loop(_query_scenario(), seed=1, cancel_event=cancel)
    assert outcome.state == LifecycleState.CANCELLED
    assert calls["n"] == 0


def test_query_loop_cancel_during_tool_stops_loop(tmp_path: Path) -> None:
    calls = {"n": 0}
    cancel = threading.Event()

    def handler(_p: SQLInput):
        calls["n"] += 1
        cancel.set()
        return {"evidence_ids": []}

    engine = _engine(
        tmp_path,
        handler,
        backend=FixtureBackend(
            response=(
                '{"action": "query", "sql": '
                '"SELECT evidence_id FROM evidence ORDER BY evidence_id"}'
            )
        ),
    )
    outcome = engine.run_query_loop(_query_scenario(), seed=1, cancel_event=cancel)
    assert outcome.state == LifecycleState.CANCELLED
    assert calls["n"] == 1


def test_query_loop_cancel_during_final_generation(tmp_path: Path) -> None:
    from types import SimpleNamespace

    from evident.agents.query_loop import QueryLoopAgent, ToolAction
    from evident.inference.backends import FixtureBackend

    dataset = load_dataset(ROOT / "data" / "synthetic")
    repository = EvidenceRepository(tmp_path / "final.duckdb")
    repository.upsert(dataset.records)
    sql_tool = ScenarioSQLTool(repository)
    cancel = threading.Event()
    agent = QueryLoopAgent(
        FixtureBackend(), sql_tool, tool_runner=lambda sql, scenario_id: _qr(), cancel_event=cancel
    )
    usage = SimpleNamespace(latency_seconds=0.0, prompt_tokens=0, completion_tokens=0)
    value = ToolAction(action="final")

    def fake_generate(*_a: object, **_k: object):
        cancel.set()
        return SimpleNamespace(
            value=value,
            result=SimpleNamespace(text="{}", usage=usage),
            errors=[],
            schema_valid=True,
        )

    agent.generator.generate = fake_generate  # type: ignore[assignment]
    with pytest.raises(ExecutionCancelled):
        agent.run(_query_scenario(), seed=1)


def test_agent_construction_failure_is_failed_and_traced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = TraceStore(tmp_path / "traces")
    engine = _engine(tmp_path, lambda p: {"evidence_ids": []}, trace_store=store)

    def boom(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("secret-construction-detail")

    monkeypatch.setattr("evident.runtime.engine.InvestigationAgent", boom)
    outcome = engine.run(_scenario(), "structured", seed=1)
    assert outcome.state == LifecycleState.FAILED
    assert outcome.error == "internal"
    assert outcome.trace_persisted is True
    trace = store.read(outcome.execution_id, "local")
    assert trace is not None
    kinds = [event["kind"] for event in trace["lifecycle"]]
    assert kinds == ["ACCEPTED", "STARTED", "FAILED"]
    assert "secret-construction-detail" not in json.dumps(trace)


def test_cancelled_trace_has_one_terminal_event(tmp_path: Path) -> None:
    store = TraceStore(tmp_path / "traces")
    engine = _engine(tmp_path, lambda p: {"evidence_ids": []}, trace_store=store)
    cancel = threading.Event()
    cancel.set()
    outcome = engine.run(_scenario(), "structured", seed=1, cancel_event=cancel)
    assert outcome.state == LifecycleState.CANCELLED
    trace = store.read(outcome.execution_id, "local")
    assert trace is not None
    kinds = [event["kind"] for event in trace["lifecycle"]]
    assert kinds == ["ACCEPTED", "CANCELLED"]
    assert sum(kind in {"COMPLETED", "FAILED", "CANCELLED", "TIMED_OUT"} for kind in kinds) == 1


def test_trace_record_keeps_stable_shape_and_execution_id(tmp_path: Path) -> None:
    store = TraceStore(tmp_path / "traces")
    engine = _engine(
        tmp_path,
        lambda p: SimpleNamespace(evidence_ids=[], row_count=0, latency_ms=0.0),
        trace_store=store,
    )
    execution_id = "c" * 32

    outcome = engine.run(_scenario(), "structured", seed=1, execution_id=execution_id)

    assert outcome.state == LifecycleState.COMPLETED
    record = store.read(execution_id, "local")
    assert record is not None
    assert record["execution_id"] == execution_id
    assert set(record) == {
        "execution_id",
        "request_id",
        "owner",
        "scenario_id",
        "arm",
        "seed",
        "agent",
        "state",
        "started_at",
        "finished_at",
        "duration_ms",
        "error",
        "lifecycle",
        "events",
        "metrics",
        "partial_evidence_ids",
        "verified_evidence_ids",
        "dropped_events",
    }
    assert "steps" not in record
