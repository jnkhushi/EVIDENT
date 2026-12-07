"""Supervised pool of tool worker processes with real termination.

Each call runs in a separate OS process. When a call exceeds its timeout or its cancel
event is set, the worker process is **terminated** (POSIX: SIGTERM to its process group,
then SIGKILL after a grace period; Windows: ``TerminateJobObject``) and reaped. The outcome
records whether the process was terminated and how, so a cooperative stop is never
reported as a kill.

Replacement: with ``min_idle > 0`` the pool starts that many workers ahead of time (when
``ensure_min_idle`` is called) and, after a worker is terminated or found dead, starts a
replacement in a background thread, so a request after a kill does not pay the worker's
start-up time. Taking an idle worker for a call does not start another one: the worker
returns to idle when the call ends. A call that finds no idle worker
waits for a background start already in flight instead of starting a second process; the
pool never holds more than ``size`` workers (idle + busy + starting).

Idle reaping: with ``idle_timeout`` set, a background thread terminates workers that have sat
idle for that long (oldest first), never going below ``min_idle``. A later call starts a fresh
worker, so memory is only held while the pool is in use. Without ``idle_timeout`` (the default)
idle workers are kept until shutdown.
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from evident.exceptions import CapacityError
from evident.runtime.oslimits import IS_WINDOWS, LimitError, WindowsJob, worker_environment
from evident.runtime.worker import _HEADER, encode

_POLL_SECONDS = 0.02
# After a background start fails, wait this long before trying again in the background.
# Calls can still start their own worker meanwhile, so this only prevents a retry storm.
_REPLENISH_BACKOFF_SECONDS = 1.0
# Upper bound for shutdown() to wait for a background start it has already aborted.
_REPLENISHER_JOIN_SECONDS = 10.0


@dataclass
class WorkerCallOutcome:
    """Result of one call. ``status`` is one of ``ok``, ``error``, ``timeout``,
    ``cancelled``, ``crashed``, ``output_too_large``, ``startup_failed``."""

    status: str
    result: Any = None
    error: str | None = None
    terminated: bool = False
    termination: str | None = None  # "terminate" | "kill" | None
    worker_pid: int | None = None
    exit_code: int | None = None
    duration_ms: float = 0.0


class _Spawner:
    """Launches worker processes from one long-lived thread.

    On Linux the worker asks for ``PR_SET_PDEATHSIG`` (SIGKILL when its parent goes away).
    The kernel sends that signal when the *thread* that forked the child exits, not only
    when the whole process exits. Workers are started from short-lived threads (background
    replacement, request threads), so each would be killed as soon as its starting thread
    finished. Every ``Popen`` therefore runs on this daemon thread, which lives as long as
    the API process; the signal still fires when the process dies. Only the launch runs
    here: waiting for the worker's ``ready`` frame stays in the caller, so starts are not
    serialised.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests: queue.SimpleQueue[
            tuple[list[str], dict[str, Any], dict[str, Any], threading.Event]
        ] = queue.SimpleQueue()
        self._thread: threading.Thread | None = None

    def popen(self, args: list[str], kwargs: dict[str, Any]) -> subprocess.Popen[bytes]:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._run, name="evident-worker-spawner", daemon=True
                )
                self._thread.start()
        box: dict[str, Any] = {}
        done = threading.Event()
        self._requests.put((args, kwargs, box, done))
        done.wait()
        if "error" in box:
            raise box["error"]
        return box["process"]

    def _run(self) -> None:
        while True:
            args, kwargs, box, done = self._requests.get()
            try:
                box["process"] = subprocess.Popen(args, **kwargs)  # noqa: S603
            except BaseException as exc:  # noqa: BLE001 - re-raised in the caller's thread
                box["error"] = exc
            finally:
                done.set()


_SPAWNER = _Spawner()


class WorkerStartError(RuntimeError):
    pass


class WorkerStartCancelled(WorkerStartError):
    """The start was aborted because the pool is shutting down: expected, not a failure."""


