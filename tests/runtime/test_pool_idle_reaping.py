"""Idle reaping: workers that sit unused for ``idle_timeout`` are stopped, never below
``min_idle``, and never while busy. Timeouts, cancellation and recovery behave as before.

Added for the hosted lab, where a warm worker kept ~160 MB resident for the life of the
process even when nobody was using the SQL tools.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from pathlib import Path

import psutil
import pytest
from pydantic import ValidationError

from evident.config import Settings
from evident.runtime.process_pool import WorkerProcessPool, worker_interpreter

HOSTILE = Path(__file__).with_name("hostile_worker.py")
GRACE = 0.5


def _wait_until(predicate, within: float = 15.0) -> bool:  # noqa: ANN001
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def _gone(pid: int, within: float = 5.0) -> bool:
    return _wait_until(lambda: not psutil.pid_exists(pid), within)


def _hostile_children() -> list[psutil.Process]:
    found = []
    for child in psutil.Process().children(recursive=True):
        try:
            if any("hostile_worker" in part for part in child.cmdline()):
                found.append(child)
        except psutil.Error:
            continue
    return found


def _pool(size: int, *, min_idle: int = 0, idle_timeout: float | None) -> WorkerProcessPool:
    return WorkerProcessPool(
        size,
        command=[*worker_interpreter(script=str(HOSTILE)), "--memory-mb=512"],
        memory_mb=512,
        kill_grace=GRACE,
        startup_timeout=60,
        max_output_bytes=1024 * 1024,
        min_idle=min_idle,
        idle_timeout=idle_timeout,
    )


@pytest.fixture
def pools() -> Iterator[list[WorkerProcessPool]]:
    created: list[WorkerProcessPool] = []
    try:
        yield created
    finally:
        for pool in created:
            pids = pool.pids()
            assert pool.shutdown() == 0
            assert all(_gone(pid) for pid in pids)
        assert _wait_until(lambda: _hostile_children() == [], 5.0), "worker left running"


def _reapers() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "evident-worker-reaper"]


def test_idle_timeout_is_validated() -> None:
    for bad in (0, -1.0):
        with pytest.raises(ValueError, match="idle_timeout"):
            WorkerProcessPool(1, idle_timeout=bad)


def test_settings_default_keeps_idle_workers() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.tool_worker_idle_timeout_seconds == 0.0
    with pytest.raises(ValidationError):
        Settings(_env_file=None, tool_worker_idle_timeout_seconds=-1)  # type: ignore[call-arg]


def test_without_idle_timeout_workers_are_kept(pools: list[WorkerProcessPool]) -> None:
    before = len(_reapers())
    pool = _pool(1, idle_timeout=None)
    pools.append(pool)
    assert len(_reapers()) == before  # no reaper thread
    assert pool.call("echo", {"n": 1}, timeout=10).status == "ok"
    pid = pool.pids()[0]
    time.sleep(0.6)
    assert pool.reap_idle(now=time.monotonic() + 3600) == 0
    assert pool.pids() == [pid]


def test_idle_worker_is_stopped_and_a_later_call_starts_a_fresh_one(
    pools: list[WorkerProcessPool],
) -> None:
    pool = _pool(2, idle_timeout=0.3)
    pools.append(pool)
    first = pool.call("echo", {"n": 1}, timeout=10)
    assert first.status == "ok"
    old = first.worker_pid
    assert old is not None
    assert _wait_until(lambda: pool.pids() == [], 10.0), "idle worker was not reaped"
    assert _gone(old)
    assert pool.stats["reaped"] == 1
    assert pool.stats["terminated"] == 0  # reaping is not reported as a call termination

    second = pool.call("echo", {"n": 2}, timeout=10, startup_deadline=time.monotonic() + 30)
    assert second.status == "ok"
    assert second.worker_pid not in (None, old)


def test_reaping_keeps_min_idle(pools: list[WorkerProcessPool]) -> None:
    pool = _pool(2, min_idle=1, idle_timeout=0.3)
    pools.append(pool)
    assert pool.warm(2) == 2
    assert _wait_until(lambda: pool.stats["reaped"] == 1, 10.0)
    time.sleep(1.0)  # several more reaper passes
    assert len(pool.pids()) == 1
    assert pool.stats["reaped"] == 1


def test_busy_worker_is_not_reaped_and_timeout_still_kills(
    pools: list[WorkerProcessPool],
) -> None:
    pool = _pool(1, idle_timeout=0.1)
    pools.append(pool)
    outcome = pool.call("sleep", {}, timeout=1.2, startup_deadline=time.monotonic() + 30)
    assert outcome.status == "timeout"
    assert outcome.terminated is True
    assert outcome.duration_ms >= 1_000  # ran for its full timeout despite idle_timeout=0.1
    assert pool.stats["reaped"] == 0
    assert pool.stats["terminated"] == 1
    # Recovery: the next call gets a new worker and succeeds.
    again = pool.call("echo", {"n": 1}, timeout=10, startup_deadline=time.monotonic() + 30)
    assert again.status == "ok"
    assert again.worker_pid != outcome.worker_pid


def test_cancellation_still_terminates_with_reaping_enabled(
    pools: list[WorkerProcessPool],
) -> None:
    pool = _pool(1, idle_timeout=0.2)
    pools.append(pool)
    cancel = threading.Event()
    threading.Timer(0.8, cancel.set).start()
    outcome = pool.call(
        "sleep", {}, timeout=30, cancel_event=cancel, startup_deadline=time.monotonic() + 30
    )
    assert outcome.status == "cancelled"
    assert outcome.terminated is True
    assert outcome.worker_pid is not None
    assert _gone(outcome.worker_pid)
    assert pool.call("echo", {"n": 1}, timeout=10).status == "ok"


def test_shutdown_stops_the_reaper(pools: list[WorkerProcessPool]) -> None:
    before = len(_reapers())
    pool = _pool(1, idle_timeout=0.2)
    assert len(_reapers()) == before + 1
    assert pool.call("echo", {"n": 1}, timeout=10).status == "ok"
    assert pool.shutdown() == 0
    assert _wait_until(lambda: len(_reapers()) == before, 5.0)
    assert pool.reap_idle() == 0  # closed pool: nothing to do
