from __future__ import annotations

import threading
import time
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evident.agents.runner import Arm
from evident.config import Settings
from evident.domain import Scenario
from evident.exceptions import ConfigurationError, QueryPolicyError
from evident.inference.base import InferenceBackend
from evident.observability.traces import TraceStore
from evident.runtime.engine import RuntimeEngine
from evident.runtime.executor import ToolExecutor
from evident.runtime.process_pool import WorkerProcessPool
from evident.runtime.registry import ToolRegistry
from evident.runtime.types import ExecutionOutcome, ToolErrorCategory, ToolSpec
from evident.storage.sql_tool import QueryResult, ScenarioSQLTool


class SQLToolInput(BaseModel):
    """Canonical input schema for the built-in read-only SQL tool."""

    model_config = ConfigDict(extra="forbid")

    sql: str = Field(min_length=10, max_length=8192)
    scenario_id: str = Field(min_length=1, max_length=128)


def validate_runtime_config(settings: Settings) -> None:
    """Enforce one coherent timeout hierarchy at startup.

    job deadline >= execution deadline >= per-tool deadline. The job deadline is
    the outer backstop; the execution deadline is the budget the engine enforces
    across attempts and backoff, so a job is never abandoned while its execution
    continues invisibly.
    """
    if settings.tool_timeout_seconds > settings.execution_deadline_seconds:
        raise ConfigurationError("tool_timeout_seconds must be <= execution_deadline_seconds")
    if settings.execution_deadline_seconds > settings.job_timeout_seconds:
        raise ConfigurationError("execution_deadline_seconds must be <= job_timeout_seconds")


