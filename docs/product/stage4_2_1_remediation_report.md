# EVIDENT Stage 4.2.1 remediation report — Inference reliability audit findings

Date: 2026-11-30
Scope: targeted correction of Stage 4.2 audit findings AUD-05 through AUD-10. No push, amend, rebase, remote change, dependency change, API contract change, workflow change, or Stage 4.3 work. Phases 10–13 artifacts and protected paths were not modified. Local commit created after final validation.

## 1. Preflight

- Branch: `main`
- HEAD: `e560944b64b8e30e21959935db66c8b2817491bd`
- Position: four commits ahead of `origin/main`; no staged changes.
- Existing Stage 4.2 modifications were preserved and extended in place.
- Affected files were inspected before editing.
- Protected paths `experiments/`, `data/`, and `.github/` remained clean.

## 2. Shutdown lifecycle (AUD-05)

`ReliableInferenceBackend` now has an explicit admission state:

- `begin_shutdown()` atomically stops new physical-call admission and returns the active count.
- `generate()` rechecks admission after semaphore acquisition and before incrementing the active count. A call that wins the semaphore race after shutdown begins is rejected without invoking the backend.
- `wait_for_idle(timeout)` waits for active physical calls to finish and returns the number still active at the deadline.
- `ExecutionService.shutdown()` calls `begin_shutdown()` first, then drains tool handlers and inference under one bounded wait derived from the executor shutdown timeout.
- API shutdown closes storage and the original backend only when the combined remaining count is zero. A non-zero result is logged as incomplete shutdown and the backend is left open.

A permanently blocked call retains its concurrency slot until it actually returns. The process does not spawn replacement workers and does not hard-kill the call. If the shutdown deadline expires, the active call keeps the backend open and shutdown is reported as incomplete.

## 3. Closed-state admission (AUD-06)

- `close()` is a synchronized final transition. It refuses to close while a physical call is active, marks the wrapper closed only when no call is active, and is idempotent on repeated calls.
- Admission and close use the same state lock, preventing a call from passing admission while close is closing the backend.
- New `generate()` calls after shutdown or closure raise `GenerationError("inference backend is shut down")` consistently.
- Active calls complete normally; a close attempted during an active call does not close the underlying backend.

## 4. Per-call metrics isolation (AUD-07)

- Removed shared `_last_stats` state.
- `bind()` now retains the completed execution state in thread-local `last_state`; `stats()` reads only the current or last state for the calling thread.
- `RuntimeEngine` reads statistics directly from the `bind()` state object for that execution, so one execution can never read another execution's metrics.
- Logical calls, physical attempts, retries, timeouts, cancellations, and timing remain distinct and call-local.

## 5. Backoff, classification, and typing (AUD-08–AUD-10)

- Jitter is applied before the final `max_backoff` clamp; the final delay can never exceed the configured maximum.
- `ConfigurationError` maps to `InferenceErrorCategory.CONFIGURATION` and remains non-retryable.
- `_unavailable()` is annotated `NoReturn`.

## 6. Regression tests added

- Generate after close is rejected without a backend call.
- Repeated close is idempotent.
- Close while a call is active preserves the call and closes only after it returns.
- A generate/close race is rejected deterministically without invoking the backend.
- Concurrent calls receive isolated metrics with different attempt counts and durations.
- Backoff jitter respects lower and upper bounds.
- Configuration errors are non-retryable and categorized as configuration/validation.
- `_unavailable()` has a `NoReturn` return annotation.
- `ExecutionService.shutdown()` drains an active inference call, rejects new calls, and does not close the backend at the deadline.
- API shutdown with an active inference call leaves the backend open.
- The abandoned-handler shutdown test now waits until the handler is actually abandoned before shutdown.

No existing test was deleted or weakened.

## 7. Validation

| Check | Result | Exit |
|---|---|---|
| `pytest -q` | **243 passed, 1 warning** in 57.51s | 0 |
| `ruff format --check .` | **210 files already formatted** | 0 |
| `ruff check .` | **All checks passed!** | 0 |
| `uv lock --check` | **Resolved 88 packages** | 0 |
| `pip-audit` | **2 findings**: `diskcache 5.6.3`, `PYSEC-2026-2447`, no fix | 1 |

The dependency advisory remains visible and unsuppressed. The project is **NOT SECURITY-CLEARED**.

## 8. Residual limitations

- Shutdown is cooperative. A permanently blocked inference call can outlive the shutdown deadline; the backend remains open and the call retains its slot.
- In-process model calls cannot be hard-killed.
- If shutdown times out, the process may exit with open storage/backend handles by design, rather than closing them under an active call.
- Evaluation continues to use the raw backend by design.

## 9. Finding disposition

| Finding | Status |
|---|---|
| AUD-05 safe inference shutdown | Fixed and regression-tested |
| AUD-06 closed backend admission | Fixed and regression-tested |
| AUD-07 concurrent metrics isolation | Fixed and regression-tested |
| AUD-08 backoff maximum | Fixed and regression-tested |
| AUD-09 configuration classification | Fixed and regression-tested |
| AUD-10 return annotation | Fixed and regression-tested |

**A — Ready for independent re-audit.**