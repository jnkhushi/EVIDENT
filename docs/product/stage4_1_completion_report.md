# EVIDENT Stage 4.1 completion report — Step-based agent runtime v1

Date: 2026-11-30
Scope: Stage 4.1 only. Refactors `InvestigationAgent.run` into explicit steps while preserving its public signature, trace shape, tool path, inference behavior, and runtime lifecycle. No commit, push, dependency, API, workflow, or historical research change. Phases 10–13 artifacts and hashes preserved.

## 1. Preflight

- Repository root: `<repo root>` (local Windows checkout)
- Branch: `main`
- HEAD before and after: `41fd40dafe132921025d9cda26934e7dad7a01f6`
- Working tree before: only the untracked Stage 4 plan `docs/product/stage4_architecture_and_implementation_plan.md`.
- Remote: `https://github.com/jnkhushi/EVIDENT.git`
- Position: three commits ahead of `origin/main`.
- No reset, discard, overwrite, or silent staging was performed.

## 2. Original investigation execution flow

`InvestigationAgent.run` previously performed, in one method:

1. Validate the arm against `ARMS`.
2. Retrieve evidence by calling the injected `tool_runner` with `scenario.retrieval_sql`.
3. Resolve each returned evidence ID through `sql_tool.repository`, filtered to the scenario.
4. Build a retrieval `ToolStep`.
5. Build prompt messages with hidden-gold fields excluded.
6. Generate once:
   - baseline: unstructured generation + parser;
   - other arms: schema-constrained `InvestigationOutput` generation.
7. Compute coverage and deterministic verification.
8. For `coverage` / `coverage_verification`, bounded repair:
   - build generic feedback;
   - append repair messages;
   - regenerate;
   - recompute coverage and verification.
9. Build and return `InvestigationTrace`.

The runtime engine owned lifecycle, tool execution, cancellation, deadline, metrics, and trace persistence. The agent owned investigation logic only.

## 3. New step architecture

New module: `src/evident/agents/steps.py`.

- `StepResult`: redacted metadata (`execution_id`, `step_id`, `name`, start/finish timestamps, monotonic duration, outcome, error category).
- `RunContext`: one mutable state object per execution. It carries scenario/arm/seed, tool runner, repository, structured generator, cancellation event, deadline, and step outputs.
- `Step`: small ABC. `run()` owns metadata/error classification; `execute()` contains step work. Failures are recorded and re-raised.
- `StepOrchestrator`: deterministic sequence runner with cancellation/deadline checks before and after every step.
- Concrete steps:
  - `RetrieveStep` — tool call, evidence resolution, retrieval `ToolStep`.
  - `GenerateStep` — baseline or structured initial generation.
  - `VerifyStep` — coverage and deterministic verification.
  - `RepairStep` — bounded coverage/verification repair loop.
  - `FinalizeStep` — build the unchanged `InvestigationTrace`.

`InvestigationAgent` now creates one `RunContext`, runs `default_steps()`, and returns the trace. `run()` is unchanged publicly. `run_with_steps()` is an additive observability/test seam returning `(trace, step_results)`.

## 4. Step-by-step execution sequence

```text
InvestigationAgent.run(scenario, arm, seed=...)
  -> validate arm
  -> RunContext(execution_id, request_id, cancel_event, deadline)
  -> RetrieveStep
  -> GenerateStep
  -> VerifyStep
  -> RepairStep (zero or more bounded repairs)
  -> FinalizeStep
  -> InvestigationTrace
```

The `RuntimeEngine` still owns `ACCEPTED → RUNNING ⇄ WAITING_FOR_TOOL → terminal`, tool executor admission, retries, cancellation propagation, metrics, and `TraceStore`. No second runtime or event system was introduced.

## 5. Backward compatibility evidence

- `InvestigationAgent.run` signature remains `(self, scenario, arm, *, seed=1337)`.
- Return type remains `InvestigationTrace`; no fields were added to `domain.py`.
- `run_with_steps()` is additive; existing callers do not use it.
- Constructor additions are optional keyword-only arguments.
- Tool calls still go through the injected `tool_runner` and existing `ToolRegistry`/`ToolExecutor`.
- Structured generation still uses `StructuredGenerator` and the same fallback output.
- Repair feedback, raw outputs, token usage, coverage, verification, and repair counts are unchanged.
- Tests compare `run()` and `run_with_steps()` output for all four arms after normalizing only timing fields.
- Existing agent, API, runtime, evaluation, and security tests remain green.

Compatibility limitation: step metadata is exposed programmatically but is not persisted into `TraceStore` in Stage 4.1, because the trace record schema is intentionally frozen. This applies to successful and failed runs: when `run_with_steps()` raises, its in-memory step results are discarded and no failed-run step spans are persisted. Persisting step spans is deferred.

