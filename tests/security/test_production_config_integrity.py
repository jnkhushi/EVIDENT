"""Phase 3, stage 3C: production configuration integrity.

- production refuses the fixture backend and plaintext API keys;
- EVIDENT_API_WORKERS > 1 is refused (it was inert);
- secret files (key-digest file, TLS private key) need safe POSIX ownership and modes;
- served TLS has an explicit minimum of TLS 1.2.
"""

from __future__ import annotations

import os
import secrets
import shutil
import socket
import ssl
import stat
import subprocess
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from evident.api import main as api_main
from evident.api.main import create_app, harden_tls_context, tls_options
from evident.api.security import (
    APIKeyAuthenticator,
    check_secret_file,
    key_digest,
    secret_file_problem,
)
from evident.config import Settings
from evident.exceptions import ConfigurationError
from evident.inference.backends import FixtureBackend

ROOT = Path(__file__).resolve().parents[2]
POSIX = os.name == "posix"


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
        "tool_isolation": "process",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


def _production(tmp_path: Path, **overrides: object) -> Settings:
    base: dict[str, object] = {
        "env": "production",
        "backend": "ollama",
        "api_key_sha256": [key_digest(_key())],
        "tls_terminated_by_proxy": True,
        "trusted_proxies": ["10.0.0.1"],
        "rate_limit_per_minute": 600,
    }
    base.update(overrides)
    return _settings(tmp_path, **base)


# --- backend ---------------------------------------------------------------------------


def test_production_refuses_fixture_backend(tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError, match="fixture backend is not permitted"):
        create_app(_production(tmp_path, backend="fixture"), backend=FixtureBackend())


def test_development_still_allows_fixture_backend(tmp_path: Path) -> None:
    with TestClient(create_app(_settings(tmp_path), backend=FixtureBackend())) as client:
        assert client.get("/health").status_code == 200


def test_production_with_a_real_backend_setting_starts(tmp_path: Path) -> None:
    good = _key()
    settings = _production(tmp_path, api_key_sha256=[key_digest(good)])
    with TestClient(create_app(settings, backend=FixtureBackend())) as client:
        assert client.get("/v1/health", headers={"X-API-Key": good}).status_code == 200


# --- plaintext keys --------------------------------------------------------------------


def test_production_refuses_plaintext_keys(tmp_path: Path) -> None:
    plain = _key()
    settings = _production(tmp_path, api_key_sha256=[], api_keys=[plain])
    with pytest.raises(ConfigurationError, match="plaintext EVIDENT_API_KEYS") as caught:
        create_app(settings, backend=FixtureBackend())
    assert plain not in str(caught.value)


def test_production_refuses_plaintext_keys_even_alongside_digests(tmp_path: Path) -> None:
    settings = _production(tmp_path, api_keys=[_key()])
    with pytest.raises(ConfigurationError, match="plaintext"):
        create_app(settings, backend=FixtureBackend())


def test_development_still_accepts_plaintext_keys(tmp_path: Path) -> None:
    good = _key()
    app = create_app(_settings(tmp_path, api_keys=[good]), backend=FixtureBackend())
    with TestClient(app) as client:
        assert client.get("/v1/health", headers={"X-API-Key": good}).status_code == 200


# --- workers ---------------------------------------------------------------------------


@pytest.mark.parametrize("rate_limit", [0, 10])
def test_multiple_api_workers_are_refused(tmp_path: Path, rate_limit: int) -> None:
    settings = _settings(tmp_path, api_workers=2, rate_limit_per_minute=rate_limit)
    with pytest.raises(ConfigurationError, match="EVIDENT_API_WORKERS > 1 is not supported"):
        create_app(settings, backend=FixtureBackend())


# --- secret-file permissions: rules (pure, every OS) ------------------------------------

SERVICE_UID = 1000


@pytest.mark.parametrize(
    ("kind", "mode", "owner", "problem"),
    [
        ("api_key_file", 0o600, SERVICE_UID, None),
        ("api_key_file", 0o644, SERVICE_UID, None),  # digests may be readable
        ("api_key_file", 0o444, 0, None),  # root-owned, read-only container secret
        ("api_key_file", 0o664, SERVICE_UID, "writable by group or others"),
        ("api_key_file", 0o646, SERVICE_UID, "writable by group or others"),
        ("api_key_file", 0o600, 4242, "not owned by the service user or root"),
        ("tls_key", 0o600, SERVICE_UID, None),
        ("tls_key", 0o640, 0, None),  # root:ssl-cert layout
        ("tls_key", 0o644, SERVICE_UID, "readable by others"),
        ("tls_key", 0o444, 0, "readable by others"),
        ("tls_key", 0o620, SERVICE_UID, "writable by group or others"),
        ("tls_key", 0o400, 4242, "not owned by the service user or root"),
    ],
)
def test_secret_file_rules(kind: str, mode: int, owner: int, problem: str | None) -> None:
    found = secret_file_problem(stat.S_IFREG | mode, owner, SERVICE_UID, kind)  # type: ignore[arg-type]
    if problem is None:
        assert found is None
    else:
        assert found is not None and problem in found


