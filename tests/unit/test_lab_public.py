"""Public-mode controls: access-code gate, throttling, usage limits, hosted API settings."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from evident.api.security import key_digest
from evident.config.settings import Settings
from evident.lab import gate, hosted, limits, policy

CODE = "correct-horse-battery-staple"
ROOT = Path(__file__).resolve().parents[2]


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture(scope="module")
def code_hash() -> str:
    return gate.hash_access_code(CODE, iterations=gate.MIN_ITERATIONS)


# --- hashing ------------------------------------------------------------------------------
def test_hash_round_trip_and_rejections(code_hash: str) -> None:
    assert code_hash.startswith("pbkdf2_sha256$")
    assert CODE not in code_hash
    assert gate.verify_access_code(CODE, code_hash)
    assert not gate.verify_access_code(CODE + "x", code_hash)
    assert not gate.verify_access_code("", code_hash)
    assert not gate.verify_access_code("a" * (gate.MAX_CODE_LENGTH + 1), code_hash)
    # A fresh salt each time: two hashes of one code differ, and both verify.
    other = gate.hash_access_code(CODE, iterations=gate.MIN_ITERATIONS)
    assert other != code_hash and gate.verify_access_code(CODE, other)


def test_hash_matches_reference_pbkdf2() -> None:
    salt = bytes(range(16))
    encoded = gate.hash_access_code(CODE, iterations=gate.MIN_ITERATIONS, salt=salt)
    parsed = gate.parse_hash(encoded)
    assert parsed is not None and parsed.salt == salt
    assert parsed.derived == hashlib.pbkdf2_hmac("sha256", CODE.encode(), salt, 200_000)


@pytest.mark.parametrize("code", ["short", "x" * 11, "y" * (gate.MAX_CODE_LENGTH + 1)])
def test_hash_refuses_bad_code_length(code: str) -> None:
    with pytest.raises(ValueError):
        gate.hash_access_code(code)


def test_hash_refuses_weak_iterations() -> None:
    with pytest.raises(ValueError):
        gate.hash_access_code(CODE, iterations=1_000)


@pytest.mark.parametrize(
    "encoded",
    [
        "",
        "plaintext-code",
        "sha256$1$abc$def",
        "pbkdf2_sha256$notanumber$AAAA$AAAA",
        "pbkdf2_sha256$1000$" + "A" * 22 + "$" + "A" * 43,  # too few iterations
        "pbkdf2_sha256$600000$AAAA$" + "A" * 43,  # salt too short
        "pbkdf2_sha256$600000$" + "A" * 22 + "$AAAA",  # wrong digest length
    ],
)
def test_malformed_or_weak_hashes_are_refused(encoded: str) -> None:
    assert gate.parse_hash(encoded) is None
    assert not gate.verify_access_code(CODE, encoded)
    assert gate.configured_hash({gate.ENV_NAME: encoded}) is None


def test_configured_hash_sources(code_hash: str) -> None:
    assert gate.configured_hash({gate.ENV_NAME: f"  {code_hash}\n"}) == code_hash
    assert gate.configured_hash({}) is None
    assert gate.configured_hash({}, lambda: {gate.ENV_NAME: code_hash}) == code_hash

    def missing_secrets() -> dict[str, str]:
        raise FileNotFoundError("no secrets.toml")

    assert gate.configured_hash({}, missing_secrets) is None
    # The environment wins over the secret store.
    other = gate.hash_access_code(CODE + "!", iterations=gate.MIN_ITERATIONS)
    assert gate.configured_hash({gate.ENV_NAME: other}, lambda: {gate.ENV_NAME: code_hash}) == other


# --- failure throttling -------------------------------------------------------------------
def _fail(throttle: gate.AttemptThrottle, session: str) -> gate.Admission:
    """One wrong-code attempt, as the gate makes it: admit, then record the failure."""
    admission = throttle.admit(session)
    if admission.wait == 0:
        throttle.record_failure(session)
    return admission


def test_session_lockout_escalates_and_recovers() -> None:
    clock = Clock()
    throttle = gate.AttemptThrottle(clock=clock)
    for _ in range(gate.SESSION_FAILURES):
        assert _fail(throttle, "s1").wait == 0
    locked = throttle.admit("s1")
    assert locked.reason == "session"
    assert locked.wait == pytest.approx(gate.LOCKOUT_SECONDS)
    assert throttle.admit("s2").wait == 0  # other sessions are not locked by s1
    clock.now += gate.LOCKOUT_SECONDS + 1
    for _ in range(gate.SESSION_FAILURES):
        assert _fail(throttle, "s1").wait == 0
    # The second lockout is twice as long; later ones are capped.
    assert throttle.admit("s1").wait == pytest.approx(2 * gate.LOCKOUT_SECONDS)
    for _ in range(8):
        clock.now += gate.MAX_LOCKOUT_SECONDS + 1
        for _ in range(gate.SESSION_FAILURES):
            _fail(throttle, "s1")
    assert throttle.admit("s1").wait <= gate.MAX_LOCKOUT_SECONDS


def test_success_clears_session_failures() -> None:
    throttle = gate.AttemptThrottle(clock=Clock())
    for _ in range(gate.SESSION_FAILURES - 1):
        _fail(throttle, "s1")
    assert throttle.admit("s1").wait == 0
    throttle.record_success("s1")
    _fail(throttle, "s1")
    assert throttle.admit("s1").wait == 0


def test_refused_attempts_reserve_nothing() -> None:
    clock = Clock()
    throttle = gate.AttemptThrottle(clock=clock)
    for _ in range(gate.SESSION_FAILURES):
        _fail(throttle, "s1")
    tokens = throttle.retry.tokens
    for _ in range(50):  # hammering while locked out
        assert throttle.admit("s1").reason == "session"
    assert throttle.retry.tokens == tokens


def test_one_visitor_repeating_wrong_codes_cannot_lock_out_others() -> None:
    """The denial-of-service the old fixed global window allowed: 30 failures from anyone
    blocked every visitor for five minutes."""
    clock = Clock()
    throttle = gate.AttemptThrottle(clock=clock)
    # One attacker session, hammering for an hour (one request per second, reloads ignored).
    for _ in range(3600):
        _fail(throttle, "attacker")
        clock.now += 1
    # A new visitor gets in at once...
    assert throttle.admit("visitor").wait == 0
    # ...and so do the next several new visitors arriving together.
    assert all(throttle.admit(f"v{i}").wait == 0 for i in range(gate.FIRST_BURST - 1))


def test_many_new_sessions_cannot_drain_the_retry_lane() -> None:
    clock = Clock()
    throttle = gate.AttemptThrottle(clock=clock)
    # Every first attempt from new sessions fails, exhausting the first-attempt bucket.
    first = [_fail(throttle, f"new-{i}") for i in range(gate.FIRST_BURST + 5)]
    assert all(a.wait == 0 for a in first[: gate.FIRST_BURST])
    assert all(a.reason == "busy" for a in first[gate.FIRST_BURST :])
    # A visitor who mistyped once can still retry: that uses the separate retry bucket.
    assert throttle.admit("new-0").wait == 0
    # A refused new visitor waits for one refill interval at most, not a long blackout.
    assert 0 < throttle.admit("late").wait <= gate.FIRST_INTERVAL_SECONDS


def test_global_guessing_rate_stays_bounded() -> None:
    """Brute-force bound: at most FIRST_BURST + RETRY_BURST at once, then ~6 per minute,
    however attempts are spread over sessions (here, a new session per guess plus retries)."""
    clock = Clock()
    throttle = gate.AttemptThrottle(clock=clock)
    admitted = 0
    for step in range(3600):  # one hour, ten attempts per second from fresh sessions
        for index in range(10):
            session = f"s{step}-{index}"
            if _fail(throttle, session).wait == 0:
                admitted += 1
            if _fail(throttle, session).wait == 0:  # and an immediate retry
                admitted += 1
        clock.now += 1
    per_minute = 60 / gate.FIRST_INTERVAL_SECONDS + 60 / gate.RETRY_INTERVAL_SECONDS
    assert per_minute == 6
    assert admitted <= gate.FIRST_BURST + gate.RETRY_BURST + 60 * per_minute + 2


def test_session_table_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gate, "MAX_TRACKED_SESSIONS", 50)
    clock = Clock()
    throttle = gate.AttemptThrottle(clock=clock, first=gate.TokenBucket(10_000, 0.001))
    for index in range(200):
        _fail(throttle, f"s{index}")
    clock.now += gate.MAX_LOCKOUT_SECONDS + 1
    throttle.admit("trigger")
    assert len(throttle._sessions) <= 51  # noqa: SLF001


# --- usage limits -------------------------------------------------------------------------
def test_action_limiter_per_session_and_global() -> None:
    clock = Clock()
    limiter = limits.ActionLimiter({"run": (3, 5)}, window=60.0, clock=clock)
    assert limiter.acquire("a", "run", 2) == 0
    assert limiter.acquire("a", "run", 2) > 0  # would exceed a's budget of 3: nothing recorded
    assert limiter.acquire("a", "run", 1) == 0
    assert limiter.acquire("a", "run") > 0
    assert limiter.acquire("b", "run", 2) == 0
    assert limiter.acquire("c", "run") > 0  # global budget of 5 is spent
    clock.now += 61
    assert limiter.acquire("a", "run", 3) == 0


def test_public_budgets_are_bounded() -> None:
    for action in ("run", "query", "demo", "lookup", "cancel"):
        per_session, global_limit = limits.PUBLIC_BUDGETS[action]
        assert 0 < per_session <= global_limit <= 1_000, action
    for action, (per_session, global_limit) in limits.PUBLIC_BUDGETS.items():
        assert 0 < per_session <= global_limit, action
    # The request backstop stays under the API's shared-key limit over the same window.
    api_limit = int(hosted.HOSTED_API_SETTINGS["EVIDENT_RATE_LIMIT_PER_MINUTE"])
    assert limits.PUBLIC_BUDGETS["api"][1] < api_limit * limits.WINDOW_SECONDS / 60
    assert set(limits.PUBLIC_BUDGETS) == set(limits.LOCAL_BUDGETS)


# --- modes --------------------------------------------------------------------------------
def test_public_mode_is_restricted(monkeypatch: pytest.MonkeyPatch) -> None:
    for value in ("public", "shared", " PUBLIC "):
        monkeypatch.setenv("EVIDENT_LAB_MODE", value)
        assert policy.is_public() and policy.lab_mode() == "restricted"
        assert not policy.may_execute("SELECT source FROM evidence")
        assert policy.may_execute(policy.get_example("drop").sql)
    for value in ("local", "restricted", ""):
        monkeypatch.setenv("EVIDENT_LAB_MODE", value)
        assert not policy.is_public()


# --- hosted API environment ---------------------------------------------------------------
def test_hosted_api_environment_is_loopback_fixture_and_digest_only(tmp_path: Path) -> None:
    key = "k" * 43
    parent = {
        "PATH": "/usr/bin",
        "EVIDENT_API_KEY": "inherited-secret",
        "EVIDENT_API_KEYS": "a,b",
        "EVIDENT_API_KEYS_FILE": "/somewhere",
        "EVIDENT_API_HOST": "0.0.0.0",  # noqa: S104 - the value being overridden
        "EVIDENT_ENV": "production",
        "EVIDENT_BACKEND": "llama",
        "EVIDENT_TLS_CERTFILE": "/cert.pem",
        "EVIDENT_TRUSTED_PROXIES": "10.0.0.0/8",
        "EVIDENT_API_DOCS_ENABLED": "true",
        "EVIDENT_TOOL_WORKER_MEMORY_MB": "256",
        gate.ENV_NAME: "pbkdf2_sha256$600000$salt$hash",
    }
    env = hosted.hosted_api_environment(
        parent,
        digest=key_digest(key),
        port=40123,
        data_dir=tmp_path,
        dataset_dir=ROOT / "data" / "synthetic",
        tool_timeout=5.0,
    )
    assert env["EVIDENT_API_HOST"] == "127.0.0.1"
    assert env["EVIDENT_ENV"] == "development"
    assert env["EVIDENT_BACKEND"] == "fixture"
    assert env["EVIDENT_TOOL_ISOLATION"] == "process"
    assert env["EVIDENT_API_DOCS_ENABLED"] == "false"
    assert env["EVIDENT_API_KEY_SHA256"] == key_digest(key)
    assert key not in env.values()
    for dropped in (
        "EVIDENT_API_KEY",
        "EVIDENT_API_KEYS",
        "EVIDENT_API_KEYS_FILE",
        "EVIDENT_TLS_CERTFILE",
        "EVIDENT_TRUSTED_PROXIES",
        "EVIDENT_TOOL_WORKER_MEMORY_MB",
        gate.ENV_NAME,
    ):
        assert dropped not in env
    for name, value in hosted.HOSTED_API_SETTINGS.items():
        assert env[name] == value
    assert str(tmp_path) in env["EVIDENT_DB_PATH"]
    assert str(tmp_path) in env["EVIDENT_TRACE_STORE_DIR"]


def test_hosted_settings_are_valid_and_tighter_than_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = hosted.hosted_api_environment(
        {},
        digest=key_digest("k" * 43),
        port=40123,
        data_dir=tmp_path,
        dataset_dir=ROOT / "data" / "synthetic",
        tool_timeout=hosted.hosted_tool_timeout(),
    )
    for name, value in env.items():
        if name.startswith("EVIDENT_"):
            monkeypatch.setenv(name, value)
    settings = Settings(_env_file=None)
    defaults = Settings.model_fields
    assert settings.rate_limit_per_minute > 0 and settings.auth_failure_limit_per_minute > 0
    assert settings.max_request_bytes < defaults["max_request_bytes"].default
    assert settings.job_max_concurrent <= defaults["job_max_concurrent"].default
    # Not lowered: on Linux this is RLIMIT_DATA and a warmed-up worker needs ~509 MB.
    assert settings.tool_worker_memory_mb == defaults["tool_worker_memory_mb"].default
    assert "EVIDENT_TOOL_WORKER_MEMORY_MB" not in env
    assert settings.trace_retention_files < defaults["trace_retention_files"].default
    assert settings.tool_timeout_seconds <= settings.execution_deadline_seconds


@pytest.mark.parametrize(("raw", "expected"), [("", 5.0), ("2", 2.0), ("999", 30.0), ("x", 5.0)])
def test_hosted_tool_timeout_is_clamped(
    raw: str, expected: float, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EVIDENT_LAB_TOOL_TIMEOUT_SECONDS", raw)
    assert hosted.hosted_tool_timeout() == expected


# --- the gate in the running app ----------------------------------------------------------
def _main_app() -> AppTest:
    def script() -> None:
        from evident.lab import app

        app.main()

    return AppTest.from_function(script, default_timeout=60)


@pytest.fixture
def public_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    monkeypatch.setenv("EVIDENT_LAB_MODE", "public")
    monkeypatch.delenv(gate.ENV_NAME, raising=False)
    # Pages must not start a real API in these tests: the supervisor reports it unavailable.

    class Unavailable:
        def client(self) -> None:
            raise hosted.HostedAPIUnavailable("Embedded API disabled in this test.")

    monkeypatch.setattr(hosted, "shared_api", lambda: Unavailable())
    monkeypatch.setattr(gate, "THROTTLE", gate.AttemptThrottle())
    return monkeypatch


def test_public_mode_without_configured_hash_fails_closed(public_env: pytest.MonkeyPatch) -> None:
    at = _main_app().run()
    assert not at.exception
    assert any("not configured" in e.value for e in at.error)
    assert not at.text_input  # no code entry, no pages
    assert not at.tabs and not at.dataframe


def test_public_mode_gate_rejects_then_accepts(
    public_env: pytest.MonkeyPatch, code_hash: str
) -> None:
    public_env.setenv(gate.ENV_NAME, code_hash)
    at = _main_app().run()
    assert not at.exception
    assert at.text_input[0].label == "Access code"
    assert not at.dataframe
    at.text_input[0].set_value("wrong-code-but-long-enough")
    at.button[0].click().run()
    assert any("not valid" in e.value for e in at.error)
    assert "lab_unlocked_at" not in at.session_state
    at.text_input[0].set_value(CODE)
    at.button[0].click().run()
    assert not at.exception
    assert "lab_unlocked_at" in at.session_state
    assert any("Deterministic demonstration execution" in i.value for i in at.info)
    assert any("Embedded API disabled" in c.value for c in at.caption)


def test_public_mode_gate_locks_out_repeated_failures(
    public_env: pytest.MonkeyPatch, code_hash: str
) -> None:
    public_env.setenv(gate.ENV_NAME, code_hash)
    at = _main_app().run()
    for _ in range(gate.SESSION_FAILURES):
        at.text_input[0].set_value("wrong-code-but-long-enough")
        at.button[0].click().run()
    at.text_input[0].set_value(CODE)  # even the right code waits out the lockout
    at.button[0].click().run()
    assert any("Too many attempts" in e.value for e in at.error)
    assert "lab_unlocked_at" not in at.session_state


def test_locked_out_visitor_does_not_block_another_visitor(
    public_env: pytest.MonkeyPatch, code_hash: str
) -> None:
    public_env.setenv(gate.ENV_NAME, code_hash)
    attacker = _main_app().run()
    for _ in range(gate.SESSION_FAILURES + 3):
        attacker.text_input[0].set_value("wrong-code-but-long-enough")
        attacker.button[0].click().run()
    assert any("Too many attempts" in e.value for e in attacker.error)
    visitor = _main_app().run()  # a separate browser session
    visitor.text_input[0].set_value(CODE)
    visitor.button[0].click().run()
    assert not visitor.exception
    assert "lab_unlocked_at" in visitor.session_state


def test_busy_gate_refuses_without_hashing(public_env: pytest.MonkeyPatch, code_hash: str) -> None:
    public_env.setenv(gate.ENV_NAME, code_hash)
    drained = gate.TokenBucket(1, 3600.0)
    drained.take(0.0)
    frozen = gate.AttemptThrottle(first=drained, clock=lambda: 0.0)
    public_env.setattr(gate, "THROTTLE", frozen)

    def no_hashing(*_args: object) -> bool:
        raise AssertionError("a refused attempt must not run PBKDF2")

    public_env.setattr(gate, "verify_access_code", no_hashing)
    at = _main_app().run()
    at.text_input[0].set_value(CODE)
    at.button[0].click().run()
    assert not at.exception
    assert any("Many sign-in attempts" in e.value for e in at.error)
    assert "lab_unlocked_at" not in at.session_state


def test_session_budget_is_enforced_in_the_app(public_env: pytest.MonkeyPatch) -> None:
    from evident.lab import app

    public_env.setitem(app._LIMITERS, "public", limits.ActionLimiter({"demo": (2, 100)}))

    def script() -> None:
        import streamlit as st

        from evident.lab import app as lab_app

        st.session_state["results"] = [lab_app._permit("demo") for _ in range(3)]

    at = AppTest.from_function(script, default_timeout=60).run()
    assert at.session_state["results"] == [True, True, False]
    assert any("Usage limit reached" in w.value for w in at.warning)


def test_custom_sql_is_refused_server_side_in_public_mode(public_env: pytest.MonkeyPatch) -> None:
    # A forged click on the disabled button must still not send custom SQL.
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


def test_hosted_entry_point_forces_public_mode(
    public_env: pytest.MonkeyPatch,
) -> None:
    public_env.setenv("EVIDENT_LAB_MODE", "local")  # ignored by streamlit_app.py
    public_env.setenv("EVIDENT_LAB_ROOT", str(ROOT))
    from streamlit import config

    previous = config.get_option("client.showErrorDetails")
    # Simulate Community Cloud's forced legacy value, which Streamlit treats as "stacktrace".
    config.set_option("client.showErrorDetails", False)
    try:
        at = AppTest.from_file("../../streamlit_app.py", default_timeout=60).run()
        assert config.get_option("client.showErrorDetails") == "none"
    finally:
        config.set_option("client.showErrorDetails", previous)
    assert not at.exception
    assert any("not configured" in e.value for e in at.error)
    assert not at.text_input


def test_hosted_entry_point_refuses_without_installed_package(
    public_env: pytest.MonkeyPatch,
) -> None:
    # SQL workers run with `python -I` and cannot use a src/ path, so a missing package must
    # close the lab instead of serving one whose SQL tools all fail (seen on Linux).
    import importlib.util

    real_find_spec = importlib.util.find_spec

    def find_spec(name: str, *args, **kwargs):  # type: ignore[no-untyped-def]
        return None if name == "evident" else real_find_spec(name, *args, **kwargs)

    public_env.setenv("EVIDENT_LAB_ROOT", str(ROOT))
    public_env.setattr(importlib.util, "find_spec", find_spec)
    at = AppTest.from_file("../../streamlit_app.py", default_timeout=60).run()
    assert not at.exception
    assert any("not installed" in e.value for e in at.error)
    assert not at.text_input  # no gate, no pages


def test_hosted_config_hides_error_details() -> None:
    import tomllib

    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert config["client"]["showErrorDetails"] == "none"
    assert config["server"]["enableXsrfProtection"] is True
    assert config["server"]["maxUploadSize"] == 1
    assert config["browser"]["gatherUsageStats"] is False
    assert not (ROOT / ".streamlit" / "secrets.toml").exists() or (
        ".streamlit/secrets.toml" in (ROOT / ".gitignore").read_text(encoding="utf-8")
    )
