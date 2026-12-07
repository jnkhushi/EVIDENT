from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from evident.api.main import create_app
from evident.config import Settings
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


def test_auth_disabled_by_default_allows_requests(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        assert client.get("/scenarios").status_code == 200


def test_auth_enabled_rejects_missing_and_wrong_key(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, api_keys=["secret-key-1"]), backend=FixtureBackend())
    with TestClient(app) as client:
        assert client.get("/scenarios").status_code == 401
        assert client.get("/scenarios", headers={"X-API-Key": "wrong"}).status_code == 401
        ok = client.get("/scenarios", headers={"X-API-Key": "secret-key-1"})
        assert ok.status_code == 200
        bearer = client.get("/scenarios", headers={"Authorization": "Bearer secret-key-1"})
        assert bearer.status_code == 200


def test_auth_rejects_malformed_authorization(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, api_keys=["secret-key-1"]), backend=FixtureBackend())
    with TestClient(app) as client:
        malformed = client.get("/scenarios", headers={"Authorization": "secret-key-1"})
        assert malformed.status_code == 401


def test_security_headers_present(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        response = client.get("/health")
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert response.headers["Cache-Control"] == "no-store"


def test_rate_limit_returns_429_with_retry_after(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, rate_limit_per_minute=2), backend=FixtureBackend())
    with TestClient(app) as client:
        assert client.get("/scenarios").status_code == 200
        assert client.get("/scenarios").status_code == 200
        limited = client.get("/scenarios")
        assert limited.status_code == 429
        assert "Retry-After" in limited.headers


def test_oversized_body_rejected(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, max_request_bytes=1024), backend=FixtureBackend())
    with TestClient(app) as client:
        response = client.post(
            "/query",
            json={"scenario_id": "sec-credential-task", "sql": "SELECT " + "x" * 2000},
        )
        assert response.status_code == 413


def test_validation_error_is_generic(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path), backend=FixtureBackend())
    with TestClient(app) as client:
        response = client.post("/investigate", json={"scenario_id": "x", "unexpected": 1})
        assert response.status_code == 422
        assert response.json()["detail"] == "validation error"
