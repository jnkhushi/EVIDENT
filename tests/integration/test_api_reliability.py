from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from evident.api.main import create_app
from evident.config import Settings
from evident.domain import GenerationUsage
from evident.exceptions import GenerationError
from evident.inference.backends import FixtureBackend
from evident.inference.base import GenerationRequest, GenerationResult, InferenceBackend
from evident.runtime import SQLToolInput, ToolExecutor, ToolRegistry, ToolSpec
from evident.storage.sql_tool import QueryResult

ROOT = Path(__file__).resolve().parents[2]


def _qr(evidence_ids: list[str] | None = None) -> QueryResult:
    return QueryResult(
        columns=["evidence_id"],
        rows=[],
        row_count=0,
        truncated=False,
        latency_ms=0.0,
        evidence_ids=evidence_ids or [],
    )


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "db_path": tmp_path / "api.duckdb",
        "dataset_dir": ROOT / "data" / "synthetic",
        "backend": "fixture",
        "api_host": "127.0.0.1",
        "trace_store_dir": tmp_path / "traces",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _executor(handler: Any, **kwargs: Any) -> ToolExecutor:
    registry = ToolRegistry()
    registry.register(
        ToolSpec(
            name="scenario_sql",
            description="test sql",
            input_model=SQLToolInput,
            handler=handler,
            retryable=kwargs.pop("retryable", False),
            timeout_seconds=kwargs.pop("timeout_seconds", None),
            output_model=QueryResult,
        )
    )
    return ToolExecutor(registry, **kwargs)


def _poll(client: TestClient, run_id: str, timeout: float = 10.0) -> dict[str, Any]:
    deadline = time.time() + timeout
    payload: dict[str, Any] = {}
    while time.time() < deadline:
        payload = client.get(f"/runs/{run_id}").json()
        if payload["status"] in {"completed", "failed", "cancelled"}:
            break
        time.sleep(0.02)
    return payload


def test_run_reports_redacted_execution_events(tmp_path: Path) -> None:
    app = create_app(
        _settings(tmp_path), backend=FixtureBackend(), executor=_executor(lambda p: _qr())
    )
    with TestClient(app) as client:
        run_id = client.post("/runs", json={"scenario_id": "sec-credential-task"}).json()["run_id"]
        payload = _poll(client, run_id)
        assert payload["status"] == "completed", payload
        execution = payload["result"]["execution"]
        assert execution["state"] == "completed"
        assert execution["events"]
        assert "select" not in json.dumps(execution["events"]).lower()
        assert "delete" not in json.dumps(execution["events"]).lower()


def test_run_timeout_is_typed(tmp_path: Path) -> None:
    def slow(_p: SQLToolInput) -> QueryResult:
        time.sleep(0.3)
        return _qr()

    app = create_app(
        _settings(
            tmp_path,
            tool_timeout_seconds=0.05,
            execution_deadline_seconds=5.0,
            job_timeout_seconds=30,
        ),
        backend=FixtureBackend(),
        executor=_executor(slow, default_timeout=0.05, interrupt_grace=0.0),
    )
    with TestClient(app) as client:
        run_id = client.post("/runs", json={"scenario_id": "sec-credential-task"}).json()["run_id"]
        payload = _poll(client, run_id)
        assert payload["status"] == "failed", payload
        assert payload["error"] == "timeout"
        assert payload["result"]["execution"]["state"] == "timed_out"


def test_run_cancellation_propagates(tmp_path: Path) -> None:
    release = threading.Event()

    def block(_p: SQLToolInput) -> QueryResult:
        release.wait(timeout=5)
        return _qr()

    app = create_app(_settings(tmp_path), backend=FixtureBackend(), executor=_executor(block))
    with TestClient(app) as client:
        run_id = client.post("/runs", json={"scenario_id": "sec-credential-task"}).json()["run_id"]
        deadline = time.time() + 5
        while time.time() < deadline:
            if client.get(f"/runs/{run_id}").json()["status"] == "running":
                break
            time.sleep(0.02)
        cancelled = client.delete(f"/runs/{run_id}")
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] in {"cancelling", "cancelled"}
        release.set()
        payload = _poll(client, run_id)
        assert payload["status"] == "cancelled", payload
        assert payload["result"]["execution"]["state"] == "cancelled"


def test_capacity_rejection_leaves_no_orphan(tmp_path: Path) -> None:
    release = threading.Event()

    def block(_p: SQLToolInput) -> QueryResult:
        release.wait(timeout=5)
        return _qr()

    app = create_app(
        _settings(tmp_path, job_max_concurrent=1, job_queue_limit=0),
        backend=FixtureBackend(),
        executor=_executor(block, max_concurrent=1, queue_limit=0),
    )
    with TestClient(app) as client:
        first = client.post("/runs", json={"scenario_id": "sec-credential-task"})
        assert first.status_code == 202
        second = client.post("/runs", json={"scenario_id": "sec-credential-task"})
        assert second.status_code == 503
        release.set()
        payload = _poll(client, first.json()["run_id"])
        assert payload["status"] == "completed"


def test_retry_then_success(tmp_path: Path) -> None:
    calls = {"n": 0}

    def flaky(_p: SQLToolInput) -> QueryResult:
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("boom")
        return _qr()

    app = create_app(
        _settings(tmp_path),
        backend=FixtureBackend(),
        executor=_executor(flaky, retryable=True, max_attempts=3, backoff=0.0, max_backoff=0.0),
    )
    with TestClient(app) as client:
        run_id = client.post("/runs", json={"scenario_id": "sec-credential-task"}).json()["run_id"]
        payload = _poll(client, run_id)
        assert payload["status"] == "completed", payload
        events = payload["result"]["execution"]["events"]
        decisions = [event["retry_decision"] for event in events if event["tool"] != "inference"]
        assert decisions == ["retry", "retry", "no_retry"]
        assert any(event["tool"] == "inference" for event in events)


