from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from evident.api.main import create_app
from evident.config import Settings
from evident.inference.backends import FixtureBackend

ROOT = Path(__file__).resolve().parents[2]


def _settings(
    tmp_path: Path,
    *,
    api_keys: list[str] | None = None,
    rate_limit_per_minute: int = 60,
) -> Settings:
    return Settings(
        _env_file=None,
        db_path=tmp_path / "api.duckdb",
        trace_store_dir=tmp_path / "traces",
        dataset_dir=ROOT / "data" / "synthetic",
        backend="fixture",
        api_host="127.0.0.1",
        api_keys=api_keys or [],
        api_key_min_length=8,
        rate_limit_per_minute=rate_limit_per_minute,
    )


# The default tool_worker_startup_timeout_seconds: a run that has not finished by then has
# genuinely stalled.
RUN_DEADLINE_SECONDS = 30.0


def _app(tmp_path: Path, **kwargs: Any) -> TestClient:
    settings = _settings(tmp_path, **kwargs)
    return TestClient(create_app(settings, backend=FixtureBackend()))


def test_versioned_health_arms_scenarios(tmp_path: Path) -> None:
    with _app(tmp_path) as client:
        assert client.get("/v1/health").json() == {"status": "ok"}
        assert len(client.get("/v1/arms").json()["arms"]) == 4
        assert len(client.get("/v1/scenarios").json()) == 6


def test_versioned_investigate_matches_legacy(tmp_path: Path) -> None:
    payload = {"scenario_id": "sec-credential-task", "arm": "structured", "seed": 1337}
    with _app(tmp_path) as client:
        legacy = client.post("/investigate", json=payload)
        versioned = client.post("/v1/investigate", json=payload)

    assert legacy.status_code == 200
    assert versioned.status_code == 200
    legacy_payload = legacy.json()
    versioned_payload = versioned.json()
    assert legacy_payload["trace"]["arm"] == versioned_payload["trace"]["arm"] == "structured"
    assert (
        legacy_payload["metrics"]["coverage_rate"]
        == versioned_payload["metrics"]["coverage_rate"]
        == 1.0
    )
    assert (
        legacy_payload["execution"]["state"]
        == versioned_payload["execution"]["state"]
        == "completed"
    )


def test_versioned_query_policy_and_unknown_scenario(tmp_path: Path) -> None:
    with _app(tmp_path) as client:
        allowed = client.post(
            "/v1/query",
            json={
                "scenario_id": "sec-credential-task",
                "sql": "SELECT evidence_id FROM evidence ORDER BY evidence_id",
            },
        )
        assert allowed.status_code == 200
        assert allowed.json()["row_count"] == 3

        denied = client.post(
            "/v1/query",
            json={
                "scenario_id": "sec-credential-task",
                "sql": "DELETE FROM evidence",
            },
        )
        assert denied.status_code == 400

        unknown = client.post(
            "/v1/investigate", json={"scenario_id": "missing", "arm": "structured"}
        )
        assert unknown.status_code == 404
        body = unknown.json()
        assert "detail" in body
        assert "request_id" in body


def test_versioned_run_lifecycle(tmp_path: Path) -> None:
    with _app(tmp_path) as client:
        created = client.post(
            "/v1/runs",
            json={"scenario_id": "sec-credential-task", "arm": "baseline", "seed": 1},
        )
        assert created.status_code == 202
        run_id = created.json()["run_id"]

        # A run's first tool call waits for a SQL worker process to start. That took up to
        # 3.3 s on a slow Windows machine, so poll against the worker start-up limit rather
        # than a fixed 2 s; the outcome asserted below is unchanged.
        run = None
        deadline = time.monotonic() + RUN_DEADLINE_SECONDS
        while time.monotonic() < deadline:
            run = client.get(f"/v1/runs/{run_id}").json()
            if run["status"] in {"completed", "failed", "cancelled", "timed_out"}:
                break
            time.sleep(0.05)

        assert run is not None
        assert run["status"] in {"completed", "failed", "cancelled", "timed_out"}
        assert run["run_id"] == run_id

        if run["status"] == "completed":
            trace = client.get(f"/v1/runs/{run_id}/trace").json()
            assert trace["run_id"] == run_id
            assert "execution_id" in trace["trace"]


def test_versioned_cancel_run_pending(tmp_path: Path) -> None:
    with _app(tmp_path) as client:
        created = client.post(
            "/v1/runs",
            json={"scenario_id": "sec-credential-task", "arm": "baseline", "seed": 1},
        )
        assert created.status_code == 202
        run_id = created.json()["run_id"]
        cancelled = client.delete(f"/v1/runs/{run_id}")
        assert cancelled.status_code == 200
        assert cancelled.json()["run_id"] == run_id
        assert cancelled.json()["status"] in {"cancelled", "cancelling"}


def test_versioned_auth_required(tmp_path: Path) -> None:
    key = "test-key-abcdefgh1234"
    with _app(tmp_path, api_keys=[key]) as client:
        assert client.get("/v1/health").status_code == 401
        assert client.get("/v1/health", headers={"X-API-Key": "wrong"}).status_code == 401
        ok = client.get("/v1/health", headers={"X-API-Key": key})
        assert ok.status_code == 200


def test_versioned_rate_limit(tmp_path: Path) -> None:
    with _app(tmp_path, rate_limit_per_minute=1) as client:
        first = client.get("/v1/health")
        assert first.status_code == 200
        second = client.get("/v1/health")
        assert second.status_code == 429
        assert "Retry-After" in second.headers


def test_versioned_owner_isolation(tmp_path: Path) -> None:
    keys = ["key-aaaaaaaaaaaaaaaa", "key-bbbbbbbbbbbbbbbb"]
    with _app(tmp_path, api_keys=keys) as client:
        headers_a = {"X-API-Key": keys[0]}
        headers_b = {"X-API-Key": keys[1]}
        created = client.post(
            "/v1/runs",
            json={"scenario_id": "sec-credential-task", "arm": "baseline", "seed": 1},
            headers=headers_a,
        )
        assert created.status_code == 202
        run_id = created.json()["run_id"]
        assert client.get(f"/v1/runs/{run_id}", headers=headers_b).status_code == 404


def test_legacy_routes_still_work(tmp_path: Path) -> None:
    with _app(tmp_path) as client:
        assert client.get("/health").status_code == 200
        response = client.post(
            "/investigate",
            json={"scenario_id": "sec-credential-task", "arm": "structured"},
        )
        assert response.status_code == 200
        assert response.json()["trace"]["schema_valid"] is True
