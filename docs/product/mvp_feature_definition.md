# EVIDENT MVP feature definition

Date: 2026-11-29
Principle: a coherent, reliable slice — not every component. Keep the proven core; add the minimum seams that make it a usable platform.

## MVP goal
A developer can run an evidence-grounded agent over a local dataset, get a verified trace with provenance, and evaluate it reproducibly — behind a safe, observable, authenticated API.

## In scope (MVP)
1. **Agent runtime (step-based)**: refactor `InvestigationAgent.run` into `Step`s (retrieve → generate → verify → repair → finalize) behind the same public API; add per-step timeout and a cancellation token. (Wraps D6.)
2. **Tool layer v1**: `Tool` protocol + `ToolRegistry`; register the existing `ScenarioSQLTool` (with `query_policy`) as the first tool; add per-tool timeout + bounded retry. (D5.)
3. **Evidence & provenance v1**: keep DuckDB `EvidenceRepository`; add span/quote provenance to claims (evidence id + quoted span + hash); keep synthetic `Ingestor`. (D10 partial.)
4. **Verification v1**: keep `verifier.py` + Phase 13 evaluator v2 as pluggable `Verifier` strategies; no model calls. (D10.)
5. **Model adapters v1**: keep `InferenceBackend` (fixture/llama/ollama); add per-call timeout + retry; no hosted providers yet. (D11 partial.)
6. **Evaluation v1**: keep `evaluation/runner.py` + manifests/hashes; add a `Benchmark` port (synthetic impl). (D12 partial.)
7. **Observability v1**: structured JSON logs + a `TraceStore` (JSONL) + counters (runs, tokens, latency, verification outcomes); correlation id per run. (D4.)
8. **API v1**: async endpoints + API-key auth + rate limit + `POST /runs` job model for long generations; keep `/health`, `/scenarios`, `/investigate*`, `/query`, `/arms`. (D1, D2, D16 partial.)
9. **Dashboard v1**: keep Streamlit; read runs from `TraceStore`; add trace/run inspection. (no rewrite.)
10. **Config/Deploy v1**: keep `Settings`; add secret refs + DB migration hook; **add CI** (lint+test+audit). (D3.)
11. **Docs v1**: update README to current findings; add API reference + architecture doc + quickstart. (D9.)

## Out of scope (MVP)
Hosted model adapters, real-corpus connectors, official benchmarks, OTel/distributed tracing, multi-tenant DB, Kubernetes, streaming, webhooks, new dashboard framework.

## Acceptance criteria (MVP)
- `pytest` green + Ruff clean + `pip-audit` run in CI (advisory may remain, but surfaced).
- A long `/investigate` no longer blocks other requests (async/job).
- Every run emits a correlation id, structured logs, and a `TraceStore` record.
- The SQL tool is invoked only through the registry with timeout/retry.
- README reflects Phase 11–13 + security status; API reference exists.
- Phases 10–13 artifacts and hashes unchanged.

## Explicit non-goals
No production-readiness or security-clearance claim; `diskcache` advisory remains open.