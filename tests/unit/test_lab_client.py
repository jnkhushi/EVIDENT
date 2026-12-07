"""The lab's API client: safe errors, key handling, owner stripping, client-side deadlines."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from evident.lab.client import LabAPIError, LabClient, public_run, safe_error

KEY = "lab-test-key-0123456789"


def _client(handler: Any) -> LabClient:
    http = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://lab.test")
    return LabClient(base_url="http://lab.test", api_key=KEY, http=http)


def _status_error(
    status: int, body: Any = None, headers: dict[str, str] | None = None
) -> Exception:
    request = httpx.Request("GET", "http://lab.test/v1/x")
    response = httpx.Response(status, json=body, headers=headers, request=request)
    return httpx.HTTPStatusError("boom", request=request, response=response)


def test_status_messages_are_fixed_and_safe() -> None:
    assert safe_error(_status_error(401)).message.startswith("Unauthorized")
    assert safe_error(_status_error(429)).message.startswith("Rate limit")
    error = safe_error(_status_error(500, {"detail": "Traceback at C:\\Users\\x\\secret.py"}))
    assert error.message == "The API request failed."
    assert "secret" not in error.message and error.status == 500


def test_policy_and_timeout_details_are_shown() -> None:
    rejected = safe_error(_status_error(400, {"detail": "only SELECT/WITH queries are allowed"}))
    assert "only SELECT/WITH" in rejected.message and rejected.status == 400
    timed_out = safe_error(
        _status_error(504, {"detail": "query timed out"}, {"X-Request-ID": "r1"})
    )
    assert timed_out.status == 504 and timed_out.request_id == "r1"
    long = safe_error(_status_error(400, {"detail": "x" * 1000}))
    assert len(long.message) < 300


def test_transport_failures() -> None:
    request = httpx.Request("GET", "http://lab.test")
    assert "in time" in safe_error(httpx.ReadTimeout("t", request=request)).message
    assert (
        safe_error(httpx.ConnectError("refused", request=request)).message
        == "The API is unavailable."
    )
    assert "malformed" in safe_error(ValueError("bad json")).message
    assert safe_error(RuntimeError("internal /etc/secret")).message.startswith("Unexpected")


def test_key_is_sent_only_as_header() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"status": "ok"})

    _client(handler).health()
    assert seen[0].headers["X-API-Key"] == KEY
    assert KEY not in str(seen[0].url)


def test_unauthenticated_probe_sends_no_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "X-API-Key" in request.headers:
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(401, json={"detail": "missing API key"})

    client = _client(handler)
    assert client.unauthenticated_health_status() == 401
    assert client.health() == {"status": "ok"}


def test_run_records_drop_owner() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"run_id": "r", "owner": "key:abc", "status": "completed"})

    run = _client(handler).get_run("r")
    assert "owner" not in run and run["status"] == "completed"
    assert public_run(None) == {}


def test_run_ids_are_url_encoded() -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.raw_path.decode())
        return httpx.Response(200, json={"run_id": "x", "status": "cancelled"})

    _client(handler).cancel_run("../health")
    assert paths == ["/v1/runs/..%2Fhealth"]


def test_wait_for_run_respects_the_client_deadline() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"run_id": "r", "status": "running"})

    now = [0.0]
    updates: list[str] = []
    run = _client(handler).wait_for_run(
        "r",
        deadline_seconds=1.0,
        poll_seconds=0.4,
        sleep=lambda seconds: now.__setitem__(0, now[0] + seconds),
        clock=lambda: now[0],
        on_update=lambda r: updates.append(r["status"]),
    )
    assert run["client_deadline_exceeded"] is True and run["status"] == "running"
    assert updates


def test_wait_for_run_returns_terminal_state() -> None:
    states = iter(["pending", "running", "completed"])

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"run_id": "r", "status": next(states)})

    run = _client(handler).wait_for_run("r", sleep=lambda _s: None)
    assert run["status"] == "completed" and "client_deadline_exceeded" not in run


def test_trace_rejects_malformed_payload() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=json.dumps({"run_id": "r", "trace": "nope"}))

    with pytest.raises(LabAPIError, match="malformed"):
        _client(handler).trace("r")


def test_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVIDENT_API_URL", "http://127.0.0.1:9/")
    monkeypatch.setenv("EVIDENT_API_KEY", f"  {KEY} ")
    client = LabClient.from_env()
    assert client.base_url == "http://127.0.0.1:9" and client.api_key == KEY and client.has_key
    monkeypatch.delenv("EVIDENT_API_KEY")
    assert not LabClient.from_env().has_key