## 6. Cancellation and deadline behavior

- Cancellation is cooperative and checked before each step, after each step, and inside the repair loop.
- `ExecutionCancelled` is recorded as a `CANCELLED` step result and re-raised; it is never swallowed.
- A cancelled execution cannot reach `FinalizeStep` completion; the engine reports `CANCELLED`.
- The agent receives the engine’s monotonic deadline and checks it at step boundaries.
- A deadline at a boundary raises `TimeoutError`; the engine maps it to `TIMED_OUT`.
- No new timeout layer or hard-kill claim was added. Blocking model/tool calls remain cooperative only.
- Existing shutdown and abandoned-handler behavior is unchanged.

## 7. Observability integration

- Each step records an execution ID, stable step ID/name, UTC start/finish, monotonic duration, outcome, and error category.
- `RuntimeEngine` continues to pass `execution_id`, `request_id`, owner, and deadline into the agent.
- Existing `EventRecorder`, lifecycle events, metrics, and `TraceStore` remain the only persistence path.
- `run_with_steps()` is the explicit seam for future step-span persistence or richer diagnostics.
- No new telemetry infrastructure or competing event store was added.

## 8. Files changed

Modified:
- `src/evident/agents/runner.py`
- `src/evident/runtime/engine.py`
- `tests/integration/test_runtime_engine.py`
- `docs/product/stage4_architecture_and_implementation_plan.md` (one justified clarification: `RunContext` is per-execution mutable state, not immutable)
- `docs/product/technical_debt_register.md` (AUD-01 through AUD-04)

Added:
- `src/evident/agents/steps.py`
- `tests/unit/test_agent_steps.py`
- `tests/integration/test_agent_step_runtime.py`
- `docs/product/stage4_1_completion_report.md`

No API, dependency, workflow, remote, or historical research file was changed.

## 9. Tests and validation

| Check | Result | Exit |
|---|---|---|
| `pytest -q` | **218 passed, 1 warning** | 0 |
| `ruff format --check .` | **204 files already formatted** | 0 |
| `ruff check .` | **All checks passed** | 0 |
| `uv lock --check` | **Resolved 88 packages** | 0 |
| `pip-audit` | **2 findings**: `diskcache 5.6.3`, `PYSEC-2026-2447`, no fix | 1 |

Baseline comparison: 204 → 218 tests (+14); 199 → 204 formatted files; Ruff clean; 88 packages; the known `diskcache` advisory remains unsuppressed.

New coverage includes step contract/order/failure metadata, public signature compatibility, all-arm output equivalence, execution/request ID propagation, cancellation before and between steps, deadline handling, and stable trace-record shape.

## 10. Research artifact preservation

- `git status --porcelain -- experiments data .github` → empty.
- All five Phase 12 preservation anchors re-verified **OK**:
  - `experiments/artifacts/final_inventory.json`
  - `experiments/revisions/phase11/artifacts/final_inventory.json`
  - `experiments/revisions/phase11/analysis/run_20261128T174733Z-affdd55f/unit_audit.json`
  - `experiments/revisions/phase11/analysis/run_20261128T174733Z-affdd55f/raw_output_inventory.json`
  - `models/qwen2.5-1.5b-instruct-q4_k_m.gguf`
- `data/synthetic/manifest.json` also re-verified **OK**.
- No result, report, fixture, manifest, or hash was regenerated or edited.

## 11. Technical debt and remaining limitations

- Step metadata is not persisted in `TraceStore` for successful or failed runs; on failure, `run_with_steps()` raises and its in-memory step results are unavailable. `run_with_steps()` is the current seam.
- No per-step retry or preemptive step timeout; cancellation/deadline are cooperative.
- `RunContext` is mutable by design and must not be shared across executions.
- `run_with_steps()` is additive API surface; callers should continue using `run()`.
- Single-process runtime, local JSON traces, and no distributed coordination remain unchanged.
- Security status unchanged: **NOT SECURITY-CLEARED** (`diskcache` PYSEC-2026-2447).
- Deferred Stage 4.2 work: model timeout/retry, step-span persistence, dashboard trace inspection, SDK/API versioning.

## 12. Git status

- Branch: `main`
- HEAD: `41fd40dafe132921025d9cda26934e7dad7a01f6`
- Working tree at report preparation: modified `runner.py`, `engine.py`, `test_runtime_engine.py`, Stage 4 plan; untracked `steps.py`, two test files, and this report.
- No commit, push, amend, rebase, remote change, or workflow change was performed while preparing this report.
- Implemented and tested; independent audit verdict: **A — Safe to commit locally**. Residual audit findings are recorded as AUD-01 through AUD-04. No production-readiness or security-clearance claim is made.

**A — Safe to commit locally.**