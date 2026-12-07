"""The embedded API supervisor against the real API process (fixture backend, loopback)."""

from __future__ import annotations

import pytest

from evident.lab import hosted, policy
from evident.lab.client import LabAPIError


@pytest.fixture
def supervisor(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("EVIDENT_LAB_TOOL_TIMEOUT_SECONDS", "1.5")
    api = hosted.HostedAPI()
    yield api
    api.stop()


def test_starts_on_loopback_with_auth_and_restarts(supervisor: hosted.HostedAPI) -> None:
    client = supervisor.client()
    assert client.base_url.startswith("http://127.0.0.1:")
    assert client.health()["status"]
    assert client.unauthenticated_health_status() == 401
    data_dir = supervisor._data_dir
    assert data_dir is not None and data_dir.is_dir()

    # Policy rejection and a curated query through the hosted API.
    scenario = client.scenarios()[0]["scenario_id"]
    with pytest.raises(LabAPIError) as rejected:
        client.query(scenario, policy.get_example("drop").sql)
    assert rejected.value.status == 400
    assert client.query(scenario, policy.get_example("aggregate").sql)["rows"]

    # Timeout: the worker is killed, and the next query succeeds.
    with pytest.raises(LabAPIError) as timed_out:
        client.query(scenario, policy.LONG_QUERY, timeout=60.0)
    assert timed_out.value.status == 504
    assert client.query(scenario, "SELECT count(*) AS n FROM evidence")["rows"]

    # Crash: the next request restarts the API with a new key; the old key no longer works.
    supervisor._process.kill()
    supervisor._process.wait(timeout=10)
    assert not supervisor.running
    restarted = supervisor.client()
    assert supervisor.running and supervisor.restarts == 1
    assert restarted.api_key != client.api_key
    assert restarted.health()["status"]
    assert not data_dir.exists()  # the old data directory was removed

    current_dir = supervisor._data_dir
    supervisor.stop()
    assert not supervisor.running
    assert current_dir is not None and not current_dir.exists()


def test_restart_budget_stops_a_crash_loop(
    supervisor: hosted.HostedAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hosted, "MAX_RESTARTS", 1)
    supervisor.client()
    supervisor._process.kill()
    supervisor._process.wait(timeout=10)
    with pytest.raises(hosted.HostedAPIUnavailable):
        supervisor.ensure()
