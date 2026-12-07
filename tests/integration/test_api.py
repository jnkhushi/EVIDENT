from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from evident.api.main import create_app
from evident.config import Settings
from evident.inference.backends import FixtureBackend


def test_api_health_scenarios_and_investigation(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    settings = Settings(
        _env_file=None,
        db_path=tmp_path / "api.duckdb",
        trace_store_dir=tmp_path / "traces",
        dataset_dir=root / "data" / "synthetic",
        backend="fixture",
        api_host="127.0.0.1",
    )
    backend = FixtureBackend()
    app = create_app(settings, backend=backend)
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}
        assert "backend" not in health.json()
        assert "default_host" not in health.json()
        scenarios = client.get("/scenarios")
        assert scenarios.status_code == 200
        assert len(scenarios.json()) == 6
        serialized = scenarios.json()
        assert "expected_answer" not in serialized[0]
        assert "claims" not in serialized[0]
        assert "supporting_evidence_ids" not in serialized[0]
        response = client.post(
            "/investigate",
            json={"scenario_id": "sec-credential-task", "arm": "structured"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["trace"]["arm"] == "structured"
        assert payload["trace"]["schema_valid"] is True
        assert payload["metrics"]["coverage_rate"] == 1.0
        assert payload["metrics"]["estimated_tokens"] is True


def test_api_query_policy_and_unknown_scenario(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    settings = Settings(
        _env_file=None,
        db_path=tmp_path / "api.duckdb",
        trace_store_dir=tmp_path / "traces",
        dataset_dir=root / "data" / "synthetic",
    )
    with TestClient(create_app(settings, backend=FixtureBackend())) as client:
        allowed = client.post(
            "/query",
            json={
                "scenario_id": "sec-credential-task",
                "sql": "SELECT evidence_id FROM evidence ORDER BY evidence_id",
            },
        )
        assert allowed.status_code == 200
        assert allowed.json()["row_count"] == 3
        denied = client.post(
            "/query",
            json={
                "scenario_id": "sec-credential-task",
                "sql": "DELETE FROM evidence",
            },
        )
        assert denied.status_code == 400
        unknown = client.post(
            "/investigate",
            json={"scenario_id": "missing", "arm": "structured"},
        )
        assert unknown.status_code == 404


def test_api_optional_query_loop_is_separate_from_four_arms(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    settings = Settings(
        _env_file=None,
        db_path=tmp_path / "api.duckdb",
        trace_store_dir=tmp_path / "traces",
        dataset_dir=root / "data" / "synthetic",
    )
    with TestClient(create_app(settings, backend=FixtureBackend())) as client:
        response = client.post(
            "/investigate_query",
            json={"scenario_id": "sec-credential-task"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["trace"]["arm"] == "query_loop"
        assert len(payload["trace"]["generations"]) == 2
        arms = client.get("/arms").json()["arms"]
        assert "query_loop" not in arms
        assert len(arms) == 4
