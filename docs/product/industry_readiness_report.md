# EVIDENT industry product readiness report

Date: 2026-11-29
Scope: read-only assessment of the existing repository against 14 product capabilities. No application code was modified. Classifications: IMPLEMENTED AND VERIFIED / IMPLEMENTED BUT UNVERIFIED / PARTIALLY IMPLEMENTED / MISSING / BLOCKED.

> **Status note (2026-12-02).** This report is a historical snapshot of 2026-11-29 and is kept
> unchanged below. Several gaps it lists have since been closed; the current status is in
> `technical_debt_register.md` and `risk_register.md`. In summary:
> - §1 Agent engine: step-based runtime with cooperative cancellation and deadlines (Stage 4.1).
> - §2 Tools: `ToolRegistry`, per-attempt timeout, bounded retry and concurrency (Stage 2–2.2); no sandbox.
> - §6 API: async endpoints, bounded `/runs` jobs, `/v1` router and Python SDK (Stages 1.1, 4.4, 4.4.1); no pagination.
> - §8 Observability: local `TraceStore`, lifecycle events, metrics, `X-Request-ID`, dashboard trace view (Stages 3, 3.1, 4.3); no JSONL/OpenTelemetry.
> - §9 Recovery: tool retries and transient-only inference retries with backoff (Stages 2, 4.2); no circuit breaker.
> - §10 Security: opt-in API-key auth, rate limiting, security headers (Stage 1/1.1); auth off by default; diskcache advisory open — **NOT SECURITY-CLEARED**.
> - §11 CI: no longer missing — hosted CI runs on py3.12/3.13 and was green for `1b6f1b9`. Docker runtime still unverified.
> - §12 Tests: 324 tests (323 pass in CI; the real-GGUF smoke test is skipped there and passes locally).
> - §13 Docs: README still predates Stages 3–4.4 and there is no API reference (open).
>
> **Status note (2026-12-03).** Corrections to the 2026-12-02 note above (kept as written):
> - §11 CI: latest green run is #7 for `35a21f8` on Python 3.12 and 3.13.
> - §12 Tests: 329 tests in total; CI reports 328 passed and 1 skipped per Python version (the
>   real-GGUF smoke test, which passes locally with the model installed).
> - §13 Docs: resolved — README rewritten (`5f3f8a0`); `docs/api_reference.md`, `docs/demo.md`,
>   `docs/release_notes_v0.1.0.md` and `docs/product/risk_acceptance_v0.1.0.md` added.
> - §10 Security: unchanged — diskcache advisory open, auth off by default, **NOT SECURITY-CLEARED**.
>   R1 and R4 are accepted for local educational/portfolio demonstration only; not production-approved.
> - §2 Tools: R6 is PARTIAL (no time-window tool rate limit, no hard kill, no sandbox).
> - §12 Tests (later on 2026-12-03): commits `f60b580` and `45d3f96` add 18 regression tests
>   (347 in total; all pass locally with the model installed). CI run #8 (`47cdaa4`) succeeded
>   on Python 3.12 and 3.13: 346 passed and 1 skipped (the real-GGUF smoke test; no model in CI).
>   `pip-audit` still reports the diskcache advisory; **NOT SECURITY-CLEARED**.

Runtime-verified = exercised by the automated suite (`pytest`: 99 passed, 1 known Starlette/httpx deprecation warning) or by a recorded real-model run (Phases 11–13). Docker/GPU/hosted-CI are BLOCKED on this host (no Docker, no CUDA, no git).

## 1. Agent execution engine and orchestration — IMPLEMENTED AND VERIFIED
- `src/evident/agents/runner.py` (`InvestigationAgent`, 4 arms, coverage/verification repair loop), `src/evident/agents/query_loop.py` (`QueryLoopAgent`, model-proposed read-only SQL loop), `src/evident/agents/prompts.py`, `parser.py`.
- Tests: `tests/integration/test_agent_workflow.py`, `test_api.py`. Real-model: Phases 11–13.
- Gaps: single-process/synchronous; no durable execution, no step-level retry/timeout/cancellation, no concurrency, no checkpoint/resume, no multi-agent or planner abstraction.

