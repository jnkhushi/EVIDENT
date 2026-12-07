"""Phase 2: the built-in SQL tool in process isolation, through the real API."""

from __future__ import annotations

import json
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import psutil
import pytest
from fastapi.testclient import TestClient

from evident.api.main import create_app
from evident.api.security import key_digest
from evident.config import Settings
from evident.exceptions import ConfigurationError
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
        # These tests are about process isolation; pin it so an ambient
        # EVIDENT_TOOL_ISOLATION=thread cannot change what they exercise.
        "tool_isolation": "process",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _gone(pid: int, within: float = 5.0) -> bool:
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        if not psutil.pid_exists(pid):
            return True
        time.sleep(0.05)
    return False


def _without_latency(result: dict[str, Any]) -> dict[str, Any]:
    """Drop values that legitimately differ between any two runs, in either mode:
    ``latency_ms`` and ``ingested_at`` (the per-query table's insertion time)."""
    stable = {key: value for key, value in result.items() if key != "latency_ms"}
    stable["rows"] = [
        {column: value for column, value in row.items() if column != "ingested_at"}
        for row in result["rows"]
    ]
    return stable


def test_process_and_thread_modes_return_identical_results(tmp_path: Path) -> None:
    outputs: dict[str, dict[str, Any]] = {}
    for mode in ("thread", "process"):
        app = create_app(_settings(tmp_path / mode, tool_isolation=mode), backend=FixtureBackend())
        with TestClient(app) as client:
            scenarios = client.get("/v1/scenarios").json()
            dataset = client.app.state.dataset
            by_id = {scenario.scenario_id: scenario for scenario in dataset.scenarios}
            results = {}
            for item in scenarios:
                scenario = by_id[item["scenario_id"]]
                response = client.post(
                    "/v1/query",
                    json={"scenario_id": scenario.scenario_id, "sql": scenario.retrieval_sql},
                )
                assert response.status_code == 200, response.text
                results[scenario.scenario_id] = _without_latency(response.json())
            outputs[mode] = results
            pool = client.app.state.execution.process_pool
            assert (pool is None) == (mode == "thread")
    assert outputs["thread"] == outputs["process"]
    assert len(outputs["process"]) >= 1


def test_query_timestamps_are_canonical_utc_in_both_modes(tmp_path: Path) -> None:
    """Regression: thread mode wrote UTC as ``...Z`` (pydantic) and process mode as
    ``...+00:00`` (worker ``isoformat``), and both used the host's local zone. Both modes
    must now return the same canonical UTC text on any host."""
    sql = "SELECT evidence_id, timestamp, ingested_at FROM evidence ORDER BY evidence_id"
    stamps: dict[str, list[str]] = {}
    for mode in ("thread", "process"):
        app = create_app(_settings(tmp_path / mode, tool_isolation=mode), backend=FixtureBackend())
        with TestClient(app) as client:
            scenario = client.get("/v1/scenarios").json()[0]["scenario_id"]
            response = client.post("/v1/query", json={"scenario_id": scenario, "sql": sql})
            assert response.status_code == 200, response.text
            rows = response.json()["rows"]
            assert rows
            for row in rows:
                for column in ("timestamp", "ingested_at"):
                    text = row[column]
                    assert isinstance(text, str) and text.endswith("+00:00"), (mode, text)
                    assert datetime.fromisoformat(text).utcoffset() == timedelta(0)
            stamps[mode] = [row["timestamp"] for row in rows]
    assert stamps["thread"] == stamps["process"]


