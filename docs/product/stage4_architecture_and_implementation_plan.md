# EVIDENT Stage 4 architecture and implementation plan

Date: 2026-11-30
Scope: Stage 4 discovery and planning only. No application code, tests, dependencies, API contracts, workflows, commits, pushes, or history changes were made. Phases 10–13 artifacts, data, manifests, reports, and hashes remain untouched.

## 1. Preflight

- Repository root: `<repo root>` (local Windows checkout)
- Branch: `main`
- HEAD: `41fd40dafe132921025d9cda26934e7dad7a01f6`
- Working tree: clean; no staged changes.
- Remote: `https://github.com/jnkhushi/EVIDENT.git`
- Position: three commits ahead of `origin/main`.
- Protected paths: `git status --porcelain -- experiments data .github` returned empty.
- No remote, workflow, dependency, or API change was made.

## 2. Discovery method

Read-only inspection covered:

- Product docs: roadmap, MVP definition, target architecture, existing architecture assessment, industry readiness, technical debt, risk register, Stage 0–3.1 reports, README, development status, and known issues.
- API: `api/main.py`, `api/models.py`, `api/security.py`, `api/jobs.py`.
- Runtime: `runtime/types.py`, `registry.py`, `executor.py`, `engine.py`, `service.py`.
- Observability: `observability/traces.py`.
- Agents: `agents/runner.py`, `agents/query_loop.py`.
- Tool/storage: `storage/sql_tool.py`, `storage/repository.py`, `storage/query_policy.py`.
- Model/ingestion: `inference/base.py`, `inference/backends.py`, `ingestion/loaders.py`, `ingestion/manifest.py`.
- Product surfaces: `dashboard.py`, `pyproject.toml`, `.github/workflows/ci.yml`, and the test inventory.

No test suite was run because this task is planning-only; the last recorded Stage 3.1 result was 204 passed, 1 warning.

## 3. Current architecture as built

```text
FastAPI API (async endpoints, API-key auth, rate limit, bounded jobs)
  -> ExecutionService (single composition root)
     -> ToolRegistry -> ToolExecutor -> ScenarioSQLTool -> DuckDB
     -> RuntimeEngine -> InvestigationAgent / QueryLoopAgent
        -> InferenceBackend (fixture / llama.cpp / Ollama)
        -> coverage + deterministic verifier + bounded repair
     -> TraceStore (local JSON, owner-scoped)
Dashboard (Streamlit) -> API over HTTP + local results directory
Evaluation runner -> agent + repository + manifests/hashes
```

The runtime is materially stronger than the older assessment documents describe: async endpoints, opt-in API-key auth, bounded jobs, cooperative cancellation, tool admission control, retries, output schemas, lifecycle events, metrics, and persistent local traces are implemented and tested.

## 4. Implementation-versus-documentation gaps

| Area | Documentation says | Code reality | Impact |
|---|---|---|---|
| Agent runtime | Stage 4 is a step-based refactor | `InvestigationAgent.run` is still monolithic; no `Step` abstraction or per-step deadline | Blocks clean tool/recovery evolution |
| Tool layer | Registry + sandbox + rate limit | Registry, timeout, retry, concurrency, and SQL policy exist; no sandbox or distributed rate limit | Safety boundary is partial |
| Observability | JSONL trace store + dashboard | JSON trace store exists; dashboard has no trace/run inspection | Operators cannot inspect retained traces in the UI |
| API | Async + auth + jobs + API reference | Async, auth, and jobs exist; no `/v1`, pagination, or API reference | Integration ergonomics remain weak |
| SDK | Not defined | No Python SDK; package exports only utilities | Developers must call HTTP or internal modules directly |
| Evidence/provenance | Span/quote provenance | Claims carry evidence IDs only | Verification remains record-level, not span-level |
| Model adapters | Per-call timeout/retry | Fixture/llama/Ollama exist; no uniform timeout/retry decorator | A blocking model call can consume a worker |
| Config/deploy | Secret refs + DB migration hook | Settings exist; no secret refs or migration hook | Deployment story incomplete |
| CI | Lint + test + audit | CI exists; audit is non-blocking; no coverage/secret/license scan | Regression and supply-chain gates are partial |
| Docs | Current findings + architecture | README is mostly current; older assessment/readiness docs are stale | Misleading onboarding and release status |
| Security | Not security-cleared | `diskcache 5.6.3` / PYSEC-2026-2447 remains open | Cannot claim security clearance |

