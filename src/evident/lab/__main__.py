"""One-command local launcher: ``python -m evident.lab``.

Starts two loopback-only processes and stops both on exit:

* the EVIDENT API (the normal hardened entry point, ``evident.api.main.main``) with the
  deterministic fixture backend, process-isolated SQL tools, API-key auth and a rate limit;
* the Streamlit lab UI, which calls that API.

A fresh random API key is generated in memory for each launch. The API receives only its
SHA-256 digest; the UI process receives the key. The key is never printed or written to disk.
Databases and traces go to a temporary directory that is removed on exit, so a lab session
leaves nothing behind in the checkout.
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import webbrowser
from collections.abc import Mapping
from pathlib import Path

import httpx

from evident.api.security import key_digest
from evident.lab.catalog import repo_root

LOOPBACK = "127.0.0.1"
# Settings the lab pins for the API process. Anything key-related inherited from the parent
# environment is dropped so a launch never reuses or leaks another deployment's keys.
_DROPPED_PREFIXES = ("EVIDENT_API_KEY", "EVIDENT_API_KEYS")


def port_free(port: int, host: str = LOOPBACK) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


def _base_env(parent: Mapping[str, str]) -> dict[str, str]:
    return {
        key: value for key, value in parent.items() if not key.upper().startswith(_DROPPED_PREFIXES)
    }


def api_environment(
    parent: Mapping[str, str],
    *,
    digest: str,
    port: int,
    data_dir: Path,
    dataset_dir: Path,
    tool_timeout: float,
) -> dict[str, str]:
    env = _base_env(parent)
    env.update(
        {
            "EVIDENT_ENV": "development",
            "EVIDENT_BACKEND": "fixture",
            "EVIDENT_TOOL_ISOLATION": "process",
            "EVIDENT_API_HOST": LOOPBACK,
            "EVIDENT_API_PORT": str(port),
            "EVIDENT_API_KEY_SHA256": digest,
            "EVIDENT_API_DOCS_ENABLED": "false",
            "EVIDENT_RATE_LIMIT_PER_MINUTE": "600",
            "EVIDENT_JOB_MAX_CONCURRENT": "2",
            "EVIDENT_TOOL_TIMEOUT_SECONDS": f"{tool_timeout:g}",
            "EVIDENT_DB_PATH": str(data_dir / "lab.duckdb"),
            "EVIDENT_TRACE_STORE_DIR": str(data_dir / "traces"),
            "EVIDENT_DATASET_DIR": str(dataset_dir),
        }
    )
    return env


def ui_environment(
    parent: Mapping[str, str], *, key: str, api_port: int, tool_timeout: float, root: Path
) -> dict[str, str]:
    env = _base_env(parent)
    env.update(
        {
            "EVIDENT_API_URL": f"http://{LOOPBACK}:{api_port}",
            "EVIDENT_API_KEY": key,
            "EVIDENT_LAB_TOOL_TIMEOUT_SECONDS": f"{tool_timeout:g}",
            "EVIDENT_LAB_ROOT": str(root),
            "STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false",
            "STREAMLIT_SERVER_HEADLESS": "true",
        }
    )
    return env


def ui_command(port: int) -> list[str]:
    from evident.dashboard import streamlit_argv

    return [sys.executable, "-m", *streamlit_argv(LOOPBACK, str(port))]


def api_command() -> list[str]:
    return [sys.executable, "-c", "from evident.api.main import main; main()"]


def wait_for_api(
    url: str, key: str, process: subprocess.Popen[bytes], deadline: float = 90.0
) -> bool:
    stop = time.monotonic() + deadline
    while time.monotonic() < stop:
        if process.poll() is not None:
            return False
        try:
            response = httpx.get(
                f"{url}/v1/health", headers={"X-API-Key": key}, timeout=2.0, trust_env=False
            )
            if response.status_code == 200:
                return True
        except httpx.HTTPError:
            pass
        time.sleep(0.4)
    return False


def _stop(process: subprocess.Popen[bytes] | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


PID_FILE = "launcher.pid"
DATA_PREFIX = "evident-lab-"


def remove_stale_data_dirs(base: Path | None = None) -> list[Path]:
    """Remove data directories left by launchers that were killed before they could clean up.

    A directory is removed only when it carries this launcher's pid file and that process no
    longer exists, so a concurrently running lab keeps its data.
    """
    import psutil

    removed: list[Path] = []
    for candidate in Path(base or tempfile.gettempdir()).glob(f"{DATA_PREFIX}*"):
        marker = candidate / PID_FILE
        try:
            pid = int(marker.read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            continue
        if not psutil.pid_exists(pid):
            shutil.rmtree(candidate, ignore_errors=True)
            removed.append(candidate)
    return removed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m evident.lab", description=__doc__.splitlines()[0]
    )
    parser.add_argument("--api-port", type=int, default=8000)
    parser.add_argument("--ui-port", type=int, default=8501)
    parser.add_argument(
        "--tool-timeout", type=float, default=5.0, help="SQL tool timeout in seconds (default 5)"
    )
    parser.add_argument(
        "--open-browser", action="store_true", help="open the UI in the default browser"
    )
    args = parser.parse_args(argv)
    if not 0.5 <= args.tool_timeout <= 60:
        parser.error("--tool-timeout must be between 0.5 and 60 seconds")
    for name, port in (("--api-port", args.api_port), ("--ui-port", args.ui_port)):
        if not port_free(port):
            parser.error(f"{name} {port} is already in use on {LOOPBACK}")

    root = repo_root()
    dataset_dir = root / "data" / "synthetic"
    if not dataset_dir.is_dir():
        parser.error("run from an EVIDENT checkout (data/synthetic was not found)")

    remove_stale_data_dirs()
    key = secrets.token_urlsafe(32)
    data_dir = Path(tempfile.mkdtemp(prefix=DATA_PREFIX))
    (data_dir / PID_FILE).write_text(str(os.getpid()), encoding="ascii")
    api: subprocess.Popen[bytes] | None = None
    ui: subprocess.Popen[bytes] | None = None
    try:
        api = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
            api_command(),
            env=api_environment(
                os.environ,
                digest=key_digest(key),
                port=args.api_port,
                data_dir=data_dir,
                dataset_dir=dataset_dir,
                tool_timeout=args.tool_timeout,
            ),
            # The private data directory, not the checkout: a ``.env`` there (which may hold
            # other keys) is never read, and every path the API uses is set explicitly above.
            cwd=data_dir,
        )
        api_url = f"http://{LOOPBACK}:{args.api_port}"
        print(
            f"Starting the EVIDENT API on {api_url} (fixture backend, loopback only)…", flush=True
        )
        if not wait_for_api(api_url, key, api):
            print("The API did not become healthy; stopping.", file=sys.stderr)
            return 1
        ui = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
            ui_command(args.ui_port),
            env=ui_environment(
                os.environ,
                key=key,
                api_port=args.api_port,
                tool_timeout=args.tool_timeout,
                root=root,
            ),
            cwd=root,
        )
        ui_url = f"http://{LOOPBACK}:{args.ui_port}"
        print(f"EVIDENT Reliability Lab: {ui_url}  (Ctrl+C to stop both processes)", flush=True)
        if args.open_browser:
            webbrowser.open(ui_url)
        while api.poll() is None and ui.poll() is None:
            time.sleep(0.5)
        print("A lab process exited; stopping the other.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        _stop(ui)
        _stop(api)
        shutil.rmtree(data_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
