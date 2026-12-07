from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from evident.api.main import create_app
from evident.api.security import SlidingWindowRateLimiter
from evident.config import Settings
from evident.exceptions import ConfigurationError, GenerationError
from evident.inference.backends import FixtureBackend

ROOT = Path(__file__).resolve().parents[2]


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


def test_non_loopback_without_keys_refuses_startup(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        create_app(_settings(tmp_path, api_host="0.0.0.0"), backend=FixtureBackend())  # noqa: S104


def test_non_loopback_with_keys_is_allowed(tmp_path: Path) -> None:
    app = create_app(
        _settings(tmp_path, api_host="0.0.0.0", api_keys=["valid-key-123"]),  # noqa: S104
        backend=FixtureBackend(),
    )
    assert app is not None


def test_short_api_key_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        create_app(_settings(tmp_path, api_keys=["short"]), backend=FixtureBackend())


def test_multiworker_with_rate_limit_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        create_app(
            _settings(tmp_path, rate_limit_per_minute=10, api_workers=2),
            backend=FixtureBackend(),
        )


def test_health_is_minimal(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        body = client.get("/health").json()
        assert body == {"status": "ok"}


def test_oversized_chunked_body_rejected(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, max_request_bytes=1024), backend=FixtureBackend())
    with TestClient(app) as client:
        response = client.post(
            "/query",
            content=iter([b"SELECT " + b"x" * 2000]),
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 413


def test_forwarded_ip_header_is_ignored(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, rate_limit_per_minute=1), backend=FixtureBackend())
    with TestClient(app) as client:
        first = client.get("/scenarios", headers={"X-Forwarded-For": "1.1.1.1"})
        second = client.get("/scenarios", headers={"X-Forwarded-For": "2.2.2.2"})
        assert first.status_code == 200
        assert second.status_code == 429


def test_internal_error_is_generic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app, raise_server_exceptions=False) as client:

        def _boom(*_args: object, **_kwargs: object) -> object:
            raise ValueError("secret-token-abc")

        monkeypatch.setattr(app.state.execution, "run_investigation", _boom)
        response = client.post("/investigate", json={"scenario_id": "sec-credential-task"})
        assert response.status_code == 500
        body = response.json()
        assert body["detail"] == "internal server error"
        assert "request_id" in body
        assert "secret-token-abc" not in response.text


def test_generation_error_is_generic(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:

        def _boom(*_args: object, **_kwargs: object) -> object:
            raise GenerationError("secret internal detail")

        monkeypatch.setattr(app.state.execution, "run_investigation", _boom)
        response = client.post("/investigate", json={"scenario_id": "sec-credential-task"})
        assert response.status_code == 502
        assert response.json()["detail"] == "generation failed"
        assert "secret internal detail" not in response.text
        assert "X-Request-ID" in response.headers


def test_rate_limiter_is_memory_bounded() -> None:
    limiter = SlidingWindowRateLimiter(limit=1, max_identities=2)
    limiter.allow("a")
    limiter.allow("b")
    limiter.allow("c")
    assert len(limiter._hits) <= 2
