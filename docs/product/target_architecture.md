# EVIDENT proposed target architecture (modular platform)

Date: 2026-11-29
Goal: a platform developers use to build and evaluate evidence-grounded tool-using agents. Keep the proven core; add seams incrementally. Not every component is in the first release (see MVP doc).

## 1. Layered target

```
+---------------------------------------------------------------+
| API & Integration (FastAPI, async, auth, rate-limit, jobs)    |
| Dashboard (Streamlit) | SDK/CLI | Webhooks                    |
+---------------------------------------------------------------+
| Agent Runtime (orchestrator, steps, retries, cancellation)    |
|   - planner/executor, step graph, durable run state           |
+---------------------------------------------------------------+
| Tool Execution Layer (registry, sandbox, timeout, retry)      |
|   - SQL tool (existing) | future: HTTP, file, search        |
+---------------------------------------------------------------+
| Evidence & Provenance Engine (ingest, store, retrieve, cite)  |
|   - connectors | DuckDB store | span-level provenance         |
+---------------------------------------------------------------+
| Deterministic Verification (rules + typed facts + support)    |
+---------------------------------------------------------------+
| Model Adapters (llama.cpp, Ollama, hosted) + Structured Gen   |
+---------------------------------------------------------------+
| Observability (structured logs, metrics, traces, run store)   |
+---------------------------------------------------------------+
| Config & Deployment (settings, secrets, migrations, CI/CD)    |
+---------------------------------------------------------------+
```

## 2. Component responsibilities
- **Agent runtime**: a `Step` abstraction (retrieve / generate / verify / repair / finalize), a `RunContext` (run id, trace, cancellation token), and an `Orchestrator` that executes steps with retry/timeout and persists state. Replaces the monolithic `InvestigationAgent.run` body behind the same public API.
- **Tool execution layer**: a `Tool` protocol (`name`, `schema`, `run(input, ctx)`), a `ToolRegistry`, and a `Sandbox`/policy wrapper. The existing `ScenarioSQLTool` + `query_policy` become the first registered tool; add timeout, retry, and rate-limit here.
- **Evidence & provenance engine**: an `EvidenceStore` port (DuckDB impl today) + `Ingestor` port (synthetic loader today; real connectors later) + provenance records (evidence id, span/quote, hash). Generalizes `repository.py` + `coverage.py`.
- **Deterministic verification**: a `Verifier` port; today's `verifier.py` + Phase 13 typed/adaptive verifiers become pluggable strategies (lexical, typed-fact, support). No model calls in this layer.
- **Model adapters**: keep `InferenceBackend` ABC; add hosted adapters and per-call timeout/retry; keep `StructuredGenerator`.
- **Evaluation & benchmarking**: keep `evaluation/runner.py`; add a `Benchmark` port (synthetic today, official later) and CI-triggered runs.
- **Observability**: a `TraceStore` (JSONL/SQLite today) + structured logging + counters (runs, tokens, latency, verification outcomes); correlation ids per run.
- **API & integration**: async endpoints, API-key auth, rate limiting, a `POST /runs` job model for long generations, OpenAPI/SDK.
- **Dashboard**: keep Streamlit; add trace/run inspection from the TraceStore.
- **Config & deployment**: keep `Settings`; add secret refs, DB migrations, and a CI pipeline (lint+test+audit).

## 3. Port/adapter seams (dependency inversion)
Define protocols in a new `evident/platform/ports.py` (no behavior change): `Tool`, `EvidenceStore`, `Ingestor`, `Verifier`, `ModelAdapter`, `TraceStore`, `Benchmark`. Concrete implementations stay in their current modules and are wired in a composition root (`api/main.py` lifespan / CLI). This lets the platform evolve without rewriting agents.

## 4. What is explicitly deferred (not first release)
- Hosted model adapters, real-corpus connectors, distributed tracing/OTel, multi-tenant DB, Kubernetes, streaming, webhooks. See MVP doc.

## 5. Migration principle
Wrap, don't rewrite: introduce ports and a composition root first; move the existing `InvestigationAgent` body behind a `Step`-based orchestrator while keeping `runner.py`'s public `run()` signature; keep `results.json` format stable so the dashboard and Phases 11–13 artifacts remain valid.