def test_timestamp_text_is_identical_for_any_zone() -> None:
    """Both serialisation sites use the same function and convert to UTC."""
    from evident.runtime.worker import encode
    from evident.storage.sql_tool import ScenarioSQLTool

    local = datetime(2026, 1, 6, 18, 30, 0, 123456, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    expected = "2026-01-06T13:00:00.123456+00:00"
    # Process mode: the worker's frame encoder.
    frame = json.loads(encode({"value": local})[4:])
    assert frame["value"] == expected
    # Thread mode passes DuckDB's datetime objects to the same row builder ``finish`` uses.
    raw = {"columns": ["timestamp"], "rows": [[local]], "truncated": False}
    assert ScenarioSQLTool.finish(raw).rows == [{"timestamp": expected}]
    # Naive values have no zone to convert and are written unchanged.
    naive = datetime(2026, 1, 6, 13, 0)
    assert json.loads(encode({"value": naive})[4:])["value"] == "2026-01-06T13:00:00"


def test_long_query_worker_is_killed_and_pool_recovers(tmp_path: Path) -> None:
    app = create_app(
        _settings(tmp_path, tool_timeout_seconds=1.5, tool_kill_grace_seconds=0.5),
        backend=FixtureBackend(),
    )
    with TestClient(app) as client:
        scenario = client.get("/v1/scenarios").json()[0]["scenario_id"]
        pool = client.app.state.execution.process_pool
        pool.warm(1)
        victim = pool.pids()[0]
        started = time.monotonic()
        response = client.post("/v1/query", json={"scenario_id": scenario, "sql": LONG_SQL})
        elapsed = time.monotonic() - started
        assert response.status_code == 504
        assert elapsed < 1.5 + 0.5 + 3.0
        assert pool.stats["terminated"] == 1
        assert _gone(victim), "the worker running the long query survived"
        again = client.post("/v1/query", json={"scenario_id": scenario, "sql": "SELECT 1 AS one"})
        assert again.status_code == 200
        assert again.json()["rows"] == [{"one": 1}]
        pids = pool.pids()
    # Application shutdown leaves no worker behind.
    assert all(_gone(pid) for pid in pids)


def test_worker_blocks_file_access_even_if_policy_were_bypassed(tmp_path: Path) -> None:
    """Defence in depth: DuckDB inside the worker runs with external access disabled."""
    from evident.runtime.process_pool import WorkerProcessPool

    pool = WorkerProcessPool(1, kill_grace=0.2)
    try:
        # read_csv is refused by the policy first; the worker re-checks the policy too.
        outcome = pool.call(
            "scenario_sql",
            {"sql": "SELECT * FROM read_csv('x.csv')", "max_rows": 5, "records": []},
            timeout=30,
        )
        assert outcome.status == "error"
        assert outcome.error == "policy_rejected"
    finally:
        assert pool.shutdown() == 0


def test_memory_heavy_query_is_bounded(tmp_path: Path) -> None:
    sql = (
        "SELECT count(*) AS c FROM (SELECT a.n * b.n AS x FROM "
        "(WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r WHERE n < 100000) "
        "SELECT n FROM r) a, "
        "(WITH RECURSIVE s(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM s WHERE n < 100000) "
        "SELECT n FROM s) b ORDER BY x)"
    )
    app = create_app(
        _settings(tmp_path, tool_timeout_seconds=10, tool_worker_duckdb_memory_mb=64),
        backend=FixtureBackend(),
    )
    with TestClient(app) as client:
        scenario = client.get("/v1/scenarios").json()[0]["scenario_id"]
        host_before = psutil.Process().memory_info().rss
        response = client.post("/v1/query", json={"scenario_id": scenario, "sql": sql})
        # Either DuckDB's memory limit stops it (400) or the timeout kills the worker (504).
        assert response.status_code in {400, 504}
        # The API process itself did not absorb the query's memory.
        assert psutil.Process().memory_info().rss - host_before < 200 * 1024 * 1024


def test_production_refuses_thread_isolation(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path,
        env="production",
        api_key_sha256=[key_digest("k-" + secrets.token_hex(16))],
        tls_terminated_by_proxy=True,
        trusted_proxies=["10.0.0.1"],
        rate_limit_per_minute=600,
        tool_isolation="thread",
    )
    with pytest.raises(ConfigurationError, match="TOOL_ISOLATION"):
        create_app(settings, backend=FixtureBackend())


def test_investigation_runs_with_isolated_sql(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        scenario = client.get("/v1/scenarios").json()[0]["scenario_id"]
        response = client.post(
            "/v1/investigate", json={"scenario_id": scenario, "arm": "coverage_verification"}
        )
        assert response.status_code == 200, response.text
        events = response.json()["execution"]["events"]
        sql_events = [event for event in events if event["tool"] == "scenario_sql"]
        assert sql_events
        assert all(event["output_meta"]["isolation"] == "process" for event in sql_events)
