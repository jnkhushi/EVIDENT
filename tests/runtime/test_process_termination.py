"""Phase 2 (step B): tool workers are really terminated.

Every termination test checks the operating system's view (the PID no longer exists),
not only the returned status. The hostile worker lives in ``hostile_worker.py``.
"""

from __future__ import annotations

import os
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import psutil
import pytest

from evident.runtime.executor import ToolExecutor
from evident.runtime.process_pool import WorkerProcessPool, worker_interpreter
from evident.runtime.registry import ToolRegistry
from evident.runtime.types import ToolErrorCategory, ToolSpec

HOSTILE = Path(__file__).with_name("hostile_worker.py")
IS_WINDOWS = sys.platform == "win32"
GRACE = 0.5


def _gone(pid: int | None, within: float = 5.0) -> bool:
    assert pid is not None
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        if not psutil.pid_exists(pid):
            return True
        try:
            if psutil.Process(pid).status() == psutil.STATUS_ZOMBIE:
                return True
        except psutil.NoSuchProcess:
            return True
        time.sleep(0.05)
    return False


def _worker_children() -> list[psutil.Process]:
    found = []
    for child in psutil.Process().children(recursive=True):
        try:
            if any("hostile_worker" in part for part in child.cmdline()):
                found.append(child)
        except psutil.Error:
            continue
    return found


@pytest.fixture
def pool() -> Iterator[WorkerProcessPool]:
    workers = WorkerProcessPool(
        2,
        command=[*worker_interpreter(script=str(HOSTILE)), "--memory-mb=512"],
        memory_mb=512,
        kill_grace=GRACE,
        startup_timeout=60,
        max_output_bytes=1024 * 1024,
    )
    try:
        yield workers
    finally:
        pids = workers.pids()
        assert workers.shutdown() == 0
        assert all(_gone(pid) for pid in pids)
        assert _worker_children() == []


def _call(pool: WorkerProcessPool, op: str, timeout: float = 1.0, **payload: object):
    pool.warm(1)
    started = time.monotonic()
    outcome = pool.call(op, dict(payload), timeout=timeout)
    return outcome, time.monotonic() - started


def test_healthy_worker_is_reused(pool: WorkerProcessPool) -> None:
    first, _ = _call(pool, "echo", value=1)
    second, _ = _call(pool, "echo", value=2)
    assert first.status == second.status == "ok"
    assert first.result["pid"] == second.result["pid"]
    assert second.result["echo"] == {"value": 2}


@pytest.mark.parametrize("op", ["sleep", "spin", "native_block", "ignore_sigterm"])
def test_hung_worker_is_terminated_on_timeout(pool: WorkerProcessPool, op: str) -> None:
    outcome, elapsed = _call(pool, op, timeout=1.0)
    assert outcome.status == "timeout"
    assert outcome.terminated is True
    assert outcome.termination in {"terminate", "kill"}
    if op in {"ignore_sigterm", "native_block", "spin"} or IS_WINDOWS:
        # SIGTERM is ignored or cannot interrupt; Windows always kills the job.
        assert outcome.termination == "kill" or not IS_WINDOWS
    assert _gone(outcome.worker_pid), f"worker {outcome.worker_pid} survived ({op})"
    assert elapsed < 1.0 + GRACE + 3.0
    # The pool recovers with a fresh process.
    after, _ = _call(pool, "echo")
    assert after.status == "ok"
    assert after.result["pid"] != outcome.worker_pid


def test_ignored_sigterm_escalates_to_kill(pool: WorkerProcessPool) -> None:
    outcome, _ = _call(pool, "ignore_sigterm", timeout=0.5)
    assert outcome.termination == "kill"
    assert _gone(outcome.worker_pid)