class ExecutionService:
    """Shared execution front door for every API entry point.

    All agent execution goes through one registry, one executor, and one engine,
    so timeout, concurrency, queue, retry, cancellation, and trace controls are
    applied consistently. Synchronous endpoints keep their synchronous contract;
    only the underlying execution is unified.
    """

    def __init__(
        self,
        backend: InferenceBackend,
        sql_tool: ScenarioSQLTool,
        settings: Settings,
        *,
        executor: ToolExecutor | None = None,
        trace_store: TraceStore | None = None,
    ) -> None:
        self.backend = backend
        self.sql_tool = sql_tool
        self.settings = settings
        if executor is not None:
            self.registry = executor.registry
            self.executor = executor
            self.process_pool = getattr(executor, "process_pool", None)
        else:
            self.registry = ToolRegistry()
            self.registry.register(
                ToolSpec(
                    name="scenario_sql",
                    description="Read-only SQL over the scenario evidence table",
                    input_model=SQLToolInput,
                    handler=lambda payload: sql_tool.run(
                        payload.sql, scenario_id=payload.scenario_id
                    ),
                    retryable=False,
                    timeout_seconds=settings.tool_timeout_seconds,
                    output_model=QueryResult,
                    interrupt=sql_tool.interrupt_all,
                    isolated_op="scenario_sql",
                    prepare=lambda payload: sql_tool.prepare(
                        payload.sql, scenario_id=payload.scenario_id
                    ),
                    finish=ScenarioSQLTool.finish,
                )
            )
            self.process_pool = (
                WorkerProcessPool(
                    settings.tool_max_concurrent,
                    memory_mb=settings.tool_worker_memory_mb,
                    duckdb_memory_mb=settings.tool_worker_duckdb_memory_mb,
                    duckdb_threads=settings.tool_worker_duckdb_threads,
                    max_request_bytes=max(settings.tool_input_max_bytes, 64 * 1024 * 1024),
                    max_output_bytes=settings.tool_output_max_bytes * 2,
                    kill_grace=settings.tool_kill_grace_seconds,
                    startup_timeout=settings.tool_worker_startup_timeout_seconds,
                    min_idle=min(settings.tool_worker_min_idle, settings.tool_max_concurrent),
                    idle_timeout=settings.tool_worker_idle_timeout_seconds or None,
                )
                if settings.tool_isolation == "process"
                else None
            )
            if self.process_pool is not None:
                # Start the warm spare(s) in the background now, so the first request does
                # not pay a worker's start-up time. Never blocks service start-up.
                self.process_pool.ensure_min_idle()
            self.executor = ToolExecutor(
                self.registry,
                max_concurrent=settings.tool_max_concurrent,
                queue_limit=settings.tool_queue_limit,
                default_timeout=settings.tool_timeout_seconds,
                max_attempts=settings.tool_max_attempts,
                backoff=settings.tool_retry_backoff_seconds,
                max_backoff=settings.tool_retry_max_backoff_seconds,
                input_max_bytes=settings.tool_input_max_bytes,
                output_max_bytes=settings.tool_output_max_bytes,
                interrupt_grace=settings.tool_interrupt_grace_seconds,
                shutdown_timeout=settings.tool_shutdown_timeout_seconds,
                process_pool=self.process_pool,
            )
        if trace_store is None and settings.trace_enabled:
            trace_store = TraceStore(
                settings.trace_store_dir,
                max_files=settings.trace_retention_files,
                max_age_seconds=settings.trace_retention_seconds,
                max_file_bytes=settings.trace_max_file_bytes,
            )
        self.trace_store = trace_store
        self.engine = RuntimeEngine(
            backend,
            sql_tool,
            self.executor,
            max_tokens=settings.max_tokens,
            max_repairs=settings.max_repairs,
            deadline_seconds=settings.execution_deadline_seconds,
            max_events=settings.event_recorder_max_events,
            trace_store=trace_store,
            inference_max_attempts=settings.inference_max_attempts,
            inference_retry_backoff_seconds=settings.inference_retry_backoff_seconds,
            inference_retry_max_backoff_seconds=settings.inference_retry_max_backoff_seconds,
            inference_max_concurrent=settings.inference_max_concurrent,
        )

    def run_investigation(
        self,
        scenario: Scenario,
        arm: Arm,
        seed: int,
        *,
        cancel_event: threading.Event | None = None,
        request_id: str = "",
        owner: str = "local",
        execution_id: str | None = None,
    ) -> ExecutionOutcome:
        return self.engine.run(
            scenario,
            arm,
            seed=seed,
            cancel_event=cancel_event,
            request_id=request_id,
            owner=owner,
            execution_id=execution_id,
        )

    def run_query_loop(
        self,
        scenario: Scenario,
        seed: int,
        *,
        cancel_event: threading.Event | None = None,
        request_id: str = "",
        owner: str = "local",
    ) -> ExecutionOutcome:
        return self.engine.run_query_loop(
            scenario,
            seed=seed,
            cancel_event=cancel_event,
            request_id=request_id,
            owner=owner,
        )

    def run_sql(self, sql: str, scenario_id: str) -> QueryResult:
        """Execute a direct SQL request through the same bounded tool path.

        The query itself gets ``tool_timeout_seconds``. In process isolation the request
        may also have to wait for a worker to start, so its overall deadline adds that
        allowance (capped by the pool's start-up timeout and the execution deadline);
        without it a cold start was charged to the query and could time it out.
        """
        budget = self.settings.tool_timeout_seconds
        if self.process_pool is not None:
            budget += min(
                self.settings.tool_worker_startup_timeout_seconds,
                max(0.0, self.settings.execution_deadline_seconds - budget),
            )
        result = self.executor.execute(
            "scenario_sql",
            {"sql": sql, "scenario_id": scenario_id},
            execution_id="sql",
            recorder=_NullRecorder(),
            deadline=time.monotonic() + budget,
        )
        if result.ok:
            return result.output
        if result.error_category is ToolErrorCategory.TIMEOUT:
            raise TimeoutError(result.error or "tool timeout")
        raise QueryPolicyError(result.error or "query failed")

    def shutdown(self, timeout: float | None = None) -> int:
        """Stop admission and drain tool handlers plus physical inference calls.

        The wait is bounded by the executor's ``shutdown_timeout`` unless an
        explicit timeout is supplied. Inference admission closes first so no new
        physical call can start while shutdown is draining. If the deadline
        expires with a call still active, the active count is returned and the
        caller must leave the backend open; in-process calls cannot be killed.
        """
        wait = self.executor.shutdown_timeout if timeout is None else timeout
        deadline = time.monotonic() + max(0.0, wait)
        self.engine.inference.begin_shutdown()
        remaining = self.executor.shutdown(max(0.0, deadline - time.monotonic()))
        if remaining:
            return remaining + self.engine.inference.wait_for_idle(0.0)
        return self.engine.inference.wait_for_idle(max(0.0, deadline - time.monotonic()))

    @property
    def abandoned(self) -> int:
        return self.executor.abandoned


class _NullRecorder:
    def add(self, _event: Any) -> None:
        return None
