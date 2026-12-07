# Stage 3 completion report — Local observability and execution traces

Date: 2026-11-30
Scope: Stage 3 observability, with Stage 3.1 remediation of audit findings OBS-01–OBS-12. Adds a local-first trace store, lifecycle events, execution metrics, and owner-scoped trace retrieval. Phases 10–13 artifacts, results, manifests, reports and hashes preserved byte-for-byte. No commit, push, visibility change, or remote change. No `.github/workflows/` changes.

## 1. What was delivered

### Trace store (`src/evident/observability/traces.py`)
- One JSON file per execution under `trace_store_dir` (default `var/traces`), with a dedicated-root marker.
- Atomic writes: unique temporary file + `Path.replace`; temp files are removed on success and on handled write/replace failure. Process interruption can leave a temp file until narrow stale-temp cleanup runs; no process-crash cleanup guarantee is claimed.
- Strict full-string execution-ID validation (`[a-f0-9]{32}`) prevents path traversal and malformed identifiers.
- Owner check on read; a different owner receives no record. Missing/empty owners fail closed.
- Corrupt, oversized, deeply nested or unreadable files are ignored and logged without execution impact; oversized writes are rejected before temp creation.
- Retention is per owner and only manages valid trace records; unrelated JSON and near-valid files are never deleted. Retention is bounded by both file count (`trace_retention_files`) and age (`trace_retention_seconds`) for valid traces. Invalid/corrupt files and stale temp files are not count-bounded and can add local disk growth (NEW-03, NEW-05).
- Storage failures are logged and reported as `trace_persisted=false` / `trace_error="storage_error"`; cleanup failures after a successful replace are reported as `trace_error="cleanup_error"` without changing `trace_persisted`.
- A failed trace write never fails an execution.

### Execution metadata (`runtime/types.py`, `runtime/engine.py`)
- `ExecutionOutcome` now carries `request_id`, `scenario_id`, `arm`, `seed`, `duration_ms`, `metrics`, `lifecycle_events`, `trace_persisted`, and `trace_error`.
- Lifecycle events: `ACCEPTED`, `STARTED`, and exactly one terminal event (`COMPLETED`, `FAILED`, `CANCELLED`, `TIMED_OUT`). Accepted runs cancelled before a worker starts get an `ACCEPTED`+`CANCELLED` trace from `RunManager`; duplicate terminal writes are suppressed.
- Metrics: total tool calls (independent of the bounded event buffer), successes, failures, timeouts, cancellations, retries, dropped events.
- Trace record contains redacted tool events and lifecycle events only; no raw SQL, prompts, secrets or raw API keys.
- `ExecutionService` constructs the store from settings (or accepts an injected store) and passes request/owner metadata through synchronous and asynchronous entry points.

### API (`api/main.py`)
- `POST /runs` uses the manager `run_id` as the execution id, so the trace is retrievable by run id.
- `GET /runs/{run_id}/trace` is owner-scoped through `TraceStore` and is independent of `RunManager` TTL; an expired in-memory run does not make its retained trace inaccessible. Unknown, unauthorized and oversized traces return the same non-disclosing 404.
- Execution payloads expose duration, metrics, trace persistence status and cleanup degradation.
- Synchronous `/investigate` and `/investigate_query` propagate the authenticated principal and correlation id into the trace.

### Settings (`config/settings.py`)
- `trace_enabled` (default true)
- `trace_store_dir` (default `var/traces`)
- `trace_retention_files` (default 1000, per owner)
- `trace_retention_seconds` (default 604800, per owner)
- `trace_max_file_bytes` (default 1000000)
- `trace_response_max_bytes` (default 1000000)

## 2. Failure isolation
- Trace write/read errors are caught and logged with the execution id only.
- A failed trace write leaves the run result intact and marks `trace_persisted=false`.
- A successful replace followed by retention failure keeps `trace_persisted=true` and reports `trace_error="cleanup_error"`.
- Retention, corrupt-file, oversized-file and deep-JSON handling never raise into the execution path.
- Queued cancellation trace persistence is best-effort and never blocks or fails cancellation/shutdown.

## 3. Tests
- `tests/unit/test_trace_store.py`: roundtrip, owner isolation, malformed IDs, corrupt/oversized/deep files, per-owner count and age retention, unrelated JSON preservation, mixed owners, concurrent same-ID writes, temp cleanup, cleanup-failure status, dedicated root.
- `tests/integration/test_api_traces.py`: persisted/retrievable trace, ownership isolation, storage/cleanup failure isolation, TTL-independent retrieval, sync owner propagation, response-size bound, queued cancellation and queued shutdown cancellation.
- `tests/integration/test_runtime_engine.py`: agent-construction failure and exactly-one-terminal cancellation trace.
- Existing API tests now use per-test trace directories.
- `tests/integration/test_sql_interrupt.py` query size increased from 100000 to 2000000 and a short wait added after the connection appears, removing a pre-existing race where the interrupt could arrive before the query began executing; the test still proves real DuckDB interruption.

## 4. Exact results
- Full suite: `pytest -q` → **204 passed, 1 warning** (known Starlette/httpx TestClient deprecation).
- `ruff format --check .` → **PASS** (199 files).
- `ruff check .` → **All checks passed**.
- `uv lock --check` → **PASS** (88 packages).
- `pip-audit` → **2 findings** (`diskcache 5.6.3`, PYSEC-2026-2447, no fix) — known, unsuppressed.
- Artifact integrity: all five Phase 12 preservation anchors re-verified **OK**; `experiments/`, `data/`, `.github/` untouched.

## 5. Remaining limitations
- Local single-process JSON store; no dashboard, no JSONL, no OpenTelemetry, no distributed trace backend.
- No durable run store; run metadata expires by `job_ttl_seconds`, while traces use their own retention. Trace retrieval does not depend on the run record.
- Retention is per owner; valid trace files are bounded by owner count × `trace_retention_files`, but invalid/corrupt files and stale temp files can add unbounded local growth (NEW-03, NEW-05).
- A non-ASCII owner value in a malformed trace file can raise an unhandled `TypeError` in `TraceStore.read` (NEW-01).
- Per-file retention unlink failures may be reported as cleanup success (NEW-02).
- A running job cancelled by shutdown has no guaranteed terminal trace if the engine does not write one (NEW-04).
- No `fsync` and no explicit restrictive file permissions are claimed; a process crash may lose the last write.
- No cross-process coordination for a shared trace root.
- No hard kill of in-process handlers (unchanged).
- Security status unchanged: **NOT SECURITY-CLEARED** (diskcache PYSEC-2026-2447).

## 6. Release-readiness assessment
**Recommendation: ready for another independent Stage 3 audit.** The OBS-01–OBS-12 remediation is implemented and regression-tested; no known Critical/High issue remains from that audit. This is not production readiness or security clearance. No commit or push performed.