class _Worker:
    def __init__(
        self,
        command: Sequence[str],
        *,
        memory_bytes: int,
        max_output_bytes: int,
        startup_timeout: float,
        abort: threading.Event | None = None,
    ) -> None:
        self.max_output_bytes = max_output_bytes
        self.workdir = tempfile.mkdtemp(prefix="evident-worker-")
        self.job: WindowsJob | None = None
        # terminate() can race: pool shutdown and the calling thread may both stop a busy
        # worker. The lock makes it run once; later calls return the recorded method.
        self._term_lock = threading.Lock()
        self._termination: str | None = None
        self._frames: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._next_id = 0
        popen_kwargs: dict[str, Any] = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.DEVNULL,
            "cwd": self.workdir,
            "env": worker_environment(),
            "close_fds": True,
        }
        if IS_WINDOWS:
            popen_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            # Create the job before the process so a failure leaves nothing running.
            self.job = WindowsJob(memory_bytes)
        else:
            popen_kwargs["start_new_session"] = True
        try:
            self.process = _SPAWNER.popen(list(command), popen_kwargs)
        except OSError as exc:
            self._cleanup_files()
            if self.job is not None:
                self.job.close()
            raise WorkerStartError("cannot start worker process") from exc
        self.pid = self.process.pid
        try:
            if self.job is not None:
                self.job.assign(self.pid)
                self.limits: dict[str, Any] = self.job.limits()
            self._reader = threading.Thread(
                target=self._read_loop, name=f"evident-worker-reader-{self.pid}", daemon=True
            )
            self._reader.start()
            # ``abort`` is the pool's shutdown signal: a start in progress stops promptly.
            ready = self._await_frame(time.monotonic() + startup_timeout, abort)
            if ready[0] == "cancelled":
                raise WorkerStartCancelled("worker start aborted by pool shutdown")
            if ready[0] != "frame" or not isinstance(ready[1], dict) or not ready[1].get("ready"):
                raise WorkerStartError(f"worker did not become ready ({ready[0]})")
            if self.job is None:
                self.limits = dict(ready[1].get("limits") or {})
                if "RLIMIT_DATA" not in self.limits:
                    raise WorkerStartError("worker did not report its OS limits")
        except (LimitError, WorkerStartError) as exc:
            self.terminate(grace=0)
            if isinstance(exc, WorkerStartCancelled):
                raise WorkerStartCancelled(str(exc)) from exc
            raise WorkerStartError(str(exc)) from exc

    # --- I/O ---
    def _read_loop(self) -> None:
        stream = self.process.stdout
        assert stream is not None
        try:
            while True:
                header = stream.read(_HEADER.size)
                if len(header) < _HEADER.size:
                    self._frames.put(("eof", None))
                    return
                (length,) = _HEADER.unpack(header)
                if length > self.max_output_bytes:
                    self._frames.put(("oversize", length))
                    return
                body = stream.read(length)
                if len(body) < length:
                    self._frames.put(("eof", None))
                    return
                try:
                    self._frames.put(("frame", json.loads(body)))
                except ValueError:
                    self._frames.put(("malformed", None))
                    return
        except (OSError, ValueError):
            self._frames.put(("eof", None))

    def _await_frame(
        self, deadline: float, cancel_event: threading.Event | None
    ) -> tuple[str, Any]:
        while True:
            if cancel_event is not None and cancel_event.is_set():
                return ("cancelled", None)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return ("timeout", None)
            try:
                return self._frames.get(timeout=min(_POLL_SECONDS, remaining))
            except queue.Empty:
                continue

    def call(
        self, op: str, payload: dict[str, Any], deadline: float, cancel_event: Any
    ) -> tuple[str, Any]:
        self._next_id += 1
        request_id = self._next_id
        stdin = self.process.stdin
        assert stdin is not None
        try:
            stdin.write(encode({"id": request_id, "op": op, "payload": payload}))
            stdin.flush()
        except (OSError, ValueError):
            return ("eof", None)
        kind, value = self._await_frame(deadline, cancel_event)
        if kind == "frame" and (not isinstance(value, dict) or value.get("id") != request_id):
            return ("malformed", None)
        return kind, value

    # --- lifecycle ---
    def alive(self) -> bool:
        return self.process.poll() is None

    def terminate(self, grace: float) -> str:
        """Stop the worker and every process it may have started; return the method.

        Idempotent and thread-safe: only the first call acts. This matters on POSIX, where a
        second ``killpg`` after the worker was reaped could signal a recycled process group.
        """
        with self._term_lock:
            if self._termination is not None:
                return self._termination
            method = "terminate"
            if IS_WINDOWS:
                if self.job is not None:
                    self.job.terminate()
                else:  # pragma: no cover - the job lives until the first termination
                    self.process.kill()
                method = "kill"  # TerminateJobObject is an immediate, unconditional kill
            else:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(self.pid, signal.SIGTERM)
                try:
                    self.process.wait(timeout=max(0.0, grace))
                except subprocess.TimeoutExpired:
                    method = "kill"
                # Also kill any remaining members of the process group (grandchildren).
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(self.pid, signal.SIGKILL)
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:  # pragma: no cover - should never happen
                self.process.kill()
                self.process.wait(timeout=10)
            self._close()
            self._termination = method
            return method

    def close(self) -> None:
        """Graceful stop for an idle worker: close stdin, then make sure it is gone."""
        with contextlib.suppress(OSError, ValueError):
            if self.process.stdin is not None:
                self.process.stdin.close()
        try:
            self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.terminate(grace=0)
            return
        with self._term_lock:
            if self._termination is None:
                self._close()
                self._termination = "exited"

    def _close(self) -> None:
        for stream in (self.process.stdin, self.process.stdout):
            with contextlib.suppress(OSError, ValueError):
                if stream is not None:
                    stream.close()
        if self.job is not None:
            self.job.close()
            self.job = None
        self._cleanup_files()

    def _cleanup_files(self) -> None:
        shutil.rmtree(self.workdir, ignore_errors=True)


