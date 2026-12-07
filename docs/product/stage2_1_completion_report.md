# Stage 2.1 completion report — Reliability correction and runtime integration

> **Superseded in part by Stage 2.2** (`stage2_2_completion_report.md`), which corrects N1 (abandoned-aware capacity), N4 (shutdown waits for abandoned handlers), and N27 (query-loop cancellation). Claims below about fail-fast capacity and shutdown completeness are superseded.

Date: 2026-11-29
Scope: Stage 2.1 only. Resolves the independent Stage 2 audit (recommendation B) for findings H1–H5 and M1–M11, plus relevant low-severity debt. Phases 10–13 artifacts, results, manifests, reports and hashes preserved byte-for-byte. No commit, push, visibility change, or remote change. No `.github/workflows/` changes. No Stage 3 work.

## 1. Finding resolution

### H1/H2 — Genuine timeout and safe retries
- **Cooperative contract.** `ToolSpec.interrupt` is an optional hook. On deadline the executor invokes it best-effort, waits `tool_interrupt_grace_seconds`, then marks the attempt `abandoned` if the handler is still running (`executor.py:_abandon`).
- **No retry while a prior attempt may still run.** Retries require `error_category == RETRYABLE`, `not abandoned`, `attempts < max_attempts`, and remaining deadline. `TIMEOUT` is never retried (`executor.py:_run`).
- **No worker multiplication.** Abandoned attempts permanently consume a slot; capacity is `active + queued + abandoned >= max_concurrent + queue_limit`, so the executor fails fast (`CapacityError`) once slots are exhausted.
- **Single deadline.** One `deadline` is threaded through every attempt and backoff; backoff is clamped to the remaining budget.
- **Explicit classification.** `VALIDATION`, `PERMANENT`, `RETRYABLE`, `TIMEOUT`, `CANCELLED`, `CAPACITY`. Permanent/policy/validation failures are never retried.
- **Built-in tool bounded behavior.** `ScenarioSQLTool` enforces `max_rows`, `max_scenario_evidence`, read-only SQL policy, and registers `interrupt_all()` (DuckDB `interrupt()`).
- **Process isolation.** Evaluated and rejected for this phase: handlers are arbitrary Python callables (lambdas/closures) and cannot be safely pickled; a process supervisor would be a new unbounded subsystem. In-process handlers are documented as **not hard-killable**; the API does not claim hard cancellation.
- **Files:** `runtime/types.py`, `runtime/executor.py`, `storage/sql_tool.py`, `runtime/service.py`.
- **Tests:** `test_timeout_marks_abandoned_and_never_retries`, `test_interrupt_hook_invoked_on_timeout`, `test_run_timeout_is_typed`, `test_engine_timeout_is_reachable`.

### H3 — Shutdown ordering
- Order in lifespan `finally`: (1) `RunManager.shutdown()` stops intake and cancels queued/running jobs; (2) `ExecutionService.shutdown()` closes the executor and waits up to `tool_shutdown_timeout_seconds`; (3) storage/backend are closed **only if zero handlers remain active**; otherwise an error is logged and they are left open rather than closed under a live handler.
- `ToolExecutor.shutdown()` returns the active-handler count; it does not claim success while work remains.
- **Files:** `api/main.py`, `runtime/executor.py`, `api/jobs.py`.
- **Tests:** `test_shutdown_with_active_handler_does_not_raise`, `test_shutdown_rejects_new_work_and_reports_active`.

### H4 — One execution architecture
- New `ExecutionService` (`runtime/service.py`) owns the single `ToolRegistry`, `ToolExecutor`, and `RuntimeEngine`.
- All four endpoints use it: `/investigate` and `/investigate_query` synchronously, `/query` via `run_sql`, `/runs` via the engine with a cancel event.
- Removed the duplicate `application.state.agent` and `application.state.query_loop_agent`; `QueryLoopAgent` now accepts the same `tool_runner`.
- API paths and response shapes are preserved; responses gain an additive `execution` object.
- **Files:** `runtime/service.py`, `api/main.py`, `agents/query_loop.py`, `agents/runner.py`.
- **Tests:** `test_api_health_scenarios_and_investigation`, `test_api_optional_query_loop_is_separate_from_four_arm` (existing), `test_engine_query_loop_uses_same_path`.

### H5 — One timeout hierarchy
- `job_timeout_seconds >= execution_deadline_seconds >= tool_timeout_seconds`, enforced by `Settings` validation and `validate_runtime_config()` at startup.
- The engine deadline is the budget across attempts/backoff; the job timeout is an outer backstop that should not fire first. A job is not marked failed while its execution continues by design; the residual `asyncio.wait_for` backstop can still abandon a threadpool thread (documented limitation).
- **Files:** `config/settings.py`, `runtime/service.py`, `api/main.py`.
- **Tests:** startup validation exercised by `test_run_timeout_is_typed` (valid hierarchy) and config tests.

### M1 — Cancellation
- `DELETE /runs/{id}` with owner check; `RunManager.cancel` sets a per-run `threading.Event`; pending runs become `cancelled`, running runs become `cancelling` until the engine unwinds.
- The engine observes the event before execution, after each tool result, and in exception mapping; a run is reported `cancelled` only after unwind.
- **Files:** `api/main.py`, `api/jobs.py`, `runtime/engine.py`.
- **Tests:** `test_run_cancellation_propagates`, `test_cancel_requires_ownership`.

