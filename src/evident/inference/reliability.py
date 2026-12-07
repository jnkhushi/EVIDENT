from __future__ import annotations

import random
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import Enum
from typing import Any, NoReturn

from pydantic import ValidationError

from evident.exceptions import (
    CapacityError,
    ConfigurationError,
    ExecutionCancelled,
    GenerationError,
    QueryPolicyError,
    TransientGenerationError,
)
from evident.inference.base import (
    GenerationRequest,
    GenerationResult,
    InferenceBackend,
    call_budget,
)
from evident.runtime.types import ToolErrorCategory, ToolEvent, ToolOutcome, utc_now


class InferenceErrorCategory(str, Enum):  # noqa: UP042
    TRANSIENT = "TRANSIENT"
    CONFIGURATION = "CONFIGURATION"
    INVALID_INPUT = "INVALID_INPUT"
    RESOURCE_EXHAUSTED = "RESOURCE_EXHAUSTED"
    CANCELLED = "CANCELLED"
    TIMEOUT = "TIMEOUT"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    INTERNAL = "INTERNAL"


_RETRYABLE_CATEGORIES = frozenset({InferenceErrorCategory.TRANSIENT})


@dataclass
class InferenceStats:
    calls: int = 0
    attempts: int = 0
    successes: int = 0
    failures: int = 0
    retries: int = 0
    timeouts: int = 0
    cancelled: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "calls": self.calls,
            "attempts": self.attempts,
            "successes": self.successes,
            "failures": self.failures,
            "retries": self.retries,
            "timeouts": self.timeouts,
            "cancelled": self.cancelled,
        }


@dataclass
class _ExecutionState:
    execution_id: str
    deadline_mono: float | None
    cancel_event: threading.Event | None
    recorder: Any
    stats: InferenceStats


def _classify(exc: BaseException) -> InferenceErrorCategory:
    if isinstance(exc, ExecutionCancelled):
        return InferenceErrorCategory.CANCELLED
    if isinstance(exc, TimeoutError):
        return InferenceErrorCategory.TIMEOUT
    if isinstance(exc, TransientGenerationError):
        return InferenceErrorCategory.TRANSIENT
    if isinstance(exc, CapacityError):
        return InferenceErrorCategory.RESOURCE_EXHAUSTED
    if isinstance(exc, ConfigurationError):
        return InferenceErrorCategory.CONFIGURATION
    if isinstance(exc, (QueryPolicyError, ValidationError)):
        return InferenceErrorCategory.INVALID_INPUT
    if isinstance(exc, GenerationError):
        return InferenceErrorCategory.MODEL_UNAVAILABLE
    return InferenceErrorCategory.INTERNAL


def _tool_category(category: InferenceErrorCategory) -> ToolErrorCategory:
    if category is InferenceErrorCategory.CANCELLED:
        return ToolErrorCategory.CANCELLED
    if category is InferenceErrorCategory.TIMEOUT:
        return ToolErrorCategory.TIMEOUT
    if category is InferenceErrorCategory.RESOURCE_EXHAUSTED:
        return ToolErrorCategory.CAPACITY
    if category in {
        InferenceErrorCategory.CONFIGURATION,
        InferenceErrorCategory.INVALID_INPUT,
    }:
        return ToolErrorCategory.VALIDATION
    if category is InferenceErrorCategory.TRANSIENT:
        return ToolErrorCategory.RETRYABLE
    return ToolErrorCategory.PERMANENT


def _tool_outcome(category: InferenceErrorCategory) -> ToolOutcome:
    if category is InferenceErrorCategory.CANCELLED:
        return ToolOutcome.CANCELLED
    if category is InferenceErrorCategory.TIMEOUT:
        return ToolOutcome.TIMEOUT
    return ToolOutcome.FAILED


