# Stage 3.1 remediation report — Observability audit findings OBS-01–OBS-12

Date: 2026-11-30
Scope: focused remediation of the independent Stage 3 audit. No new product stage, no commit, no push, no Stage 4 work. Phases 10–13 artifacts, data, manifests, reports and hashes preserved.

## Preflight

- Repository root: `<repo root>` (local Windows checkout)
- Branch: `main`
- HEAD before and after: `feb7539507c10c644d9c02a52380293c566ff533`
- Stage 3 remained uncommitted; no staged changes; `main` is ahead of `origin/main` by 2 commits.
- No remote or workflow changes.

## Finding remediation

### OBS-01 — Retention isolation
- Original: cleanup could delete unrelated JSON and other owners’ traces.
- Root cause: extension-only glob and global count/age retention with no record/owner validation.
- Change: `TraceStore` now uses a dedicated-root marker, strict full-ID filenames, valid-record shape checks, per-owner count/age retention, and a per-root lock. Unrelated and near-valid files are never deleted.
- Tests: `test_trace_retention_is_per_owner`, `test_trace_retention_preserves_unrelated_json`, `test_trace_retention_boundary_keeps_max_files`, `test_trace_retention_removes_old_files`, `test_concurrent_same_id_writes_are_valid`.
- Remaining: process-local only; no cross-process coordination (D30).

### OBS-02 — Trace retrieval after run-manager TTL
- Original: trace retrieval depended on `RunManager.get`, so traces 404 after run TTL.
- Root cause: authorization and trace lifetime were coupled to the in-memory run record.
- Change: `GET /runs/{run_id}/trace` reads `TraceStore` directly and uses the trace record’s owner hash. Unknown, unauthorized, malformed and oversized traces return the same 404. Run TTL and trace retention are independent.
- Tests: `test_trace_survives_run_manager_ttl`, `test_sync_execution_owner_is_propagated`, ownership tests.
- Remaining: no durable owner index; the trace file is the authorization record.

### OBS-03 — Accepted but not started cancellations
- Original: queued/shutdown cancellations had no trace.
- Root cause: `RunManager` marked pending runs cancelled without entering the engine.
- Change: `RunManager` writes one `ACCEPTED`+`CANCELLED` trace for pending cancellation and queued shutdown cancellation. A `trace_written` guard prevents duplicate terminal events. Trace persistence is best-effort.
- Tests: `test_cancel_before_worker_records_one_terminal_trace`, `test_queued_shutdown_cancellation_records_trace`, `test_cancel_trace_failure_does_not_break_cancellation`.
- Remaining: a running job cancelled during shutdown relies on the engine to write its terminal trace.

### OBS-04 — Persistence status accuracy
- Original: cleanup failure could make `write()` return false after a successful replace.
- Root cause: persistence and retention shared one return value.
- Change: `TraceWriteResult(persisted, cleanup_ok, error)` separates file persistence from retention. `trace_persisted` reflects the replace; cleanup failure sets `trace_error="cleanup_error"`.
- Tests: `test_cleanup_failure_does_not_change_persistence`, `test_cleanup_failure_keeps_persisted_status`.
- Remaining: no `fsync`; process-crash durability is not claimed.

### OBS-05 — Concurrent same-ID writes
- Original: fixed temp filename caused collisions.
- Root cause: `<id>.json.tmp` was shared by concurrent writers.
- Change: unique `mkstemp` temp file per write, atomic replace, per-root lock, `finally` cleanup. Policy: last completed write wins; every write is valid.
- Test: `test_concurrent_same_id_writes_are_valid`.
- Remaining: no cross-process locking.

### OBS-06 — Temporary-file cleanup
- Original: failed writes could leave temp files indefinitely.
- Root cause: no `finally` cleanup and cleanup ignored temp files.
- Change: temp file removed on success/failure; narrow stale-temp cleanup only matches `.<32hex>.*.tmp`.
- Tests: `test_replace_failure_cleans_temp_file`, `test_stale_temp_cleanup_is_narrow`.
- Remaining: stale cleanup runs on write/cleanup, not continuously.

### OBS-07 — Tool-call metric accuracy
- Original: `tool_calls` counted retained events only.
- Root cause: the bounded recorder discarded events without a total counter.
- Change: `EventRecorder.total` counts every call; engine reports it; `dropped_events` remains visible.
- Test: `test_event_recorder_is_bounded_and_reports_drops` (now asserts total/dropped).
- Remaining: none known.

