"""Phase 2 (step A): client-address resolution, trusted proxies and the real server's
handling of forwarded headers (regression for finding P2-F1)."""

from __future__ import annotations

import os
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from evident.api.main import create_app, uvicorn_options
from evident.api.security import parse_networks, resolve_client_ip
from evident.config import Settings
from evident.exceptions import ConfigurationError
from evident.inference.backends import FixtureBackend

ROOT = Path(__file__).resolve().parents[2]
PROXIES = parse_networks(["10.0.0.0/24", "fd00::/64"])


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "db_path": tmp_path / "api.duckdb",
        "dataset_dir": ROOT / "data" / "synthetic",
        "backend": "fixture",
        "trace_store_dir": tmp_path / "traces",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


# --- resolution algorithm ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("peer", "headers", "expected"),
    [
        # untrusted peer: header ignored entirely
        ("198.51.100.7", ["203.0.113.1"], "198.51.100.7"),
        # trusted peer: rightmost untrusted hop wins; a spoofed leftmost entry is ignored
        ("10.0.0.2", ["1.1.1.1, 203.0.113.9"], "203.0.113.9"),
        # chain of trusted proxies is skipped
        ("10.0.0.2", ["203.0.113.9, 10.0.0.3, 10.0.0.4"], "203.0.113.9"),
        # trusted peer without header -> peer
        ("10.0.0.2", [], "10.0.0.2"),
        # several headers -> peer (ambiguous)
        ("10.0.0.2", ["203.0.113.9", "203.0.113.10"], "10.0.0.2"),
        # malformed rightmost entry -> peer, never the attacker-chosen left entry
        ("10.0.0.2", ["203.0.113.9, not-an-ip"], "10.0.0.2"),
        ("10.0.0.2", ["203.0.113.9, unknown"], "10.0.0.2"),
        ("10.0.0.2", [""], "10.0.0.2"),
        # only trusted hops -> peer
        ("10.0.0.2", ["10.0.0.9"], "10.0.0.2"),
        # ports and IPv6 forms are normalised
        ("10.0.0.2", ["203.0.113.9:4711"], "203.0.113.9"),
        ("10.0.0.2", ["[2001:db8::1]:443"], "2001:db8::1"),
        ("fd00::5", ["2001:db8::2"], "2001:db8::2"),
        ("::ffff:10.0.0.2", ["203.0.113.9"], "203.0.113.9"),
        ("10.0.0.2", ["::ffff:203.0.113.9"], "203.0.113.9"),
        # non-IP peer (for example the test client) is never trusted
        ("testclient", ["203.0.113.9"], "testclient"),
        (None, ["203.0.113.9"], "unknown"),
    ],
)
def test_resolve_client_ip(peer: str | None, headers: list[str], expected: str) -> None:
    assert resolve_client_ip(peer, headers, PROXIES) == expected


def test_no_trusted_proxies_means_header_never_used() -> None:
    assert resolve_client_ip("127.0.0.1", ["203.0.113.9"], ()) == "127.0.0.1"


def test_oversized_or_long_header_falls_back_to_peer() -> None:
    too_many = ", ".join(["203.0.113.9"] * 21)
    assert resolve_client_ip("10.0.0.2", [too_many], PROXIES) == "10.0.0.2"
    huge = "203.0.113.9" + " " * 3000
    assert resolve_client_ip("10.0.0.2", [huge], PROXIES) == "10.0.0.2"


@pytest.mark.parametrize("bad", ["*", "0.0.0.0/0", "::/0", "proxy.example.com", "10.0.0.300"])
def test_invalid_trusted_proxy_entries_rejected(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValidationError):
        _settings(tmp_path, trusted_proxies=[bad])


def test_trusted_proxies_accept_list_formats(tmp_path: Path) -> None:
    settings = _settings(tmp_path, trusted_proxies="10.0.0.1, 192.168.0.0/16")
    assert settings.trusted_proxies == ["10.0.0.1/32", "192.168.0.0/16"]


def test_production_behind_proxy_requires_trusted_proxies(tmp_path: Path) -> None:
    from evident.api.security import key_digest

    settings = _settings(
        tmp_path,
        env="production",
        api_key_sha256=[key_digest("k-" + secrets.token_hex(16))],
        tls_terminated_by_proxy=True,
        rate_limit_per_minute=600,
    )
    with pytest.raises(ConfigurationError, match="EVIDENT_TRUSTED_PROXIES"):
        create_app(settings, backend=FixtureBackend())


# --- lockout behaviour behind a trusted proxy (in-process) -------------------------------


