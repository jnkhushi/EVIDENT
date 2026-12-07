"""Phase 1 security regression tests: production profile, key storage, rotation,
revocation, failed-authentication throttling, docs exposure and error redaction."""

from __future__ import annotations

import secrets
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from evident.api import keys as keys_cli
from evident.api.main import create_app
from evident.api.security import key_digest
from evident.config import Settings
from evident.exceptions import ConfigurationError
from evident.inference.backends import FixtureBackend

ROOT = Path(__file__).resolve().parents[2]


def _key() -> str:
    return "test-" + secrets.token_hex(16)


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "db_path": tmp_path / "api.duckdb",
        "dataset_dir": ROOT / "data" / "synthetic",
        "backend": "fixture",
        "api_host": "127.0.0.1",
        "trace_store_dir": tmp_path / "traces",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _production(tmp_path: Path, **overrides: object) -> Settings:
    base: dict[str, object] = {
        "env": "production",
        "api_key_sha256": [key_digest(_key())],
        "tls_terminated_by_proxy": True,
        # Phase 2: proxy TLS in production requires trusted proxies.
        "trusted_proxies": ["10.0.0.1"],
        "rate_limit_per_minute": 600,
        # Explicit, so an ambient EVIDENT_TOOL_ISOLATION=thread cannot change these tests.
        "tool_isolation": "process",
        # Stage 3C: production refuses the fixture backend in configuration. Tests still
        # inject FixtureBackend() in code (create_app(backend=...)), which is a test seam,
        # not a setting.
        "backend": "ollama",
    }
    base.update(overrides)
    return _settings(tmp_path, **base)


def _client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings, backend=FixtureBackend()))


# --- failed-authentication throttling -------------------------------------------------


def test_failed_auth_attempts_are_throttled(tmp_path: Path) -> None:
    good = _key()
    settings = _settings(tmp_path, api_keys=[good], auth_failure_limit_per_minute=5)
    with _client(settings) as client:
        codes = [
            client.get("/v1/arms", headers={"X-API-Key": secrets.token_hex(12)}).status_code
            for _ in range(5)
        ]
        assert codes == [401] * 5
        blocked = client.get("/v1/arms", headers={"X-API-Key": secrets.token_hex(12)})
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
        # While blocked, the key is not even checked: a correct guess is indistinguishable.
        assert client.get("/v1/arms", headers={"X-API-Key": good}).status_code == 429


def test_successful_auth_is_not_counted_as_failure(tmp_path: Path) -> None:
    good = _key()
    settings = _settings(tmp_path, api_keys=[good], auth_failure_limit_per_minute=2)
    with _client(settings) as client:
        for _ in range(10):
            assert client.get("/v1/arms", headers={"X-API-Key": good}).status_code == 200


def test_failed_auth_throttle_can_be_disabled_outside_production(tmp_path: Path) -> None:
    settings = _settings(tmp_path, api_keys=[_key()], auth_failure_limit_per_minute=0)
    with _client(settings) as client:
        codes = {
            client.get("/v1/arms", headers={"X-API-Key": "nope-nope"}).status_code
            for _ in range(30)
        }
        assert codes == {401}


def test_rate_limiter_never_stores_raw_key(tmp_path: Path) -> None:
    good = _key()
    settings = _settings(tmp_path, api_keys=[good], rate_limit_per_minute=100)
    with _client(settings) as client:
        assert client.get("/v1/arms", headers={"X-API-Key": good}).status_code == 200
        identities = list(client.app.state.rate_limiter._hits)  # type: ignore[attr-defined]
        assert identities == ["key:" + key_digest(good)]
        assert all(good not in identity for identity in identities)


# --- digest-based key storage ------------------------------------------------------------


def test_digest_configured_key_authenticates(tmp_path: Path) -> None:
    good = _key()
    settings = _settings(tmp_path, api_key_sha256=[key_digest(good).upper()])
    with _client(settings) as client:
        assert client.get("/v1/arms", headers={"X-API-Key": good}).status_code == 200
        # Presenting the stored digest itself must not work.
        digest = key_digest(good)
        assert client.get("/v1/arms", headers={"X-API-Key": digest}).status_code == 401
        assert client.get("/v1/arms").status_code == 401