## 2. Tool interfaces, execution safety, retries, timeouts — PARTIALLY IMPLEMENTED
- `src/evident/storage/sql_tool.py` (`ScenarioSQLTool`), `src/evident/storage/query_policy.py` (sqlglot + DuckDB validation: single SELECT/WITH, table allowlist `evidence`/CTEs, function denylist, forbidden-keyword scan, row/scenario caps).
- Tests: `tests/security/test_query_policy.py`, `tests/integration/test_storage.py` (verified).
- Gaps: no per-tool timeout, no retry/backoff, no rate limiting, no tool registry/plugin contract, no sandbox beyond SQL policy, in-memory DuckDB rebuilt per query (O(n)).

## 3. Evidence ingestion, provenance, claim-level verification — IMPLEMENTED AND VERIFIED
- `src/evident/ingestion/loaders.py`, `manifest.py` (hash-verified synthetic loader), `src/evident/storage/repository.py` (DuckDB), `src/evident/evidence/coverage.py`, `src/evident/verification/verifier.py` (citation/coverage/timeline/term checks).
- Tests: `test_ingestion.py`, `test_reliability_properties.py`, `test_repair.py`.
- Gaps: synthetic-only ingestion (no real-corpus connectors); verification is lexical/rule-based; provenance is evidence-ID + claim overlap, not span/character-level; no human-adjudication workflow.

## 4. Model/provider abstraction and structured generation — IMPLEMENTED AND VERIFIED
- `src/evident/inference/base.py` (`InferenceBackend` ABC, `GenerationRequest/Result`), `backends.py` (fixture, llama.cpp CPU, Ollama), `structured.py` (JSON-schema grammar + `jsonschema` validation + extraction).
- Tests: `test_inference.py`, `tests/integration/test_llama_smoke.py` (verified with real 1.5B).
- Gaps: only 3 backends; no hosted-provider adapters (OpenAI/Anthropic/Bedrock); no retry/timeout on llama.cpp; no streaming; structured layer has no repair loop (repair lives in the agent).

## 5. Evaluation framework and benchmarking — IMPLEMENTED AND VERIFIED
- `src/evident/evaluation/runner.py`, `metrics.py`, `statistics.py` (scenario-clustered bootstrap), `resources.py` (psutil RSS), `dataset.py`, `runner_models.py`; CLI `evident-experiment`.
- Tests: `tests/integration/test_evaluation.py`. Real-model: Phases 11–13 with manifests/hashes.
- Gaps: synthetic scenarios only; no official-benchmark adapters (ExCyTIn/Spider/BIRD); no CI-triggered benchmark; single-host, no VRAM.

## 6. API functionality and integration — IMPLEMENTED AND VERIFIED
- `src/evident/api/main.py` (FastAPI: `/health`, `/scenarios`, `/investigate`, `/investigate_query`, `/query`, `/arms`), loopback default, Pydantic request validation.
- Tests: `tests/integration/test_api.py` (verified).
- Gaps: no authentication/authorization, no rate limiting, synchronous endpoints (block the event loop), no pagination, no versioning/SDK, no async job model for long runs.

## 7. Database and data management — IMPLEMENTED AND VERIFIED
- `src/evident/storage/repository.py` (DuckDB single-file, upsert, scenario indexes), `sql_tool.py` (per-query in-memory DB).
- Tests: `test_storage.py` (verified).
- Gaps: single-file, no migrations, no pooling, no multi-tenant isolation, no backup/restore, per-query rebuild cost, no retention policy.