Notable stale statements include the industry readiness report’s “auth MISSING” and “CI MISSING,” the existing architecture assessment’s “no tool layer/observability,” and technical-debt rows D1–D3 that remain marked open despite implementation. These should be corrected in a later documentation task, not by rewriting history.

## 5. Stage 4 MVP recommendation

**Recommended Stage 4 MVP: step-based agent runtime v1.**

This is the smallest change that directly closes the roadmap’s Stage 4 gap and unblocks later tool, recovery, and dashboard work. It is local-first, needs no new dependency, and preserves the existing public agent signature and `results.json` shape.

### In scope

1. Introduce a `Step` abstraction and a `RunContext` carrying run id, trace/metrics, cancellation event, and remaining deadline.
2. Refactor `InvestigationAgent.run` into retrieve, generate, verify, repair, and finalize steps behind the unchanged public signature.
3. Add cooperative cancellation and deadline checks at every step boundary.
4. Preserve the exact `InvestigationTrace` and `results.json` structure.
5. Add focused tests for step behavior, cancellation, deadline handling, and output compatibility.

### Out of scope for Stage 4 MVP

- New hosted model adapters or real-corpus connectors.
- A second production tool or sandbox/container runtime.
- SDK, `/v1` API versioning, pagination, or webhook streaming.
- Dashboard redesign or trace UI.
- Durable/distributed run store, Redis, Kubernetes, or OTel.
- Any security-clearance claim.

### Fallback if a product-facing slice is mandatory

If the next release must be user-visible rather than architectural, the fallback is a **trace-aware dashboard v1** that reads `TraceStore` and shows run history, lifecycle, metrics, and owner-scoped detail. It is not recommended before the runtime refactor because it would expose a monolithic execution path and add UI surface without improving the underlying seams.

## 6. Target Stage 4 architecture

```text
InvestigationAgent.run(scenario, arm, seed=...)   # unchanged public signature
  -> RunContext(cancel_event, deadline, request_id, trace)
  -> StepOrchestrator
     -> RetrieveStep      (tool call through existing ToolExecutor)
     -> GenerateStep      (structured or baseline generation)
     -> VerifyStep        (coverage + deterministic verification)
     -> RepairStep        (bounded repair messages, re-enter verify)
     -> FinalizeStep      (build InvestigationTrace)
  -> ExecutionOutcome / results.json
```

Design rules:

- `Step` is a small protocol with a name and `run(context)`; no dynamic code loading.
- `RunContext` is the only shared mutable state and is scoped to one execution; it is never shared across runs.
- The orchestrator checks cancellation and remaining budget before and after each step.
- A step timeout is cooperative: blocking model/tool calls cannot be hard-killed in-process. The plan must not claim preemptive termination.
- `RuntimeEngine` remains the outer lifecycle/trace owner; the agent owns step orchestration.
- Existing `tool_runner` injection remains the only path to tools.

## 7. Implementation sequence

1. **Contracts:** add `Step`, `StepResult`, and `RunContext` without changing `domain.py` or the public agent signature.
2. **Refactor:** move retrieval, generation, verification, repair, and finalization into step objects; keep the current branch behavior for all four arms.
3. **Cancellation:** thread `cancel_event` from `RuntimeEngine` into `InvestigationAgent`; check at each step boundary and before final return.
4. **Deadline:** derive a per-step budget from the existing execution deadline; record a timeout outcome when the budget is exhausted at a boundary.
5. **Compatibility tests:** assert the serialized trace shape and metrics are unchanged for fixture runs.
6. **Failure tests:** cancel before retrieval, after retrieval, during repair, and before finalization; assert no post-cancel step runs.
7. **Documentation:** update the roadmap status and Stage 4 report only after implementation is authorized.

