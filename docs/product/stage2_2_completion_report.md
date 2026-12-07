# Stage 2.2 completion report — Final runtime reliability corrections

Date: 2026-11-29
Scope: Stage 2.2 only. Resolves the independent Stage 2.1 re-audit findings N1, N4, N27 and secondary N2/N39/N41/N43/N45. Phases 10–13 artifacts, results, manifests, reports and hashes preserved byte-for-byte. No commit, push, visibility change, or remote change. No `.github/workflows/` changes. No Stage 3 work.

## 1. Finding resolution

### N1 — Capacity after abandonment
- Admission now uses **real** worker capacity: `free_workers = max_concurrent - abandoned` (`executor.py:_admit`). If `free_workers <= 0`, new work is rejected immediately with `CapacityError`; queue capacity is added on top of the remaining workers, so the queue cannot mask a saturated pool.
- Abandoned handlers are counted exactly once (`_abandoned += 1`) and decremented by a `future.add_done_callback` when the handler actually terminates (`_release_abandoned`). Capacity therefore recovers automatically.
- No work is submitted into a saturated `ThreadPoolExecutor`.
- **Tests:** `test_abandoned_capacity_blocks_until_handler_exits`, `test_no_worker_multiplication_with_abandonment`, `test_capacity_rejection` (executor), `test_capacity_rejection_leaves_no_orphan` (API).

### N4 — Safe shutdown
- `ToolExecutor.shutdown()` now waits for `active + abandoned` handlers, not just `active` (`executor.py:shutdown`). It returns the number still alive.
- `main.py` closes the repository/backend **only if the remaining count is 0**; otherwise it logs an incomplete shutdown and leaves storage/backend open. It never claims graceful shutdown while handlers remain.
- Abandoned handlers are tracked independently of the awaiting coroutine.
- **Tests:** `test_shutdown_waits_for_abandoned_handler`, `test_shutdown_rejects_new_work_and_reports_active`, `test_shutdown_with_active_handler_does_not_raise`, `test_shutdown_does_not_close_storage_with_abandoned_handler`.
- **Limitation:** Python cannot terminate a thread. A handler that ignores interruption keeps running; shutdown is bounded and honest, not a hard kill.

### N27 — Query-loop cancellation
- New `ExecutionCancelled` exception, distinct from `QueryPolicyError` (`exceptions.py`), so tool loops cannot swallow it.
- `QueryLoopAgent` checks cancellation before the first query, at each iteration start, after successful tool execution, before final generation, after final generation, and before returning (`query_loop.py:_check_cancel` and call sites).
- `RuntimeEngine` raises `ExecutionCancelled` on a set event and maps it to `CANCELLED`; it also re-checks after `run()` returns, so a run cannot be reported `COMPLETED` after cancellation.
- **Tests:** `test_query_loop_cancel_before_first_query`, `test_query_loop_cancel_during_tool_stops_loop` (asserts exactly one tool call), `test_query_loop_cancel_during_final_generation`, `test_run_cancellation_propagates`, `test_cancel_requires_ownership`.

### N2 — Real DuckDB interruption
- `tests/integration/test_sql_interrupt.py::test_real_duckdb_interrupt_stops_query` runs a real recursive-CTE query, waits for an active connection, calls `interrupt_all()`, and asserts the thread stops with `QueryPolicyError` and zero remaining connections. This is real interruption evidence, not a fake hook.
- **Test:** `test_real_duckdb_interrupt_stops_query`.

### N39 — Collateral interruption
- `ScenarioSQLTool` now serializes queries with `_query_lock`; at most one connection exists, so `interrupt_all()` can only affect the in-flight query. This trades SQL concurrency for interruption safety (D24).
- **Test:** `test_sql_tool_serializes_queries` (second query cannot overlap the first; it runs after the first is interrupted).

