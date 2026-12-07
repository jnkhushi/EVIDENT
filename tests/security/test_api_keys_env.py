"""EVIDENT_API_KEYS from the environment must start the API and enforce the keys.

Regression for the defect where a plain or comma-separated value crashed startup with a
pydantic-settings ``SettingsError`` (only the JSON-list form worked), although the README
and API reference document both forms.
"""

from __future__ import annotations

import traceback
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from evident.api.main import create_app
from evident.config import Settings
from evident.inference.backends import FixtureBackend

ROOT = Path(__file__).resolve().parents[2]


def _settings_from_env(tmp_path: Path) -> Settings:
    # api_keys is deliberately NOT passed: it must come from EVIDENT_API_KEYS.
    return Settings(
        _env_file=None,
        db_path=tmp_path / "api.duckdb",
        dataset_dir=ROOT / "data" / "synthetic",
        backend="fixture",
        api_host="127.0.0.1",
        trace_store_dir=tmp_path / "traces",
    )


@pytest.mark.parametrize(
    "raw",
    [
        "env-key-alpha-123",
        "env-key-alpha-123,env-key-beta-456",
        '["env-key-alpha-123", "env-key-beta-456"]',
    ],
)
def test_env_keys_start_api_and_enforce_auth(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    monkeypatch.setenv("EVIDENT_API_KEYS", raw)
    app = create_app(_settings_from_env(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200  # legacy probe stays public
        assert client.get("/v1/scenarios").status_code == 401
        assert (
            client.get("/v1/scenarios", headers={"X-API-Key": "not-a-key-999"}).status_code == 401
        )
        ok = client.get("/v1/scenarios", headers={"X-API-Key": "env-key-alpha-123"})
        assert ok.status_code == 200


CANARY = "env-canary-zeta-9f3c1a"


@pytest.mark.parametrize(
    "raw",
    [
        f'["{CANARY}',  # malformed JSON
        f'["{CANARY}", 1]',  # valid JSON, non-string item
        f'{{"key": "{CANARY}"}}',  # JSON object instead of a list
    ],
)
def test_rejected_env_keys_are_not_echoed_in_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, raw: str
) -> None:
    # Regression: pydantic echoed the rejected value (input_value=...) into the startup
    # error, which printed configured API keys to the console and any captured logs.
    monkeypatch.setenv("EVIDENT_API_KEYS", raw)
    with pytest.raises(ValidationError) as info:
        _settings_from_env(tmp_path)
    rendered = "".join(traceback.format_exception(info.value))
    assert "api_keys" in rendered  # the error still names the offending setting
    assert CANARY not in rendered
    assert "input_value" not in rendered


def test_weak_key_error_does_not_echo_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from evident.exceptions import ConfigurationError

    monkeypatch.setenv("EVIDENT_API_KEYS", f"{CANARY},weak-1")
    with pytest.raises(ConfigurationError) as info:
        create_app(_settings_from_env(tmp_path), backend=FixtureBackend())
    rendered = "".join(traceback.format_exception(info.value))
    assert CANARY not in rendered
    assert "weak-1" not in rendered


def test_env_weak_key_still_refused_at_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from evident.exceptions import ConfigurationError

    monkeypatch.setenv("EVIDENT_API_KEYS", "short")
    with pytest.raises(ConfigurationError):
        create_app(_settings_from_env(tmp_path), backend=FixtureBackend())