## 8. Integration shortlist

| Priority | Integration | Reason | Stage |
|---|---|---|---|
| P0 | `InvestigationAgent` step orchestration | Closes the roadmap Stage 4 gap | 4 |
| P0 | `RuntimeEngine` cancellation/deadline propagation | Needed for step cancellation | 4 |
| P1 | `TraceStore` -> dashboard | Makes retained traces usable | 4B/5 |
| P1 | `TraceStore` -> developer dashboard (Stage 4.3) | Local trace inspection without new listing endpoint | 4.3 |
| P1 | `InferenceBackend` timeout/retry wrapper | Prevents blocking model calls | 4C/5 |
| P1 | API reference + `/v1` versioning | Stable external contract | 5 |
| P2 | Minimal Python SDK | Developer experience | 5/6 |
| P2 | Second local tool via `ToolRegistry` | Proves the tool seam | 5 |
| P2 | `EvidenceStore`/`Ingestor`/`Verifier` ports | Roadmap Stage 5 | 5 |
| P3 | DB migration/backup runbook | Operations | 6 |
| P3 | Official benchmark adapters | External validity | Post-MVP |

## 9. Priorities

- **P0:** step refactor, cancellation/deadline propagation, compatibility tests, documentation alignment.
- **P1:** trace-aware dashboard, model timeout/retry, API reference, stale-doc correction.
- **P2:** SDK, API versioning, second tool, evidence/verifier ports, migration hook.
- **P3:** coverage gate, secret/license scanning, load/soak test, official benchmarks, hosted/OTel/Kubernetes.

## 10. Risks and dependencies

- **Behavior drift:** the refactor must preserve arm behavior and trace shape; fixture compatibility tests are mandatory.
- **Timeout honesty:** in-process model/tool calls cannot be force-killed; only cooperative cancellation and boundary deadlines can be promised.
- **Single-process limits:** job state, rate limiting, and trace coordination remain process-local.
- **Security:** `diskcache` PYSEC-2026-2447 remains unresolved; EVIDENT is **NOT SECURITY-CLEARED**.
- **Dashboard auth:** the Streamlit app calls the API over HTTP; it must not be exposed without the API’s auth/TLS assumptions.
- **Documentation drift:** older readiness/debt documents must be corrected without altering preserved research artifacts.
- **No new dependencies:** the MVP must work on the current local CPU-only host.

## 11. Acceptance criteria for a future Stage 4 implementation

- `InvestigationAgent.run` keeps its public signature and `results.json` shape.
- Each step is independently testable and cancellation is observed at every boundary.
- A step can be cancelled or reach its deadline without reporting `COMPLETED`.
- Existing tests remain green; new regression tests cover cancellation and compatibility.
- Ruff, `uv lock --check`, and the existing CI definition remain valid.
- `experiments/`, `data/`, and `.github/` are unchanged.
- No commit, push, dependency, API, or workflow change is made without explicit approval.
- No production-readiness or security-clearance claim is made.

## 12. Files changed by this task

- Added: `docs/product/stage4_architecture_and_implementation_plan.md`

No other file was created, modified, staged, committed, or pushed.

## 13. Stage 4.2 implementation update

Stage 4.2 added `ReliableInferenceBackend` around the existing synchronous backend interface. It propagates the RuntimeEngine deadline and cancellation event, bounds concurrent physical calls, retries only `TransientGenerationError`, records redacted inference events in the existing trace path, and adds inference metrics without changing the Stage 3 trace schema.

Timeout remains cooperative: a blocking in-process generation cannot be hard-killed and holds its concurrency slot until it returns. The evaluation runner still uses the raw backend for controlled reproducibility. See `stage4_2_completion_report.md`.