"""Embedded API supervisor for a hosted (public) lab.

A hosted platform such as Streamlit Community Cloud runs one Streamlit process and exposes only
its port. The lab still talks to the real, unchanged ``/v1`` API: this module starts it as a
child process bound to 127.0.0.1 on a free port, with

* a fresh random API key held only in this process's memory (the child gets its SHA-256 digest);
* the deterministic fixture backend and process-isolated SQL tools;
* tighter resource limits than the local launcher (fewer workers, smaller memory caps, a short
  job lifetime, bounded trace retention);
* a private temporary working directory, so no ``.env`` or checkout file is read and nothing is
  written outside that directory.

The API runs in the ``development`` profile because the ``production`` profile refuses the fixture
backend. It is never reachable from outside the host: it binds to loopback, and the platform only
routes traffic to the Streamlit port. That is a demonstration setup, not a production deployment.

If the child exits, the next page view restarts it (with a bounded number of restarts per window,
so a crash loop cannot spin). The child is stopped when the Streamlit process exits.
"""

from __future__ import annotations

import atexit
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from evident.api.security import key_digest
from evident.lab.__main__ import (
    DATA_PREFIX,
    LOOPBACK,
    PID_FILE,
    _stop,
    api_command,
    api_environment,
    remove_stale_data_dirs,
    wait_for_api,
)
from evident.lab.catalog import repo_root
from evident.lab.client import LabClient

DEFAULT_TOOL_TIMEOUT = 5.0
# Resource settings for a small shared host. They only lower the API's own limits.
HOSTED_API_SETTINGS: dict[str, str] = {
    "EVIDENT_RATE_LIMIT_PER_MINUTE": "300",
    "EVIDENT_AUTH_FAILURE_LIMIT_PER_MINUTE": "10",
    "EVIDENT_MAX_REQUEST_BYTES": "16384",
    "EVIDENT_JOB_MAX_CONCURRENT": "2",
    "EVIDENT_JOB_QUEUE_LIMIT": "8",
    "EVIDENT_JOB_TIMEOUT_SECONDS": "120",
    "EVIDENT_JOB_TTL_SECONDS": "1800",
    "EVIDENT_EXECUTION_DEADLINE_SECONDS": "60",
    "EVIDENT_TOOL_MAX_CONCURRENT": "2",
    "EVIDENT_TOOL_QUEUE_LIMIT": "8",
    # No warm spare, and idle SQL workers are stopped after a minute: measured on Linux, each
    # worker holds ~160 MB resident, and before this two used workers stayed resident for the
    # life of the process. The price is a cold start on the first query after a pause
    # (measured 1.5-2.6 s on Linux, against ~0.1 s with a warm worker).
    "EVIDENT_TOOL_WORKER_MIN_IDLE": "0",
    "EVIDENT_TOOL_WORKER_IDLE_TIMEOUT_SECONDS": "60",
    # The worker memory cap (EVIDENT_TOOL_WORKER_MEMORY_MB) keeps its default of 1024 MB: on
    # Linux it is RLIMIT_DATA, and a warmed-up worker was measured at ~509 MB of data
    # (see evident.runtime.oslimits), so a lower cap could stop workers from starting.
    "EVIDENT_TOOL_WORKER_DUCKDB_MEMORY_MB": "128",
    "EVIDENT_TOOL_OUTPUT_MAX_BYTES": "262144",
    "EVIDENT_INFERENCE_MAX_CONCURRENT": "2",
    "EVIDENT_TRACE_RETENTION_FILES": "200",
    "EVIDENT_TRACE_RETENTION_SECONDS": "3600",
    "EVIDENT_TRACE_MAX_FILE_BYTES": "500000",
}
MAX_RESTARTS = 3
RESTART_WINDOW_SECONDS = 600.0


class HostedAPIUnavailable(RuntimeError):
    """The embedded API could not be started; the message is safe to show."""


def free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((LOOPBACK, 0))
        return int(probe.getsockname()[1])


def hosted_tool_timeout() -> float:
    raw = os.environ.get("EVIDENT_LAB_TOOL_TIMEOUT_SECONDS", "").strip()
    try:
        value = float(raw) if raw else DEFAULT_TOOL_TIMEOUT
    except ValueError:
        value = DEFAULT_TOOL_TIMEOUT
    return min(max(value, 0.5), 30.0)