def test_failed_auth_lockout_is_per_real_client_behind_trusted_proxy(tmp_path: Path) -> None:
    good = "k-" + secrets.token_hex(16)
    settings = _settings(
        tmp_path, api_keys=[good], auth_failure_limit_per_minute=3, trusted_proxies=["10.0.0.0/24"]
    )
    app = create_app(settings, backend=FixtureBackend())
    with TestClient(app, client=("10.0.0.2", 50000)) as client:
        attacker = {"X-Forwarded-For": "203.0.113.66"}
        for _ in range(3):
            response = client.get("/v1/arms", headers={**attacker, "X-API-Key": "wrong-key-x"})
            assert response.status_code == 401
        blocked = client.get("/v1/arms", headers={**attacker, "X-API-Key": good})
        assert blocked.status_code == 429
        # Another client behind the same proxy is unaffected (the Phase 1 lockout problem).
        other = client.get(
            "/v1/arms", headers={"X-Forwarded-For": "203.0.113.77", "X-API-Key": good}
        )
        assert other.status_code == 200


def test_untrusted_peer_cannot_rotate_spoofed_addresses(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path,
        api_keys=["k-" + secrets.token_hex(16)],
        auth_failure_limit_per_minute=3,
        trusted_proxies=["10.0.0.0/24"],
    )
    app = create_app(settings, backend=FixtureBackend())
    with TestClient(app, client=("198.51.100.7", 50000)) as client:
        codes = [
            client.get(
                "/v1/arms",
                headers={"X-Forwarded-For": f"203.0.113.{i}", "X-API-Key": "wrong-key-x"},
            ).status_code
            for i in range(6)
        ]
        assert codes == [401, 401, 401, 429, 429, 429]


def test_made_up_keys_do_not_evade_rate_limit_when_auth_disabled(tmp_path: Path) -> None:
    app = create_app(_settings(tmp_path, rate_limit_per_minute=3), backend=FixtureBackend())
    with TestClient(app) as client:
        codes = [
            client.get("/scenarios", headers={"X-API-Key": secrets.token_hex(8)}).status_code
            for _ in range(5)
        ]
        assert codes == [200, 200, 200, 429, 429]


# --- the real server (uvicorn) ----------------------------------------------------------


def test_uvicorn_options_disable_proxy_headers(tmp_path: Path) -> None:
    options = uvicorn_options(_settings(tmp_path))
    assert options["proxy_headers"] is False
    assert options["forwarded_allow_ips"] == ""
    assert options["server_header"] is False


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def _real_server(tmp_path: Path, **env: str) -> Iterator[str]:
    port = _free_port()
    clean = {k: v for k, v in os.environ.items() if not k.startswith("EVIDENT_")}
    clean.update(
        {
            "EVIDENT_API_HOST": "127.0.0.1",
            "EVIDENT_API_PORT": str(port),
            "EVIDENT_DB_PATH": str(tmp_path / "server.duckdb"),
            "EVIDENT_TRACE_STORE_DIR": str(tmp_path / "server-traces"),
            "EVIDENT_DATASET_DIR": str(ROOT / "data" / "synthetic"),
            "EVIDENT_BACKEND": "fixture",
            # Would make uvicorn trust any forwarder if its proxy handling were on.
            "FORWARDED_ALLOW_IPS": "*",
            **env,
        }
    )
    process = subprocess.Popen(  # noqa: S603 - fixed interpreter and arguments
        [sys.executable, "-c", "from evident.api.main import main; main()"],
        cwd=tmp_path,
        env=clean,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 30
        while True:
            if process.poll() is not None:
                raise RuntimeError("server exited during startup")
            try:
                if httpx.get(f"{base}/health", timeout=1, trust_env=False).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError("server did not start")
            time.sleep(0.2)
        yield base
    finally:
        process.kill()
        process.wait(timeout=10)


@pytest.mark.integration
def test_real_server_ignores_spoofed_forwarded_for(tmp_path: Path) -> None:
    key = "k-" + secrets.token_hex(16)
    with (
        _real_server(
            tmp_path, EVIDENT_API_KEYS=key, EVIDENT_AUTH_FAILURE_LIMIT_PER_MINUTE="3"
        ) as base,
        httpx.Client(base_url=base, trust_env=False, timeout=10) as client,
    ):
        codes = [
            client.get(
                "/v1/arms",
                headers={"X-API-Key": "wrong-key-x", "X-Forwarded-For": f"203.0.113.{i}"},
            ).status_code
            for i in range(6)
        ]
        assert codes == [401, 401, 401, 429, 429, 429]
        assert "server" not in client.get("/health").headers


@pytest.mark.integration
def test_real_server_trusted_proxy_isolates_lockout(tmp_path: Path) -> None:
    key = "k-" + secrets.token_hex(16)
    with (
        _real_server(
            tmp_path,
            EVIDENT_API_KEYS=key,
            EVIDENT_AUTH_FAILURE_LIMIT_PER_MINUTE="3",
            EVIDENT_TRUSTED_PROXIES="127.0.0.1",
        ) as base,
        httpx.Client(base_url=base, trust_env=False, timeout=10) as client,
    ):
        attacker = {"X-Forwarded-For": "203.0.113.66", "X-API-Key": "wrong-key-x"}
        assert [client.get("/v1/arms", headers=attacker).status_code for _ in range(4)] == [
            401,
            401,
            401,
            429,
        ]
        other = client.get(
            "/v1/arms", headers={"X-Forwarded-For": "203.0.113.77", "X-API-Key": key}
        )
        assert other.status_code == 200
