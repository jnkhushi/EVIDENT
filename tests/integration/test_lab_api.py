"""The lab client against the real API: runs, traces, cancellation, policy, timeout and recovery."""

from __future__ import annotations

import secrets
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from evident.api.main import create_app
from evident.api.security import key_digest
from evident.config import Settings
from evident.inference.backends import FixtureBackend
from evident.lab import explain, policy
from evident.lab.client import LabAPIError, LabClient

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def lab(tmp_path: Path) -> Iterator[LabClient]:
    key = "lab-" + secrets.token_hex(16)
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        db_path=tmp_path / "api.duckdb",
        dataset_dir=ROOT / "data" / "synthetic",
        backend="fixture",
        trace_store_dir=tmp_path / "traces",
        tool_isolation="process",
        tool_timeout_seconds=1.5,
        tool_kill_grace_seconds=0.5,
        api_key_sha256=[key_digest(key)],
        rate_limit_per_minute=600,
    )
    with TestClient(create_app(settings, backend=FixtureBackend())) as http:
        yield LabClient(base_url="", api_key=key, http=http)


def test_run_lifecycle_and_explanation(lab: LabClient) -> None:
    scenarios = lab.scenarios()
    assert scenarios and {"scenario_id", "domain", "question"} <= set(scenarios[0])
    assert set(lab.arms()) == {"baseline", "structured", "coverage", "coverage_verification"}
    created = lab.create_run(scenarios[0]["scenario_id"], "coverage_verification", 7)
    run = lab.wait_for_run(created["run_id"], deadline_seconds=60, poll_seconds=0.05)
    assert run["status"] == "completed"
    assert "owner" not in run
    execution, trace, metrics = explain.run_parts(run)
    checks = {c.name: c for c in explain.outcome_checks(trace, metrics)}
    assert checks["Schema"].status == "pass"
    assert checks["Task completed"].status in {"pass", "fail"}
    rows = explain.tool_rows(execution)
    assert rows[0]["call"] == "scenario_sql" and rows[0]["isolation"] == "process"
    assert explain.backend_label(trace) == "fixture"
    stored = lab.trace(created["run_id"])
    assert stored is not None and stored["state"]
    assert "owner" not in explain.strip_private(stored)


def test_cancel_and_unknown_runs(lab: LabClient) -> None:
    scenario = lab.scenarios()[0]["scenario_id"]
    created = lab.create_run(scenario, "baseline", 1)
    status = lab.cancel_run(created["run_id"])["status"]
    assert status in {"cancelled", "cancelling", "completed"}
    final = lab.wait_for_run(created["run_id"], deadline_seconds=30, poll_seconds=0.05)
    assert final["status"] in {"cancelled", "completed"}
    with pytest.raises(LabAPIError) as missing:
        lab.get_run("does-not-exist")
    assert missing.value.status == 404


def test_query_loop_agent(lab: LabClient) -> None:
    scenario = lab.scenarios()[0]["scenario_id"]
    response = lab.investigate_query(scenario, 7)
    assert {"trace", "metrics", "execution"} <= set(response)


@pytest.mark.parametrize(
    "example", [e for e in policy.EXAMPLES if e.expectation != "timeout"], ids=lambda e: e.key
)
def test_policy_examples_behave_as_labelled_in_the_api(
    lab: LabClient, example: policy.PolicyExample
) -> None:
    scenario = lab.scenarios()[0]["scenario_id"]
    if example.expectation == "allowed":
        assert isinstance(lab.query(scenario, example.sql)["rows"], list)
    else:
        with pytest.raises(LabAPIError) as rejected:
            lab.query(scenario, example.sql)
        assert rejected.value.status == 400


def test_timeout_demo_kills_worker_and_recovers(lab: LabClient) -> None:
    scenario = lab.scenarios()[0]["scenario_id"]
    with pytest.raises(LabAPIError) as timed_out:
        lab.query(scenario, policy.LONG_QUERY, timeout=60)
    assert timed_out.value.status == 504
    recovered = lab.query(scenario, "SELECT count(*) AS records FROM evidence")
    assert recovered["rows"][0]["records"] > 0


def test_auth_demo(lab: LabClient) -> None:
    assert lab.unauthenticated_health_status() == 401
    assert lab.health() == {"status": "ok"}
    wrong = LabClient(base_url="", api_key="wrong-key-123456", http=lab.http)
    with pytest.raises(LabAPIError) as denied:
        wrong.health()
    assert denied.value.status == 401