def worker_interpreter(module: str | None = None, script: str | None = None) -> list[str]:
    """Interpreter prefix for a worker, run in isolated mode (``-I``).

    On Windows a virtual environment's ``python.exe`` is a launcher that starts the real
    interpreter as a *child* process, which the worker's Job Object (active-process limit
    1) correctly forbids. There the base interpreter is started directly and the
    environment's site-packages directory is added explicitly (``site.addsitedir`` also
    processes ``.pth`` files, so editable installs work).
    """
    base = getattr(sys, "_base_executable", sys.executable)
    if not IS_WINDOWS or os.path.normcase(base) == os.path.normcase(sys.executable):
        if module is not None:
            return [sys.executable, "-I", "-m", module]
        return [sys.executable, "-I", str(script)]
    import sysconfig

    site_packages = sysconfig.get_paths()["purelib"]
    if module is not None:
        target = f"import runpy; runpy.run_module({module!r}, run_name='__main__')"
    else:
        target = f"import runpy; runpy.run_path({str(script)!r}, run_name='__main__')"
    bootstrap = f"import site, sys; site.addsitedir({site_packages!r}); {target}"
    return [base, "-I", "-c", bootstrap]


def default_worker_command(
    *,
    memory_mb: int,
    duckdb_memory_mb: int,
    duckdb_threads: int,
    max_request_bytes: int,
) -> list[str]:
    return [
        *worker_interpreter("evident.runtime.worker"),
        f"--memory-mb={memory_mb}",
        f"--duckdb-memory-mb={duckdb_memory_mb}",
        f"--duckdb-threads={duckdb_threads}",
        f"--max-request-bytes={max_request_bytes}",
    ]


