"""Server-side per-visitor budgets in the public lab: requests, lookups, polling, cancel.

These run the real app code in Streamlit's test harness (which runs the script in this process,
as the Streamlit server would) against a fake API transport that records every request that
actually leaves the client. Nothing here depends on a browser respecting disabled controls.
"""

from __future__ import annotations

import time
from typing import Any

import httpx
import pytest
from streamlit.testing.v1 import AppTest

from evident.lab import gate, hosted, limits
from evident.lab.client import LabAPIError, LabClient

BIG = (10_000, 100_000)


class FakeAPI:
    """Stands in for the hosted API supervisor; records the requests that were sent."""

    def __init__(self) -> None:
        self.requests: list[tuple[str, str]] = []
        self.status: dict[str, str] = {}  # run_id -> status reported (default "running")

    def _handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requests.append((request.method, path))
        if path == "/v1/health":
            return httpx.Response(200, json={"status": "ok"})
        if request.method == "DELETE":
            return httpx.Response(200, json={"status": "cancelling"})
        if path.endswith("/trace"):
            return httpx.Response(200, json={"trace": {"lifecycle": []}})
        if path.startswith("/v1/runs/"):
            run_id = path.rsplit("/", 1)[1]
            status = self.status.get(run_id, "running")
            return httpx.Response(200, json={"run_id": run_id, "status": status})
        return httpx.Response(404, json={"detail": "not found"})

    def client(self) -> LabClient:
        http = httpx.Client(transport=httpx.MockTransport(self._handle), base_url="http://fake")
        return LabClient(base_url="http://fake", api_key="test-key", http=http)

    def sent(self, method: str | None = None, prefix: str = "") -> int:
        return sum(
            1 for m, p in self.requests if (method is None or m == method) and p.startswith(prefix)
        )


@pytest.fixture
def fake_api(monkeypatch: pytest.MonkeyPatch) -> FakeAPI:
    from evident.lab import app

    api = FakeAPI()
    monkeypatch.setenv("EVIDENT_LAB_MODE", "public")
    monkeypatch.setattr(hosted, "shared_api", lambda: api)
    monkeypatch.setattr(gate, "THROTTLE", gate.AttemptThrottle())
    # Fresh limiters per test, generous unless a test narrows one budget.
    monkeypatch.setitem(
        app._LIMITERS, "public", limits.ActionLimiter(dict.fromkeys(limits.PUBLIC_BUDGETS, BIG))
    )
    return api


def _set_budget(monkeypatch: pytest.MonkeyPatch, **budgets: tuple[int, int]) -> None:
    from evident.lab import app

    merged = dict.fromkeys(limits.PUBLIC_BUDGETS, BIG) | budgets
    monkeypatch.setitem(app._LIMITERS, "public", limits.ActionLimiter(merged))


def _active(run_id: str, age: float = 0.0) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "kind": "async",
        "scenario_id": "s",
        "arm": "structured",
        "seed": 1,
        "status": "running",
        "submitted": "00:00:00",
        "submitted_at": time.monotonic() - age,
    }


