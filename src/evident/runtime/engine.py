from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from evident.agents.query_loop import QueryLoopAgent
from evident.agents.runner import Arm, InvestigationAgent
from evident.domain import Scenario
from evident.exceptions import (
    CapacityError,
    ExecutionCancelled,
    GenerationError,
    QueryPolicyError,
)
from evident.inference.base import InferenceBackend
from evident.observability.traces import TraceStore
from evident.runtime.executor import ToolExecutor
from evident.runtime.types import (
    ALLOWED_TRANSITIONS,
    TERMINAL_STATES,
    ExecutionOutcome,
    LifecycleEvent,
    LifecycleState,
    ToolErrorCategory,
    ToolEvent,
    ToolOutcome,
    utc_now,
)
from evident.storage.sql_tool import ScenarioSQLTool


class InvalidTransitionError(RuntimeError):
    """Raised when an execution attempts an illegal lifecycle transition."""


class ExecutionState:
    """Thread-safe lifecycle state machine; terminal states are final."""

    def __init__(self, execution_id: str) -> None:
        self.execution_id = execution_id
        self._state = LifecycleState.CREATED
        self._lock = threading.Lock()

    @property
    def state(self) -> LifecycleState:
        with self._lock:
            return self._state

    def transition(self, target: LifecycleState) -> None:
        with self._lock:
            if target == self._state:
                return
            if self._state in TERMINAL_STATES:
                raise InvalidTransitionError(f"cannot leave terminal state {self._state.value}")
            if target not in ALLOWED_TRANSITIONS[self._state]:
                raise InvalidTransitionError(
                    f"invalid transition {self._state.value} -> {target.value}"
                )
            self._state = target


class EventRecorder:
    """Thread-safe, bounded collector of structured tool events."""

    def __init__(self, max_events: int = 256) -> None:
        if max_events < 1:
            raise ValueError("max_events must be positive")
        self._events: deque[ToolEvent] = deque(maxlen=max_events)
        self._lock = threading.Lock()
        self.dropped = 0
        self.total = 0

    def add(self, event: ToolEvent) -> None:
        with self._lock:
            self.total += 1
            if len(self._events) == self._events.maxlen:
                self.dropped += 1
            self._events.append(event)

    def snapshot(self) -> list[ToolEvent]:
        with self._lock:
            return list(self._events)


