from __future__ import annotations

import asyncio
import time
from pathlib import Path

from fastapi.testclient import TestClient

from evident.api.jobs import RunManager
from evident.api.main import create_app
from evident.config import Settings
from evident.exceptions import CapacityError
from evident.inference.backends import FixtureBackend

ROOT = Path(__file__).resolve().parents[2]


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


def test_run_job_lifecycle(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        created = client.post(
            "/runs", json={"scenario_id": "sec-credential-task", "arm": "structured"}
        )
        assert created.status_code == 202
        run_id = created.json()["run_id"]
        deadline = time.time() + 10
        payload: dict[str, object] = {}
        while time.time() < deadline:
            payload = client.get(f"/runs/{run_id}").json()
            if payload["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.05)
        assert payload["status"] == "completed", payload
        assert payload["result"]["trace"]["arm"] == "structured"


def test_unknown_run_returns_404(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        assert client.get("/runs/does-not-exist").status_code == 404


def test_run_unknown_scenario_returns_404(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        assert client.post("/runs", json={"scenario_id": "missing"}).status_code == 404


def test_job_ownership_isolation(tmp_path: Path) -> None:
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
        deadline = time.time() + 10
        while time.time() < deadline:
            if client.get(f"/runs/{run_id}", headers={"X-API-Key": "owner-key-123"}).json()[
                "status"
            ] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.05)
        assert (
            client.get(f"/runs/{run_id}", headers={"X-API-Key": "owner-key-123"}).status_code == 200
        )
        assert (
            client.get(f"/runs/{run_id}", headers={"X-API-Key": "other-key-456"}).status_code == 404
        )
        assert client.get(f"/runs/{run_id}").status_code == 401


def test_anonymous_local_job_access(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        run_id = client.post("/runs", json={"scenario_id": "sec-credential-task"}).json()["run_id"]
        assert client.get(f"/runs/{run_id}").status_code == 200


def test_capacity_rejection() -> None:
    async def scenario() -> None:
        manager = RunManager(max_concurrent=1, queue_limit=0, timeout_seconds=30)
        manager.start()
        release = asyncio.Event()

        async def block() -> dict[str, str]:
            await release.wait()
            return {"ok": "1"}

        first = manager.create(owner="local", scenario_id="s", arm="structured", seed=1)
        await manager.submit(first, block)
        await asyncio.sleep(0.05)
        second = manager.create(owner="local", scenario_id="s", arm="structured", seed=2)
        rejected = False
        try:
            await manager.submit(second, block)
        except CapacityError:
            rejected = True
        finally:
            release.set()
        await manager.shutdown()
        assert rejected

    asyncio.run(scenario())


def test_timeout_marks_failed() -> None:
    async def scenario() -> None:
        manager = RunManager(max_concurrent=1, queue_limit=4, timeout_seconds=1)
        manager.start()

        async def slow() -> dict[str, str]:
            await asyncio.sleep(5)
            return {"ok": "1"}

        run_id = manager.create(owner="local", scenario_id="s", arm="structured", seed=1)
        await manager.submit(run_id, slow)
        for _ in range(100):
            run = manager.get(run_id, "local")
            if run and run["status"] in {"failed", "completed"}:
                break
            await asyncio.sleep(0.05)
        assert run["status"] == "failed"
        assert run["error"] == "timeout"
        await manager.shutdown()

    asyncio.run(scenario())


def test_result_size_cap() -> None:
    async def scenario() -> None:
        manager = RunManager(max_concurrent=1, queue_limit=4, result_max_bytes=64)
        manager.start()

        async def big() -> dict[str, str]:
            return {"blob": "x" * 1000}

        run_id = manager.create(owner="local", scenario_id="s", arm="structured", seed=1)
        await manager.submit(run_id, big)
        for _ in range(100):
            run = manager.get(run_id, "local")
            if run and run["status"] in {"failed", "completed"}:
                break
            await asyncio.sleep(0.02)
        assert run["status"] == "failed"
        assert run["error"] == "result_too_large"
        await manager.shutdown()

    asyncio.run(scenario())


def test_ttl_expiry() -> None:
    async def scenario() -> None:
        manager = RunManager(max_concurrent=1, queue_limit=4, ttl_seconds=1)
        manager.start()

        async def quick() -> dict[str, str]:
            return {"ok": "1"}

        run_id = manager.create(owner="local", scenario_id="s", arm="structured", seed=1)
        await manager.submit(run_id, quick)
        for _ in range(100):
            if (manager.get(run_id, "local") or {}).get("status") == "completed":
                break
            await asyncio.sleep(0.02)
        await asyncio.sleep(1.1)
        assert manager.get(run_id, "local") is None
        await manager.shutdown()

    asyncio.run(scenario())


def test_shutdown_cancels_running() -> None:
    async def scenario() -> None:
        manager = RunManager(max_concurrent=1, queue_limit=4, timeout_seconds=30)
        manager.start()

        async def block() -> dict[str, str]:
            await asyncio.sleep(30)
            return {"ok": "1"}

        run_id = manager.create(owner="local", scenario_id="s", arm="structured", seed=1)
        await manager.submit(run_id, block)
        await asyncio.sleep(0.05)
        await manager.shutdown()
        run = manager.get(run_id, "local")
        assert run is not None
        assert run["status"] in {"cancelled", "failed"}

    asyncio.run(scenario())