### N41 — EventRecorder
- `ExecutionOutcome.dropped_events` surfaces `EventRecorder.dropped`; `/runs` and synchronous responses include `dropped_events` (no sensitive content).
- **Test:** `test_event_recorder_is_bounded_and_reports_drops`.

### N43 — Tool registration
- `ToolRegistry.register` rejects a missing or non-callable handler at registration time.
- **Test:** `test_registry_rejects_missing_handler`.

### N45 — Dependency injection
- `ExecutionService` reuses `executor.registry` when an executor is injected and only builds a registry/executor otherwise (`service.py`). No unused registry.

## 2. Timeout guarantees (exact)
- **Hierarchy:** `job_timeout_seconds >= execution_deadline_seconds >= tool_timeout_seconds`, enforced by `Settings` validation and `validate_runtime_config()`.
- **Per attempt:** `min(tool_timeout, remaining execution deadline)`.
- **On timeout:** cooperative `interrupt()` (SQL only), grace `tool_interrupt_grace_seconds`, then `abandoned=True` if still running.
- **Retry:** only explicit `RETRYABLE`, never after timeout/abandonment, never past the single deadline; backoff exponential + jitter, clamped to remaining budget.
- **Hard kill:** not supported for in-process Python handlers. The API does not claim it.

## 3. Abandoned-worker accounting and capacity recovery
- `abandoned` increments once per timed-out attempt that is still running after grace.
- A done-callback decrements it when the handler exits; admission uses `max_concurrent - abandoned`.
- If abandoned handlers never exit, capacity is permanently reduced and the executor fails fast (`503`); this is intentional and documented.

## 4. Shutdown guarantees and limitations
- Order: stop intake/cancel jobs → `executor.shutdown()` waits for active + abandoned → close storage/backend only if none remain.
- Bounded wait (`tool_shutdown_timeout_seconds`). If handlers remain, storage/backend are left open and an error is logged.
- Limitation: Python threads cannot be force-terminated; a hung handler can delay process exit and keep storage open.

## 5. Query-loop cancellation semantics
- Cancellation is cooperative and observed at every loop boundary.
- Once accepted, the run is `CANCELLED`, never `COMPLETED`; no further tool calls are made.
- `DELETE /runs/{id}` ownership checks are unchanged.

## 6. Actual DuckDB interruption evidence
- Real recursive-CTE query interrupted via `connection.interrupt()`; thread terminated with `QueryPolicyError`; `active_connections == 0`.
- Queries are serialized, so interruption is connection-specific in effect (only one connection exists).

## 7. Tests and exact results
- Focused reliability (registry, executor, engine, API reliability, SQL interrupt): **45 passed, 1 warning**.
- Full suite: `pytest -q` → **177 passed, 1 warning** (known Starlette/httpx TestClient deprecation). Baseline 166 → +11.
- `ruff format --check src tests` → **PASS** (73 files).
- `ruff check src tests` → **All checks passed**.
- `uv lock --check` → **PASS** (88 packages).
- `pip-audit` → **2 findings** (`diskcache 5.6.3`, PYSEC-2026-2447, no fix) — known, unsuppressed.
- Artifact integrity: `git status --porcelain -- experiments data .github` empty; synthetic/Phase 12/Phase 13 hashes re-verified OK.

## 8. Remaining limitations and technical debt
- No hard kill of in-process handlers (D17).
- Shutdown may leave storage open if a handler outlives the drain timeout (D18).
- Single-process; no distributed rate limit/sandbox (D19, D22).
- No durable run store (D20).
- SQL tool serialized: one query at a time (D24).
- Security status unchanged: **NOT SECURITY-CLEARED** (diskcache PYSEC-2026-2447).

## 9. Release-readiness assessment
**Recommendation: A (safe to commit locally) for the corrected runtime scope, not production/security clearance.** N1/N4/N27 and secondary findings are fixed with deterministic tests, including real DuckDB interruption. Remaining items are documented limitations. No Stage 3 work started.