def test_cancellation_terminates_running_worker(pool: WorkerProcessPool) -> None:
    pool.warm(1)
    cancel = threading.Event()
    timer = threading.Timer(0.3, cancel.set)
    timer.start()
    started = time.monotonic()
    outcome = pool.call("spin", {}, timeout=30, cancel_event=cancel)
    elapsed = time.monotonic() - started
    timer.cancel()
    assert outcome.status == "cancelled"
    assert outcome.terminated is True
    assert _gone(outcome.worker_pid)
    assert elapsed < 0.3 + GRACE + 3.0


def test_output_flood_is_cut_off(pool: WorkerProcessPool) -> None:
    outcome, _ = _call(pool, "flood", timeout=10)
    assert outcome.status == "output_too_large"
    assert outcome.terminated is True
    assert _gone(outcome.worker_pid)


def test_malformed_frame_terminates_worker(pool: WorkerProcessPool) -> None:
    outcome, _ = _call(pool, "garbage", timeout=10)
    assert outcome.status == "crashed"
    assert _gone(outcome.worker_pid)


def test_crash_is_reported_and_replaced(pool: WorkerProcessPool) -> None:
    outcome, _ = _call(pool, "crash", timeout=10)
    assert outcome.status == "crashed"
    assert outcome.terminated is False
    assert outcome.exit_code == 3
    assert _call(pool, "echo")[0].status == "ok"


def test_memory_cap_is_enforced_by_the_os(pool: WorkerProcessPool) -> None:
    # The worker is capped at 512 MiB; ask it to allocate 2 GiB.
    outcome, _ = _call(pool, "alloc", timeout=60, mb=2048)
    assert outcome.status in {"error", "crashed"}
    if outcome.status == "error":
        assert outcome.error == "resource_limit"
    # A small allocation still works afterwards (same or new worker).
    assert _call(pool, "alloc", timeout=30, mb=16)[0].status == "ok"


def test_worker_cannot_leave_child_processes_behind(pool: WorkerProcessPool) -> None:
    spawned, _ = _call(pool, "spawn_child", timeout=30)
    assert spawned.status == "ok"
    if IS_WINDOWS:
        # Job Object active-process limit of 1: creating a child process is refused.
        assert spawned.result["spawned"] is False
        return
    child_pid = spawned.result["child_pid"]
    assert psutil.pid_exists(child_pid)
    outcome, _ = _call(pool, "sleep", timeout=0.5)
    assert outcome.terminated is True
    assert _gone(child_pid), "grandchild survived the worker's termination"


def test_worker_environment_has_no_secrets(pool: WorkerProcessPool, monkeypatch) -> None:
    monkeypatch.setenv("EVIDENT_API_KEYS", "must-not-leak-0123456789")
    monkeypatch.setenv("EVIDENT_API_KEY_SHA256", "a" * 64)
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "must-not-leak")
    outcome, _ = _call(pool, "env", timeout=30)
    keys = set(outcome.result["keys"])
    assert not any(key.upper().startswith("EVIDENT_") for key in keys)
    assert "AWS_SECRET_ACCESS_KEY" not in {key.upper() for key in keys}


def test_os_limits_are_applied(pool: WorkerProcessPool) -> None:
    pool.warm(1)
    limits = pool._idle[0].limits  # noqa: SLF001 - verifying the applied limits
    if IS_WINDOWS:
        assert limits["process_memory_limit"] == 512 * 1024 * 1024
        assert limits["active_process_limit"] == 1
    else:
        assert limits["RLIMIT_DATA"] == 512 * 1024 * 1024
        assert limits["RLIMIT_CORE"] == 0


def test_shutdown_terminates_busy_workers(pool: WorkerProcessPool) -> None:
    pool.warm(1)
    results: list[object] = []
    thread = threading.Thread(
        target=lambda: results.append(pool.call("spin", {}, timeout=60)), daemon=True
    )
    thread.start()
    time.sleep(0.5)
    pids = pool.pids()
    assert pool.shutdown() == 0
    thread.join(10)
    assert not thread.is_alive()
    assert all(_gone(pid) for pid in pids)
    assert results and results[0].status in {"crashed", "cancelled", "timeout"}