def test_ownership_is_identical_for_plaintext_and_digest_config(tmp_path: Path) -> None:
    good, other = _key(), _key()
    plain = _settings(tmp_path / "a", api_keys=[good, other])
    hashed = _settings(tmp_path / "b", api_key_sha256=[key_digest(good), key_digest(other)])
    for settings in (plain, hashed):
        with _client(settings) as client:
            created = client.post(
                "/v1/runs",
                headers={"X-API-Key": good},
                json={"scenario_id": _first_scenario(client, good), "arm": "baseline"},
            )
            assert created.status_code == 202
            run_id = created.json()["run_id"]
            assert client.get(f"/v1/runs/{run_id}", headers={"X-API-Key": good}).status_code == 200
            assert client.get(f"/v1/runs/{run_id}", headers={"X-API-Key": other}).status_code == 404


@pytest.mark.parametrize("bad", ["abc", "g" * 64, "a" * 63])
def test_invalid_digest_rejected_without_echo(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValidationError) as excinfo:
        _settings(tmp_path, api_key_sha256=[bad])
    assert bad not in str(excinfo.value)


# --- key file: rotation and revocation -------------------------------------------------


def _write_keys(path: Path, *keys: str) -> None:
    lines = ["# EVIDENT API key digests"] + [key_digest(key) for key in keys]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_key_file_rotation_and_revocation_without_restart(tmp_path: Path) -> None:
    old, new = _key(), _key()
    key_file = tmp_path / "keys.txt"
    _write_keys(key_file, old)
    settings = _settings(tmp_path, api_keys_file=key_file, api_keys_file_reload_seconds=0)
    with _client(settings) as client:
        assert client.get("/v1/arms", headers={"X-API-Key": old}).status_code == 200
        assert client.get("/v1/arms", headers={"X-API-Key": new}).status_code == 401
        _write_keys(key_file, old, new)  # rotation: both valid
        assert client.get("/v1/arms", headers={"X-API-Key": new}).status_code == 200
        assert client.get("/v1/arms", headers={"X-API-Key": old}).status_code == 200
        _write_keys(key_file, new)  # revocation of the old key
        assert client.get("/v1/arms", headers={"X-API-Key": old}).status_code == 401
        assert client.get("/v1/arms", headers={"X-API-Key": new}).status_code == 200


def test_key_file_becoming_invalid_fails_closed(tmp_path: Path) -> None:
    good = _key()
    key_file = tmp_path / "keys.txt"
    _write_keys(key_file, good)
    settings = _settings(tmp_path, api_keys_file=key_file, api_keys_file_reload_seconds=0)
    with _client(settings) as client:
        assert client.get("/v1/arms", headers={"X-API-Key": good}).status_code == 200
        key_file.write_text("this is not a digest\n", encoding="utf-8")
        assert client.get("/v1/arms", headers={"X-API-Key": good}).status_code == 401
        key_file.unlink()
        assert client.get("/v1/arms", headers={"X-API-Key": good}).status_code == 401
        _write_keys(key_file, good)
        assert client.get("/v1/arms", headers={"X-API-Key": good}).status_code == 200


def test_empty_key_file_enables_auth_and_denies_everything(tmp_path: Path) -> None:
    key_file = tmp_path / "keys.txt"
    key_file.write_text("# no keys yet\n", encoding="utf-8")
    settings = _settings(tmp_path, api_keys_file=key_file)
    with _client(settings) as client:
        assert client.get("/v1/arms").status_code == 401
        assert client.get("/v1/arms", headers={"X-API-Key": _key()}).status_code == 401


def test_plaintext_key_in_key_file_is_rejected_without_echo(tmp_path: Path) -> None:
    secret = _key()
    key_file = tmp_path / "keys.txt"
    key_file.write_text(secret + "\n", encoding="utf-8")
    with pytest.raises(ConfigurationError) as excinfo:
        create_app(_settings(tmp_path, api_keys_file=key_file), backend=FixtureBackend())
    assert secret not in str(excinfo.value)
    assert "line 1" in str(excinfo.value)


def test_missing_key_file_refuses_startup(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="not readable"):
        create_app(
            _settings(tmp_path, api_keys_file=tmp_path / "absent.txt"), backend=FixtureBackend()
        )


# --- production profile ----------------------------------------------------------------


def test_production_requires_authentication(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="production requires API authentication"):
        create_app(_production(tmp_path, api_key_sha256=[]), backend=FixtureBackend())


def test_production_requires_authentication_even_on_loopback(tmp_path: Path) -> None:
    settings = _production(tmp_path, api_key_sha256=[], api_host="127.0.0.1")
    with pytest.raises(ConfigurationError):
        create_app(settings, backend=FixtureBackend())


