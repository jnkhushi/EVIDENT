# EVIDENT Stage 4.2 completion report — Inference reliability and model execution control

Date: 2026-11-30
Scope: Stage 4.2 only. Adds a bounded inference reliability boundary around the existing backend and integrates it with the Stage 2/3 runtime lifecycle. No push, dependency, API contract, workflow, or historical research change. Phases 10–13 artifacts and hashes preserved. Local commit created after final validation.

## 1. Existing inference architecture

Before Stage 4.2:

- `InferenceBackend.generate(request)` was synchronous.
- `FixtureBackend`, `LlamaCppBackend`, and `OllamaBackend` implemented the interface directly.
- `StructuredGenerator` called `backend.generate()` for structured output.
- `InvestigationAgent` called the backend directly for baseline output and through `StructuredGenerator` for structured arms.
- `RuntimeEngine` owned the execution deadline, cancellation event, lifecycle, tool executor, metrics, and `TraceStore`.
- `QueryLoopAgent` also called `StructuredGenerator` directly.
- The evaluation runner used the raw backend for controlled experiments.

The backend interface remains unchanged.

## 2. New reliability boundary

New module: `src/evident/inference/reliability.py`.

`ReliableInferenceBackend` wraps one `InferenceBackend` and centralizes:

- Parent execution deadline propagation.
- Cooperative cancellation checks before and after each physical call.
- Bounded concurrent physical calls via a semaphore.
- Error classification.
- Bounded retries only for explicitly transient failures.
- Bounded exponential backoff with jitter.
- Per-attempt redacted events.
- Logical-call versus physical-attempt metrics.

The wrapper creates no worker pool and no replacement generation threads.

## 3. Timeout and deadline behavior

- The wrapper receives the RuntimeEngine monotonic deadline through `bind()`.
- It checks cancellation and remaining budget before each attempt and before each retry.
- A call that returns after the deadline is reported as `TIMEOUT`; its result is discarded.
- A deadline exhausted during backoff raises `TimeoutError`; no retry starts.
- The RuntimeEngine maps `TimeoutError` to `TIMED_OUT`, never `COMPLETED`.
- No second timeout layer was introduced.

Limitation: in-process model generation cannot be forcibly stopped. A blocking backend call continues in its calling thread until it returns. The wrapper does not abandon or replace that thread; its semaphore slot remains occupied until return. This is cooperative timeout behavior, not hard process-level termination.

## 4. Retry policy and error classification

Retryable:

- `TransientGenerationError` only.

Non-retryable:

- `ExecutionCancelled`.
- `TimeoutError` / exhausted deadline.
- `ConfigurationError`.
- `QueryPolicyError`.
- Pydantic `ValidationError`.
- `CapacityError`.
- Ordinary `GenerationError` (including model unavailable/configuration failures).
- Unexpected internal exceptions.

Policy:

- Maximum attempts are bounded by `inference_max_attempts`.
- Backoff is bounded by `inference_retry_backoff_seconds` and `inference_retry_max_backoff_seconds`.
- Cancellation and remaining deadline are rechecked before every retry and during backoff.
- The final original exception is re-raised with context preserved.
- Ollama timeout/transport errors are classified as transient; llama.cpp generation errors remain non-retryable.

## 5. Cancellation semantics

- Cancellation before inference prevents backend invocation.
- Cancellation during inference is observed after the backend returns.
- Cancellation during backoff stops the retry.
- Cancellation is never retried or swallowed.
- RuntimeEngine remains the terminal lifecycle authority.

## 6. Resource and concurrency behavior

- `inference_max_concurrent` bounds physical calls per engine wrapper.
- The wrapper holds no locks during backend generation.
- A hung call holds one semaphore slot; no unbounded replacement workers are created.
- `begin_shutdown()` stops new inference admission; `generate()` rechecks admission after semaphore acquisition.
- `close()` refuses to close while a physical call is active and is idempotent.
- `ExecutionService.shutdown()` drains jobs, tool handlers, and active inference under one bounded wait.
- API shutdown closes the original backend only when no tool handler or inference call remains.
- The local CPU-only default model size is unchanged.

## 7. Observability integration

