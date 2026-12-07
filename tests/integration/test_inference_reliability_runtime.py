from __future__ import annotations

import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from evident.config import Settings
from evident.domain import GenerationUsage, Scenario
from evident.evaluation.dataset import load_dataset
from evident.exceptions import GenerationError, TransientGenerationError
from evident.inference.backends import FixtureBackend
from evident.inference.base import (
    ChatMessage,
    GenerationRequest,
    GenerationResult,
    InferenceBackend,
)
from evident.runtime import (
    ExecutionService,
    LifecycleState,
    RuntimeEngine,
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


class _Backend(InferenceBackend):
    name = "fake"

    def __init__(self, behavior) -> None:
        self.behavior = behavior
        self.calls = 0
        self.close_calls = 0

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self.calls += 1
        return self.behavior(request)

    def close(self) -> None:
        self.close_calls += 1

    def describe(self) -> dict[str, object]:
        return {"backend": self.name, "model": "fake"}


def _result() -> GenerationResult:
    return GenerationResult(
        text='{"answer":"yes"}',
        usage=GenerationUsage(
            prompt_tokens=1,
            completion_tokens=1,
            latency_seconds=0.0,
            model="fake",
            backend="fake",
        ),
    )


def _scenario() -> Scenario:
    return load_dataset(ROOT / "data" / "synthetic").scenarios[0]


def _engine(tmp_path: Path, backend: InferenceBackend, **kwargs) -> RuntimeEngine:
    dataset = load_dataset(ROOT / "data" / "synthetic")
    repository = EvidenceRepository(tmp_path / "reliability-engine.duckdb")
    repository.upsert(dataset.records)
    sql_tool = ScenarioSQLTool(repository)
    registry = ToolRegistry()
    handler = kwargs.pop("handler", None) or (
        lambda p: sql_tool.run(p.sql, scenario_id=p.scenario_id)
    )
    registry.register(
        ToolSpec(
            name="scenario_sql",
            description="read-only sql",
            input_model=SQLInput,
            handler=handler,
            retryable=False,
        )
    )
    executor = ToolExecutor(registry)
    return RuntimeEngine(backend, sql_tool, executor, **kwargs)


def test_engine_timeout_does_not_report_completion(tmp_path: Path) -> None:
    backend = _Backend(lambda _request: (time.sleep(0.2), _result())[1])
    engine = _engine(
        tmp_path,
        backend,
        deadline_seconds=0.05,
        handler=lambda _p: SimpleNamespace(evidence_ids=[], row_count=0, latency_ms=0.0),
    )

    outcome = engine.run(_scenario(), "structured", seed=1)

    assert outcome.state is LifecycleState.TIMED_OUT
    assert outcome.error == "timeout"
    assert outcome.metrics["inference_timeouts"] == 1
    assert outcome.metrics["inference_successes"] == 0


def test_engine_cancellation_during_generation_is_cancelled(tmp_path: Path) -> None:
    cancel = threading.Event()

    def behavior(_request: GenerationRequest) -> GenerationResult:
        cancel.set()
        return _result()

    engine = _engine(tmp_path, _Backend(behavior), deadline_seconds=5.0)

    outcome = engine.run(_scenario(), "structured", seed=1, cancel_event=cancel)

    assert outcome.state is LifecycleState.CANCELLED
    assert outcome.error == "cancelled"
    assert outcome.metrics["inference_cancelled"] == 1


def test_engine_retry_metrics_count_logical_calls_once(tmp_path: Path) -> None:
    calls = {"n": 0}

    def behavior(request: GenerationRequest) -> GenerationResult:
        calls["n"] += 1
        if calls["n"] == 1:
            raise TransientGenerationError("temporary")
        return FixtureBackend().generate(request)

    engine = _engine(
        tmp_path,
        _Backend(behavior),
        deadline_seconds=5.0,
        inference_retry_backoff_seconds=0.0,
        inference_retry_max_backoff_seconds=0.0,
    )

    outcome = engine.run(_scenario(), "structured", seed=1)

    assert outcome.state is LifecycleState.COMPLETED
    assert outcome.metrics["inference_calls"] == 1
    assert outcome.metrics["inference_attempts"] == 2
    assert outcome.metrics["inference_retries"] == 1
    assert outcome.metrics["tool_calls"] == 1
    assert any(
        event.tool == "inference" and event.retry_decision == "retry" for event in outcome.events
    )


def _service(tmp_path: Path, backend: InferenceBackend, **overrides) -> ExecutionService:
    dataset = load_dataset(ROOT / "data" / "synthetic")
    repository = EvidenceRepository(tmp_path / "reliability-service.duckdb")
    repository.upsert(dataset.records)
    sql_tool = ScenarioSQLTool(repository)
    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="scenario_sql",
            description="read-only sql",
            input_model=SQLInput,
            handler=lambda p: sql_tool.run(p.sql, scenario_id=p.scenario_id),
            retryable=False,
        )
    )
    executor = ToolExecutor(registry)
    base = {
        "_env_file": None,
        "db_path": tmp_path / "service.duckdb",
        "dataset_dir": ROOT / "data" / "synthetic",
        "trace_enabled": False,
        "tool_timeout_seconds": 1.0,
        "execution_deadline_seconds": 5.0,
        "job_timeout_seconds": 30.0,
        "tool_shutdown_timeout_seconds": 0.05,
    }
    base.update(overrides)
    settings = Settings(**base)  # type: ignore[arg-type]
    return ExecutionService(backend, sql_tool, settings, executor=executor)


def test_service_shutdown_drains_active_inference_and_rejects_new(tmp_path: Path) -> None:
    release = threading.Event()
    entered = threading.Event()

    def behavior(_request: GenerationRequest) -> GenerationResult:
        entered.set()
        release.wait(2.0)
        return _result()

    backend = _Backend(behavior)
    service = _service(tmp_path, backend)
    errors: list[BaseException] = []

    def run() -> None:
        try:
            service.run_investigation(_scenario(), "structured", seed=1)
        except BaseException as exc:  # noqa: BLE001 - test collects thread errors
            errors.append(exc)

    thread = threading.Thread(target=run)
    thread.start()
    assert entered.wait(1.0)
    assert service.engine.inference.active == 1

    remaining = service.shutdown(timeout=0.05)

    assert remaining >= 1
    assert backend.close_calls == 0
    assert service.engine.inference.active == 1
    with pytest.raises(GenerationError, match="shut down"):
        service.engine.inference.generate(
            GenerationRequest(messages=[ChatMessage(role="user", content="blocked")], max_tokens=64)
        )

    release.set()
    deadline = time.time() + 2.0
    while service.engine.inference.active and time.time() < deadline:
        time.sleep(0.01)
    thread.join(2.0)

    assert service.engine.inference.active == 0
    assert service.shutdown(timeout=1.0) == 0
    service.engine.inference.close()
    assert backend.close_calls == 1
    assert not errors