# --- executor integration ----------------------------------------------------------------


class _Empty:
    pass


def _executor(pool: WorkerProcessPool) -> ToolExecutor:
    from pydantic import BaseModel

    class Payload(BaseModel):
        n: int = 0

    registry = ToolRegistry()
    for op in ("spin", "echo"):
        registry.register(
            ToolSpec(
                name=f"hostile_{op}",
                description=op,
                input_model=Payload,
                handler=lambda _payload: None,
                timeout_seconds=1.0,
                isolated_op=op,
                prepare=lambda payload: payload.model_dump(),
            )
        )
    return ToolExecutor(registry, max_concurrent=2, process_pool=pool, interrupt_grace=GRACE)


class _Recorder:
    def __init__(self) -> None:
        self.events: list[object] = []

    def add(self, event: object) -> None:
        self.events.append(event)


def test_executor_reports_termination_not_abandonment(pool: WorkerProcessPool) -> None:
    executor = _executor(pool)
    recorder = _Recorder()
    pool.warm(1)
    result = executor.execute(
        "hostile_spin",
        {"n": 1},
        execution_id="e" * 32,
        recorder=recorder,
        deadline=time.monotonic() + 10,
    )
    assert result.error_category is ToolErrorCategory.TIMEOUT
    assert result.terminated is True and result.abandoned is False
    assert result.isolation == "process"
    meta = recorder.events[-1].output_meta  # type: ignore[attr-defined]
    assert meta["terminated"] is True and meta["isolation"] == "process"
    assert executor.abandoned == 0


def test_executor_cancellation_terminates_during_call(pool: WorkerProcessPool) -> None:
    executor = _executor(pool)
    pool.warm(1)
    cancel = threading.Event()
    threading.Timer(0.3, cancel.set).start()
    started = time.monotonic()
    result = executor.execute(
        "hostile_spin",
        {"n": 1},
        execution_id="f" * 32,
        recorder=_Recorder(),
        deadline=time.monotonic() + 30,
        cancel_event=cancel,
    )
    assert result.error_category is ToolErrorCategory.CANCELLED
    assert result.terminated is True
    assert time.monotonic() - started < 0.3 + GRACE + 3.0


def test_terminate_is_idempotent_and_thread_safe(pool: WorkerProcessPool) -> None:
    """Regression: pool shutdown and the calling thread can both stop a busy worker.

    Before the fix, a second ``terminate`` on Windows (job already closed) fell into the
    POSIX branch and raised ``AttributeError: os.killpg``; on POSIX it could signal a
    recycled process group.
    """
    pool.warm(2)
    first, second = list(pool._idle)  # noqa: SLF001 - exercising the worker directly
    assert first.terminate(grace=GRACE) == first.terminate(grace=GRACE)
    assert _gone(first.pid)

    methods: list[str] = []
    errors: list[BaseException] = []

    def stop() -> None:
        try:
            methods.append(second.terminate(grace=GRACE))
        except BaseException as exc:  # noqa: BLE001 - the assertion reports it
            errors.append(exc)

    threads = [threading.Thread(target=stop) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(15)
    assert errors == []
    assert len(methods) == 4 and len(set(methods)) == 1
    assert _gone(second.pid)


def test_startup_past_the_deadline_is_a_counted_timeout(pool: WorkerProcessPool) -> None:
    """A cold worker that cannot start before the deadline is killed and reported as timeout."""
    assert pool.pids() == []
    outcome = pool.call("echo", {}, timeout=10, startup_deadline=time.monotonic() + 0.05)
    assert outcome.status == "timeout"
    assert pool.stats["start_failures"] == 1
    assert pool.stats["calls"] == 0
    assert pool.pids() == []
    time.sleep(0.5)
    assert _worker_children() == [], "a half-started worker was left running"


def test_no_worker_processes_survive_module(pool: WorkerProcessPool) -> None:
    _call(pool, "echo")
    assert os.getpid() not in pool.pids()