- Existing `EventRecorder` and `TraceStore` remain the only persistence path.
- Inference attempts are recorded as `tool="inference"` events with backend/model, attempt, duration, outcome, error category, and retry decision.
- Raw prompts, outputs, credentials, and secrets are not recorded.
- Metrics distinguish logical calls from physical attempts:
  - `inference_calls`
  - `inference_attempts`
  - `inference_successes`
  - `inference_failures`
  - `inference_retries`
  - `inference_timeouts`
  - `inference_cancelled`
- Tool metrics exclude inference events.
- The Stage 3 trace record shape is unchanged.

## 8. Configuration

Added settings:

- `inference_max_attempts` (default 3).
- `inference_retry_backoff_seconds` (default 0.2).
- `inference_retry_max_backoff_seconds` (default 5.0).
- `inference_max_concurrent` (default 4).

Validation rejects a maximum backoff below the base backoff. Defaults preserve normal successful behavior.

## 9. Backward compatibility

- `InvestigationAgent.run(self, scenario, arm, *, seed=1337)` is unchanged.
- Stage 4.1 step order and semantics are unchanged.
- Prompts, repair limits, evidence selection, verification, and trace structure are unchanged.
- Normal successful execution makes the same number of logical model calls.
- Retries affect physical attempts only; they do not create extra agent steps, repairs, or tool calls.
- All four arms (`baseline`, `structured`, `coverage`, `coverage_verification`) match the Stage 4.1 fixture output after normalizing timing fields.
- Existing public runtime imports remain compatible.
- The evaluation runner intentionally uses the raw backend for controlled experiment reproducibility.

## 10. Import-cycle correction

The partial implementation created:

`evident.inference.reliability` → `evident.runtime.types` → `evident.runtime.__init__` → `RuntimeEngine` → `reliability`.

Correction: `RuntimeEngine` now imports `ReliableInferenceBackend` lazily inside its `backend` setter. Package initialization has no import-time model loading or inference construction. A fresh-process regression test imports `evident.runtime`, `evident.runtime.engine`, and `evident.inference.reliability`.

## 11. Tests and validation

New tests:

- Fresh-process import cycle.
- Success logical/physical counts.
- Transient retry and bounded maximum attempts.
- Non-retryable failure.
- Cancellation before call, after call, and during backoff.
- Deadline before call, after call, and during backoff.
- Concurrency bound and close-while-active rejection.
- RuntimeEngine timeout/cancellation/retry metrics.
- Four-arm output compatibility.
- Stage 4.2.1: post-close rejection, repeated close, close/active race, per-call metrics isolation, backoff clamp, configuration classification, `NoReturn`, service/API inference draining.

Full validation:

| Check | Result | Exit |
|---|---|---|
| `pytest -q` | **233 passed, 1 warning** in 93.14s | 0 |
| `ruff format --check .` | **209 files already formatted** | 0 |
| `ruff check .` | **All checks passed!** | 0 |
| `uv lock --check` | **Resolved 88 packages** | 0 |
| `pip-audit` | **2 findings**: `diskcache 5.6.3`, `PYSEC-2026-2447`, no fix | 1 |

The dependency advisory remains visible and unsuppressed. The project is **NOT SECURITY-CLEARED**.

Stage 4.2.1 remediation validation: **243 passed, 1 warning**; formatting (210 files), lint, and lock checks clean; `pip-audit` unchanged. See `stage4_2_1_remediation_report.md`.

## 12. Research artifact preservation

- `git status --porcelain -- experiments data .github` empty.
- All five Phase 12 preservation anchors and `data/synthetic/manifest.json` re-verified unchanged.
- No research result, report, fixture, manifest, or hash was regenerated or edited.

## 13. Remaining limitations and deferred work

- Cooperative timeout only; no hard kill of a blocking model call.
- A hung call holds a concurrency slot until it returns.
- Shutdown is bounded; if the deadline expires with inference still active, the backend is left open and shutdown is reported incomplete.
- Failed-run inference events are recorded, but step spans remain unpersisted (AUD-02).
- Evaluation uses the raw backend by design.
- Deferred: model-call streaming cancellation, per-step retry policy, trace dashboard, SDK/API versioning.

**A — Ready for independent re-audit (Stage 4.2.1).**