def test_shutdown_with_active_handler_does_not_raise(tmp_path: Path) -> None:
    release = threading.Event()

    def block(_p: SQLToolInput) -> QueryResult:
        release.wait(timeout=0.5)
        return _qr()

    app = create_app(_settings(tmp_path), backend=FixtureBackend(), executor=_executor(block))
    with TestClient(app) as client:
        client.post("/runs", json={"scenario_id": "sec-credential-task"})
        time.sleep(0.1)
    release.set()


def test_partial_results_on_generation_failure(tmp_path: Path) -> None:
    class FailingBackend:
        def generate(self, request: Any) -> Any:
            raise GenerationError("boom")

        def close(self) -> None:
            return None

    app = create_app(
        _settings(tmp_path),
        backend=FailingBackend(),
        executor=_executor(lambda p: _qr(["e1"])),
    )
    with TestClient(app) as client:
        run_id = client.post("/runs", json={"scenario_id": "sec-credential-task"}).json()["run_id"]
        payload = _poll(client, run_id)
        assert payload["status"] == "failed", payload
        execution = payload["result"]["execution"]
        assert execution["state"] == "failed"
        assert execution["partial_evidence_ids"] == ["e1"]
        assert execution["verified_evidence_ids"] == []


def test_cancel_requires_ownership(tmp_path: Path) -> None:
    app = create_app(
        _settings(tmp_path, api_keys=["owner-key-123", "other-key-456"]),
        backend=FixtureBackend(),
        executor=_executor(lambda p: _qr()),
    )
    with TestClient(app) as client:
        run_id = client.post(
            "/runs",
            json={"scenario_id": "sec-credential-task"},
            headers={"X-API-Key": "owner-key-123"},
        ).json()["run_id"]
        denied = client.delete(f"/runs/{run_id}", headers={"X-API-Key": "other-key-456"})
        assert denied.status_code == 404
        allowed = client.delete(f"/runs/{run_id}", headers={"X-API-Key": "owner-key-123"})
        assert allowed.status_code == 200


def test_query_still_returns_policy_error(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        denied = client.post(
            "/query",
            json={"scenario_id": "sec-credential-task", "sql": "DELETE FROM evidence"},
        )
        assert denied.status_code == 400


def test_shutdown_does_not_close_storage_with_abandoned_handler(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from evident.storage.repository import EvidenceRepository

    closed = {"value": False}
    monkeypatch.setattr(EvidenceRepository, "close", lambda self: closed.__setitem__("value", True))
    release = threading.Event()

    def hang(_p: SQLToolInput) -> QueryResult:
        release.wait(timeout=5)
        return _qr()

    app = create_app(
        _settings(
            tmp_path,
            tool_timeout_seconds=0.05,
            execution_deadline_seconds=5.0,
            job_timeout_seconds=30,
        ),
        backend=FixtureBackend(),
        executor=_executor(hang, default_timeout=0.05, interrupt_grace=0.0, shutdown_timeout=0.05),
    )
    with TestClient(app) as client:
        client.post("/runs", json={"scenario_id": "sec-credential-task"})
        deadline = time.time() + 2.0
        while app.state.execution.executor.abandoned < 1 and time.time() < deadline:
            time.sleep(0.01)
        assert app.state.execution.executor.abandoned == 1
    release.set()
    assert closed["value"] is False


class _BlockingBackend(InferenceBackend):
    name = "blocking"
    model = "blocking"

    def __init__(self) -> None:
        self.active = 0
        self.close_calls = 0
        self.close_active: int | None = None
        self.entered = threading.Event()
        self.release = threading.Event()
        self._lock = threading.Lock()

    def generate(self, request: GenerationRequest) -> GenerationResult:
        with self._lock:
            self.active += 1
        self.entered.set()
        try:
            self.release.wait(2.0)
            return GenerationResult(
                text='{"answer":"yes"}',
                usage=GenerationUsage(
                    prompt_tokens=1,
                    completion_tokens=1,
                    latency_seconds=0.0,
                    model=self.model,
                    backend=self.name,
                ),
            )
        finally:
            with self._lock:
                self.active -= 1

    def close(self) -> None:
        with self._lock:
            self.close_calls += 1
            self.close_active = self.active

    def describe(self) -> dict[str, object]:
        return {"backend": self.name, "model": self.model}


def test_shutdown_does_not_close_backend_with_active_inference(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = _BlockingBackend()
    monkeypatch.setattr("evident.api.main.create_backend", lambda _settings: backend)
    app = create_app(
        _settings(
            tmp_path,
            tool_timeout_seconds=1.0,
            execution_deadline_seconds=5.0,
            job_timeout_seconds=30.0,
            tool_shutdown_timeout_seconds=0.05,
        )
    )

    with TestClient(app) as client:
        client.post("/runs", json={"scenario_id": "sec-credential-task"})
        # The run reaches the backend only after a SQL worker process has started, which took
        # up to 3.3 s on a slow Windows machine; wait up to the worker start-up limit.
        assert backend.entered.wait(30.0)
        assert backend.active == 1

    assert backend.close_calls == 0
    assert backend.close_active is None
    assert backend.active == 1

    backend.release.set()
    deadline = time.time() + 2.0
    while backend.active and time.time() < deadline:
        time.sleep(0.01)
    assert backend.active == 0
