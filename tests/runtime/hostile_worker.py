"""Test-only worker with deliberately hostile operations.

Started by tests through ``WorkerProcessPool(command=...)`` (a code-level argument). It is
never selectable through settings or the environment, and it is not part of the package.
"""

from __future__ import annotations

import ctypes
import os
import signal
import subprocess
import sys
import time
from typing import Any

from evident.runtime.worker import _HEADER, serve


def _echo(payload: dict[str, Any], _options: Any) -> Any:
    return {"echo": payload, "pid": os.getpid()}


def _sleep(_payload: dict[str, Any], _options: Any) -> Any:
    time.sleep(3600)


def _spin(_payload: dict[str, Any], _options: Any) -> Any:
    x = 0
    while True:  # pure-Python busy loop
        x += 1


def _native_block(_payload: dict[str, Any], _options: Any) -> Any:
    # A native call that never returns and ignores Python-level interruption.
    if sys.platform == "win32":
        ctypes.windll.kernel32.Sleep(0xFFFFFFFF)  # INFINITE
    else:
        ctypes.CDLL(None).pause()


def _ignore_sigterm(_payload: dict[str, Any], _options: Any) -> Any:
    if hasattr(signal, "SIGTERM") and os.name == "posix":
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    time.sleep(3600)


def _alloc(payload: dict[str, Any], _options: Any) -> Any:
    chunks = []
    target = int(payload["mb"])
    for _ in range(target):
        chunks.append(bytearray(1024 * 1024))
    return {"allocated_mb": len(chunks)}


def _flood(_payload: dict[str, Any], _options: Any) -> Any:
    out = sys.__stdout__.buffer
    out.write(_HEADER.pack(1024 * 1024 * 1024))
    out.write(b"x" * (1024 * 1024))
    out.flush()
    time.sleep(3600)


def _garbage(_payload: dict[str, Any], _options: Any) -> Any:
    out = sys.__stdout__.buffer
    body = b"{not json"
    out.write(_HEADER.pack(len(body)) + body)
    out.flush()
    time.sleep(3600)


def _crash(_payload: dict[str, Any], _options: Any) -> Any:
    os._exit(3)


def _spawn_child(_payload: dict[str, Any], _options: Any) -> Any:
    try:
        child = subprocess.Popen(  # noqa: S603 - test-only
            [sys.executable, "-c", "import time; time.sleep(120)"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as exc:
        return {"spawned": False, "error": type(exc).__name__}
    return {"spawned": True, "child_pid": child.pid}


def _env(_payload: dict[str, Any], _options: Any) -> Any:
    return {"keys": sorted(os.environ)}


OPERATIONS = {
    "echo": _echo,
    "sleep": _sleep,
    "spin": _spin,
    "native_block": _native_block,
    "ignore_sigterm": _ignore_sigterm,
    "alloc": _alloc,
    "flood": _flood,
    "garbage": _garbage,
    "crash": _crash,
    "spawn_child": _spawn_child,
    "env": _env,
}


def _split_args(argv: list[str]) -> tuple[list[str], float | None, bool]:
    """Strip the test-only ``--startup-delay=S`` and ``--fail-warmup`` options."""
    rest: list[str] = []
    delay: float | None = None
    fail = False
    for arg in argv:
        if arg.startswith("--startup-delay="):
            delay = float(arg.split("=", 1)[1])
        elif arg == "--fail-warmup":
            fail = True
        else:
            rest.append(arg)
    return rest, delay, fail


if __name__ == "__main__":
    args, startup_delay, fail_warmup = _split_args(sys.argv[1:])

    def _warmup(_options: Any) -> None:
        # Simulates a slow first-use cost (or a broken one) before the ready frame.
        if startup_delay:
            time.sleep(startup_delay)
        if fail_warmup:
            raise RuntimeError("warm-up failed")

    slow = startup_delay is not None or fail_warmup
    raise SystemExit(serve(OPERATIONS, args, warmup=_warmup if slow else None))
