from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel


class LifecycleState(str, Enum):  # noqa: UP042
    CREATED = "CREATED"
    RUNNING = "RUNNING"
    WAITING_FOR_TOOL = "WAITING_FOR_TOOL"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    TIMED_OUT = "TIMED_OUT"


TERMINAL_STATES: frozenset[LifecycleState] = frozenset(
    {
        LifecycleState.COMPLETED,
        LifecycleState.FAILED,
        LifecycleState.CANCELLED,
        LifecycleState.TIMED_OUT,
    }
)

ALLOWED_TRANSITIONS: dict[LifecycleState, frozenset[LifecycleState]] = {
    LifecycleState.CREATED: frozenset({LifecycleState.RUNNING, LifecycleState.CANCELLED}),
    LifecycleState.RUNNING: frozenset(
        {
            LifecycleState.WAITING_FOR_TOOL,
            LifecycleState.COMPLETED,
            LifecycleState.FAILED,
            LifecycleState.CANCELLED,
            LifecycleState.TIMED_OUT,
        }
    ),
    LifecycleState.WAITING_FOR_TOOL: frozenset(
        {
            LifecycleState.RUNNING,
            LifecycleState.COMPLETED,
            LifecycleState.FAILED,
            LifecycleState.CANCELLED,
            LifecycleState.TIMED_OUT,
        }
    ),
    LifecycleState.COMPLETED: frozenset(),
    LifecycleState.FAILED: frozenset(),
    LifecycleState.CANCELLED: frozenset(),
    LifecycleState.TIMED_OUT: frozenset(),
}


class ToolErrorCategory(str, Enum):  # noqa: UP042
    VALIDATION = "VALIDATION"
    RETRYABLE = "RETRYABLE"
    PERMANENT = "PERMANENT"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"
    CAPACITY = "CAPACITY"


class ToolOutcome(str, Enum):  # noqa: UP042
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    TIMEOUT = "TIMEOUT"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class ToolSpec:
    """A registered tool definition. Execution is data-driven; no dynamic code.

    ``interrupt`` is an optional cooperative cancellation hook invoked when a
    call exceeds its deadline. It is best-effort: in-process handlers cannot be
    hard-killed. Tools that cannot be interrupted must leave it unset, in which
    case a timed-out call is reported as abandoned and never retried.
    """

    name: str
    description: str
    input_model: type[BaseModel]
    handler: Callable[[BaseModel], Any] | None = None
    retryable: bool = False
    timeout_seconds: float | None = None
    output_max_bytes: int | None = None
    output_model: type[BaseModel] | None = None
    interrupt: Callable[[], None] | None = None
    # Process isolation: when the executor has a worker pool and ``isolated_op`` is set,
    # ``prepare`` runs in the API process (bounded reads, policy checks) and returns the
    # JSON payload for the worker operation; ``finish`` turns the worker result into the
    # tool output. The worker process is terminated on timeout or cancellation.
    isolated_op: str | None = None
    prepare: Callable[[BaseModel], dict[str, Any]] | None = None
    finish: Callable[[Any], Any] | None = None


@dataclass
class ToolResult:
    ok: bool
    tool: str
    output: Any = None
    error_category: ToolErrorCategory | None = None
    error: str | None = None
    attempts: int = 0
    duration_ms: float = 0.0
    input_bytes: int = 0
    output_bytes: int = 0
    # Thread mode: the handler was still running when the caller gave up (not stopped).
    abandoned: bool = False
    # Process mode: the worker process was ended by the supervisor. ``termination`` is
    # "terminate" (exited after SIGTERM) or "kill" (SIGKILL / TerminateJobObject).
    terminated: bool = False
    termination: str | None = None
    isolation: str = "thread"


@dataclass
class ToolEvent:
    """Structured, redacted execution event (no raw payloads or secrets)."""

    execution_id: str
    tool: str
    timestamp: str
    input_meta: dict[str, Any]
    output_meta: dict[str, Any]
    attempt: int
    duration_ms: float
    outcome: ToolOutcome
    error_category: ToolErrorCategory | None
    retry_decision: str
    evidence_refs: list[str] = field(default_factory=list)


@dataclass
class LifecycleEvent:
    """Structured execution lifecycle event (no raw payloads or secrets)."""

    execution_id: str
    kind: str
    timestamp: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class ExecutionOutcome:
    execution_id: str
    state: LifecycleState
    events: list[ToolEvent]
    error: str | None = None
    result: Any = None
    started_at: str = ""
    finished_at: str = ""
    agent: str = "investigation"
    partial_evidence_ids: list[str] = field(default_factory=list)
    verified_evidence_ids: list[str] = field(default_factory=list)
    dropped_events: int = 0
    lifecycle_events: list[LifecycleEvent] = field(default_factory=list)
    request_id: str = ""
    scenario_id: str = ""
    arm: str = ""
    seed: int = 0
    duration_ms: float = 0.0
    metrics: dict[str, int] = field(default_factory=dict)
    trace_persisted: bool = False
    trace_error: str | None = None


def utc_now() -> str:
    return datetime.now(UTC).isoformat()