def hosted_api_environment(
    parent: Mapping[str, str],
    *,
    digest: str,
    port: int,
    data_dir: Path,
    dataset_dir: Path,
    tool_timeout: float,
) -> dict[str, str]:
    env = api_environment(
        parent,
        digest=digest,
        port=port,
        data_dir=data_dir,
        dataset_dir=dataset_dir,
        tool_timeout=tool_timeout,
    )
    env.update(HOSTED_API_SETTINGS)
    # Values the hosted lab must never inherit from the platform environment.
    for name in (
        "EVIDENT_TLS_CERTFILE",
        "EVIDENT_TLS_KEYFILE",
        "EVIDENT_TRUSTED_PROXIES",
        "EVIDENT_TOOL_WORKER_MEMORY_MB",  # keep the default (see HOSTED_API_SETTINGS)
        # The API does not need the lab's access settings; keep them out of its environment.
        "EVIDENT_LAB_ACCESS_CODE_HASH",
        "EVIDENT_LAB_ACCESS",
    ):
        env.pop(name, None)
    env["EVIDENT_API_HOST"] = LOOPBACK
    env["EVIDENT_API_DOCS_ENABLED"] = "false"
    return env


@dataclass
class HostedAPI:
    """One supervised API child process. Thread-safe; shared by every session."""

    tool_timeout: float = field(default_factory=hosted_tool_timeout)
    startup_deadline: float = 90.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _process: subprocess.Popen[bytes] | None = field(default=None, repr=False)
    _key: str = field(default="", repr=False)
    _port: int = 0
    _data_dir: Path | None = None
    _starts: deque[float] = field(default_factory=deque, repr=False)
    restarts: int = 0

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    @property
    def base_url(self) -> str:
        return f"http://{LOOPBACK}:{self._port}"

    def client(self) -> LabClient:
        """A client for the running API, starting or restarting it when needed."""
        self.ensure()
        return LabClient(base_url=self.base_url, api_key=self._key)

    def ensure(self) -> None:
        with self._lock:
            if self.running:
                return
            now = time.monotonic()
            while self._starts and now - self._starts[0] > RESTART_WINDOW_SECONDS:
                self._starts.popleft()
            if len(self._starts) >= MAX_RESTARTS:
                raise HostedAPIUnavailable(
                    "The embedded API stopped repeatedly and was not restarted; try again later."
                )
            if self._process is not None:
                self.restarts += 1
            self._starts.append(now)
            self._start_locked()

    def _start_locked(self) -> None:
        self._cleanup_locked()
        remove_stale_data_dirs()
        dataset_dir = repo_root() / "data" / "synthetic"
        if not dataset_dir.is_dir():
            raise HostedAPIUnavailable("The synthetic scenario data is not present.")
        key = secrets.token_urlsafe(32)
        data_dir = Path(tempfile.mkdtemp(prefix=DATA_PREFIX))
        (data_dir / PID_FILE).write_text(str(os.getpid()), encoding="ascii")
        port = free_loopback_port()
        process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
            api_command(),
            env=hosted_api_environment(
                os.environ,
                digest=key_digest(key),
                port=port,
                data_dir=data_dir,
                dataset_dir=dataset_dir,
                tool_timeout=self.tool_timeout,
            ),
            cwd=data_dir,
            stdin=subprocess.DEVNULL,
        )
        self._process, self._key, self._port, self._data_dir = process, key, port, data_dir
        if not wait_for_api(self.base_url, key, process, deadline=self.startup_deadline):
            self._cleanup_locked()
            raise HostedAPIUnavailable("The embedded API did not become healthy.")

    def _cleanup_locked(self) -> None:
        _stop(self._process)
        if self._data_dir is not None:
            # Worker processes may hold files for a moment after the API exits (Windows).
            for _ in range(10):
                shutil.rmtree(self._data_dir, ignore_errors=True)
                if not self._data_dir.exists():
                    break
                time.sleep(0.3)
        self._process, self._key, self._port, self._data_dir = None, "", 0, None

    def stop(self) -> None:
        with self._lock:
            self._cleanup_locked()


_SHARED: HostedAPI | None = None
_SHARED_LOCK = threading.Lock()


def shared_api() -> HostedAPI:
    """The process-wide supervisor (one API child per Streamlit server process)."""
    global _SHARED
    with _SHARED_LOCK:
        if _SHARED is None:
            _SHARED = HostedAPI()
            atexit.register(_SHARED.stop)
        return _SHARED
