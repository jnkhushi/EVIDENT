# EVIDENT existing architecture assessment

Date: 2026-11-29
Basis: direct source inspection (paths below). No code changed.

> **Status note (2026-12-02).** Historical snapshot of 2026-11-29, kept unchanged below. Most §3
> weaknesses have since been addressed: the agent is step-based with cooperative cancellation
> (Stage 4.1); tools run through `ToolRegistry`/`ToolExecutor` with timeout and retry (Stages 2–2.2);
> a local `TraceStore`, metrics and a dashboard trace view exist (Stages 3, 3.1, 4.3); the API is
> async with opt-in auth, bounded jobs, `/v1` and a Python SDK (Stages 1, 1.1, 4.4, 4.4.1); and
> hosted CI runs green. Still open: lexical verification, no evidence/verifier ports, no DB
> migrations, cooperative-only timeouts, and the diskcache advisory (NOT SECURITY-CLEARED). The
> source tree in §1 now also includes `runtime/`, `observability/`, `sdk/` and `api/v1.py`.
>
> **Correction (2026-12-05).** One wording change in §1: `sql_tool.py` was described as a
> "sandboxed query". It is not a security sandbox. The query is policy-checked and read-only; in
> the later process-isolation mode it runs in a worker process with OS termination and memory
> limits, as the same OS user with the same filesystem access.

## 1. Current shape (as built)

```
src/evident/
  domain.py                # Pydantic contracts: EvidenceRecord, Scenario, InvestigationOutput/Trace, ToolStep, Usage
  config/settings.py       # pydantic-settings (EVIDENT_ env prefix)
  inference/               # base.py (ABC), backends.py (fixture/llama/ollama), structured.py (schema+validate)
  agents/                  # runner.py (4-arm), query_loop.py (model SQL loop), prompts.py, parser.py
  storage/                 # repository.py (DuckDB), sql_tool.py (policy-checked read-only query; not a sandbox), query_policy.py (sqlglot guard)
  ingestion/               # loaders.py, manifest.py (hash-verified synthetic)
  evidence/coverage.py     # required-evidence/claim accounting
  verification/verifier.py # citation/coverage/timeline/term checks
  reliability/repair.py    # feedback-message builder
  evaluation/              # runner.py, metrics.py, statistics.py, resources.py, dataset.py, runner_models.py
  api/main.py              # FastAPI app
  dashboard.py             # Streamlit UI
  utils/                   # doctor.py, common.py
```

Data flow (single scenario): `Scenario` → `ScenarioSQLTool.run(retrieval_sql)` → DuckDB → `EvidenceRecord[]` → prompt build → `StructuredGenerator`/`backend` → `InvestigationOutput` → `compute_coverage` + `verify_output` → repair loop → `InvestigationTrace` → `compute_metrics` → `results.json`/`report.md` / API JSON / dashboard.

## 2. Strengths
- Clean domain contracts (`domain.py`) and a real `InferenceBackend` abstraction with 3 implementations.
- Genuine execution safety: `query_policy.py` is a layered sqlglot+DuckDB read-only guard (allowlisted table, denylisted functions, single statement).
- Reproducible evaluation: seeds, run order, dataset/harness/model hashes, scenario-clustered bootstrap, deterministic + oracle controls.
- Honest research record (Phases 11–13) with preserved raw artifacts.
- FastAPI + Streamlit + DuckDB keep the stack small and local-first.

## 3. Structural weaknesses (product lens)
- **Monolithic agent**: `InvestigationAgent.run` couples retrieval, prompting, generation, coverage, verification, and repair in one synchronous method; no step abstraction, no durable state.
- **No tool layer contract**: tools are concrete (`ScenarioSQLTool`), not a registry/interface; no timeout/retry/rate-limit; per-query in-memory DuckDB rebuild.
- **Verification is lexical/rule-based** and tied to synthetic `Scenario` metadata (gold support, required terms); not a general evidence engine.
- **Observability is thin**: trace is a data model + JSON; no structured logs, metrics, or tracing; `print` in runner.
- **API is synchronous and unauthenticated**; long generations block the event loop; no jobs/queue.
- **Config is single-node**; no deployment/secret/DB-migration story; no CI.
- **Docs stale** relative to the research record.

## 4. Coupling / boundaries
- `agents` depend on `storage`, `inference`, `evidence`, `verification`, `reliability` directly (no ports/adapters). A platform would invert these behind interfaces.
- `evaluation` reuses the agent and storage; `api` reuses agent+query_loop; `dashboard` calls the API over HTTP (good boundary).
- No shared "run/trace store" beyond per-run `results.json` + DuckDB; the dashboard reads `results_dir` from disk.

## 5. Verdict
A coherent **research harness** with a credible safety and reproducibility core, but not yet a modular **platform**: the agent, tool, evidence, and observability layers are concrete and coupled, and the API/ops layers are minimal. The target architecture (next doc) keeps the strong core (domain, inference abstraction, SQL safety, evaluation) and adds seams (tool registry, evidence engine interface, trace store, async API, auth) incrementally.