def test_production_requires_tls(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="production requires TLS"):
        create_app(_production(tmp_path, tls_terminated_by_proxy=False), backend=FixtureBackend())


def test_production_requires_rate_limits(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="RATE_LIMIT_PER_MINUTE"):
        create_app(_production(tmp_path, rate_limit_per_minute=0), backend=FixtureBackend())
    with pytest.raises(ConfigurationError, match="AUTH_FAILURE_LIMIT"):
        create_app(_production(tmp_path, auth_failure_limit_per_minute=0), backend=FixtureBackend())


def test_production_refuses_llama_backend(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="PYSEC-2026-2447"):
        create_app(_production(tmp_path, backend="llama"), backend=FixtureBackend())


def test_production_tls_files_must_exist(tmp_path: Path) -> None:
    settings = _production(
        tmp_path,
        tls_terminated_by_proxy=False,
        tls_certfile=tmp_path / "missing.crt",
        tls_keyfile=tmp_path / "missing.key",
    )
    with pytest.raises(ConfigurationError, match="TLS certificate file not found"):
        create_app(settings, backend=FixtureBackend())


def test_tls_cert_and_key_must_be_set_together(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        _settings(tmp_path, tls_certfile=tmp_path / "a.crt")


def test_unknown_environment_profile_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        _settings(tmp_path, env="prod")


def test_valid_production_config_starts_with_hardened_surface(tmp_path: Path) -> None:
    good = _key()
    settings = _production(tmp_path, api_key_sha256=[key_digest(good)])
    with _client(settings) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/redoc").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        response = client.get("/v1/health", headers={"X-API-Key": good})
        assert response.status_code == 200
        assert response.headers["Strict-Transport-Security"] == "max-age=31536000"
        assert client.get("/v1/health").status_code == 401


def test_development_keeps_docs_and_omits_hsts(tmp_path: Path) -> None:
    with _client(_settings(tmp_path)) as client:
        assert client.get("/openapi.json").status_code == 200
        assert "Strict-Transport-Security" not in client.get("/health").headers


def test_docs_can_be_explicitly_enabled_in_production(tmp_path: Path) -> None:
    with _client(_production(tmp_path, api_docs_enabled=True)) as client:
        assert client.get("/openapi.json").status_code == 200


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT no_such_column_xyz FROM evidence",  # DuckDB binder error
        "SELEC broken ((",  # parser error
        "DELETE FROM evidence",  # policy violation
    ],
)
def test_rejected_query_never_returns_engine_text(tmp_path: Path, sql: str) -> None:
    """Regression guard: the tool executor maps every rejected query to a fixed code,
    so parser/DuckDB exception text never reaches the client in any profile."""
    good = _key()
    for settings in (
        _production(tmp_path / "p", api_key_sha256=[key_digest(good)]),
        _settings(tmp_path / "d", api_keys=[good]),
    ):
        with _client(settings) as client:
            scenario = _first_scenario(client, good)
            for path in ("/query", "/v1/query"):
                response = client.post(
                    path, headers={"X-API-Key": good}, json={"scenario_id": scenario, "sql": sql}
                )
                assert response.status_code == 400
                assert response.json()["detail"] == "policy_rejected"


# --- key helper -------------------------------------------------------------------------


def test_key_helper_generates_strong_key_and_matching_digest(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert keys_cli.main(["new"]) == 0
    lines = capsys.readouterr().out.splitlines()
    key = lines[0].split(":", 1)[1].strip()
    digest = lines[1].split(":", 1)[1].strip()
    assert key.startswith("evk_") and len(key) >= 40
    assert digest == key_digest(key)
    assert keys_cli.generate_key() != keys_cli.generate_key()


@pytest.mark.parametrize("prefix", ["", "﻿"])
def test_key_helper_digest_ignores_byte_order_mark(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], prefix: str
) -> None:
    import io

    key = _key()
    monkeypatch.setattr("sys.stdin", io.StringIO(prefix + key + "\r\n"))
    assert keys_cli.main(["digest"]) == 0
    assert capsys.readouterr().out.strip() == key_digest(key)


def _first_scenario(client: TestClient, key: str) -> str:
    response = client.get("/v1/scenarios", headers={"X-API-Key": key})
    assert response.status_code == 200
    return response.json()[0]["scenario_id"]