class RuntimeEngine:
    """Single execution path for all agent entry points.

    Routes tool calls through the registry/executor (timeout, concurrency, queue,
    retries, cooperative cancellation) and records a structured, redacted
    execution trace. The underlying agent logic is reused, not duplicated.
    """

    def __init__(
        self,
        backend: InferenceBackend,
        sql_tool: ScenarioSQLTool,
        executor: ToolExecutor,
        *,
        max_tokens: int = 768,
        max_repairs: int = 2,
        deadline_seconds: float = 300.0,
        max_events: int = 256,
        trace_store: TraceStore | None = None,
        inference_max_attempts: int = 3,
        inference_retry_backoff_seconds: float = 0.2,
        inference_retry_max_backoff_seconds: float = 5.0,
        inference_max_concurrent: int = 4,
    ) -> None:
        self._inference_max_attempts = inference_max_attempts
        self._inference_retry_backoff_seconds = inference_retry_backoff_seconds
        self._inference_retry_max_backoff_seconds = inference_retry_max_backoff_seconds
        self._inference_max_concurrent = inference_max_concurrent
        self.backend = backend
        self.sql_tool = sql_tool
        self.executor = executor
        self.max_tokens = max_tokens
        self.max_repairs = max_repairs
        self.deadline_seconds = deadline_seconds
        self.max_events = max_events
        self.trace_store = trace_store

    @property
    def backend(self) -> InferenceBackend:
        return self._backend

    @backend.setter
    def backend(self, value: InferenceBackend) -> None:
        from evident.inference.reliability import ReliableInferenceBackend

        self._backend = value
        self.inference = (
            value
            if isinstance(value, ReliableInferenceBackend)
            else ReliableInferenceBackend(
                value,
                max_attempts=self._inference_max_attempts,
                backoff=self._inference_retry_backoff_seconds,
                max_backoff=self._inference_retry_max_backoff_seconds,
                max_concurrent=self._inference_max_concurrent,
            )
        )

    def run(
        self,
        scenario: Scenario,
        arm: Arm,
        *,
        seed: int = 1337,
        execution_id: str | None = None,
        cancel_event: threading.Event | None = None,
        request_id: str = "",
        owner: str = "local",
    ) -> ExecutionOutcome:
        def build(
            tool_runner: Callable[[str, str], Any], deadline_mono: float
        ) -> Callable[[], Any]:
            agent = InvestigationAgent(
                self.inference,
                self.sql_tool,
                max_tokens=self.max_tokens,
                max_repairs=self.max_repairs,
                tool_runner=tool_runner,
                cancel_event=cancel_event,
                execution_id=execution_id,
                request_id=request_id,
                deadline_mono=deadline_mono,
            )
            return lambda: agent.run(scenario, arm, seed=seed)

        return self._execute(
            scenario,
            cancel_event,
            build,
            "investigation",
            execution_id,
            request_id=request_id,
            owner=owner,
            arm=arm,
            seed=seed,
        )

    def run_query_loop(
        self,
        scenario: Scenario,
        *,
        seed: int = 1337,
        execution_id: str | None = None,
        cancel_event: threading.Event | None = None,
        request_id: str = "",
        owner: str = "local",
    ) -> ExecutionOutcome:
        def build(
            tool_runner: Callable[[str, str], Any], _deadline_mono: float
        ) -> Callable[[], Any]:
            agent = QueryLoopAgent(
                self.inference,
                self.sql_tool,
                max_tokens=self.max_tokens,
                tool_runner=tool_runner,
                cancel_event=cancel_event,
            )
            return lambda: agent.run(scenario, seed=seed)

        return self._execute(
            scenario,
            cancel_event,
            build,
            "query_loop",
            execution_id,
            request_id=request_id,
            owner=owner,
            arm="query_loop",
            seed=seed,
        )

    def _execute(
        self,
        scenario: Scenario,
        cancel_event: threading.Event | None,
        build: Callable[[Callable[[str, str], Any], float], Callable[[], Any]],
        agent_name: str,
        execution_id: str | None,
        request_id: str = "",
        owner: str = "local",
        arm: str = "",
        seed: int = 0,
    ) -> ExecutionOutcome:
        execution_id = execution_id or uuid.uuid4().hex
        recorder = EventRecorder(self.max_events)
        state = ExecutionState(execution_id)
        started = utc_now()
        started_mono = time.monotonic()
        lifecycle = [
            LifecycleEvent(
                execution_id,
                "ACCEPTED",
                started,
                {"request_id": request_id, "agent": agent_name},
            )
        ]
        deadline = time.monotonic() + self.deadline_seconds
        retrieved: list[str] = []

        def tool_runner(sql: str, scenario_id: str) -> Any:
            state.transition(LifecycleState.WAITING_FOR_TOOL)
            try:
                result = self.executor.execute(
                    "scenario_sql",
                    {"sql": sql, "scenario_id": scenario_id},
                    execution_id=execution_id,
                    recorder=recorder,
                    deadline=deadline,
                    cancel_event=cancel_event,
                )
            finally:
                if state.state == LifecycleState.WAITING_FOR_TOOL:
                    state.transition(LifecycleState.RUNNING)
            if not result.ok:
                if cancel_event is not None and cancel_event.is_set():
                    raise ExecutionCancelled("cancelled")
                if result.error_category is ToolErrorCategory.TIMEOUT:
                    raise TimeoutError(result.error or "tool timeout")
                raise QueryPolicyError(result.error or "tool failed")
            if cancel_event is not None and cancel_event.is_set():
                raise ExecutionCancelled("cancelled")
            for evidence_id in getattr(result.output, "evidence_ids", []) or []:
                if evidence_id not in retrieved:
                    retrieved.append(str(evidence_id))
            return result.output

        run: Callable[[], Any] | None = None
        error: str | None = None
        result: Any = None
        inference_state: Any = None
        cancelled = cancel_event is not None and cancel_event.is_set()
        try:
            if cancelled:
                state.transition(LifecycleState.CANCELLED)
            else:
                state.transition(LifecycleState.RUNNING)
                lifecycle.append(LifecycleEvent(execution_id, "STARTED", utc_now()))
                run = build(tool_runner, deadline)
                with self.inference.bind(
                    execution_id=execution_id,
                    deadline_mono=deadline,
                    cancel_event=cancel_event,
                    recorder=recorder,
                ) as inference_state:
                    result = run()
                if cancel_event is not None and cancel_event.is_set():
                    raise ExecutionCancelled("cancelled")
                state.transition(LifecycleState.COMPLETED)
        except CapacityError:
            error = "capacity"
            state.transition(LifecycleState.FAILED)
            result = None
        except ExecutionCancelled:
            error = "cancelled"
            result = None
            state.transition(LifecycleState.CANCELLED)
        except GenerationError:
            error = "generation"
            state.transition(LifecycleState.FAILED)
        except QueryPolicyError:
            if cancel_event is not None and cancel_event.is_set():
                error = "cancelled"
                state.transition(LifecycleState.CANCELLED)
            else:
                error = "tool_policy"
                state.transition(LifecycleState.FAILED)
        except TimeoutError:
            error = "timeout"
            state.transition(LifecycleState.TIMED_OUT)
        except Exception:
            if cancel_event is not None and cancel_event.is_set():
                error = "cancelled"
                state.transition(LifecycleState.CANCELLED)
            else:
                error = "internal"
                state.transition(LifecycleState.FAILED)

        verified: list[str] = []
        if state.state is LifecycleState.COMPLETED and result is not None:
            verified = [str(item) for item in getattr(result, "observed_evidence_ids", []) or []]
        finished = utc_now()
        duration_ms = (time.monotonic() - started_mono) * 1000
        terminal_kind = {
            LifecycleState.COMPLETED: "COMPLETED",
            LifecycleState.FAILED: "FAILED",
            LifecycleState.CANCELLED: "CANCELLED",
            LifecycleState.TIMED_OUT: "TIMED_OUT",
        }.get(state.state, "FAILED")
        lifecycle.append(
            LifecycleEvent(
                execution_id,
                terminal_kind,
                finished,
                {"error": error, "duration_ms": round(duration_ms, 3)},
            )
        )
        events = recorder.snapshot()
        tool_events = [event for event in events if event.tool != "inference"]
        inference_stats = (
            inference_state.stats.as_dict()
            if inference_state is not None
            else {
                "calls": 0,
                "attempts": 0,
                "successes": 0,
                "failures": 0,
                "retries": 0,
                "timeouts": 0,
                "cancelled": 0,
            }
        )
        metrics = {
            "tool_calls": len(tool_events),
            "tool_successes": sum(
                1 for event in tool_events if event.outcome is ToolOutcome.SUCCESS
            ),
            "tool_failures": sum(1 for event in tool_events if event.outcome is ToolOutcome.FAILED),
            "tool_timeouts": sum(
                1 for event in tool_events if event.outcome is ToolOutcome.TIMEOUT
            ),
            "tool_cancelled": sum(
                1 for event in tool_events if event.outcome is ToolOutcome.CANCELLED
            ),
            "retries": sum(1 for event in tool_events if event.retry_decision == "retry"),
            "inference_calls": inference_stats["calls"],
            "inference_attempts": inference_stats["attempts"],
            "inference_successes": inference_stats["successes"],
            "inference_failures": inference_stats["failures"],
            "inference_retries": inference_stats["retries"],
            "inference_timeouts": inference_stats["timeouts"],
            "inference_cancelled": inference_stats["cancelled"],
            "dropped_events": recorder.dropped,
        }
        outcome = ExecutionOutcome(
            execution_id=execution_id,
            state=state.state,
            events=events,
            error=error,
            result=result,
            started_at=started,
            finished_at=finished,
            agent=agent_name,
            partial_evidence_ids=[] if state.state is LifecycleState.COMPLETED else retrieved,
            verified_evidence_ids=verified,
            dropped_events=recorder.dropped,
            lifecycle_events=lifecycle,
            request_id=request_id,
            scenario_id=scenario.scenario_id,
            arm=arm,
            seed=seed,
            duration_ms=round(duration_ms, 3),
            metrics=metrics,
        )
        if self.trace_store is not None:
            record = {
                "execution_id": execution_id,
                "request_id": request_id,
                "owner": owner,
                "scenario_id": scenario.scenario_id,
                "arm": arm,
                "seed": seed,
                "agent": agent_name,
                "state": state.state.value,
                "started_at": started,
                "finished_at": finished,
                "duration_ms": outcome.duration_ms,
                "error": error,
                "lifecycle": [asdict(event) for event in lifecycle],
                "events": [asdict(event) for event in events],
                "metrics": metrics,
                "partial_evidence_ids": outcome.partial_evidence_ids,
                "verified_evidence_ids": verified,
                "dropped_events": recorder.dropped,
            }
            write_result = self.trace_store.write_result(record)
            outcome.trace_persisted = write_result.persisted
            if not write_result.persisted:
                outcome.trace_error = "storage_error"
            elif not write_result.cleanup_ok:
                outcome.trace_error = "cleanup_error"
        return outcome