class WorkerProcessPool:
    """At most ``size`` concurrent calls, each in its own worker process."""

    def __init__(
        self,
        size: int,
        *,
        command: Sequence[str] | None = None,
        memory_mb: int = 1024,
        duckdb_memory_mb: int = 256,
        duckdb_threads: int = 1,
        max_request_bytes: int = 64 * 1024 * 1024,
        max_output_bytes: int = 16 * 1024 * 1024,
        kill_grace: float = 1.0,
        startup_timeout: float = 30.0,
        min_idle: int = 0,
        idle_timeout: float | None = None,
    ) -> None:
        if size < 1:
            raise ValueError("pool size must be positive")
        if not 0 <= min_idle <= size:
            raise ValueError("min_idle must be between 0 and the pool size")
        if idle_timeout is not None and idle_timeout <= 0:
            raise ValueError("idle_timeout must be positive (or None to keep idle workers)")
        self.size = size
        self.min_idle = min_idle
        self.idle_timeout = idle_timeout
        self.memory_bytes = memory_mb * 1024 * 1024
        self.command = list(
            command
            or default_worker_command(
                memory_mb=memory_mb,
                duckdb_memory_mb=duckdb_memory_mb,
                duckdb_threads=duckdb_threads,
                max_request_bytes=max_request_bytes,
            )
        )
        self.max_output_bytes = max_output_bytes
        self.kill_grace = kill_grace
        self.startup_timeout = startup_timeout
        self._slots = threading.BoundedSemaphore(size)
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._idle: list[_Worker] = []  # oldest first; calls take the most recent
        self._idle_since: dict[_Worker, float] = {}
        self._busy: set[_Worker] = set()
        # Workers being started: by a call for itself, by warm(), or in the background.
        # idle + busy + starting never exceeds ``size``.
        self._starting = 0
        # Starts whose worker will land in ``_idle`` (warm() and background replacement);
        # calls wait for these instead of starting another process.
        self._background = 0
        self._waiters = 0
        self._replenishers: set[threading.Thread] = set()
        self._replenish_after = 0.0
        self._closed = False
        self._closing = threading.Event()
        self.stats = {
            "spawned": 0,
            "terminated": 0,
            "crashed": 0,
            "calls": 0,
            "start_failures": 0,
            # Starts aborted by shutdown(); expected, so not counted as start failures.
            "starts_cancelled": 0,
            "replenished": 0,
            "startup_waits_expired": 0,
            # Idle workers stopped by the idle timeout.
            "reaped": 0,
        }
        self._reaper: threading.Thread | None = None
        if idle_timeout is not None:
            self._reaper = threading.Thread(
                target=self._reap_loop, name="evident-worker-reaper", daemon=True
            )
            self._reaper.start()

    # --- introspection (used by tests and health reporting) ---
    def pids(self) -> list[int]:
        with self._lock:
            return [worker.pid for worker in [*self._idle, *self._busy]]

    @property
    def closed(self) -> bool:
        with self._lock:
            return self._closed

    # --- lifecycle ---
    def _spawn(self, deadline: float) -> _Worker:
        timeout = min(self.startup_timeout, deadline - time.monotonic())
        if timeout <= 0:
            raise WorkerStartError("no time left to start a worker")
        worker = _Worker(
            self.command,
            memory_bytes=self.memory_bytes,
            max_output_bytes=self.max_output_bytes,
            startup_timeout=timeout,
            abort=self._closing,
        )
        with self._lock:
            self.stats["spawned"] += 1
        return worker

    def _has_room(self) -> bool:
        """Caller holds the lock."""
        return len(self._idle) + len(self._busy) + self._starting < self.size

    def warm(self, count: int | None = None) -> int:
        """Start idle workers ahead of time and wait for them; returns how many are idle.

        Raises ``WorkerStartError`` if a worker cannot be started."""
        target = min(self.size, count or self.size)
        while True:
            with self._cond:
                if self._closed:
                    return 0
                if len(self._idle) + len(self._busy) >= target:
                    return len(self._idle)
                if len(self._idle) + len(self._busy) + self._starting >= target:
                    # Enough starts are already in flight; wait for them to land.
                    self._cond.wait(timeout=_POLL_SECONDS * 5)
                    continue
                self._starting += 1
                self._background += 1
            try:
                worker = self._spawn(time.monotonic() + self.startup_timeout)
            except BaseException:
                with self._cond:
                    self._starting -= 1
                    self._background -= 1
                    self._cond.notify_all()
                raise
            self._land(worker)

    def ensure_min_idle(self) -> int:
        """Start background workers until ``min_idle`` are idle or starting, within
        ``size``. Returns how many starts were begun; never blocks on a start."""
        begun = 0
        with self._cond:
            while (
                not self._closed
                and len(self._idle) + self._background < self.min_idle
                and self._has_room()
                and time.monotonic() >= self._replenish_after
            ):
                self._starting += 1
                self._background += 1
                thread = threading.Thread(
                    target=self._replenish, name="evident-worker-replenish", daemon=True
                )
                self._replenishers.add(thread)
                thread.start()
                begun += 1
        return begun

    def _replenish(self) -> None:
        try:
            worker = self._spawn(time.monotonic() + self.startup_timeout)
        except Exception as exc:  # noqa: BLE001 - counted; a call can still start its own worker
            with self._cond:
                self._starting -= 1
                self._background -= 1
                if isinstance(exc, WorkerStartCancelled):
                    # shutdown() aborted this start: no failure, no retry pause.
                    self.stats["starts_cancelled"] += 1
                else:
                    self.stats["start_failures"] += 1
                    self._replenish_after = time.monotonic() + _REPLENISH_BACKOFF_SECONDS
                self._replenishers.discard(threading.current_thread())
                self._cond.notify_all()
            return
        with self._cond:
            self.stats["replenished"] += 1
        # Land before leaving the set, so shutdown() waits for a worker it must stop.
        self._land(worker)
        with self._cond:
            self._replenishers.discard(threading.current_thread())

    def _land(self, worker: _Worker) -> None:
        """A warm()/background start finished: make the worker idle (or stop it)."""
        with self._cond:
            self._starting -= 1
            self._background -= 1
            discard = self._closed
            if not discard:
                self._make_idle(worker)
            self._cond.notify_all()
        if discard:
            worker.terminate(grace=0)

    def _make_idle(self, worker: _Worker) -> None:
        """Caller holds the lock."""
        self._idle.append(worker)
        self._idle_since[worker] = time.monotonic()

    def reap_idle(self, now: float | None = None) -> int:
        """Terminate workers idle for at least ``idle_timeout``, oldest first, keeping
        ``min_idle``. Returns how many were stopped. A no-op without ``idle_timeout``."""
        if self.idle_timeout is None:
            return 0
        with self._cond:
            if self._closed:
                return 0
            now = time.monotonic() if now is None else now
            expired: list[_Worker] = []
            for worker in list(self._idle):
                if len(self._idle) - len(expired) <= self.min_idle:
                    break
                if now - self._idle_since.get(worker, now) >= self.idle_timeout:
                    expired.append(worker)
            for worker in expired:
                self._idle.remove(worker)
                self._idle_since.pop(worker, None)
            self.stats["reaped"] += len(expired)
            if expired:
                self._cond.notify_all()
        for worker in expired:
            # An idle worker holds no call state, so it is stopped at once (as on discard).
            worker.terminate(grace=0)
        return len(expired)

    def _reap_loop(self) -> None:
        assert self.idle_timeout is not None
        interval = min(max(self.idle_timeout / 4, 0.05), 5.0)
        while not self._closing.wait(interval):
            try:
                self.reap_idle()
            except Exception:  # noqa: BLE001, S112 - reaping is best effort; keep the thread
                continue

    def shutdown(self) -> int:
        """Stop every worker. Returns the number of worker processes still alive."""
        with self._cond:
            self._closed = True
            self._closing.set()
            workers = [*self._idle, *self._busy]
            self._idle.clear()
            self._idle_since.clear()
            replenishers = list(self._replenishers)
            self._cond.notify_all()
        for worker in workers:
            worker.terminate(grace=self.kill_grace)
        # Background starts were aborted by ``_closing``; wait for them to clean up.
        for thread in replenishers:
            thread.join(timeout=_REPLENISHER_JOIN_SECONDS)
        if self._reaper is not None and self._reaper is not threading.current_thread():
            self._reaper.join(timeout=_REPLENISHER_JOIN_SECONDS)
        return sum(1 for worker in workers if worker.alive())

    # --- calls ---
    def call(
        self,
        op: str,
        payload: dict[str, Any],
        *,
        timeout: float,
        cancel_event: threading.Event | None = None,
        startup_deadline: float | None = None,
    ) -> WorkerCallOutcome:
        """Run one operation.

        ``timeout`` bounds the operation itself and starts counting once a ready worker is
        assigned. Obtaining a worker (an idle one, a background start in flight, or a new
        one) is bounded by the pool's startup timeout and ``startup_deadline``, which also
        caps the operation (normally the execution deadline). If ``startup_deadline``
        expires before a worker is ready, the call is reported as ``timeout``."""
        started = time.monotonic()
        hard_deadline = startup_deadline if startup_deadline is not None else float("inf")
        if not self._slots.acquire(timeout=max(0.0, min(timeout, hard_deadline - started))):
            raise CapacityError("no tool worker available")
        try:
            obtain_by = min(started + self.startup_timeout, hard_deadline)
            obtained = self._obtain(obtain_by, hard_deadline, cancel_event)
            if isinstance(obtained, WorkerCallOutcome):
                obtained.duration_ms = _ms(started)
                return obtained
            deadline = min(time.monotonic() + max(0.0, timeout), hard_deadline)
            outcome = self._call_worker(obtained, op, payload, deadline, cancel_event)
            outcome.duration_ms = _ms(started)
            return outcome
        finally:
            self._slots.release()

    def _obtain(
        self, obtain_by: float, hard_deadline: float, cancel_event: threading.Event | None
    ) -> _Worker | WorkerCallOutcome:
        """Return a busy-registered worker, or the outcome explaining why there is none.

        The caller holds a call slot. Order: an idle worker; else wait for a background
        start that no other waiting call has claimed; else start a worker for this call.
        Starting only when ``background <= waiters`` keeps idle + busy + starting within
        ``size``: every slot holder owns at most one worker or waits on one background start.
        """
        with self._cond:
            while True:
                if self._closed:
                    raise CapacityError("tool worker pool is shut down")
                if self._idle:
                    worker = self._idle.pop()
                    self._idle_since.pop(worker, None)
                    self._busy.add(worker)
                    self.stats["calls"] += 1
                    break
                if self._background > self._waiters:
                    remaining = obtain_by - time.monotonic()
                    cancelled = cancel_event is not None and cancel_event.is_set()
                    if cancelled or remaining <= 0:
                        self.stats["startup_waits_expired"] += 1
                        status = "cancelled" if cancelled else _expiry(hard_deadline)
                        return WorkerCallOutcome(status, error=status)
                    self._waiters += 1
                    try:
                        self._cond.wait(timeout=min(remaining, _POLL_SECONDS * 5))
                    finally:
                        self._waiters -= 1
                    continue
                self._starting += 1
                worker = None
                break
        if worker is not None:
            # Not topped up here: a used worker returns to idle when the call ends. Starting
            # another process on every take measurably slowed concurrent work under load.
            return worker
        try:
            worker = self._spawn(obtain_by)
        except BaseException as exc:
            with self._cond:
                self._starting -= 1
                if isinstance(exc, WorkerStartCancelled):
                    self.stats["starts_cancelled"] += 1
                elif isinstance(exc, WorkerStartError):
                    self.stats["start_failures"] += 1
                self._cond.notify_all()
            if not isinstance(exc, WorkerStartError):
                raise
            status = _expiry(hard_deadline)
            return WorkerCallOutcome(status, error=status)
        with self._cond:
            self._starting -= 1
            closed = self._closed
            if not closed:
                self._busy.add(worker)
                self.stats["calls"] += 1
            self._cond.notify_all()
        if closed:
            worker.terminate(grace=0)
            raise CapacityError("tool worker pool is shut down")
        return worker

    def _call_worker(
        self,
        worker: _Worker,
        op: str,
        payload: dict[str, Any],
        deadline: float,
        cancel_event: threading.Event | None,
    ) -> WorkerCallOutcome:
        kind, value = worker.call(op, payload, deadline, cancel_event)
        if kind == "frame":
            self._release(worker)
            if value.get("ok"):
                return WorkerCallOutcome("ok", result=value.get("result"), worker_pid=worker.pid)
            return WorkerCallOutcome(
                "error", error=str(value.get("error") or "internal"), worker_pid=worker.pid
            )
        status = {
            "timeout": "timeout",
            "cancelled": "cancelled",
            "oversize": "output_too_large",
        }.get(kind, "crashed")
        if kind == "eof":
            # The pipe closes a moment before the process finishes exiting; let it exit on
            # its own so a self-inflicted crash is not reported as a supervisor kill.
            with contextlib.suppress(subprocess.TimeoutExpired):
                worker.process.wait(timeout=1.0)
        was_alive = worker.alive()
        method = worker.terminate(grace=self.kill_grace)
        with self._cond:
            self._busy.discard(worker)
            self.stats["terminated" if was_alive else "crashed"] += 1
            self._cond.notify_all()
        self.ensure_min_idle()  # replace the stopped worker without waiting for a request
        return WorkerCallOutcome(
            status,
            error=status,
            terminated=was_alive,
            termination=method if was_alive else None,
            worker_pid=worker.pid,
            exit_code=worker.process.returncode,
        )

    def _release(self, worker: _Worker) -> None:
        with self._cond:
            self._busy.discard(worker)
            if self._closed or not worker.alive():
                close = True
            else:
                self._make_idle(worker)
                close = False
            self._cond.notify_all()
        if close:
            worker.terminate(grace=0)
            self.ensure_min_idle()


def _expiry(hard_deadline: float) -> str:
    """Status for a call that got no worker: ``timeout`` once its deadline has passed."""
    return "timeout" if time.monotonic() >= hard_deadline - 0.01 else "startup_failed"


def _ms(started: float) -> float:
    return (time.monotonic() - started) * 1000