### M2 — Lifecycle
- `TIMED_OUT` is reachable: tool `TIMEOUT` raises `TimeoutError` in `tool_runner`, engine maps to `TIMED_OUT`.
- `/runs` preserves `outcome_status` (`completed|failed|cancelled|timed_out`) and the full `execution.state`; failures are no longer collapsed.
- **Tests:** `test_run_timeout_is_typed`, `test_engine_timeout_is_reachable`.

### M3 — Retry
- Retry is covered with a controlled retryable test tool; the SQL tool remains `retryable=False` (not artificially enabled).
- **Tests:** `test_retryable_failure_retries_then_succeeds`, `test_retry_then_success`.

### M4/M5 — Capacity rejection
- `has_capacity()` pre-check before `create()`; `submit` takes a **callable factory** (no coroutine constructed before admission); on rejection the run is discarded and `503` returned.
- **Tests:** `test_capacity_rejection_leaves_no_orphan`, `test_capacity_rejection` (no unawaited-coroutine warning).

### M6 — API state
- `_run_engine` returns `outcome_status` + `execution`; `RunManager` maps `cancelled`/`timed_out`/`failed` distinctly.
- **Tests:** `test_run_reports_redacted_execution_events`, `test_run_timeout_is_typed`.

### M7 — Output validation
- `ToolSpec.output_model` optional; validated when present; backward compatible when absent.
- **Tests:** `test_output_schema_validation`.

### M8 — Output size
- `serialized_bytes()` uses `model_dump_json()` for pydantic and JSON otherwise; the same measure is used for enforcement and events.
- **Tests:** `test_output_too_large_is_permanent`.

### M9 — Provenance
- Events carry `evidence_refs` from tool output and are explicitly **in-memory, redacted** (bytes/category only; no SQL, credentials, or raw payloads). `ExecutionOutcome` separates `partial_evidence_ids` (tool output) from `verified_evidence_ids` (trace `observed_evidence_ids`). No persistent tracing is claimed.
- **Tests:** `test_run_reports_redacted_execution_events`, `test_partial_results_on_generation_failure`.

### M10 — Partial results
- `tool_runner` accumulates retrieved evidence ids; on failure the outcome preserves them as `partial_evidence_ids` and never labels them verified.
- **Tests:** `test_engine_preserves_partial_evidence_on_failure`, `test_partial_results_on_generation_failure`.

### M11 — Integration tests
- New `tests/integration/test_api_reliability.py` covers lifecycle, timeout, cancellation, capacity, retry, shutdown, ownership, trace events, partial results, and error handling.

## 2. Execution architecture after integration

```
API endpoints ──> ExecutionService
                    ├─ ToolRegistry (scenario_sql, input+output schema, interrupt)
                    ├─ ToolExecutor (bounded concurrency/queue, deadline, retry, abandon)
                    └─ RuntimeEngine (lifecycle, trace, partial/verified evidence)
                          └─ InvestigationAgent / QueryLoopAgent (shared tool_runner)
```

One agent construction path per execution; no duplicate `state.agent`. Synchronous endpoints keep synchronous contracts.

## 3. Job lifecycle

`pending → running → completed | failed | cancelled`; `timed_out` is reported as `failed` with `error="timeout"` and `execution.state="TIMED_OUT"`. Capacity rejection returns `503` with no orphan job. Cancellation is cooperative and only final after unwind.

## 4. Retry semantics

Retry only on explicit `RETRYABLE` failures, only when `spec.retryable=True`, never after a timeout/abandoned attempt, never past the single deadline. Backoff is exponential with jitter and clamped to the remaining budget.

## 5. Resource controls

- Tool concurrency/queue bounded; abandoned attempts consume slots and trigger fail-fast.
- `EventRecorder` bounded (`event_recorder_max_events`, default 256).
- Shutdown drains handlers before closing storage/backend; if handlers remain, storage is left open and an error is logged.
- Single-process only; no distributed coordination.

## 6. Provenance and partial results

Events are redacted and in-memory. Partial evidence is preserved on failure; verified evidence is only populated on `COMPLETED`. Historical Phase 12 source-hash drift is documented in `docs/development/provenance_stage2_source_hash_drift.md`; no historical manifest or result was modified.

## 7. Tests and exact results

- Focused Stage 2.1 (registry, executor, engine, API reliability, jobs): **50 passed, 1 warning**.
- Full suite: `pytest -q` → **166 passed, 1 warning** (known Starlette/httpx TestClient deprecation). Baseline 149 → +17.
- `ruff format --check src tests` → **PASS** (72 files).
- `ruff check src tests` → **All checks passed**.
- `uv lock --check` → **PASS** (88 packages).
- `pip-audit` → **2 findings** (`diskcache 5.6.3`, PYSEC-2026-2447, no fix) — known, **not suppressed**.
- Artifact integrity: `git status --porcelain -- experiments data` empty; `data/synthetic` and Phase 12 result hashes re-verified OK.

## 8. Remaining limitations and technical debt

- **No hard kill.** In-process handlers cannot be terminated; timeout is cooperative + abandon (D17).
- **Shutdown may leave storage open** if a handler outlives the drain timeout (D18).
- **Single-process** runtime; no distributed rate limit/sandbox (D19, D22).
- **No durable run store**; state is lost on restart (D20).
- **Job timeout backstop** can abandon a threadpool thread in pathological cases (H5 residual).
- Security status unchanged: **NOT SECURITY-CLEARED** (diskcache PYSEC-2026-2447).

## 9. Release-readiness assessment

**Recommendation: B (targeted fixes) → substantially improved; ready for local commit review, not production/security clearance.** H1–H5 and M1–M11 are addressed with tests. Remaining items are documented limitations (hard-kill impossibility, single-process, no durable trace), not unaddressed audit findings. No Stage 3 work started.