@pytest.mark.skipif(POSIX, reason="Windows-only: POSIX mode checks do not apply")
def test_secret_file_check_is_not_applicable_on_windows(tmp_path: Path) -> None:
    path = tmp_path / "keys.txt"
    path.write_text("", encoding="utf-8")
    check_secret_file(path, "api_key_file")  # documented no-op: Windows ACLs not checked


# --- secret-file permissions: real files (POSIX only; runs in Linux CI) -------------------


def _digest_file(tmp_path: Path, mode: int, key: str) -> Path:
    path = tmp_path / "keys.txt"
    path.write_text(key_digest(key) + "\n", encoding="utf-8")
    path.chmod(mode)
    return path


@pytest.mark.skipif(not POSIX, reason="POSIX file modes")
def test_production_refuses_writable_key_file(tmp_path: Path) -> None:
    path = _digest_file(tmp_path, 0o666, _key())
    settings = _production(tmp_path, api_key_sha256=[], api_keys_file=path)
    with pytest.raises(ConfigurationError, match="writable by group or others") as caught:
        create_app(settings, backend=FixtureBackend())
    assert str(path) not in str(caught.value)


@pytest.mark.skipif(not POSIX, reason="POSIX file modes")
def test_production_accepts_private_key_file(tmp_path: Path) -> None:
    good = _key()
    path = _digest_file(tmp_path, 0o600, good)
    settings = _production(tmp_path, api_key_sha256=[], api_keys_file=path)
    with TestClient(create_app(settings, backend=FixtureBackend())) as client:
        assert client.get("/v1/health", headers={"X-API-Key": good}).status_code == 200


@pytest.mark.skipif(not POSIX, reason="POSIX file modes")
def test_development_keeps_accepting_a_writable_key_file(tmp_path: Path) -> None:
    good = _key()
    path = _digest_file(tmp_path, 0o666, good)
    app = create_app(_settings(tmp_path, api_keys_file=path), backend=FixtureBackend())
    with TestClient(app) as client:
        assert client.get("/v1/health", headers={"X-API-Key": good}).status_code == 200


@pytest.mark.skipif(not POSIX, reason="POSIX file modes")
def test_key_file_that_becomes_writable_fails_closed_at_runtime(tmp_path: Path) -> None:
    good = _key()
    path = _digest_file(tmp_path, 0o600, good)
    auth = APIKeyAuthenticator(keys_file=path, reload_seconds=0.0, check_file_permissions=True)
    assert auth.authenticate(good)
    path.chmod(0o666)
    assert not auth.authenticate(good)
    path.chmod(0o600)
    assert auth.authenticate(good)


@pytest.mark.skipif(not POSIX, reason="POSIX file modes")
def test_production_refuses_world_readable_tls_key(tmp_path: Path) -> None:
    cert = tmp_path / "tls.crt"
    key = tmp_path / "tls.key"
    cert.write_text("not parsed at validation time", encoding="utf-8")
    key.write_text("not parsed at validation time", encoding="utf-8")
    key.chmod(0o644)
    settings = _production(
        tmp_path, tls_terminated_by_proxy=False, tls_certfile=cert, tls_keyfile=key
    )
    with pytest.raises(ConfigurationError, match="TLS key file is readable by others"):
        create_app(settings, backend=FixtureBackend())


# --- TLS minimum version -----------------------------------------------------------------


def test_harden_tls_context_raises_the_minimum() -> None:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1
    assert harden_tls_context(context).minimum_version == ssl.TLSVersion.TLSv1_2


def test_harden_tls_context_never_lowers_a_stricter_minimum() -> None:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_3
    assert harden_tls_context(context).minimum_version == ssl.TLSVersion.TLSv1_3


def test_tls_options_empty_without_certificate(tmp_path: Path) -> None:
    assert tls_options(_settings(tmp_path)) == {}


