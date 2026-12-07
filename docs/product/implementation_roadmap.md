# EVIDENT staged implementation roadmap

Date: 2026-11-29
Principle: wrap, don't rewrite. Each stage is independently shippable and preserves Phases 10–13 artifacts/hashes. No stage runs new research experiments or changes thresholds.

## Stage 0 — Safety net (days)
- Add `.github/workflows/ci.yml`: `ruff format --check`, `ruff check`, `pytest`, `uv lock --check`, `pip-audit` (advisory surfaced, not gating on the known diskcache finding).
- Add `.gitignore` for `.venv/`, `.cache/`, `.dc/`, caches, `dist/`, `var/`.
- Update `README.md` to current findings + security status; add `docs/product/` links.
- Exit: CI green on the existing tree; docs current.

## Stage 1 — API hardening (week 1)
- Convert API endpoints to `async`; add `POST /runs` + `GET /runs/{id}` job model for long generations.
- Add API-key auth dependency + per-key rate limit; keep loopback default.
- Exit: long `/investigate` no longer blocks; unauthenticated requests rejected when auth enabled.

## Stage 2 — Observability (week 1–2)
- Structured JSON logging with correlation id per run; counters (runs, tokens, latency, verification outcomes).
- `TraceStore` (JSONL) + dashboard reads from it; keep `results.json` format stable.
- Exit: every run has a trace record + logs; dashboard shows run history.
- **Status:** local trace store, lifecycle events, metrics and owner-scoped `GET /runs/{id}/trace` delivered in Stage 3 (`stage3_completion_report.md`). JSON (not JSONL) and no dashboard yet.

## Stage 3 — Tool layer (week 2)
- `Tool` protocol + `ToolRegistry` + `Sandbox` wrapper; register `ScenarioSQLTool`.
- Per-tool timeout + bounded retry + rate limit.
- Exit: SQL only reachable via registry with timeout/retry; tests cover rejection/timeout.
- **Status:** registry + cooperative timeout (interrupt + abandon + capacity recovery) + bounded retry/concurrency delivered in Stage 2/2.1/2.2 (`stage2_2_completion_report.md`); timeout is cooperative (no hard kill); SQL tool serialized for safe interruption; sandbox and rate-limit remain.

## Stage 4 — Agent runtime refactor (week 3)
- Extract `Step`s (retrieve/generate/verify/repair/finalize) behind the existing `InvestigationAgent.run` signature; add cancellation token + per-step timeout.
- Exit: identical `results.json` shape; all tests pass; a step can be cancelled/timed out.

## Stage 5 — Evidence/verification seams (week 3–4)
- `EvidenceStore`/`Ingestor`/`Verifier` ports; span/quote provenance on claims; evaluator v2 as a verifier strategy.
- Exit: ports wired in composition root; provenance present; no behavior regression.

## Stage 6 — Hardening & docs (week 4)
- DB migration hook + backup runbook; load/soak test; API reference; contribution guide.
- Exit: documented capacity; API ref; migrations.

## Out of scope for this roadmap
Hosted adapters, real connectors, official benchmarks, OTel, multi-tenant DB, K8s. Revisit after MVP acceptance.

## Single highest-priority implementation task
**Stage 0 CI gate + README update** is the highest-priority first task: it is cheap, protects all subsequent work, and removes the "no automated gate" release blocker (R3) without touching application logic. (If a code task is preferred first, Stage 1 async+auth API is the highest-value code change.)