"""Open demo (``EVIDENT_LAB_ACCESS=open``): only the access-code gate is skipped.

These tests pin the boundary: the setting is parsed fail-closed, and with it every other
public-mode control (curated SQL, budgets, loopback API with an in-memory key, the fixture
backend, run-ID isolation, forced public mode in the hosted entry point) still applies.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from evident.lab import gate, hosted, limits, policy

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_NOTICE = "Deterministic demonstration execution"


# --- parsing --------------------------------------------------------------------------------
@pytest.mark.parametrize("value", ["open", "OPEN", "  Open\n"])
def test_only_the_exact_value_opens_the_demo(value: str) -> None:
    assert gate.access_mode({gate.ACCESS_ENV_NAME: value}) == gate.ACCESS_OPEN


@pytest.mark.parametrize(
    "value", ["", "code", "true", "1", "yes", "opened", "open please", "o pen", "public", "none"]
)
def test_anything_else_keeps_the_gate(value: str) -> None:
    assert gate.access_mode({gate.ACCESS_ENV_NAME: value}) == gate.ACCESS_CODE


def test_default_is_the_gate() -> None:
    assert gate.access_mode({}) == gate.ACCESS_CODE
    assert gate.access_mode({}, lambda: {}) == gate.ACCESS_CODE


def test_secret_store_is_read_and_the_environment_wins() -> None:
    assert gate.access_mode({}, lambda: {gate.ACCESS_ENV_NAME: "open"}) == gate.ACCESS_OPEN
    env = {gate.ACCESS_ENV_NAME: "code"}
    assert gate.access_mode(env, lambda: {gate.ACCESS_ENV_NAME: "open"}) == gate.ACCESS_CODE


@pytest.mark.parametrize("raw", [True, 1, ["open"], {"open": True}, None])
def test_non_string_secret_values_keep_the_gate(raw: object) -> None:
    assert gate.access_mode({}, lambda: {gate.ACCESS_ENV_NAME: raw}) == gate.ACCESS_CODE


def test_unreadable_secret_store_keeps_the_gate() -> None:
    def broken() -> dict[str, str]:
        raise FileNotFoundError("no secrets.toml")

    assert gate.access_mode({}, broken) == gate.ACCESS_CODE


# --- the app ----------------------------------------------------------------------------------
@pytest.fixture
def public_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    monkeypatch.setenv("EVIDENT_LAB_MODE", "public")
    monkeypatch.delenv(gate.ENV_NAME, raising=False)
    monkeypatch.delenv(gate.ACCESS_ENV_NAME, raising=False)

    class Unavailable:
        def client(self) -> None:
            raise hosted.HostedAPIUnavailable("Embedded API disabled in this test.")

    monkeypatch.setattr(hosted, "shared_api", lambda: Unavailable())
    monkeypatch.setattr(gate, "THROTTLE", gate.AttemptThrottle())
    return monkeypatch


def _main_app() -> AppTest:
    def script() -> None:
        from evident.lab import app

        app.main()

    return AppTest.from_function(script, default_timeout=60)


def _opened(at: AppTest) -> bool:
    return "lab_pages" in at.session_state and any(FIXTURE_NOTICE in i.value for i in at.info)


def test_open_demo_shows_the_lab_without_a_code_or_hash(public_env: pytest.MonkeyPatch) -> None:
    public_env.setenv(gate.ACCESS_ENV_NAME, "open")
    at = _main_app().run()
    assert not at.exception
    assert _opened(at)
    assert not any(t.label == "Access code" for t in at.text_input)
    assert not any("not configured" in e.value for e in at.error)
    assert "lab_unlocked_at" not in at.session_state  # no unlock state is created


def test_open_demo_from_the_secret_store(public_env: pytest.MonkeyPatch) -> None:
    at = _main_app()
    at.secrets[gate.ACCESS_ENV_NAME] = "open"
    at.run()
    assert not at.exception
    assert _opened(at)


@pytest.mark.parametrize("value", ["", "true", "opne"])
def test_without_open_and_without_hash_the_lab_stays_closed(
    public_env: pytest.MonkeyPatch, value: str
) -> None:
    public_env.setenv(gate.ACCESS_ENV_NAME, value)
    at = _main_app().run()
    assert not at.exception
    assert any("not configured" in e.value for e in at.error)
    assert not _opened(at)
    assert not at.text_input


def test_code_mode_still_asks_for_the_code(public_env: pytest.MonkeyPatch) -> None:
    public_env.setenv(gate.ENV_NAME, gate.hash_access_code("x" * 16, iterations=200_000))
    public_env.setenv(gate.ACCESS_ENV_NAME, "code")
    at = _main_app().run()
    assert at.text_input[0].label == "Access code"
    assert not _opened(at)


def test_open_demo_keeps_public_mode_and_curated_sql(public_env: pytest.MonkeyPatch) -> None:
    public_env.setenv(gate.ACCESS_ENV_NAME, "open")
    assert policy.is_public()
    assert policy.lab_mode() == "restricted"
    assert not policy.may_execute("SELECT 1 AS x")
    assert not policy.may_execute("DROP TABLE runs")
    assert all(policy.may_execute(example.sql) for example in policy.EXAMPLES)


def test_open_demo_refuses_custom_sql_server_side(public_env: pytest.MonkeyPatch) -> None:
    public_env.setenv(gate.ACCESS_ENV_NAME, "open")

    def script() -> None:
        from evident.lab import app as lab_app
        from evident.lab.client import LabClient

        class Exploding(LabClient):
            def query(self, *args, **kwargs):  # type: ignore[override]
                raise AssertionError("custom SQL reached the API")

        lab_app._send_query(Exploding(base_url="http://127.0.0.1:9"), "s", "SELECT 1 AS x")

    at = AppTest.from_function(script, default_timeout=60).run()
    assert not at.exception
    assert any("Not sent" in e.value for e in at.error)


def test_open_demo_uses_public_budgets(public_env: pytest.MonkeyPatch) -> None:
    from evident.lab import app

    public_env.setenv(gate.ACCESS_ENV_NAME, "open")
    assert app._limiter() is app._LIMITERS["public"]
    assert app._LIMITERS["public"].budgets == limits.PUBLIC_BUDGETS
    public_env.setitem(app._LIMITERS, "public", limits.ActionLimiter({"demo": (2, 100)}))

    def script() -> None:
        import streamlit as st

        from evident.lab import app as lab_app

        st.session_state["results"] = [lab_app._permit("demo") for _ in range(3)]

    at = AppTest.from_function(script, default_timeout=60).run()
    assert at.session_state["results"] == [True, True, False]
    assert any("Usage limit reached" in w.value for w in at.warning)


def test_open_demo_ignores_inherited_api_url_and_key(public_env: pytest.MonkeyPatch) -> None:
    public_env.setenv(gate.ACCESS_ENV_NAME, "open")
    public_env.setenv("EVIDENT_API_URL", "https://api.example.invalid")
    public_env.setenv("EVIDENT_API_KEY", "inherited-key-must-not-be-used")

    def script() -> None:
        import streamlit as st

        from evident.lab import app as lab_app

        client = lab_app._client()
        st.session_state["client"] = (client.base_url, client.api_key)

    at = AppTest.from_function(script, default_timeout=60).run()
    assert not at.exception
    base_url, key = at.session_state["client"]
    assert base_url.startswith("http://127.0.0.1:")
    assert key != "inherited-key-must-not-be-used"


def test_open_demo_refuses_another_sessions_run_id(public_env: pytest.MonkeyPatch) -> None:
    public_env.setenv(gate.ACCESS_ENV_NAME, "open")

    def script() -> None:
        from evident.lab import app as lab_app

        lab_app.page_explorer()

    at = AppTest.from_function(script, default_timeout=60).run()
    run_id_box = next(t for t in at.text_input if "run ID" in t.label)
    run_id_box.set_value("run-started-by-someone-else").run()
    assert not at.exception
    assert any("only the runs started in this browser session" in e.value for e in at.error)


def test_hosted_api_keeps_the_fixture_backend_and_drops_access_settings(tmp_path: Path) -> None:
    parent = {
        "EVIDENT_BACKEND": "llama",
        "EVIDENT_ENV": "production",
        "EVIDENT_API_HOST": "0.0.0.0",  # noqa: S104 - an inherited value that must be overridden
        gate.ACCESS_ENV_NAME: "open",
        gate.ENV_NAME: "pbkdf2_sha256$600000$c2FsdA$ZGVyaXZlZA",
        "EVIDENT_API_KEY": "inherited",
    }
    env = hosted.hosted_api_environment(
        parent,
        digest=hashlib.sha256(b"k").hexdigest(),
        port=8123,
        data_dir=tmp_path / "data",
        dataset_dir=tmp_path / "ds",
        tool_timeout=hosted.hosted_tool_timeout(),
    )
    assert env["EVIDENT_BACKEND"] == "fixture"
    assert env["EVIDENT_ENV"] == "development"
    assert env["EVIDENT_API_HOST"] == "127.0.0.1"
    assert env["EVIDENT_API_DOCS_ENABLED"] == "false"
    for name in (gate.ACCESS_ENV_NAME, gate.ENV_NAME, "EVIDENT_API_KEY"):
        assert name not in env


def test_hosted_entry_point_forces_public_mode_in_an_open_demo(
    public_env: pytest.MonkeyPatch,
) -> None:
    public_env.setenv("EVIDENT_LAB_MODE", "local")  # ignored by streamlit_app.py
    public_env.setenv("EVIDENT_LAB_ROOT", str(ROOT))
    public_env.setenv(gate.ACCESS_ENV_NAME, "open")
    at = AppTest.from_file("../../streamlit_app.py", default_timeout=60).run()
    assert not at.exception
    assert _opened(at)  # the fixture notice is shown only in public mode
    assert policy.is_public()
