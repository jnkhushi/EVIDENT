from __future__ import annotations

from typing import Any

import httpx
import pytest

from evident import dashboard

RUN_ID = "a" * 32


def _request() -> httpx.Request:
    return httpx.Request("GET", "http://127.0.0.1/x")


def _response(status: int) -> httpx.Response:
    return httpx.Response(status, request=_request())


def _status_error(status: int) -> httpx.HTTPStatusError:
    return httpx.HTTPStatusError("boom", request=_request(), response=_response(status))


def _trace_record() -> dict[str, Any]:
    return {
        "execution_id": RUN_ID,
        "owner": "local",
        "request_id": "req-123",
        "scenario_id": "sec-credential-task",
        "arm": "coverage_verification",
        "seed": 1337,
        "agent": "investigation",
        "state": "COMPLETED",
        "started_at": "2026-01-01T00:00:01+00:00",
        "finished_at": "2026-01-01T00:00:02+00:00",
        "duration_ms": 1234.5,
        "error": None,
        "lifecycle": [
            {"kind": "COMPLETED", "timestamp": "2026-01-01T00:00:02+00:00", "data": {}},
            {"kind": "ACCEPTED", "timestamp": "2026-01-01T00:00:00+00:00", "data": {}},
            {"kind": "STARTED", "timestamp": "2026-01-01T00:00:00.500+00:00", "data": {}},
        ],
        "events": [
            {
                "tool": "scenario_sql",
                "timestamp": "2026-01-01T00:00:01+00:00",
                "input_meta": {"bytes": 42},
                "output_meta": {"bytes": 100, "abandoned": False},
                "attempt": 1,
                "duration_ms": 10.0,
                "outcome": "SUCCESS",
                "error_category": None,
                "retry_decision": "no_retry",
                "evidence_refs": ["e1"],
            },
            {
                "tool": "inference",
                "timestamp": "2026-01-01T00:00:01.500+00:00",
                "input_meta": {"backend": "fixture", "model": "fake"},
                "output_meta": {},
                "attempt": 1,
                "duration_ms": 50.0,
                "outcome": "SUCCESS",
                "error_category": None,
                "retry_decision": "no_retry",
                "evidence_refs": [],
            },
        ],
        "metrics": {"tool_calls": 2, "tool_successes": 2},
        "partial_evidence_ids": ["e1"],
        "verified_evidence_ids": ["e1"],
        "dropped_events": 0,
    }


def _trace_response() -> dict[str, Any]:
    """Body of GET /runs/{id}/trace exactly as the API returns it."""
    return {"run_id": RUN_ID, "trace": _trace_record()}


def _run_payload(trace_persisted: bool, trace_error: str | None = None) -> dict[str, Any]:
    return {
        "run_id": RUN_ID,
        "status": "completed",
        "result": {
            "execution": {
                "state": "COMPLETED",
                "started_at": "2026-01-01T00:00:01+00:00",
                "finished_at": "2026-01-01T00:00:02+00:00",
                "duration_ms": 1234.5,
                "trace_persisted": trace_persisted,
                "trace_error": trace_error,
                "metrics": {"tool_calls": 2},
            }
        },
    }


def test_safe_api_error_messages() -> None:
    assert (
        dashboard._safe_api_error(httpx.TimeoutException("boom", request=_request()))
        == "API request timed out."
    )
    assert dashboard._safe_api_error(_status_error(401)) == "Unauthorized or missing API key."
    assert dashboard._safe_api_error(_status_error(404)) == "Not found or unavailable."
    assert dashboard._safe_api_error(_status_error(429)) == "Rate limit exceeded."
    assert dashboard._safe_api_error(_status_error(500)) == "API request failed."
    assert dashboard._safe_api_error(httpx.HTTPError("boom")) == "API unavailable."
    assert (
        dashboard._safe_api_error(ValueError("Expecting value"))
        == "Trace unavailable (corrupt or malformed response)."
    )


def test_api_headers_do_not_leak_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EVIDENT_API_KEY", raising=False)
    assert dashboard._api_headers() == {}
    monkeypatch.setenv("EVIDENT_API_KEY", "test-key-12345678")
    assert dashboard._api_headers() == {"X-API-Key": "test-key-12345678"}


def test_trace_persistence_detection() -> None:
    assert dashboard._trace_persistence(_run_payload(True)) == (True, None)
    assert dashboard._trace_persistence(_run_payload(False, "storage_error")) == (
        False,
        "storage_error",
    )
    assert dashboard._trace_persistence({}) == (None, None)
    assert dashboard._trace_persistence(None) == (None, None)


