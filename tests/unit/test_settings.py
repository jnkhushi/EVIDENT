from __future__ import annotations

import pytest
from pydantic import ValidationError

from evident.config import Settings


def test_environment_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVIDENT_BACKEND", "ollama")
    settings = Settings(_env_file=None)
    assert settings.backend == "ollama"


def test_context_size_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EVIDENT_N_CTX", raising=False)
    settings = Settings(_env_file=None, n_ctx=512)
    assert settings.n_ctx == 512
    with pytest.raises(ValidationError):
        Settings(_env_file=None, n_ctx=511)


def test_api_defaults_to_loopback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EVIDENT_API_HOST", raising=False)
    assert Settings(_env_file=None).api_host == "127.0.0.1"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("demo-key-abc123", ["demo-key-abc123"]),
        ("demo-key-abc123,demo-key-def456", ["demo-key-abc123", "demo-key-def456"]),
        (" demo-key-abc123 , demo-key-def456 ,", ["demo-key-abc123", "demo-key-def456"]),
        ('["demo-key-abc123"]', ["demo-key-abc123"]),
        ('["demo-key-abc123", "demo-key-def456"]', ["demo-key-abc123", "demo-key-def456"]),
        ("", []),
    ],
)
def test_api_keys_env_accepts_documented_formats(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: list[str]
) -> None:
    # Regression: a plain or comma-separated EVIDENT_API_KEYS used to crash startup
    # because pydantic-settings JSON-decoded the value before the splitter ran.
    monkeypatch.setenv("EVIDENT_API_KEYS", raw)
    assert Settings(_env_file=None).api_keys == expected


@pytest.mark.parametrize("raw", ['["unterminated', "[1, 2]", '{"key": "demo-key-abc123"}'])
def test_api_keys_env_rejects_malformed_json(monkeypatch: pytest.MonkeyPatch, raw: str) -> None:
    monkeypatch.setenv("EVIDENT_API_KEYS", raw)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_api_keys_constructor_string_is_split(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EVIDENT_API_KEYS", raising=False)
    settings = Settings(_env_file=None, api_keys="demo-key-abc123, demo-key-def456")
    assert settings.api_keys == ["demo-key-abc123", "demo-key-def456"]
