# Stage 2 Phase A completion report — Runtime tool-execution layer

> **Superseded in part by Stage 2.1 and Stage 2.2** (`stage2_1_completion_report.md`, `stage2_2_completion_report.md`), which correct the timeout, shutdown, duplicate-path, lifecycle, capacity, and cancellation findings from the independent audits. Claims below about enforced timeout, cancellation, and end-to-end runtime use are superseded.

Date: 2026-11-29
Scope: Stage 2 Phase A only. Implements the tool-execution layer (registry, per-tool timeout, bounded retry, bounded concurrency, lifecycle states) that closes risk **R6** and technical debt **D5**. Phases 10–13 artifacts, results, manifests, reports and hashes preserved byte-for-byte. No commit, push, visibility change, or remote change. No `.github/workflows/` changes. No new research experiments or threshold changes.

## 1. What was built

### 1.1 Runtime package (`src/evident/runtime/`)
- **`types.py`** — `LifecycleState` (`CREATED → RUNNING ⇄ WAITING_FOR_TOOL → COMPLETED | FAILED | CANCELLED | TIMED_OUT`) with an explicit `ALLOWED_TRANSITIONS` table; `ToolErrorCategory` (`PERMANENT`, `TRANSIENT`, `TIMEOUT`, `CAPACITY`, `CANCELLED`, `VALIDATION`); `ToolOutcome`, `ToolSpec`, `ToolResult`, `ToolEvent`, `ExecutionOutcome`; `utc_now()`.
- **`registry.py`** — `ToolRegistry` with name validation (`^[a-z][a-z0-9_]{0,63}$`), duplicate/empty-name rejection (`ToolRegistrationError`), and pydantic input-model validation (`ToolValidationError`). Registering a non-pydantic model is rejected.
- **`executor.py`** — `ToolExecutor`: `BoundedSemaphore` + `ThreadPoolExecutor` for bounded concurrency; `CapacityError` when `active + queued` exceeds `tool_max_concurrent + tool_queue_limit` (no unbounded queue); input/output byte caps; per-call timeout; error categorization; bounded retries with exponential backoff + jitter (retry only `TRANSIENT`/`TIMEOUT`); redacted `ToolEvent` emission; idempotent `shutdown()`.
- **`engine.py`** — `ExecutionState` (guards illegal transitions via `InvalidTransitionError`), `EventRecorder` (bounded, lock-protected), and `RuntimeEngine.run(...)` which drives `CREATED → RUNNING → WAITING_FOR_TOOL → RUNNING → COMPLETED|FAILED|CANCELLED|TIMED_OUT`, mapping `TimeoutError`/`CapacityError`/tool errors to outcomes.
- **`__init__.py`** — public exports.

### 1.2 Wiring (backward compatible)
- `src/evident/agents/runner.py`: `InvestigationAgent` gains an optional `tool_runner: Callable[[str, str], Any] | None`. When `None`, behavior is byte-identical to before (calls `sql_tool.run(sql, scenario_id=...)`). When provided, `_retrieve` routes through it.
- `src/evident/api/main.py`: lifespan builds the registry, registers `scenario_sql` (`ToolSpec` with the SQL input model), constructs `ToolExecutor` + `RuntimeEngine`; `POST /runs` executes through the engine in a threadpool; executor `shutdown()` in the `finally` block. Synchronous endpoints unchanged.
- `src/evident/config/settings.py`: Stage 2 settings — `tool_timeout_seconds=30.0`, `tool_max_concurrent=4`, `tool_queue_limit=16`, `tool_max_attempts=3`, `tool_retry_backoff_seconds=0.2`, `tool_retry_max_backoff_seconds=5.0`, `tool_input_max_bytes=65536`, `tool_output_max_bytes=1000000`, `execution_deadline_seconds=300.0`.

## 2. Design decisions
- **Wrap, don't rewrite.** The existing `ScenarioSQLTool` + `query_policy` remain the only registered tool; the engine is additive and the agent's default path is unchanged.
- **Bounded everything.** Concurrency, queue, input, output, attempts, and per-run deadline are all capped; overload fails fast (`503`/`CAPACITY`) instead of queueing without limit.
- **Explicit lifecycle.** Illegal transitions raise rather than silently corrupt state; terminal states are immutable.
- **Redaction by construction.** Events carry category/outcome/timing/size only — never SQL text, arguments, or outputs.

## 3. Files changed
Modified: `src/evident/agents/runner.py`, `src/evident/api/main.py`, `src/evident/config/settings.py`.
Added: `src/evident/runtime/{__init__,types,registry,executor,engine}.py`, `tests/unit/test_runtime_registry.py`, `tests/unit/test_runtime_executor.py`, `tests/integration/test_runtime_engine.py`, `docs/product/stage2_completion_report.md`.

## 4. Tests and exact results
- Focused (registry + executor + engine): **23 passed**.
- Full suite: `pytest -q` → **149 passed, 1 warning** (known Starlette/httpx TestClient deprecation). Baseline 126 → +23.
- `ruff format --check src tests` → **PASS** (69 files).
- `ruff check src tests` → **All checks passed**.
- `uv lock --check` → **PASS** (88 packages, up to date).
- `pip-audit` → **2 findings** (`diskcache 5.6.3`, PYSEC-2026-2447, `fix_versions: []`) — known, **not suppressed**.

## 5. Artifact preservation
`git diff --quiet HEAD -- experiments` and `-- data` both exit `0`; `git status --porcelain -- experiments data` empty → **artifacts unchanged**. No test writes into `experiments/` or `data/`.

## 6. Residual limitations (not in this phase)
- In-process only: concurrency/queue/retry are per-process; no cross-process coordination (relevant only if `api_workers>1`, already rejected with rate limiting).
- No sandbox/isolation of tool execution; no durable run state or step graph (roadmap Stage 4).
- No metrics/counters or `TraceStore` (roadmap Stage 2 observability).
- Rate limiting remains the Stage 1.1 single-process sliding window; the tool layer adds concurrency/timeout/retry, not a distributed limiter.
- **Security status unchanged: NOT SECURITY-CLEARED** (diskcache PYSEC-2026-2447 unfixed).

## 7. Next
Roadmap Stage 2 observability (structured logs, counters, `TraceStore`) and Stage 4 step-based runtime remain. R6 is now mitigated; R1–R5 remain release-blocking.