"""The dashboard trace view must read real API responses, not hand-built fakes.

Regression for the Stage 4.3 defect where ``_fetch_trace`` treated the
``{"run_id", "trace"}`` wrapper returned by ``GET /runs/{id}/trace`` as the trace
record itself, so every stored trace rendered as empty.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from evident import dashboard
from evident.api.main import create_app
from evident.config import Settings

ROOT = Path(__file__).resolve().parents[2]


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        db_path=tmp_path / "api.duckdb",
        trace_store_dir=tmp_path / "traces",
        dataset_dir=ROOT / "data" / "synthetic",
        backend="fixture",
        api_host="127.0.0.1",
        api_keys=[],
    )


def _wait_terminal(client: TestClient, run_id: str) -> str:
    deadline = time.monotonic() + 30.0
    while time.monotonic() < deadline:
        status = client.get(f"/runs/{run_id}").json()["status"]
        if status not in {"pending", "running"}:
            return status
        time.sleep(0.05)
    raise AssertionError("run did not finish")


@pytest.mark.integration
def test_dashboard_fetch_trace_reads_real_api_response(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(_settings(tmp_path))
    with TestClient(app) as client:
        created = client.post(
            "/runs", json={"scenario_id": "sql-join-duplicates", "arm": "structured"}
        )
        assert created.status_code == 202, created.text
        run_id = created.json()["run_id"]
        assert _wait_terminal(client, run_id) == "completed"

        def api_get(path: str, timeout: float = 30.0) -> Any:
            # Same contract as dashboard._get: raise on error status, return JSON.
            response = client.get(path)
            response.raise_for_status()
            return response.json()

        monkeypatch.setattr(dashboard, "_get", api_get)
        view = dashboard._fetch_trace(run_id)

    assert view["error"] is None
    record = view["trace"]
    assert isinstance(record, dict)
    assert record["execution_id"] == run_id
    assert record["state"] == "COMPLETED"
    assert record["agent"] == "investigation"
    assert record["scenario_id"] == "sql-join-duplicates"
    assert [event["kind"] for event in dashboard._sorted_lifecycle(record)]
    assert dashboard._tool_events(record)
    assert isinstance(record.get("metrics"), dict) and record["metrics"]