def test_home_cards_escape_text_from_the_api(
    fake_api: FakeAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The home page's cards are raw HTML; API-supplied text must not become markup."""
    from evident.lab import app

    payload = '<img src=x onerror="alert(1)">'
    monkeypatch.setattr(app, "_api_status", lambda: (False, payload))

    def script() -> None:
        from evident.lab import app as lab_app

        lab_app.page_home()

    at = AppTest.from_function(script, default_timeout=60).run()
    assert not at.exception
    rendered = " ".join(m.value for m in at.markdown)
    assert "<img" not in rendered
    assert "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;" in rendered

    # Scenario domains reported by the API are escaped too.
    monkeypatch.setattr(app, "_api_status", lambda: (True, "Connected"))
    monkeypatch.setattr(
        app, "_scenarios", lambda: ([{"scenario_id": "s", "domain": "<b>x</b>"}], None)
    )
    at = AppTest.from_function(script, default_timeout=60).run()
    assert not at.exception
    rendered = " ".join(m.value for m in at.markdown)
    assert "<b>x</b>" not in rendered and "&lt;b&gt;x&lt;/b&gt;" in rendered


def test_raw_html_helpers_escape_every_argument(fake_api: FakeAPI) -> None:
    """_card, _number_card and the experiment tags are raw HTML; no argument may become markup."""
    from evident.lab import app

    payload = "<script>alert(1)</script>"

    def script() -> None:  # AppTest runs only this function's source: no closures
        from evident.lab import app as lab_app

        payload = "<script>alert(1)</script>"
        lab_app._card(payload, payload)
        lab_app._number_card(payload, payload, payload)
        lab_app._number_card("NO-GO", "label", "provenance", alarm=True)

    at = AppTest.from_function(script, default_timeout=60).run()
    assert not at.exception
    rendered = [m.value for m in at.markdown]
    assert all("<script>" not in value for value in rendered)
    assert sum(value.count("&lt;script&gt;") for value in rendered) == 5
    # The alarm style is still applied to the (escaped) value.
    assert '<span style="color:#ff8a8a">NO-GO</span>' in rendered[-1]
    assert app.html.escape(payload) not in rendered[-1]


# --- building blocks ----------------------------------------------------------------------
def test_acquire_many_is_all_or_nothing() -> None:
    limiter = limits.ActionLimiter({"a": (5, 50), "b": (1, 50)})
    assert limiter.acquire_many("s", {"a": 1, "b": 1}) == 0
    assert limiter.acquire_many("s", {"a": 1, "b": 1}) > 0  # b is spent: a is not charged
    assert limiter.acquire_many("s", {"a": 4}) == 0  # all of a's remaining budget is intact
    with pytest.raises(KeyError):
        limiter.acquire("s", "unknown")


def test_client_meter_refuses_without_sending() -> None:
    api = FakeAPI()
    client = api.client()
    client.meter = lambda: 12.0
    with pytest.raises(LabAPIError) as caught:
        client.health()
    assert caught.value.status == 429
    assert "Usage limit" in caught.value.message
    assert api.requests == []
    client.meter = lambda: 0.0
    client.health()
    assert api.sent() == 1


# --- in the app ---------------------------------------------------------------------------
def test_every_api_request_is_charged_to_the_session(
    fake_api: FakeAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_budget(monkeypatch, api=(3, 100))

    def script() -> None:
        import streamlit as st

        from evident.lab import app
        from evident.lab.client import LabAPIError

        outcomes = []
        for _ in range(5):
            try:
                app._client().get_run("r1")
                outcomes.append(200)
            except LabAPIError as exc:
                outcomes.append(exc.status)
        st.session_state["outcomes"] = outcomes

    at = AppTest.from_function(script, default_timeout=60).run()
    assert not at.exception
    assert at.session_state["outcomes"] == [200, 200, 200, 429, 429]
    assert fake_api.sent() == 3  # refused requests never left the server
    # A second browser session has its own budget.
    other = AppTest.from_function(script, default_timeout=60).run()
    assert other.session_state["outcomes"][:3] == [200, 200, 200]


def test_health_check_is_reused_across_reruns(fake_api: FakeAPI) -> None:
    def script() -> None:
        from evident.lab import app

        for _ in range(5):
            app._api_status()

    at = AppTest.from_function(script, default_timeout=60).run()
    at.run()
    assert not at.exception
    assert fake_api.sent("GET", "/v1/health") == 1


def test_polling_interval_lifetime_and_budget_are_enforced_server_side(
    fake_api: FakeAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_budget(monkeypatch, poll=(3, 100))

    def script() -> None:
        from evident.lab import app

        client = app._client()
        # A client could ask for reruns as fast as it likes; the server polls at its own pace.
        for _ in range(5):
            app._refresh_active(client)

    at = AppTest.from_function(script, default_timeout=60)
    at.session_state["lab_runs"] = [
        _active("young-1"),
        _active("young-2"),
        _active("stale", age=limits.MAX_POLL_SECONDS + 60),
        {**_active("done"), "status": "completed"},
    ]
    at.run()
    assert not at.exception
    polled = {p.rsplit("/", 1)[1] for m, p in fake_api.requests if m == "GET"}
    assert polled == {"young-1", "young-2"}  # not the stale run, not the finished one
    assert fake_api.sent("GET", "/v1/runs/") == 2  # once each, despite five refresh calls
    stale = next(e for e in at.session_state["lab_runs"] if e["run_id"] == "stale")
    assert "Automatic refresh stopped" in stale["note"]

    # Next poll after the interval: 2 more polls would exceed the budget of 3, so it pauses.
    at.session_state["lab_last_poll"] = time.monotonic() - 60
    at.run()
    assert fake_api.sent("GET", "/v1/runs/") == 2
    assert at.session_state["lab_poll_paused"] is True


def test_monitor_pauses_auto_refresh_when_the_poll_budget_is_spent(
    fake_api: FakeAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_budget(monkeypatch, poll=(1, 100))

    def script() -> None:
        from evident.lab import app

        app._run_monitor()

    at = AppTest.from_function(script, default_timeout=60)
    at.session_state["lab_runs"] = [_active("young-1"), _active("young-2")]  # costs 2 > 1
    at.run()
    assert not at.exception
    assert at.session_state["lab_poll_paused"] is True
    assert any("Automatic refresh is paused" in c.value for c in at.caption)
    assert fake_api.sent("GET", "/v1/runs/") == 0


def test_explorer_refuses_run_ids_from_other_sessions(fake_api: FakeAPI) -> None:
    def script() -> None:
        from evident.lab import app

        app.page_explorer()

    at = AppTest.from_function(script, default_timeout=60)
    at.session_state["lab_runs"] = [{**_active("mine"), "status": "completed"}]
    at.run()
    before = fake_api.sent("GET", "/v1/runs/")
    at.text_input[0].set_value("someone-elses-run-id").run()
    assert not at.exception
    assert any("only the runs started in this browser session" in e.value for e in at.error)
    assert not any("someone-elses" in p for _, p in fake_api.requests)
    assert fake_api.sent("GET", "/v1/runs/") == before


def test_explorer_lookups_are_budgeted(fake_api: FakeAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    _set_budget(monkeypatch, lookup=(2, 100))

    def script() -> None:
        from evident.lab import app

        app.page_explorer()

    at = AppTest.from_function(script, default_timeout=60)
    at.session_state["lab_runs"] = [_active("r1")]
    at.run()  # a running run is not cached, so every rerun of the page looks it up again
    at.run()
    assert fake_api.sent("GET", "/v1/runs/r1") == 2
    at.run()  # the lookup budget is spent: nothing more is sent
    assert not at.exception
    assert fake_api.sent("GET", "/v1/runs/") == 2
    assert any("Usage limit reached" in w.value for w in at.warning)


def test_cancel_is_rechecked_and_budgeted_server_side(
    fake_api: FakeAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    _set_budget(monkeypatch, cancel=(1, 100))

    def script() -> None:
        from evident.lab import app

        app._run_monitor()

    # The button was enabled when drawn, but the run finished before the click arrived (or the
    # click was forged): the server re-checks and sends no DELETE.
    at = AppTest.from_function(script, default_timeout=60)
    at.session_state["lab_runs"] = [_active("done")]
    at.run()
    assert not at.button(key="monitor_cancel").disabled
    fake_api.status["done"] = "completed"
    at.session_state["lab_runs"] = [{**_active("done"), "status": "completed"}]
    at.button(key="monitor_cancel").click().run()
    assert not at.exception
    assert fake_api.sent("DELETE") == 0

    # An active run: the first cancel is sent, the second is over this session's budget.
    at = AppTest.from_function(script, default_timeout=60)
    at.session_state["lab_runs"] = [_active("live")]
    at.run()
    at.button(key="monitor_cancel").click().run()
    at.button(key="monitor_cancel").click().run()
    assert not at.exception
    assert fake_api.sent("DELETE") == 1
    assert any("Usage limit reached" in w.value for w in at.warning)
