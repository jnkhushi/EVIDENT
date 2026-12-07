"""Phase 2 reliability: warm-up, background replacement and the pool size bound.

Regression for the worker-recovery failure: after a kill, the next request started a cold
worker whose start-up (~0.9 s) plus first-use cost (~0.5 s) was charged to a 1.5 s
budget, so the healthy new worker was killed too; under CPU load this repeated on every
request. These tests use the hostile test worker with an artificial start-up delay so the
slow start is deterministic, and check the operating system's view of the processes.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import psutil
import pytest
from pydantic import ValidationError

from evident.config import Settings
from evident.runtime.process_pool import WorkerProcessPool, WorkerStartError, worker_interpreter
from evident.runtime.worker import read_frame

HOSTILE = Path(__file__).with_name("hostile_worker.py")
GRACE = 0.5


def _hostile_children() -> list[psutil.Process]:
    found = []
    for child in psutil.Process().children(recursive=True):
        try:
            if any("hostile_worker" in part for part in child.cmdline()):
                found.append(child)
        except psutil.Error:
            continue
    return found


def _wait_until(predicate, within: float = 15.0) -> bool:  # noqa: ANN001
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def _gone(pid: int, within: float = 5.0) -> bool:
    return _wait_until(lambda: not psutil.pid_exists(pid), within)


def _pool(size: int, *, min_idle: int, extra: tuple[str, ...] = ()) -> WorkerProcessPool:
    return WorkerProcessPool(
        size,
        command=[*worker_interpreter(script=str(HOSTILE)), "--memory-mb=512", *extra],
        memory_mb=512,
        kill_grace=GRACE,
        startup_timeout=60,
        max_output_bytes=1024 * 1024,
        min_idle=min_idle,
    )


@pytest.fixture
def pools() -> Iterator[list[WorkerProcessPool]]:
    """Pools created by a test; each is shut down and checked for leftovers."""
    created: list[WorkerProcessPool] = []
    try:
        yield created
    finally:
        for pool in created:
            pids = pool.pids()
            assert pool.shutdown() == 0
            assert all(_gone(pid) for pid in pids)
        assert _wait_until(lambda: _hostile_children() == [], 5.0), "worker left running"


def test_min_idle_is_validated() -> None:
    with pytest.raises(ValueError, match="min_idle"):
        WorkerProcessPool(2, min_idle=3)
    with pytest.raises(ValueError, match="min_idle"):
        WorkerProcessPool(2, min_idle=-1)


def test_settings_refuse_more_spares_than_concurrency() -> None:
    with pytest.raises(ValidationError, match="tool_worker_min_idle"):
        Settings(_env_file=None, tool_max_concurrent=2, tool_worker_min_idle=3)  # type: ignore[call-arg]
    assert Settings(_env_file=None).tool_worker_min_idle == 1  # type: ignore[call-arg]


def test_real_worker_warms_up_before_ready() -> None:
    """The production worker pays its first-use cost before reporting ready."""
    process = subprocess.Popen(  # noqa: S603 - the package's own worker module
        worker_interpreter("evident.runtime.worker"),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    try:
        assert process.stdout is not None
        frame = read_frame(process.stdout, 1024 * 1024)
        assert frame is not None
        ready = json.loads(frame)
        assert ready["ready"] is True
        assert ready["warmed"] is True
    finally:
        assert process.stdin is not None
        process.stdin.close()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:  # pragma: no cover - reported by the assert
            process.kill()
            process.wait(timeout=10)
    assert process.returncode == 0


def test_real_worker_serves_a_query_under_default_limits() -> None:
    """Regression (found on Linux): with the default 1 GiB memory setting the real worker
    never became ready, because RLIMIT_AS counted DuckDB's ~1.26 GB of address-space
    reservations. The limit is now RLIMIT_DATA at the same configured value."""
    pool = WorkerProcessPool(1, kill_grace=GRACE)  # default memory and command
    try:
        record = [
            "ev-1", "s-1", "d-1", "log", "2026-01-01T00:00:00+00:00", None,
            '{"text": "hello"}', "{}",
        ]  # fmt: skip
        outcome = pool.call(
            "scenario_sql",
            {"sql": "SELECT count(*) AS n FROM evidence", "max_rows": 10, "records": [record]},
            timeout=30,
            startup_deadline=time.monotonic() + 60,
        )
        assert outcome.status == "ok", outcome
        assert outcome.result["rows"] == [[1]]
        if sys.platform.startswith("linux"):
            limits = pool._idle[0].limits  # noqa: SLF001 - verifying the applied limit
            assert limits["RLIMIT_DATA"] == 1024 * 1024 * 1024
    finally:
        assert pool.shutdown() == 0


def test_failed_warm_up_is_a_start_failure(pools: list[WorkerProcessPool]) -> None:
    pool = _pool(1, min_idle=0, extra=("--fail-warmup",))
    pools.append(pool)
    with pytest.raises(WorkerStartError):
        pool.warm(1)
    assert pool.pids() == []


def test_killed_worker_is_replaced_without_a_request(pools: list[WorkerProcessPool]) -> None:
    pool = _pool(2, min_idle=1)
    pools.append(pool)
    assert pool.ensure_min_idle() == 1
    assert _wait_until(lambda: len(pool.pids()) == 1)
    victim = pool.pids()[0]

    outcome = pool.call("sleep", {}, timeout=0.3)
    assert outcome.status == "timeout"
    assert outcome.terminated is True
    assert outcome.worker_pid == victim
    assert _gone(victim)

    # No further call: the pool starts the replacement on its own.
    assert _wait_until(lambda: len(pool.pids()) >= 1 and victim not in pool.pids())
    assert pool.stats["terminated"] == 1
    assert pool.stats["replenished"] >= 2  # the initial spare and the replacement


def test_slow_starts_do_not_cascade_into_kills(pools: list[WorkerProcessPool]) -> None:
    """Kill, then a short request, several times over, with a slow-starting worker.

    The follow-up request has a 0.5 s operation timeout while a worker takes 0.8 s to
    start. It must get a worker whose start-up is not charged to that timeout, so only the
    deliberately long calls are ever terminated.
    """
    pool = _pool(2, min_idle=1, extra=("--startup-delay=0.8",))
    pools.append(pool)
    pool.warm(1)
    rounds = 3
    for _ in range(rounds):
        killed = pool.call("sleep", {}, timeout=0.3)
        assert killed.status == "timeout"
        follow_up = pool.call(
            "echo", {"n": 1}, timeout=0.5, startup_deadline=time.monotonic() + 0.5 + 10
        )
        assert follow_up.status == "ok", follow_up
    assert pool.stats["terminated"] == rounds
    assert pool.stats["start_failures"] == 0


def test_pool_never_holds_more_than_size_workers(pools: list[WorkerProcessPool]) -> None:
    """Concurrent kills, background replacements and cold calls stay within ``size``."""
    size = 3
    pool = _pool(size, min_idle=2, extra=("--startup-delay=0.2",))
    pools.append(pool)
    peak = 0
    stop = threading.Event()

    def watch() -> None:
        nonlocal peak
        while not stop.is_set():
            peak = max(peak, len(_hostile_children()))
            time.sleep(0.01)

    statuses: list[str] = []
    errors: list[BaseException] = []

    def client() -> None:
        try:
            for _ in range(3):
                statuses.append(pool.call("sleep", {}, timeout=0.2).status)
                statuses.append(
                    pool.call(
                        "echo", {}, timeout=2.0, startup_deadline=time.monotonic() + 20
                    ).status
                )
        except BaseException as exc:  # noqa: BLE001 - reported by the assertion
            errors.append(exc)

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    pool.ensure_min_idle()
    clients = [threading.Thread(target=client) for _ in range(size)]
    for thread in clients:
        thread.start()
    for thread in clients:
        thread.join(120)
    stop.set()
    watcher.join(5)

    assert errors == []
    assert statuses.count("timeout") == size * 3
    assert statuses.count("ok") == size * 3
    assert peak <= size, f"{peak} worker processes for a pool of {size}"
    assert len(pool.pids()) <= size


def test_waiting_for_a_background_start_respects_the_deadline(
    pools: list[WorkerProcessPool],
) -> None:
    pool = _pool(1, min_idle=1, extra=("--startup-delay=3",))
    pools.append(pool)
    assert pool.ensure_min_idle() == 1
    outcome = pool.call("echo", {}, timeout=5, startup_deadline=time.monotonic() + 0.2)
    assert outcome.status == "timeout"
    assert pool.stats["startup_waits_expired"] == 1
    assert pool.stats["calls"] == 0


def test_shutdown_during_a_background_start_leaves_nothing(
    pools: list[WorkerProcessPool],
) -> None:
    pool = _pool(1, min_idle=1, extra=("--startup-delay=30",))
    assert pool.ensure_min_idle() == 1
    assert _wait_until(lambda: len(_hostile_children()) == 1)
    started = time.monotonic()
    assert pool.shutdown() == 0
    assert time.monotonic() - started < 10, "shutdown waited for the slow start"
    assert _wait_until(lambda: _hostile_children() == [], 5.0)
    assert pool.pids() == []
    pools.append(pool)  # shutdown is idempotent; the fixture re-checks for leftovers


def test_worker_started_from_an_exited_thread_survives(pools: list[WorkerProcessPool]) -> None:
    """Regression (found on Linux): a worker asks for SIGKILL when its parent goes away, and
    Linux sends it when the *thread* that forked the worker exits. Workers started by a
    short-lived thread (background replacement) were killed right after start-up."""
    pool = _pool(1, min_idle=0)
    pools.append(pool)
    starter = threading.Thread(target=pool.warm, args=(1,))
    starter.start()
    starter.join(60)
    assert not starter.is_alive()
    victim = pool.pids()[0]
    time.sleep(1.0)  # the kernel signal, if any, is immediate
    assert psutil.pid_exists(victim)
    assert psutil.Process(victim).status() != psutil.STATUS_ZOMBIE
    outcome = pool.call("echo", {"n": 1}, timeout=5)
    assert outcome.status == "ok", outcome
    assert outcome.worker_pid == victim


_PARENT_SCRIPT = """
import sys, threading, time
from evident.runtime.process_pool import WorkerProcessPool, worker_interpreter
pool = WorkerProcessPool(
    1, command=[*worker_interpreter(script=sys.argv[1]), "--memory-mb=512"], memory_mb=512,
    startup_timeout=60,
)
starter = threading.Thread(target=pool.warm, args=(1,))
starter.start()
starter.join()
print(pool.pids()[0], flush=True)
time.sleep(120)
"""


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="PR_SET_PDEATHSIG is Linux-only")
def test_worker_dies_when_its_parent_process_is_killed() -> None:
    """The parent-death signal still protects against orphans: killing the API process
    (here a stand-in parent) kills its workers."""
    parent = subprocess.Popen(  # noqa: S603 - fixed test script
        [sys.executable, "-c", _PARENT_SCRIPT, str(HOSTILE)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        assert parent.stdout is not None
        worker = int(parent.stdout.readline())
        assert psutil.pid_exists(worker)
    finally:
        parent.kill()
        parent.wait(10)

    def gone() -> bool:
        try:
            return psutil.Process(worker).status() == psutil.STATUS_ZOMBIE
        except psutil.NoSuchProcess:
            return True

    assert _wait_until(gone, 5.0), "worker outlived its parent process"


def _replenisher_threads() -> list[threading.Thread]:
    return [t for t in threading.enumerate() if t.name == "evident-worker-replenish"]


def test_shutdown_abort_of_a_background_start_is_not_a_start_failure(
    pools: list[WorkerProcessPool],
) -> None:
    """Regression: every service shutdown aborted the spare's start, and the pool counted
    that expected cancellation as a start failure and set the retry pause."""
    pool = _pool(1, min_idle=1, extra=("--startup-delay=30",))
    assert pool.ensure_min_idle() == 1
    assert _wait_until(lambda: len(_hostile_children()) == 1)
    assert pool.shutdown() == 0
    assert pool.stats["start_failures"] == 0
    assert pool.stats["starts_cancelled"] == 1
    assert pool._replenish_after == 0.0, "an expected cancellation set the retry pause"
    assert _wait_until(lambda: _replenisher_threads() == [], 5.0), "replenisher left running"
    assert _wait_until(lambda: _hostile_children() == [], 5.0)
    assert pool.pids() == []
    pools.append(pool)


def test_genuine_background_start_failure_is_counted_and_paused(
    pools: list[WorkerProcessPool],
) -> None:
    pool = _pool(1, min_idle=1, extra=("--fail-warmup",))
    pools.append(pool)
    before = time.monotonic()
    assert pool.ensure_min_idle() == 1
    assert _wait_until(lambda: pool.stats["start_failures"] == 1)
    assert pool.stats["starts_cancelled"] == 0
    assert pool._replenish_after > before, "a genuine failure must set the retry pause"
    assert pool.ensure_min_idle() == 0  # still paused
    assert pool.pids() == []