### OBS-08 — Trace read limits
- Original: no file-size/read-depth bound and unbounded API response.
- Root cause: `read` parsed any file and the API returned the full record.
- Change: writes and reads are bounded by `trace_max_file_bytes`; oversized writes are rejected before temp creation, oversized reads are ignored, `RecursionError` is handled, and `trace_response_max_bytes` bounds the API response.
- Tests: `test_oversized_trace_is_not_written_or_read`, `test_deeply_nested_trace_is_rejected`, `test_trace_response_size_is_bounded`.
- Remaining: local file can still be large on disk; only reads are bounded.

### OBS-09 — Agent-construction failures
- Original: `build()` was outside the guarded block.
- Root cause: constructor exceptions bypassed lifecycle handling.
- Change: `build()` runs inside the try; failures become `FAILED` outcomes with a terminal trace and generic `internal` error.
- Test: `test_agent_construction_failure_is_failed_and_traced`.
- Remaining: none known.

### OBS-10 — Synchronous endpoint ownership
- Original: sync endpoints used owner `local`.
- Root cause: principal/request id were not passed to the service.
- Change: `/investigate` and `/investigate_query` pass `principal_identity()` and the correlation id.
- Test: `test_sync_execution_owner_is_propagated`.
- Remaining: none known.

### OBS-11 — Strict execution-ID validation
- Original: regex `$` accepted trailing newlines.
- Root cause: `re.match` with a non-full-string anchor.
- Change: `re.fullmatch(r"[a-f0-9]{32}", execution_id)` for reads/writes; strict filename pattern for retention.
- Test: `test_trace_rejects_malformed_execution_ids`.
- Remaining: none known.

### OBS-12 — Documentation
- Original: stale file count, obsolete D23, missing TTL/cancellation/persistence semantics.
- Root cause: docs were not updated with Stage 3.1 behavior.
- Change: updated Stage 3 report, technical debt D4/D23/D29/D30, risk R5, and this report. No `fsync` or restrictive-permission claim is made.
- Remaining: documentation only.

## Validation

| Check | Result | Exit |
|---|---|---|
| `pytest -q` | **204 passed, 1 warning** | 0 |
| `ruff format --check .` | **199 files already formatted** | 0 |
| `ruff check .` | **All checks passed** | 0 |
| `uv lock --check` | **Resolved 88 packages** | 0 |
| `pip-audit` | **2 findings**: `diskcache 5.6.3`, `PYSEC-2026-2447`, no fix | 1 |

The `diskcache` finding remains visible and unsuppressed. The project is **NOT SECURITY-CLEARED**.

## Files changed

Stage 3.1 source/tests/docs:
- `src/evident/observability/traces.py`
- `src/evident/api/main.py`
- `src/evident/api/jobs.py`
- `src/evident/runtime/engine.py`
- `src/evident/runtime/service.py`
- `src/evident/config/settings.py`
- `tests/unit/test_trace_store.py`
- `tests/integration/test_api_traces.py`
- `tests/integration/test_runtime_engine.py`
- `tests/unit/test_runtime_executor.py`
- `docs/product/stage3_completion_report.md`
- `docs/product/technical_debt_register.md`
- `docs/product/risk_register.md`
- `docs/product/stage3_1_remediation_report.md`

## Research artifact preservation

- `git status --porcelain -- experiments data .github` → empty.
- All five Phase 12 preservation anchors re-verified **OK**.
- No protected artifact, manifest, report, fixture or hash was modified.

## Git status

- Branch: `main`
- HEAD: `feb7539507c10c644d9c02a52380293c566ff533`
- Stage 3/3.1 changes remain uncommitted and unstaged; no commit, push, amend or remote change.
- `main` is ahead of `origin/main` by 2 commits.

## Residual low-severity findings

The independent Stage 3.1 audit returned verdict A and recorded six new Low findings; they are not fixed in this commit and are tracked as D31–D36 / R13:

- NEW-01: non-ASCII owner value can raise an unhandled `TypeError` in `TraceStore.read`.
- NEW-02: per-file retention unlink failures may be reported as cleanup success.
- NEW-03: invalid/corrupt JSON files are not retention-managed.
- NEW-04: running shutdown cancellations do not have a guaranteed trace.
- NEW-05: stale temporary files may remain until the configured age threshold.
- NEW-06: Stage 3 documentation overstated interruption cleanup and total disk bounds; corrected in `stage3_completion_report.md`.

## Final status

Stage 3 is **ready for another independent audit**. The OBS-01–OBS-12 findings are fixed and regression-tested. The NEW-01–NEW-06 findings remain open as Low-severity debt. This does not assert production readiness or security clearance.