## 8. Execution tracing, logging, observability — PARTIALLY IMPLEMENTED
- `InvestigationTrace`/`ToolStep`/`GenerationUsage` domain models, JSON `results.json` + `report.md`, `ResourceSampler`.
- Gaps: no structured logging, no metrics export (Prometheus/OTel), no distributed tracing, no correlation IDs, runner uses `print`; trace inspection only via dashboard/JSON.

## 9. Error handling and recovery — PARTIALLY IMPLEMENTED
- `src/evident/exceptions.py` hierarchy; API maps `GenerationError`→502, `QueryPolicyError`→400; coverage-driven repair loop (`reliability/repair.py`).
- Gaps: no retry/backoff/circuit-breaker, no graceful degradation, repair is coverage-driven not error-driven, no dead-letter/compensation, no idempotency keys.

## 10. Authentication, authorization, security — PARTIALLY IMPLEMENTED (auth MISSING)
- Present: loopback default, read-only SQL policy, `trust_env=False`, no secrets in repo, `diskcache` reachability documented.
- Missing: authn/authz, RBAC, TLS, secret management, audit log. Outstanding advisory: `diskcache 5.6.3`/PYSEC-2026-2447 → NOT SECURITY-CLEARED.

## 11. Docker, deployment, CI — PARTIALLY IMPLEMENTED / CI MISSING
- `Dockerfile`, `compose.yaml` (api+dashboard, fixture backend, loopback, healthcheck). IMPLEMENTED BUT UNVERIFIED (Docker unavailable on host).
- CI: **MISSING** — no `.github/` workflows; no automated test/lint/audit gate.

## 12. Test coverage and reproducibility — IMPLEMENTED AND VERIFIED
- 99 unit/integration tests + 11 Phase 13 tests pass; Ruff clean; `uv lock --check` clean; experiments record seeds/hashes/manifests.
- Gaps: no coverage threshold/measurement, no CI, no mutation/property gate beyond `hypothesis` in reliability.

## 13. Documentation and developer onboarding — PARTIALLY IMPLEMENTED
- `README.md`, `docs/development/PROGRESS.md`, `KNOWN_ISSUES.md`, `docs/research/*`, docstrings.
- Gaps: README is stale re: Phase 11–13 findings; no API reference, no tutorials, no architecture doc, no contribution guide.

## 14. Performance and resource requirements — IMPLEMENTED BUT UNVERIFIED
- `ResourceSampler` (RSS), recorded latency/tokens; 1.5B CPU ~26–42 s/unit, ~1.1 GiB RSS (Phases 12–13).
- Gaps: no load/soak test, no throughput benchmark, no concurrency profile, single host, no VRAM.

## Summary
| # | Capability | Class |
|---|---|---|
| 1 | Agent engine/orchestration | IMPLEMENTED AND VERIFIED |
| 2 | Tool safety/retries/timeouts | PARTIALLY IMPLEMENTED |
| 3 | Ingestion/provenance/verification | IMPLEMENTED AND VERIFIED |
| 4 | Model abstraction/structured gen | IMPLEMENTED AND VERIFIED |
| 5 | Evaluation/benchmarking | IMPLEMENTED AND VERIFIED |
| 6 | API/integration | IMPLEMENTED AND VERIFIED |
| 7 | Database/data mgmt | IMPLEMENTED AND VERIFIED |
| 8 | Tracing/logging/observability | PARTIALLY IMPLEMENTED |
| 9 | Error handling/recovery | PARTIALLY IMPLEMENTED |
| 10 | Auth/authz/security | PARTIALLY IMPLEMENTED (auth MISSING) |
| 11 | Docker/deploy/CI | PARTIALLY IMPLEMENTED / CI MISSING |
| 12 | Test coverage/reproducibility | IMPLEMENTED AND VERIFIED |
| 13 | Docs/onboarding | PARTIALLY IMPLEMENTED |
| 14 | Performance/resources | IMPLEMENTED BUT UNVERIFIED |

No production-readiness or security-clearance claim is made.