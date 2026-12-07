"""Stage 4.4.1 contract tests: real FastAPI app, real SDK, no mocked HTTP responses.

The SDK's ``httpx.Client`` is replaced by a ``fastapi.testclient.TestClient``
(itself an ``httpx.Client``) bound to the real application, so every SDK call
travels through routing, validation, auth, rate limiting, execution and the
exception handlers exactly as in production.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from evident.api.main import create_app
from evident.config import Settings
from evident.exceptions import CapacityError, GenerationError
from evident.inference.backends import FixtureBackend
from evident.inference.base import GenerationRequest, GenerationResult
from evident.sdk import EvidentAPIError, EvidentClient

pytestmark = [
    pytest.mark.integration,
    # The SDK always forwards its timeout to httpx; Starlette's TestClient (used here
    # as the in-process transport) warns that it ignores it. Harness-only, not an SDK issue.
    pytest.mark.filterwarnings("ignore:You should not use the 'timeout' argument"),
]

ROOT = Path(__file__).resolve().parents[2]
SCENARIO = "sec-credential-task"
LEAK_MARKER = "internal-exception-detail-xyz"


class _FailingBackend(FixtureBackend):
    """Real backend whose generation always fails with a non-transient error."""

    def generate(self, request: GenerationRequest) -> GenerationResult:
        raise GenerationError(LEAK_MARKER)


class _SlowBackend(FixtureBackend):
    """Real backend that outlives a short execution deadline (cooperative timeout)."""

    def generate(self, request: GenerationRequest) -> GenerationResult:
        time.sleep(0.5)
        return super().generate(request)


def _settings(tmp_path: Path, *, api_keys: list[str] | None = None, **overrides: Any) -> Settings:
    return Settings(
        **overrides,
        _env_file=None,
        db_path=tmp_path / "api.duckdb",
        trace_store_dir=tmp_path / "traces",
        dataset_dir=ROOT / "data" / "synthetic",
        backend="fixture",
        api_host="127.0.0.1",
        api_keys=api_keys or [],
        api_key_min_length=8,
        rate_limit_per_minute=600,
    )


@contextmanager
def _client(
    tmp_path: Path,
    *,
    backend: Any = None,
    api_keys: list[str] | None = None,
    **overrides: Any,
) -> Iterator[TestClient]:
    settings = _settings(tmp_path, api_keys=api_keys, **overrides)
    app = create_app(settings, backend=backend or FixtureBackend())
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@contextmanager
def _sdk(test_client: TestClient, api_key: str | None = None) -> Iterator[EvidentClient]:
    sdk = EvidentClient(str(test_client.base_url), api_key=api_key)
    original = sdk._client
    test_client.headers.update(original.headers)
    sdk._client = test_client
    try:
        yield sdk
    finally:
        original.close()


# --- Defect A: /v1/investigate_query contract ---------------------------------------------


def test_v1_investigate_query_accepts_legacy_contract(tmp_path: Path) -> None:
    with _client(tmp_path) as client:
        response = client.post("/v1/investigate_query", json={"scenario_id": SCENARIO, "seed": 7})
        default_seed = client.post("/v1/investigate_query", json={"scenario_id": SCENARIO})

    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"trace", "metrics", "execution"}
    assert body["execution"]["state"] == "completed"
    assert default_seed.status_code == 200, default_seed.text


@pytest.mark.parametrize("prefix", ["", "/v1"])
@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"scenario_id": ""},
        {"scenario_id": SCENARIO, "seed": "not-an-int"},
        # The direct-SQL shape must not be accepted by the query-loop endpoint.
        {"scenario_id": SCENARIO, "sql": "SELECT evidence_id FROM evidence"},
    ],
)
def test_investigate_query_validation_matches_legacy(
    tmp_path: Path, prefix: str, payload: dict[str, Any]
) -> None:
    with _client(tmp_path) as client:
        response = client.post(f"{prefix}/investigate_query", json=payload)
    assert response.status_code == 422
    body = response.json()
    assert body["detail"] == "validation error"
    assert body["request_id"] == response.headers["X-Request-ID"]


@pytest.mark.parametrize("path", ["investigate", "investigate_query"])
def test_unknown_scenario_is_404_on_both_versions(tmp_path: Path, path: str) -> None:
    payload = {"scenario_id": "missing"}
    with _client(tmp_path) as client:
        legacy = client.post(f"/{path}", json=payload)
        versioned = client.post(f"/v1/{path}", json=payload)
    assert legacy.status_code == versioned.status_code == 404
    assert legacy.json()["detail"] == versioned.json()["detail"] == "unknown scenario_id"


def test_investigate_query_legacy_and_v1_are_equivalent(tmp_path: Path) -> None:
    payload = {"scenario_id": SCENARIO, "seed": 1337}
    with _client(tmp_path) as client:
        legacy = client.post("/investigate_query", json=payload).json()
        versioned = client.post("/v1/investigate_query", json=payload).json()

    # Same deterministic fixture run => same trace content; timings may differ.
    for key in ("scenario_id", "arm", "output", "observed_evidence_ids", "schema_valid"):
        assert legacy["trace"][key] == versioned["trace"][key], key

    def _stable(metrics: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in metrics.items() if "latency" not in k}

    assert _stable(legacy["metrics"]) == _stable(versioned["metrics"])
    assert set(legacy["execution"]) == set(versioned["execution"])
    assert legacy["execution"]["state"] == versioned["execution"]["state"] == "completed"


# --- Defect B: shared error mapping -------------------------------------------------------

_ROUTES = [
    ("/investigate", "run_investigation", {"scenario_id": SCENARIO, "arm": "structured"}),
    ("/v1/investigate", "run_investigation", {"scenario_id": SCENARIO, "arm": "structured"}),
    ("/investigate_query", "run_query_loop", {"scenario_id": SCENARIO}),
    ("/v1/investigate_query", "run_query_loop", {"scenario_id": SCENARIO}),
]


@pytest.mark.parametrize(("path", "method", "payload"), _ROUTES)
@pytest.mark.parametrize(
    ("exc", "status", "detail"),
    [
        (TimeoutError(LEAK_MARKER), 504, "execution timed out"),
        (CapacityError(LEAK_MARKER), 503, "tool capacity exhausted"),
        (GenerationError(LEAK_MARKER), 502, "generation failed"),
        (RuntimeError(LEAK_MARKER), 500, "internal server error"),
    ],
)
def test_execution_errors_map_identically(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    method: str,
    payload: dict[str, Any],
    exc: Exception,
    status: int,
    detail: str,
) -> None:
    def _raise(*_args: Any, **_kwargs: Any) -> Any:
        raise exc

    with _client(tmp_path) as client:
        monkeypatch.setattr(client.app.state.execution, method, _raise)
        response = client.post(path, json=payload)

    assert response.status_code == status
    body = response.json()
    assert body == {"detail": detail, "request_id": response.headers["X-Request-ID"]}
    assert LEAK_MARKER not in response.text
    assert response.headers["X-Content-Type-Options"] == "nosniff"


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/investigate", {"scenario_id": SCENARIO, "arm": "structured"}),
        ("/v1/investigate", {"scenario_id": SCENARIO, "arm": "structured"}),
        ("/investigate_query", {"scenario_id": SCENARIO}),
        ("/v1/investigate_query", {"scenario_id": SCENARIO}),
    ],
)
def test_real_backend_generation_failure_is_502(
    tmp_path: Path, path: str, payload: dict[str, Any]
) -> None:
    with _client(tmp_path, backend=_FailingBackend()) as client:
        response = client.post(path, json=payload)
    assert response.status_code == 502, response.text
    assert response.json()["detail"] == "generation failed"
    assert LEAK_MARKER not in response.text


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/investigate", {"scenario_id": SCENARIO, "arm": "structured"}),
        ("/v1/investigate", {"scenario_id": SCENARIO, "arm": "structured"}),
        ("/investigate_query", {"scenario_id": SCENARIO}),
        ("/v1/investigate_query", {"scenario_id": SCENARIO}),
    ],
)
def test_real_execution_deadline_is_504(tmp_path: Path, path: str, payload: dict[str, Any]) -> None:
    """No patching: a real TIMED_OUT outcome flows through _raise_for_sync to 504."""
    with _client(
        tmp_path,
        backend=_SlowBackend(),
        execution_deadline_seconds=0.2,
        tool_timeout_seconds=0.1,
    ) as client:
        response = client.post(path, json=payload)
    assert response.status_code == 504, response.text
    assert response.json()["detail"] == "execution timed out"


# --- SDK against the real application -----------------------------------------------------


def test_sdk_full_contract_against_real_app(tmp_path: Path) -> None:
    with _client(tmp_path) as client, _sdk(client) as sdk:
        assert sdk.get_health() == {"status": "ok"}
        assert len(sdk.get_arms()["arms"]) == 4
        scenarios = sdk.get_scenarios()
        assert isinstance(scenarios, list)
        assert scenarios == client.get("/v1/scenarios").json()
        assert SCENARIO in {item["scenario_id"] for item in scenarios}

        investigated = sdk.investigate(SCENARIO, arm="structured")
        assert investigated["execution"]["state"] == "completed"

        looped = sdk.investigate_query(SCENARIO, seed=1337)
        assert looped["execution"]["state"] == "completed"
        assert set(looped) == {"trace", "metrics", "execution"}

        rows = sdk.query("SELECT evidence_id FROM evidence ORDER BY evidence_id", SCENARIO)
        assert rows["row_count"] == 3

        created = sdk.create_run(SCENARIO, arm="baseline", seed=1)
        assert created["status"] == "pending"
        run = sdk.get_run(created["run_id"])
        assert run["run_id"] == created["run_id"]
        cancelled = sdk.cancel_run(created["run_id"])
        assert cancelled["run_id"] == created["run_id"]
        assert cancelled["status"] in {"cancelled", "cancelling", "completed", "failed"}

        # get_run_trace: run to completion, then fetch the persisted trace.
        traced_id = sdk.create_run(SCENARIO, arm="structured", seed=1)["run_id"]
        status = "pending"
        # Bounded by the SQL worker start-up limit (30 s), not a fixed iteration count.
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            status = sdk.get_run(traced_id)["status"]
            if status in {"completed", "failed", "cancelled", "timed_out"}:
                break
            time.sleep(0.05)
        assert status == "completed"
        trace = sdk.get_run_trace(traced_id)
        assert trace["run_id"] == traced_id
        assert trace["trace"]["execution_id"]


def test_sdk_surfaces_real_api_errors(tmp_path: Path) -> None:
    with _client(tmp_path, backend=_FailingBackend()) as client, _sdk(client) as sdk:
        with pytest.raises(EvidentAPIError) as not_found:
            sdk.investigate_query("missing")
        assert not_found.value.status_code == 404
        assert not_found.value.detail == "unknown scenario_id"
        assert not_found.value.request_id

        with pytest.raises(EvidentAPIError) as failed:
            sdk.investigate_query(SCENARIO)
        assert failed.value.status_code == 502
        assert failed.value.detail == "generation failed"
        assert LEAK_MARKER not in str(failed.value)

        with pytest.raises(EvidentAPIError) as policy:
            sdk.query("DELETE FROM evidence WHERE 1=1", SCENARIO)
        assert policy.value.status_code == 400


def test_sdk_api_key_against_real_auth(tmp_path: Path) -> None:
    key = "sdk-contract-key-12345678"
    with _client(tmp_path, api_keys=[key]) as client:
        with _sdk(client, api_key=key) as sdk:
            assert sdk.investigate_query(SCENARIO)["execution"]["state"] == "completed"
        client.headers.pop("X-API-Key", None)
        with _sdk(client, api_key="wrong-key-123456789") as bad:
            with pytest.raises(EvidentAPIError) as denied:
                bad.get_health()
            assert denied.value.status_code == 401
            assert "wrong-key-123456789" not in str(denied.value)


# --- Pinned contracts ---------------------------------------------------------------------


def test_health_and_arms_auth_contract(tmp_path: Path) -> None:
    """Legacy /health and /arms stay public (probes); every /v1 route is protected."""
    key = "contract-key-abcdefgh"
    with _client(tmp_path, api_keys=[key]) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/arms").status_code == 200
        assert client.get("/v1/health").status_code == 401
        assert client.get("/v1/arms").status_code == 401
        assert client.get("/v1/arms", headers={"X-API-Key": key}).status_code == 200


def test_cancel_route_matches_legacy(tmp_path: Path) -> None:
    """Owner decision (Stage 4.4.1): v1 cancels via DELETE /v1/runs/{id}, like legacy."""
    payload = {"scenario_id": SCENARIO, "arm": "baseline", "seed": 1}
    with _client(tmp_path) as client:
        legacy_id = client.post("/runs", json=payload).json()["run_id"]
        v1_id = client.post("/v1/runs", json=payload).json()["run_id"]
        legacy = client.delete(f"/runs/{legacy_id}")
        versioned = client.delete(f"/v1/runs/{v1_id}")
        assert legacy.status_code == versioned.status_code == 200
        assert set(legacy.json()) == set(versioned.json()) == {"run_id", "status"}
        assert versioned.json()["run_id"] == v1_id
        assert client.delete("/runs/unknown").status_code == 404
        assert client.delete("/v1/runs/unknown").status_code == 404
        # The pre-release /cancel suffix no longer exists.
        assert client.delete(f"/v1/runs/{v1_id}/cancel").status_code == 404