def test_lifecycle_is_sorted_chronologically() -> None:
    record = _trace_record()
    events = dashboard._sorted_lifecycle(record)
    kinds = [event["kind"] for event in events]
    assert kinds == ["ACCEPTED", "STARTED", "COMPLETED"]
    timestamps = [event["timestamp"] for event in events]
    assert timestamps == sorted(timestamps)


def test_tool_events_extraction() -> None:
    record = _trace_record()
    events = dashboard._tool_events(record)
    assert [event["tool"] for event in events] == ["scenario_sql", "inference"]


def test_evidence_refs_deduped() -> None:
    record = _trace_record()
    assert dashboard._evidence_refs(record) == ["e1"]


def test_fetch_trace_missing_with_storage_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(path: str, timeout: float = 30.0) -> Any:
        if path == f"/runs/{RUN_ID}":
            return _run_payload(False, "storage_error")
        raise _status_error(404)

    monkeypatch.setattr(dashboard, "_get", fake_get)
    result = dashboard._fetch_trace(RUN_ID)
    assert result["run"] is not None
    assert result["trace"] is None
    assert result["error"] == "Trace was not persisted (storage_error)."


def test_fetch_trace_missing_generic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        dashboard, "_get", lambda path, timeout=30.0: (_ for _ in ()).throw(_status_error(404))
    )
    result = dashboard._fetch_trace(RUN_ID)
    assert result["run"] is None
    assert result["trace"] is None
    assert (
        result["error"]
        == "Trace unavailable (missing, expired, corrupt, oversized, or inaccessible)."
    )


def test_fetch_trace_corrupt_json(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(path: str, timeout: float = 30.0) -> Any:
        if path == f"/runs/{RUN_ID}":
            return _run_payload(True)
        raise ValueError("Expecting value")

    monkeypatch.setattr(dashboard, "_get", fake_get)
    result = dashboard._fetch_trace(RUN_ID)
    assert result["error"] == "Trace unavailable (corrupt or malformed response)."


def test_fetch_trace_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        dashboard,
        "_get",
        lambda path, timeout=30.0: (_ for _ in ()).throw(
            httpx.TimeoutException("boom", request=_request())
        ),
    )
    result = dashboard._fetch_trace(RUN_ID)
    assert result["error"] == "API request timed out."


def test_fetch_trace_unauthorized(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        dashboard, "_get", lambda path, timeout=30.0: (_ for _ in ()).throw(_status_error(401))
    )
    result = dashboard._fetch_trace(RUN_ID)
    assert result["error"] == "Unauthorized or missing API key."
    assert "not found" not in result["error"].lower()


class _FakeColumn:
    def __init__(self, fake: _FakeStreamlit) -> None:
        self._fake = fake

    def markdown(self, value: str) -> None:
        self._fake.calls.append(("markdown", value))

    def write(self, value: Any) -> None:
        self._fake.calls.append(("write", value))

    def metric(self, label: str, value: Any) -> None:
        self._fake.calls.append(("metric", label, value))


class _FakeStreamlit:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.session_state: dict[str, Any] = {}
        self.inputs: dict[str, str] = {}
        self.dataframes: list[Any] = []

    def subheader(self, value: str) -> None:
        self.calls.append(("subheader", value))

    def caption(self, value: str) -> None:
        self.calls.append(("caption", value))

    def info(self, value: str) -> None:
        self.calls.append(("info", value))

    def warning(self, value: str) -> None:
        self.calls.append(("warning", value))

    def error(self, value: str) -> None:
        self.calls.append(("error", value))

    def markdown(self, value: str) -> None:
        self.calls.append(("markdown", value))

    def text_input(self, label: str, key: str | None = None) -> str:
        return self.inputs.get(key, "")

    def button(self, label: str, key: str | None = None, **kwargs: Any) -> bool:
        return False

    def columns(self, count: int) -> list[_FakeColumn]:
        return [_FakeColumn(self) for _ in range(count)]

    def metric(self, label: str, value: Any) -> None:
        self.calls.append(("metric", label, value))

    def dataframe(self, df: Any, **kwargs: Any) -> None:
        self.dataframes.append(df)

    def spinner(self, *args: Any, **kwargs: Any) -> _FakeStreamlit:
        return self

    def __enter__(self) -> _FakeStreamlit:
        return self

    def __exit__(self, *args: Any) -> bool:
        return False