class ReliableInferenceBackend(InferenceBackend):
    """Bounded, deadline-aware wrapper around one inference backend.

    The wrapper owns no worker pool. It bounds concurrent physical calls with a
    semaphore, checks the parent execution deadline and cancellation event at
    every boundary, and retries only explicitly transient failures. A blocking
    backend call cannot be forcibly stopped; if it returns after the deadline it
    is reported as ``TIMEOUT`` and its result is discarded.
    """

    def __init__(
        self,
        backend: InferenceBackend,
        *,
        max_attempts: int = 3,
        backoff: float = 0.2,
        max_backoff: float = 5.0,
        max_concurrent: int = 4,
    ) -> None:
        if max_attempts < 1 or max_concurrent < 1:
            raise ValueError("inference limits must be positive")
        if max_backoff < backoff:
            raise ValueError("max_backoff must be >= backoff")
        self.backend = backend
        self.max_attempts = max_attempts
        self.backoff = backoff
        self.max_backoff = max_backoff
        self.max_concurrent = max_concurrent
        self._sem = threading.BoundedSemaphore(max_concurrent)
        self._state_lock = threading.Lock()
        self._active = 0
        self._accepting = True
        self._closed = False
        self._local = threading.local()

    @property
    def name(self) -> str:
        return self.backend.name

    @property
    def active(self) -> int:
        with self._state_lock:
            return self._active

    @property
    def accepting(self) -> bool:
        with self._state_lock:
            return self._accepting and not self._closed

    @property
    def closed(self) -> bool:
        with self._state_lock:
            return self._closed

    @contextmanager
    def bind(
        self,
        *,
        execution_id: str,
        deadline_mono: float | None,
        cancel_event: threading.Event | None,
        recorder: Any,
    ) -> Iterator[_ExecutionState]:
        previous = getattr(self._local, "state", None)
        state = _ExecutionState(
            execution_id=execution_id,
            deadline_mono=deadline_mono,
            cancel_event=cancel_event,
            recorder=recorder,
            stats=InferenceStats(),
        )
        self._local.state = state
        try:
            yield state
        finally:
            self._local.last_state = state
            self._local.state = previous

    def stats(self) -> dict[str, int]:
        state = getattr(self._local, "state", None)
        if state is None:
            state = getattr(self._local, "last_state", None)
        if state is None:
            return InferenceStats().as_dict()
        return state.stats.as_dict()

    def generate(self, request: GenerationRequest) -> GenerationResult:
        state = self._state()
        acquired = self._acquire(state)
        if not acquired:
            return self._unavailable(state)
        with self._state_lock:
            if not self._accepting or self._closed:
                rejected = True
            else:
                self._active += 1
                rejected = False
        if rejected:
            self._sem.release()
            raise GenerationError("inference backend is shut down")
        state.stats.calls += 1
        try:
            attempts = 0
            while True:
                attempts += 1
                state.stats.attempts += 1
                started = time.perf_counter()
                try:
                    self._check(state)
                    with call_budget(state.deadline_mono, state.cancel_event):
                        result = self.backend.generate(request)
                except ExecutionCancelled:
                    self._record(
                        state, attempts, started, InferenceErrorCategory.CANCELLED, "no_retry"
                    )
                    state.stats.cancelled += 1
                    raise
                except TimeoutError as exc:
                    self._record(
                        state, attempts, started, InferenceErrorCategory.TIMEOUT, "no_retry"
                    )
                    state.stats.timeouts += 1
                    raise TimeoutError(str(exc) or "deadline_exceeded") from exc
                except Exception as exc:
                    if state.cancel_event is not None and state.cancel_event.is_set():
                        self._record(
                            state, attempts, started, InferenceErrorCategory.CANCELLED, "no_retry"
                        )
                        state.stats.cancelled += 1
                        raise ExecutionCancelled("cancelled") from exc
                    if self._remaining(state) <= 0:
                        self._record(
                            state, attempts, started, InferenceErrorCategory.TIMEOUT, "no_retry"
                        )
                        state.stats.timeouts += 1
                        raise TimeoutError("deadline_exceeded") from exc
                    category = _classify(exc)
                    retryable = (
                        category in _RETRYABLE_CATEGORIES
                        and attempts < self.max_attempts
                        and self._remaining(state) > 0
                    )
                    self._record(
                        state,
                        attempts,
                        started,
                        category,
                        "retry" if retryable else "no_retry",
                    )
                    if not retryable:
                        state.stats.failures += 1
                        raise
                    state.stats.retries += 1
                    delay = min(
                        self.max_backoff,
                        self.backoff * (2 ** (attempts - 1)),
                    )
                    delay = min(
                        self.max_backoff,
                        delay + random.uniform(0, delay * 0.1),  # noqa: S311 - jitter
                    )
                    try:
                        self._sleep(state, delay)
                    except ExecutionCancelled:
                        self._record(
                            state, attempts, started, InferenceErrorCategory.CANCELLED, "no_retry"
                        )
                        state.stats.cancelled += 1
                        raise
                    except TimeoutError as exc:
                        self._record(
                            state, attempts, started, InferenceErrorCategory.TIMEOUT, "no_retry"
                        )
                        state.stats.timeouts += 1
                        raise TimeoutError(str(exc) or "deadline_exceeded") from exc
                    continue
                else:
                    if state.cancel_event is not None and state.cancel_event.is_set():
                        self._record(
                            state, attempts, started, InferenceErrorCategory.CANCELLED, "no_retry"
                        )
                        state.stats.cancelled += 1
                        raise ExecutionCancelled("cancelled")
                    if self._remaining(state) <= 0:
                        self._record(
                            state, attempts, started, InferenceErrorCategory.TIMEOUT, "no_retry"
                        )
                        state.stats.timeouts += 1
                        raise TimeoutError("deadline_exceeded")
                    self._record(
                        state,
                        attempts,
                        started,
                        InferenceErrorCategory.INTERNAL,
                        "no_retry",
                        success=True,
                    )
                    state.stats.successes += 1
                    return result
        finally:
            with self._state_lock:
                self._active -= 1
            self._sem.release()

    def begin_shutdown(self) -> int:
        """Stop admitting new calls and return the active physical call count."""
        with self._state_lock:
            self._accepting = False
            return self._active

    def wait_for_idle(self, timeout: float | None = None) -> int:
        """Wait up to ``timeout`` seconds for active physical calls to finish."""
        deadline = None if timeout is None else time.monotonic() + max(0.0, timeout)
        while True:
            with self._state_lock:
                active = self._active
            if active == 0:
                return 0
            if deadline is None:
                time.sleep(0.01)
                continue
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return active
            time.sleep(min(0.01, remaining))

    def close(self) -> None:
        with self._state_lock:
            if self._closed:
                return
            if self._active:
                raise GenerationError("cannot close active inference backend")
            self._accepting = False
            self._closed = True
        self.backend.close()

    def describe(self) -> dict[str, Any]:
        return self.backend.describe()

    def _state(self) -> _ExecutionState:
        state = getattr(self._local, "state", None)
        if state is not None:
            return state
        state = _ExecutionState(
            execution_id="",
            deadline_mono=None,
            cancel_event=None,
            recorder=None,
            stats=InferenceStats(),
        )
        self._local.state = state
        return state

    def _remaining(self, state: _ExecutionState) -> float:
        if state.deadline_mono is None:
            return float("inf")
        return state.deadline_mono - time.monotonic()

    def _check(self, state: _ExecutionState) -> None:
        if state.cancel_event is not None and state.cancel_event.is_set():
            raise ExecutionCancelled("cancelled")
        if state.deadline_mono is not None and time.monotonic() >= state.deadline_mono:
            raise TimeoutError("deadline_exceeded")

    def _acquire(self, state: _ExecutionState) -> bool:
        remaining = self._remaining(state)
        if remaining <= 0:
            return False
        while True:
            with self._state_lock:
                if not self._accepting or self._closed:
                    raise GenerationError("inference backend is shut down")
            wait = 0.05 if remaining == float("inf") else min(0.05, remaining)
            if not self._sem.acquire(timeout=wait):
                remaining = self._remaining(state)
                if remaining <= 0:
                    return False
                continue
            return True

    def _unavailable(self, state: _ExecutionState) -> NoReturn:
        self._record(
            state,
            0,
            time.perf_counter(),
            InferenceErrorCategory.TIMEOUT,
            "no_retry",
        )
        state.stats.timeouts += 1
        raise TimeoutError("deadline_exceeded")

    def _sleep(self, state: _ExecutionState, delay: float) -> None:
        end = time.monotonic() + max(0.0, delay)
        while True:
            self._check(state)
            now = time.monotonic()
            if now >= end:
                return
            time.sleep(min(0.01, end - now))

    def _record(
        self,
        state: _ExecutionState,
        attempt: int,
        started: float,
        category: InferenceErrorCategory,
        decision: str,
        *,
        success: bool = False,
    ) -> None:
        if state.recorder is None:
            return
        outcome = ToolOutcome.SUCCESS if success else _tool_outcome(category)
        model = getattr(self.backend, "model_name", getattr(self.backend, "model", ""))
        state.recorder.add(
            ToolEvent(
                execution_id=state.execution_id,
                tool="inference",
                timestamp=utc_now(),
                input_meta={"backend": self.backend.name, "model": model},
                output_meta={"attempt": attempt, "retryable": decision == "retry"},
                attempt=attempt,
                duration_ms=round((time.perf_counter() - started) * 1000, 3),
                outcome=outcome,
                error_category=None if success else _tool_category(category),
                retry_decision=decision,
                evidence_refs=[],
            )
        )


__all__ = [
    "InferenceErrorCategory",
    "InferenceStats",
    "ReliableInferenceBackend",
]