def test_tls_options_refuse_a_uvicorn_without_the_context_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """pyproject allows uvicorn>=0.30; a version without ``ssl_context_factory`` could not
    apply the TLS minimum, so startup must fail closed instead of serving weaker TLS."""
    import uvicorn

    cert, key = tmp_path / "tls.crt", tmp_path / "tls.key"
    cert.write_text("not parsed by tls_options", encoding="utf-8")
    key.write_text("not parsed by tls_options", encoding="utf-8")
    settings = _settings(tmp_path, tls_certfile=cert, tls_keyfile=key)
    assert "ssl_context_factory" in tls_options(settings)  # installed uvicorn has the hook

    class ConfigWithoutHook:
        def __init__(
            self, app: object, ssl_certfile: str | None = None, ssl_keyfile: str | None = None
        ) -> None:
            pass

    monkeypatch.setattr(uvicorn, "Config", ConfigWithoutHook)
    with pytest.raises(ConfigurationError, match="cannot enforce the TLS policy"):
        tls_options(settings)


def _openssl() -> str | None:
    return shutil.which("openssl")


def _self_signed(directory: Path) -> tuple[Path, Path]:
    """Throwaway self-signed certificate made with the openssl CLI (no test secret is
    committed to the repository)."""
    openssl = _openssl()
    assert openssl is not None
    cert, key = directory / "cert.pem", directory / "key.pem"
    env = {**os.environ, "MSYS_NO_PATHCONV": "1", "MSYS2_ARG_CONV_EXCL": "*"}
    subprocess.run(  # noqa: S603 - fixed arguments, test-only
        [
            openssl,
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        capture_output=True,
        env=env,
        timeout=60,
    )
    return cert, key


requires_openssl = pytest.mark.skipif(
    _openssl() is None, reason="openssl CLI not available to create a throwaway certificate"
)


@requires_openssl
def test_uvicorn_loads_the_hardened_context(tmp_path: Path) -> None:
    """The exact path main() uses: uvicorn.Config(**tls_options).load()."""
    import uvicorn

    cert, key = _self_signed(tmp_path)
    settings = _settings(tmp_path, tls_certfile=cert, tls_keyfile=key)
    options = tls_options(settings)
    assert options["ssl_context_factory"] is api_main._tls_context_factory  # noqa: SLF001
    config = uvicorn.Config(api_main.app, **api_main.uvicorn_options(settings), **options)
    config.load()
    assert config.ssl is not None
    assert config.ssl.minimum_version == ssl.TLSVersion.TLSv1_2


def _handshake(server_context: ssl.SSLContext, client_version: ssl.TLSVersion) -> str | None:
    """One loopback TLS handshake; returns the negotiated version or None if refused."""
    listener = socket.create_server(("127.0.0.1", 0))
    port = listener.getsockname()[1]

    def serve() -> None:
        connection, _ = listener.accept()
        with connection:
            try:
                with server_context.wrap_socket(connection, server_side=True) as tls:
                    tls.recv(1)
            except (ssl.SSLError, OSError):
                pass

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.check_hostname = False
    client.verify_mode = ssl.CERT_NONE
    client.set_ciphers("DEFAULT:@SECLEVEL=0")
    client.minimum_version = client_version
    client.maximum_version = client_version
    try:
        with (
            socket.create_connection(("127.0.0.1", port), timeout=10) as raw,
            client.wrap_socket(raw) as tls,
        ):
            version = tls.version()
            tls.sendall(b"x")
            return version
    except (ssl.SSLError, OSError):
        return None
    finally:
        thread.join(10)
        listener.close()


def _server_context(cert: Path, key: Path) -> ssl.SSLContext:
    from uvicorn.config import create_ssl_context

    context = create_ssl_context(
        certfile=cert,
        keyfile=key,
        password=None,
        ssl_version=ssl.PROTOCOL_TLS_SERVER,
        cert_reqs=ssl.CERT_NONE,
        ca_certs=None,
        ciphers="DEFAULT:@SECLEVEL=0",
    )
    context.minimum_version = ssl.TLSVersion.TLSv1  # as permissive as the host allows
    return context


@requires_openssl
@pytest.mark.filterwarnings("ignore:ssl.TLSVersion.TLSv1:DeprecationWarning")
def test_tls_1_1_handshake_is_refused_by_the_hardened_server(tmp_path: Path) -> None:
    cert, key = _self_signed(tmp_path)
    # Control: an unhardened server with the same certificate and ciphers. If this host's
    # OpenSSL cannot negotiate TLS 1.1 at all, the refusal below would prove nothing.
    if _handshake(_server_context(cert, key), ssl.TLSVersion.TLSv1_1) != "TLSv1.1":
        pytest.skip("this host's OpenSSL cannot negotiate TLS 1.1 even without the policy")
    hardened = harden_tls_context(_server_context(cert, key))
    assert _handshake(hardened, ssl.TLSVersion.TLSv1_1) is None
    assert _handshake(hardened, ssl.TLSVersion.TLSv1_2) == "TLSv1.2"
