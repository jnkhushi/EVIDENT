from __future__ import annotations

import json
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from typing import Any

from pydantic import BaseModel, ValidationError

from evident.exceptions import CapacityError, QueryPolicyError
from evident.runtime.registry import ToolRegistry, ToolValidationError
from evident.runtime.types import (
    ToolErrorCategory,
    ToolEvent,
    ToolOutcome,
    ToolResult,
    utc_now,
)


def serialized_bytes(value: Any) -> int:
    """Return the serialized byte size of a tool input/output.

    Pydantic models use their JSON encoding; other values fall back to JSON with
    a string coercion. This is the same measure used for limit enforcement.
    """
    if isinstance(value, BaseModel):
        return len(value.model_dump_json().encode("utf-8"))
    return len(json.dumps(value, default=str).encode("utf-8"))


class ToolExecutor:
    """Controlled, thread-safe tool execution.

    Enforces per-call timeout, bounded concurrency and queue, input/output size
    limits, cooperative cancellation, and bounded retries with exponential
    backoff + jitter. Excess work raises ``CapacityError`` rather than exhausting
    resources.

    Timeout semantics: a call that exceeds its deadline is reported as
    ``TIMEOUT``. If the tool exposes an ``interrupt`` hook it is invoked
    best-effort; the attempt is then marked ``abandoned`` when the handler is
    still running after a short grace period. Abandoned attempts are never
    retried (an earlier attempt may still be running) and permanently consume a
    worker slot, so the executor fails fast once ``max_concurrent`` attempts have
    been abandoned. In-process handlers cannot be hard-killed.

    Process isolation: when a ``process_pool`` is given, tools that declare an
    ``isolated_op`` run in a supervised worker process instead. On timeout or when the
    cancel event is set, that process is terminated (not merely abandoned) and the result
    reports ``terminated`` and the method used. Cancellation is observed *during* the call.
    """

    def __init__(
        self,
        registry: ToolRegistry,
        *,
        max_concurrent: int = 4,
        queue_limit: int = 16,
        default_timeout: float = 30.0,
        max_attempts: int = 3,
        backoff: float = 0.2,
        max_backoff: float = 5.0,
        input_max_bytes: int = 65_536,
        output_max_bytes: int = 1_000_000,
        interrupt_grace: float = 0.5,
        shutdown_timeout: float = 5.0,
        process_pool: Any = None,
    ) -> None:
        if max_concurrent < 1 or queue_limit < 0 or max_attempts < 1:
            raise ValueError("invalid executor limits")
        self.registry = registry
        self.max_concurrent = max_concurrent
        self.queue_limit = queue_limit
        self.default_timeout = default_timeout
        self.max_attempts = max_attempts
        self.backoff = backoff
        self.max_backoff = max_backoff
        self.input_max_bytes = input_max_bytes
        self.output_max_bytes = output_max_bytes
        self.interrupt_grace = interrupt_grace
        self.shutdown_timeout = shutdown_timeout
        self.process_pool = process_pool
        self._sem = threading.BoundedSemaphore(max_concurrent)
        self._lock = threading.Lock()
        self._active = 0
        self._queued = 0
        self._abandoned = 0
        self._closed = False
        self._pool = ThreadPoolExecutor(
            max_workers=max_concurrent, thread_name_prefix="evident-tool"
        )

    # --- introspection ---
    @property
    def active(self) -> int:
        with self._lock:
            return self._active

    @property
    def queued(self) -> int:
        with self._lock:
            return self._queued

    @property
    def abandoned(self) -> int:
        with self._lock:
            return self._abandoned

    @property
    def closed(self) -> bool:
        with self._lock:
            return self._closed

    # --- lifecycle ---
    def shutdown(self, timeout: float | None = None) -> int:
        """Stop accepting work and wait for handlers to finish.

        Waits for both ``active`` handlers and ``abandoned`` handlers that are
        still running after their caller stopped waiting. Returns the number of
        handlers still alive after the wait; callers must not release
        storage/backend resources while this is non-zero.
        """
        wait = self.shutdown_timeout if timeout is None else timeout
        with self._lock:
            self._closed = True
        self._pool.shutdown(wait=False, cancel_futures=True)
        # Worker processes are terminated outright; in-flight calls then return promptly.
        surviving_workers = self.process_pool.shutdown() if self.process_pool is not None else 0
        deadline = time.monotonic() + max(0.0, wait)
        while time.monotonic() < deadline:
            with self._lock:
                remaining = self._active + self._abandoned
            if remaining == 0:
                return surviving_workers
            time.sleep(0.01)
        with self._lock:
            return self._active + self._abandoned + surviving_workers

    def _admit(self) -> None:
        """Admit one call or raise ``CapacityError``.

        Effective worker capacity excludes abandoned handlers, which still
        occupy pool threads. Queue capacity is added on top of the *remaining*
        workers so a saturated pool cannot be masked by the queue limit.
        """
        with self._lock:
            if self._closed:
                raise CapacityError("tool executor is shut down")
            free_workers = self.max_concurrent - self._abandoned
            if free_workers <= 0:
                raise CapacityError("no tool worker capacity (abandoned handlers active)")
            if self._active + self._queued >= free_workers + self.queue_limit:
                raise CapacityError("tool queue is full")
            self._queued += 1

    def _release_abandoned(self, _future: Any) -> None:
        """Completion callback: an abandoned handler has actually terminated."""
        with self._lock:
            if self._abandoned > 0:
                self._abandoned -= 1

    # --- execution ---
    def execute(
        self,
        name: str,
        payload: dict[str, Any],
        *,
        execution_id: str,
        recorder: Any,
        deadline: float,
        cancel_event: threading.Event | None = None,
    ) -> ToolResult:
        with self._lock:
            if self._closed:
                raise CapacityError("tool executor is shut down")
        spec = self.registry.get(name)
        input_bytes = serialized_bytes(payload)
        if input_bytes > self.input_max_bytes:
            result = ToolResult(
                ok=False,
                tool=name,
                error_category=ToolErrorCategory.VALIDATION,
                error="input_too_large",
                attempts=0,
                input_bytes=input_bytes,
            )
            return self._record(execution_id, spec, 0, result, recorder, "no_retry")
        try:
            validated = self.registry.validate(name, payload)
        except ToolValidationError:
            result = ToolResult(
                ok=False,
                tool=name,
                error_category=ToolErrorCategory.VALIDATION,
                error="invalid_input",
                attempts=0,
                input_bytes=input_bytes,
            )
            return self._record(execution_id, spec, 0, result, recorder, "no_retry")

        self._admit()
        try:
            self._sem.acquire()
        except BaseException:
            with self._lock:
                self._queued -= 1
            raise
        with self._lock:
            self._queued -= 1
            self._active += 1
        try:
            return self._run(spec, validated, execution_id, recorder, deadline, cancel_event)
        finally:
            with self._lock:
                self._active -= 1
            self._sem.release()

    def _run(
        self,
        spec: Any,
        validated: BaseModel,
        execution_id: str,
        recorder: Any,
        deadline: float,
        cancel_event: threading.Event | None,
    ) -> ToolResult:
        attempts = 0
        while True:
            attempts += 1
            if cancel_event is not None and cancel_event.is_set():
                result = ToolResult(
                    False,
                    spec.name,
                    error_category=ToolErrorCategory.CANCELLED,
                    error="cancelled",
                    attempts=attempts,
                )
                return self._record(execution_id, spec, attempts, result, recorder, "no_retry")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                result = ToolResult(
                    False,
                    spec.name,
                    error_category=ToolErrorCategory.TIMEOUT,
                    error="deadline_exceeded",
                    attempts=attempts,
                )
                return self._record(execution_id, spec, attempts, result, recorder, "no_retry")

            timeout = min(spec.timeout_seconds or self.default_timeout, remaining)
            started = time.perf_counter()
            abandoned = False
            if self.process_pool is not None and spec.isolated_op is not None:
                result = self._attempt_isolated(
                    spec, validated, timeout, cancel_event, attempts, deadline
                )
                result = self._check_output(spec, result, attempts)
            else:
                result = self._attempt_thread(spec, validated, timeout, attempts)
                abandoned = result.abandoned
            result.duration_ms = (time.perf_counter() - started) * 1000
            result.input_bytes = serialized_bytes(validated)
            result.abandoned = abandoned

            retryable = (
                not result.ok
                and spec.retryable
                and result.error_category is ToolErrorCategory.RETRYABLE
                and not result.abandoned
                and not result.terminated
                and attempts < self.max_attempts
                and time.monotonic() < deadline
            )
            self._record(
                execution_id,
                spec,
                attempts,
                result,
                recorder,
                "retry" if retryable else "no_retry",
            )
            if not retryable:
                return result

            delay = min(self.max_backoff, self.backoff * (2 ** (attempts - 1)))
            delay += random.uniform(0, delay * 0.1)  # noqa: S311 - jitter, not cryptographic
            delay = min(delay, max(0.0, deadline - time.monotonic()))
            if delay > 0:
                time.sleep(delay)

    _ISOLATED_STATUS = {
        "timeout": (ToolErrorCategory.TIMEOUT, "timeout"),
        "cancelled": (ToolErrorCategory.CANCELLED, "cancelled"),
        "output_too_large": (ToolErrorCategory.PERMANENT, "output_too_large"),
        "crashed": (ToolErrorCategory.PERMANENT, "worker_crashed"),
        "startup_failed": (ToolErrorCategory.CAPACITY, "worker_startup_failed"),
    }
    _ISOLATED_ERRORS = {
        "policy_rejected": ToolErrorCategory.PERMANENT,
        "resource_limit": ToolErrorCategory.PERMANENT,
        "unknown_operation": ToolErrorCategory.PERMANENT,
    }

    def _attempt_isolated(
        self,
        spec: Any,
        validated: BaseModel,
        timeout: float,
        cancel_event: threading.Event | None,
        attempts: int,
        deadline: float,
    ) -> ToolResult:
        """One attempt in a worker process; the process is terminated on timeout/cancel.

        ``timeout`` bounds the operation and starts once a ready worker is assigned.
        Obtaining a worker (and the operation too) is capped by the execution ``deadline``:
        a cold start is not charged to ``timeout``, but it does consume the deadline, so a
        caller whose deadline equals the tool timeout must add a start-up allowance (see
        ``ExecutionService.run_sql``)."""
        try:
            payload = spec.prepare(validated) if spec.prepare is not None else {}
        except QueryPolicyError:
            return ToolResult(
                False,
                spec.name,
                error_category=ToolErrorCategory.PERMANENT,
                error="policy_rejected",
                attempts=attempts,
                isolation="process",
            )
        except Exception:
            return ToolResult(
                False,
                spec.name,
                error_category=ToolErrorCategory.RETRYABLE,
                error="tool_error",
                attempts=attempts,
                isolation="process",
            )
        try:
            outcome = self.process_pool.call(
                spec.isolated_op,
                payload,
                timeout=timeout,
                cancel_event=cancel_event,
                startup_deadline=deadline,
            )
        except CapacityError:
            return ToolResult(
                False,
                spec.name,
                error_category=ToolErrorCategory.CAPACITY,
                error="capacity",
                attempts=attempts,
                isolation="process",
            )
        common = {
            "attempts": attempts,
            "terminated": outcome.terminated,
            "termination": outcome.termination,
            "isolation": "process",
        }
        if outcome.status == "ok":
            try:
                output = spec.finish(outcome.result) if spec.finish is not None else outcome.result
            except (ValidationError, ValueError, TypeError, KeyError):
                return ToolResult(
                    False,
                    spec.name,
                    error_category=ToolErrorCategory.VALIDATION,
                    error="invalid_output",
                    **common,
                )
            return ToolResult(True, spec.name, output=output, **common)
        if outcome.status == "error":
            error = outcome.error or "tool_error"
            category = self._ISOLATED_ERRORS.get(error, ToolErrorCategory.RETRYABLE)
            if error not in self._ISOLATED_ERRORS:
                error = "tool_error"
            return ToolResult(False, spec.name, error_category=category, error=error, **common)
        category, error = self._ISOLATED_STATUS.get(
            outcome.status, (ToolErrorCategory.PERMANENT, "worker_crashed")
        )
        return ToolResult(False, spec.name, error_category=category, error=error, **common)

    def _check_output(self, spec: Any, result: ToolResult, attempts: int) -> ToolResult:
        if not result.ok:
            return result
        output_bytes = serialized_bytes(result.output)
        result.output_bytes = output_bytes
        max_out = spec.output_max_bytes or self.output_max_bytes
        if output_bytes > max_out:
            return ToolResult(
                False,
                spec.name,
                error_category=ToolErrorCategory.PERMANENT,
                error="output_too_large",
                attempts=attempts,
                output_bytes=output_bytes,
                isolation=result.isolation,
            )
        if spec.output_model is not None and not self._output_valid(spec, result.output):
            return ToolResult(
                False,
                spec.name,
                error_category=ToolErrorCategory.VALIDATION,
                error="invalid_output",
                attempts=attempts,
                output_bytes=output_bytes,
                isolation=result.isolation,
            )
        return result

    def _attempt_thread(
        self, spec: Any, validated: BaseModel, timeout: float, attempts: int
    ) -> ToolResult:
        """One in-process attempt. A timed-out handler cannot be stopped; it is reported
        as ``abandoned`` if it is still running after the interrupt grace period."""
        abandoned = False
        future = self._submit(spec, validated)
        try:
            output = future.result(timeout=timeout)
        except TimeoutError:
            abandoned = self._abandon(spec, future)
            result = ToolResult(
                False,
                spec.name,
                error_category=ToolErrorCategory.TIMEOUT,
                error="timeout",
                attempts=attempts,
                abandoned=abandoned,
            )
            if abandoned:
                with self._lock:
                    self._abandoned += 1
                future.add_done_callback(self._release_abandoned)
        except QueryPolicyError:
            result = ToolResult(
                False,
                spec.name,
                error_category=ToolErrorCategory.PERMANENT,
                error="policy_rejected",
                attempts=attempts,
            )
        except ValidationError:
            result = ToolResult(
                False,
                spec.name,
                error_category=ToolErrorCategory.VALIDATION,
                error="invalid_output",
                attempts=attempts,
            )
        except Exception:
            result = ToolResult(
                False,
                spec.name,
                error_category=ToolErrorCategory.RETRYABLE,
                error="tool_error",
                attempts=attempts,
            )
        else:
            output_bytes = serialized_bytes(output)
            max_out = spec.output_max_bytes or self.output_max_bytes
            if output_bytes > max_out:
                result = ToolResult(
                    False,
                    spec.name,
                    error_category=ToolErrorCategory.PERMANENT,
                    error="output_too_large",
                    attempts=attempts,
                    output_bytes=output_bytes,
                )
            elif spec.output_model is not None and not self._output_valid(spec, output):
                result = ToolResult(
                    False,
                    spec.name,
                    error_category=ToolErrorCategory.VALIDATION,
                    error="invalid_output",
                    attempts=attempts,
                    output_bytes=output_bytes,
                )
            else:
                result = ToolResult(
                    True,
                    spec.name,
                    output=output,
                    attempts=attempts,
                    output_bytes=output_bytes,
                )
        result.abandoned = abandoned
        return result

    def _submit(self, spec: Any, validated: BaseModel) -> Any:
        if spec.handler is None:
            raise RuntimeError("tool has no handler")
        return self._pool.submit(spec.handler, validated)

    def _abandon(self, spec: Any, future: Any) -> bool:
        """Best-effort interrupt; return True when the handler is still running."""
        if spec.interrupt is not None:
            with suppress(Exception):
                spec.interrupt()
        grace = max(0.0, self.interrupt_grace)
        if grace > 0:
            time.sleep(grace)
        return not future.done()

    @staticmethod
    def _output_valid(spec: Any, output: Any) -> bool:
        model = spec.output_model
        if isinstance(output, model):
            return True
        try:
            model.model_validate(output)
        except ValidationError:
            return False
        return True

    def _record(
        self,
        execution_id: str,
        spec: Any,
        attempt: int,
        result: ToolResult,
        recorder: Any,
        decision: str,
    ) -> ToolResult:
        if result.ok:
            outcome = ToolOutcome.SUCCESS
        elif result.error_category == ToolErrorCategory.CANCELLED:
            outcome = ToolOutcome.CANCELLED
        elif result.error_category == ToolErrorCategory.TIMEOUT:
            outcome = ToolOutcome.TIMEOUT
        else:
            outcome = ToolOutcome.FAILED
        recorder.add(
            ToolEvent(
                execution_id=execution_id,
                tool=spec.name,
                timestamp=utc_now(),
                input_meta={"bytes": result.input_bytes},
                output_meta={
                    "bytes": result.output_bytes,
                    "abandoned": result.abandoned,
                    "isolation": result.isolation,
                    "terminated": result.terminated,
                    "termination": result.termination,
                },
                attempt=attempt,
                duration_ms=round(result.duration_ms, 3),
                outcome=outcome,
                error_category=result.error_category,
                retry_decision=decision,
                evidence_refs=_evidence_refs(result.output),
            )
        )
        return result


def _evidence_refs(output: Any) -> list[str]:
    ids = getattr(output, "evidence_ids", None)
    if isinstance(ids, list):
        return [str(item) for item in ids][:50]
    return []
