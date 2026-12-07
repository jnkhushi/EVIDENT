from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from evident.api.jobs import RunManager
from evident.api.main import create_app
from evident.config import Settings
from evident.inference.backends import FixtureBackend
from evident.observability.traces import TraceStore, TraceWriteResult

ROOT = Path(__file__).resolve().parents[2]
TERMINAL = {"completed", "failed", "cancelled", "timed_out"}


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


def _finish(
    client: TestClient,
    run_id: str,
    timeout: float = 10.0,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        payload = client.get(f"/runs/{run_id}", headers=headers).json()
        if payload["status"] in TERMINAL:
            return payload
        time.sleep(0.02)
    raise AssertionError("run did not finish")


def test_run_trace_is_persisted_and_retrievable(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        run_id = client.post("/runs", json={"scenario_id": "sec-credential-task"}).json()["run_id"]
        payload = _finish(client, run_id)
        assert payload["status"] == "completed"
        execution = payload["result"]["execution"]
        assert execution["trace_persisted"] is True
        assert execution["duration_ms"] >= 0
        assert execution["metrics"]["tool_calls"] >= 1
        response = client.get(f"/runs/{run_id}/trace")
        assert response.status_code == 200
        trace = response.json()["trace"]
        assert trace["execution_id"] == run_id
        assert trace["owner"] == "local"
        kinds = [event["kind"] for event in trace["lifecycle"]]
        assert kinds[0] == "ACCEPTED"
        assert "STARTED" in kinds
        assert kinds[-1] == "COMPLETED"


def test_run_trace_requires_ownership(tmp_path: Path) -> None:
    app = create_app(
        _settings(tmp_path, api_keys=["owner-key-123", "other-key-456"]),
        backend=FixtureBackend(),
    )
    with TestClient(app) as client:
        created = client.post(
            "/runs",
            json={"scenario_id": "sec-credential-task"},
            headers={"X-API-Key": "owner-key-123"},
        )
        run_id = created.json()["run_id"]
        _finish(client, run_id, headers={"X-API-Key": "owner-key-123"})
        assert (
            client.get(f"/runs/{run_id}/trace", headers={"X-API-Key": "owner-key-123"}).status_code
            == 200
        )
        assert (
            client.get(f"/runs/{run_id}/trace", headers={"X-API-Key": "other-key-456"}).status_code
            == 404
        )


def test_trace_storage_failure_does_not_fail_run(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        TraceStore,
        "write_result",
        lambda self, record: TraceWriteResult(False, False, "storage_error"),
    )
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        run_id = client.post("/runs", json={"scenario_id": "sec-credential-task"}).json()["run_id"]
        payload = _finish(client, run_id)
        assert payload["status"] == "completed"
        execution = payload["result"]["execution"]
        assert execution["trace_persisted"] is False
        assert execution["trace_error"] == "storage_error"
        assert client.get(f"/runs/{run_id}/trace").status_code == 404


def test_cleanup_failure_keeps_persisted_status(tmp_path: Path, monkeypatch) -> None:
    def cleanup_fail(_self: TraceStore) -> bool:
        raise OSError("cleanup")

    monkeypatch.setattr(TraceStore, "_cleanup_locked", cleanup_fail)
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        run_id = client.post("/runs", json={"scenario_id": "sec-credential-task"}).json()["run_id"]
        payload = _finish(client, run_id)
        execution = payload["result"]["execution"]
        assert execution["trace_persisted"] is True
        assert execution["trace_error"] == "cleanup_error"
        assert client.get(f"/runs/{run_id}/trace").status_code == 200


def test_trace_survives_run_manager_ttl(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        run_id = client.post("/runs", json={"scenario_id": "sec-credential-task"}).json()["run_id"]
        _finish(client, run_id)
        app.state.run_manager.ttl_seconds = 0
        time.sleep(0.02)
        assert client.get(f"/runs/{run_id}").status_code == 404
        response = client.get(f"/runs/{run_id}/trace")
        assert response.status_code == 200
        assert response.json()["trace"]["execution_id"] == run_id


def test_sync_execution_owner_is_propagated(tmp_path: Path) -> None:
    app = create_app(
        _settings(tmp_path, api_keys=["owner-key-123", "other-key-456"]),
        backend=FixtureBackend(),
    )
    with TestClient(app) as client:
        response = client.post(
            "/investigate",
            json={"scenario_id": "sec-credential-task"},
            headers={"X-API-Key": "owner-key-123"},
        )
        assert response.status_code == 200
        execution = response.json()["execution"]
        execution_id = execution["execution_id"]
        assert execution["request_id"] == response.headers["X-Request-ID"]
        owner_trace = client.get(
            f"/runs/{execution_id}/trace", headers={"X-API-Key": "owner-key-123"}
        )
        assert owner_trace.status_code == 200
        assert owner_trace.json()["trace"]["owner"] != "local"
        assert (
            client.get(
                f"/runs/{execution_id}/trace", headers={"X-API-Key": "other-key-456"}
            ).status_code
            == 404
        )
        assert client.get(f"/runs/{execution_id}/trace").status_code == 401
        assert (
            client.get(
                "/runs/does-not-exist/trace", headers={"X-API-Key": "owner-key-123"}
            ).status_code
            == 404
        )


def test_trace_response_size_is_bounded(tmp_path: Path) -> None:
    app = create_app(
        _settings(tmp_path, trace_response_max_bytes=1024),
        backend=FixtureBackend(),
    )
    with TestClient(app) as client:
        run_id = client.post("/runs", json={"scenario_id": "sec-credential-task"}).json()["run_id"]
        _finish(client, run_id)
        assert client.get(f"/runs/{run_id}/trace").status_code == 404


def test_cancel_before_worker_records_one_terminal_trace(tmp_path: Path) -> None:
    store = TraceStore(tmp_path / "traces")

    async def scenario() -> None:
        manager = RunManager(max_concurrent=1, queue_limit=4, trace_store=store)
        manager.start()
        release = asyncio.Event()

        async def block() -> dict[str, str]:
            await release.wait()
            return {"ok": "1"}

        first = manager.create(owner="local", scenario_id="s", arm="structured", seed=1)
        await manager.submit(first, block)
        await asyncio.sleep(0.05)
        second = manager.create(owner="local", scenario_id="s", arm="structured", seed=2)
        await manager.submit(second, block)
        assert manager.cancel(second, "local") == "cancelled"
        assert manager.cancel(second, "local") == "cancelled"
        release.set()
        await manager.shutdown()

    asyncio.run(scenario())
    files = list((tmp_path / "traces").glob("*.json"))
    assert len(files) == 1
    trace = json.loads(files[0].read_text())
    kinds = [event["kind"] for event in trace["lifecycle"]]
    assert kinds == ["ACCEPTED", "CANCELLED"]
    assert trace["state"] == "CANCELLED"


def test_queued_shutdown_cancellation_records_trace(tmp_path: Path) -> None:
    store = TraceStore(tmp_path / "traces")

    async def scenario() -> None:
        manager = RunManager(max_concurrent=1, queue_limit=4, trace_store=store)
        manager.start()
        release = asyncio.Event()

        async def block() -> dict[str, str]:
            await release.wait()
            return {"ok": "1"}

        first = manager.create(owner="local", scenario_id="s", arm="structured", seed=1)
        await manager.submit(first, block)
        await asyncio.sleep(0.05)
        second = manager.create(owner="local", scenario_id="s", arm="structured", seed=2)
        await manager.submit(second, block)
        await manager.shutdown()
        assert manager.get(second, "local")["status"] == "cancelled"

    asyncio.run(scenario())
    files = list((tmp_path / "traces").glob("*.json"))
    assert len(files) == 1
    trace = json.loads(files[0].read_text())
    assert [event["kind"] for event in trace["lifecycle"]] == ["ACCEPTED", "CANCELLED"]


def test_cancel_trace_failure_does_not_break_cancellation(tmp_path: Path) -> None:
    root = tmp_path / "not-a-dir"
    root.write_text("x", encoding="utf-8")
    store = TraceStore(root)

    async def scenario() -> None:
        manager = RunManager(trace_store=store)
        manager.start()
        run_id = manager.create(owner="local", scenario_id="s", arm="structured", seed=1)
        assert manager.cancel(run_id, "local") == "cancelled"
        await manager.shutdown()

    asyncio.run(scenario())