def _install_fake_st(monkeypatch: pytest.MonkeyPatch) -> _FakeStreamlit:
    fake = _FakeStreamlit()
    monkeypatch.setattr(dashboard, "st", fake)
    return fake


def test_render_lifecycle_is_chronological(monkeypatch: pytest.MonkeyPatch) -> None:
    st = _install_fake_st(monkeypatch)
    dashboard._render_lifecycle(_trace_record())
    df = st.dataframes[0]
    assert list(df["kind"]) == ["ACCEPTED", "STARTED", "COMPLETED"]
    assert any(
        "Step-level history is not persisted" in str(call[1])
        for call in st.calls
        if call[0] == "info"
    )


def test_render_tools_redacts_payloads(monkeypatch: pytest.MonkeyPatch) -> None:
    st = _install_fake_st(monkeypatch)
    dashboard._render_tools(_trace_record())
    df = st.dataframes[0]
    assert list(df["tool"]) == ["scenario_sql", "inference"]
    assert list(df["outcome"]) == ["SUCCESS", "SUCCESS"]
    assert list(df["evidence_refs"]) == ["e1", ""]
    assert not any("raw_outputs" in str(call) for call in st.calls)


def test_render_evidence_distinguishes_states(monkeypatch: pytest.MonkeyPatch) -> None:
    st = _install_fake_st(monkeypatch)
    dashboard._render_evidence(_trace_record())
    writes = [call[1] for call in st.calls if call[0] == "write"]
    assert "e1" in writes
    assert any(
        "not proof of verification" in str(call[1]) for call in st.calls if call[0] == "caption"
    )


def test_empty_history_message(monkeypatch: pytest.MonkeyPatch) -> None:
    st = _install_fake_st(monkeypatch)
    st.inputs["trace_run_id"] = ""
    dashboard._traces_tab(dashboard.Settings()) if hasattr(dashboard, "Settings") else None
    from evident.config import Settings

    st = _FakeStreamlit()
    monkeypatch.setattr(dashboard, "st", st)
    dashboard._traces_tab(Settings())
    assert any("No execution selected" in str(call[1]) for call in st.calls if call[0] == "info")


def test_fetch_trace_run_expired_trace_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_get(path: str, timeout: float = 30.0) -> Any:
        if path == f"/runs/{RUN_ID}":
            raise _status_error(404)
        if path == f"/runs/{RUN_ID}/trace":
            return _trace_response()
        raise _status_error(404)

    monkeypatch.setattr(dashboard, "_get", fake_get)
    result = dashboard._fetch_trace(RUN_ID)
    assert result["run"] is None
    assert result["trace"] is not None
    assert result["trace"]["execution_id"] == RUN_ID
    assert result["error"] is None


def test_fetch_trace_unwraps_api_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """The API returns {"run_id", "trace"}; the view must get the inner record."""

    def fake_get(path: str, timeout: float = 30.0) -> Any:
        if path == f"/runs/{RUN_ID}":
            return _run_payload(True)
        return _trace_response()

    monkeypatch.setattr(dashboard, "_get", fake_get)
    result = dashboard._fetch_trace(RUN_ID)
    assert result["error"] is None
    assert result["trace"] == _trace_record()
    assert "run_id" not in result["trace"]


@pytest.mark.parametrize(
    "body",
    [{"run_id": RUN_ID}, {"run_id": RUN_ID, "trace": "not-a-dict"}, ["not", "a", "dict"]],
)
def test_fetch_trace_rejects_malformed_wrapper(monkeypatch: pytest.MonkeyPatch, body: Any) -> None:
    def fake_get(path: str, timeout: float = 30.0) -> Any:
        if path == f"/runs/{RUN_ID}":
            return _run_payload(True)
        return body

    monkeypatch.setattr(dashboard, "_get", fake_get)
    result = dashboard._fetch_trace(RUN_ID)
    assert result["trace"] is None
    assert result["error"] == "Trace unavailable (malformed response)."


def test_load_trace_clears_when_run_id_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    from evident.config import Settings

    st = _FakeStreamlit()
    st.inputs["trace_run_id"] = "b" * 32
    st.session_state["trace_view"] = {"run": None, "trace": _trace_record(), "error": None}
    st.session_state["trace_loaded_id"] = RUN_ID
    monkeypatch.setattr(dashboard, "st", st)
    dashboard._traces_tab(Settings())

    assert "trace_view" not in st.session_state
    assert "trace_loaded_id" not in st.session_state
