from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
import uuid
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Any

from evident.exceptions import CapacityError
from evident.observability.traces import TraceStore

logger = logging.getLogger("evident.api.jobs")

_TERMINAL = {"completed", "failed", "cancelled"}


class RunManager:
    """Bounded, in-memory store for asynchronous investigation runs.

    Limits: ``max_concurrent`` workers, ``queue_limit`` waiting jobs, per-run
    ``timeout_seconds``, ``result_max_bytes`` result cap, and ``ttl_seconds``
    expiry for finished jobs. State is process-local (single-process only).

    Cancellation is cooperative: ``cancel`` sets a per-run event that the engine
    and executor observe between steps. A run is only reported ``cancelled``
    after the worker observes the event and the execution unwinds.
    """

    def __init__(
        self,
        *,
        max_concurrent: int = 4,
        queue_limit: int = 16,
        timeout_seconds: int = 300,
        result_max_bytes: int = 1_000_000,
        ttl_seconds: int = 3_600,
        trace_store: TraceStore | None = None,
    ) -> None:
        self.max_concurrent = max_concurrent
        self.queue_limit = queue_limit
        self.timeout_seconds = timeout_seconds
        self.result_max_bytes = result_max_bytes
        self.ttl_seconds = ttl_seconds
        self.trace_store = trace_store
        self._runs: dict[str, dict[str, Any]] = {}
        self._queue: asyncio.Queue[tuple[str, Callable[[], Coroutine[Any, Any, Any]]]] = (
            asyncio.Queue()
        )
        self._workers: list[asyncio.Task[None]] = []
        self._lock = threading.Lock()
        self._active = 0
        self._queued = 0
        self._closed = False

    # --- lifecycle ---
    def start(self) -> None:
        if not self._workers:
            self._workers = [
                asyncio.create_task(self._worker()) for _ in range(self.max_concurrent)
            ]

    async def shutdown(self) -> None:
        with self._lock:
            self._closed = True
        for task in self._workers:
            task.cancel()
        if self._workers:
            await asyncio.gather(*self._workers, return_exceptions=True)
        self._workers = []
        pending: list[str] = []
        with self._lock:
            for run_id, run in self._runs.items():
                if run["status"] == "pending":
                    run["status"] = "cancelled"
                    run["error"] = "shutdown"
                    run["cancel_event"].set()
                    pending.append(run_id)
                elif run["status"] == "running":
                    run["status"] = "cancelled"
                    run["error"] = "shutdown"
                    run["cancel_event"].set()
        for run_id in pending:
            await asyncio.to_thread(self._write_cancelled_trace, run_id, "shutdown")

    # --- submission ---
    def create(self, *, owner: str, scenario_id: str, arm: str, seed: int) -> str:
        run_id = uuid.uuid4().hex
        with self._lock:
            if self._closed:
                raise CapacityError("run manager is shut down")
            self._runs[run_id] = {
                "run_id": run_id,
                "owner": owner,
                "status": "pending",
                "scenario_id": scenario_id,
                "arm": arm,
                "seed": seed,
                "created_at": time.time(),
                "created_mono": time.monotonic(),
                "trace_written": False,
                "result": None,
                "error": None,
                "cancel_event": threading.Event(),
            }
        return run_id

    def has_capacity(self) -> bool:
        with self._lock:
            if self._closed:
                return False
            return self._active < self.max_concurrent or self._queued < self.queue_limit

    def event_for(self, run_id: str) -> threading.Event | None:
        with self._lock:
            run = self._runs.get(run_id)
            return run["cancel_event"] if run is not None else None

    def discard(self, run_id: str) -> None:
        with self._lock:
            self._runs.pop(run_id, None)

    async def submit(self, run_id: str, factory: Callable[[], Coroutine[Any, Any, Any]]) -> None:
        with self._lock:
            if self._closed:
                raise CapacityError("run manager is shut down")
            if self._active >= self.max_concurrent and self._queued >= self.queue_limit:
                raise CapacityError("job queue is full")
            self._queued += 1
        await self._queue.put((run_id, factory))

    def cancel(self, run_id: str, owner: str) -> str | None:
        """Request cancellation. Returns the resulting status, or None if absent."""
        with self._lock:
            run = self._runs.get(run_id)
            if run is None or run["owner"] != owner:
                return None
            if run["status"] in _TERMINAL:
                return run["status"]
            run["cancel_event"].set()
            if run["status"] == "pending":
                run["status"] = "cancelled"
                run["error"] = "cancelled"
                write_trace = True
            else:
                write_trace = False
        if write_trace:
            self._write_cancelled_trace(run_id, "cancelled")
        return "cancelled" if write_trace else "cancelling"

    # --- workers ---
    async def _worker(self) -> None:
        while True:
            run_id, factory = await self._queue.get()
            with self._lock:
                self._queued -= 1
                run = self._runs.get(run_id)
                if run is None:
                    continue
                if run["cancel_event"].is_set():
                    run["status"] = "cancelled"
                    run["error"] = "cancelled"
                    write_trace = True
                else:
                    write_trace = False
                    self._active += 1
            if write_trace:
                await asyncio.to_thread(self._write_cancelled_trace, run_id, "cancelled")
                continue
            try:
                await self._execute(run_id, factory)
            finally:
                with self._lock:
                    self._active -= 1

    async def _execute(self, run_id: str, factory: Callable[[], Coroutine[Any, Any, Any]]) -> None:
        self._update(run_id, status="running")
        try:
            result = await asyncio.wait_for(factory(), timeout=self.timeout_seconds)
        except TimeoutError:
            self._update(run_id, status="failed", error="timeout")
        except asyncio.CancelledError:
            self._update(run_id, status="cancelled", error="cancelled")
            raise
        except Exception as exc:  # noqa: BLE001 - surface type only, never internals
            self._update(run_id, status="failed", error=type(exc).__name__)
        else:
            outcome_status = None
            if isinstance(result, dict):
                outcome_status = result.get("outcome_status")
            if outcome_status == "cancelled":
                self._update(run_id, status="cancelled", error="cancelled", result=result)
                return
            if outcome_status == "timed_out":
                self._update(run_id, status="failed", error="timeout", result=result)
                return
            if outcome_status == "failed":
                error = "failed"
                if isinstance(result, dict):
                    error = str(result.get("error") or "failed")
                self._update(run_id, status="failed", error=error, result=result)
                return
            try:
                size = len(json.dumps(result, default=str).encode("utf-8"))
            except (TypeError, ValueError):
                self._update(run_id, status="failed", error="unserializable")
                return
            if size > self.result_max_bytes:
                self._update(run_id, status="failed", error="result_too_large")
            else:
                self._update(run_id, status="completed", result=result)

    def _update(self, run_id: str, **fields: Any) -> None:
        with self._lock:
            run = self._runs.get(run_id)
            if run is not None:
                run.update(fields)

    def _write_cancelled_trace(self, run_id: str, reason: str) -> None:
        """Persist one ACCEPTED+CANCELLED trace for a run cancelled before start."""
        with self._lock:
            run = self._runs.get(run_id)
            if run is None or run.get("trace_written"):
                return
            run["trace_written"] = True
            owner = run["owner"]
            scenario_id = run["scenario_id"]
            arm = run["arm"]
            seed = run["seed"]
            created_at = run["created_at"]
            created_mono = run["created_mono"]
        if self.trace_store is None:
            return
        created = datetime.fromtimestamp(created_at, UTC)
        finished = datetime.now(UTC)
        duration_ms = (time.monotonic() - created_mono) * 1000
        record = {
            "execution_id": run_id,
            "request_id": run_id,
            "owner": owner,
            "scenario_id": scenario_id,
            "arm": arm,
            "seed": seed,
            "agent": "investigation",
            "state": "CANCELLED",
            "started_at": created.isoformat(),
            "finished_at": finished.isoformat(),
            "duration_ms": round(duration_ms, 3),
            "error": "cancelled",
            "lifecycle": [
                {
                    "execution_id": run_id,
                    "kind": "ACCEPTED",
                    "timestamp": created.isoformat(),
                    "data": {"request_id": run_id, "agent": "investigation", "queued": True},
                },
                {
                    "execution_id": run_id,
                    "kind": "CANCELLED",
                    "timestamp": finished.isoformat(),
                    "data": {"error": "cancelled", "reason": reason},
                },
            ],
            "events": [],
            "metrics": {
                "tool_calls": 0,
                "tool_successes": 0,
                "tool_failures": 0,
                "tool_timeouts": 0,
                "tool_cancelled": 0,
                "retries": 0,
                "dropped_events": 0,
            },
            "partial_evidence_ids": [],
            "verified_evidence_ids": [],
            "dropped_events": 0,
        }
        result = self.trace_store.write_result(record)
        if not result.persisted:
            logger.warning("queued cancellation trace not persisted for %s", run_id)

    def get(self, run_id: str, owner: str) -> dict[str, Any] | None:
        with self._lock:
            run = self._runs.get(run_id)
            if run is None or run["owner"] != owner:
                return None
            if run["status"] in _TERMINAL and (time.time() - run["created_at"] > self.ttl_seconds):
                del self._runs[run_id]
                return None
            excluded = {"cancel_event", "trace_written", "created_mono"}
            return {key: value for key, value in run.items() if key not in excluded}

    @property
    def active(self) -> int:
        with self._lock:
            return self._active

    @property
    def queued(self) -> int:
        with self._lock:
            return self._queued
