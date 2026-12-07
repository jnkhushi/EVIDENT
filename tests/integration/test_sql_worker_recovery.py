"""Phase 2 reliability: direct SQL requests after a worker kill, through the real API.

Before the fix, ``/v1/query`` gave the whole request a deadline equal to the tool timeout.
A request that had to start a worker spent most of that budget on start-up, and the new,
healthy worker was then killed mid-query (504). See ``test_pool_recovery.py``.
"""

from __future__ import annotations

import time
from pathlib import Path

import psutil
from fastapi.testclient import TestClient

from evident.api.main import create_app
from evident.config import Settings
from evident.inference.backends import FixtureBackend

ROOT = Path(__file__).resolve().parents[2]
LONG_SQL = (
    "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r WHERE n < 2000000000) "
    "SELECT count(*) AS c FROM r"
)


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "db_path": tmp_path / "api.duckdb",
        "dataset_dir": ROOT / "data" / "synthetic",
        "backend": "fixture",
        "trace_store_dir": tmp_path / "traces",
        "tool_isolation": "process",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _wait_until(predicate, within: float = 15.0) -> bool:  # noqa: ANN001
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_cold_start_is_not_charged_to_the_query_timeout(tmp_path: Path) -> None:
    """No warm spare: the first request must start a worker and still get its full timeout."""
    app = create_app(
        _settings(tmp_path, tool_timeout_seconds=1.0, tool_worker_min_idle=0),
        backend=FixtureBackend(),
    )
    with TestClient(app) as client:
        scenario = client.get("/v1/scenarios").json()[0]["scenario_id"]
        pool = client.app.state.execution.process_pool
        assert pool.pids() == []
        response = client.post(
            "/v1/query", json={"scenario_id": scenario, "sql": "SELECT 1 AS one"}
        )
        assert response.status_code == 200, response.text
        assert pool.stats["terminated"] == 0


def test_service_start_warms_a_spare_worker(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        pool = client.app.state.execution.process_pool
        assert _wait_until(lambda: len(pool.pids()) == 1)
        pids = pool.pids()
    assert all(_wait_until(lambda pid=pid: not psutil.pid_exists(pid), 5.0) for pid in pids)


def test_lazy_pool_with_idle_timeout_starts_stops_and_recovers(tmp_path: Path) -> None:
    """The hosted lab's configuration: no warm spare, idle workers stopped after a timeout.

    Nothing runs until the first query; the worker is stopped once idle; a query that times
    out is still killed (504) and the next query still succeeds."""
    app = create_app(
        _settings(
            tmp_path,
            tool_timeout_seconds=1.5,
            tool_kill_grace_seconds=0.5,
            tool_worker_min_idle=0,
            tool_worker_idle_timeout_seconds=1.0,
        ),
        backend=FixtureBackend(),
    )
    ok_sql = {"sql": "SELECT 1 AS one"}
    with TestClient(app) as client:
        scenario = client.get("/v1/scenarios").json()[0]["scenario_id"]
        pool = client.app.state.execution.process_pool
        assert pool.idle_timeout == 1.0
        time.sleep(0.5)
        assert pool.pids() == []  # lazy: no worker before the first query

        first = client.post("/v1/query", json={"scenario_id": scenario, **ok_sql})
        assert first.status_code == 200, first.text
        used = pool.pids()
        assert len(used) == 1
        assert _wait_until(lambda: pool.pids() == [], 10.0), "idle worker was not stopped"
        assert all(_wait_until(lambda pid=pid: not psutil.pid_exists(pid), 5.0) for pid in used)
        assert pool.stats["reaped"] == 1

        killed = client.post("/v1/query", json={"scenario_id": scenario, "sql": LONG_SQL})
        assert killed.status_code == 504
        assert pool.stats["terminated"] == 1
        again = client.post("/v1/query", json={"scenario_id": scenario, **ok_sql})
        assert again.status_code == 200, again.text
        assert again.json()["rows"] == [{"one": 1}]
        assert _wait_until(lambda: pool.pids() == [], 10.0)
    assert pool.pids() == []


def test_requests_after_a_kill_all_succeed(tmp_path: Path) -> None:
    app = create_app(
        _settings(tmp_path, tool_timeout_seconds=1.5, tool_kill_grace_seconds=0.5),
        backend=FixtureBackend(),
    )
    with TestClient(app) as client:
        scenario = client.get("/v1/scenarios").json()[0]["scenario_id"]
        pool = client.app.state.execution.process_pool
        pool.warm(1)
        killed = client.post("/v1/query", json={"scenario_id": scenario, "sql": LONG_SQL})
        assert killed.status_code == 504
        for _ in range(5):
            again = client.post(
                "/v1/query", json={"scenario_id": scenario, "sql": "SELECT 1 AS one"}
            )
            assert again.status_code == 200, again.text
            assert again.json()["rows"] == [{"one": 1}]
        assert pool.stats["terminated"] == 1
        assert len(pool.pids()) <= pool.size
        pids = pool.pids()
    assert all(_wait_until(lambda pid=pid: not psutil.pid_exists(pid), 5.0) for pid in pids)
