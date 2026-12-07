# EVIDENT v0.1.0 — release notes

Date: 2026-12-03
Status: local educational/portfolio demonstration release · **NOT SECURITY-CLEARED** · **NOT PRODUCTION-APPROVED**

EVIDENT is a local-first investigation platform. It turns evidence into claim-level
answers that can be checked, and records every run as an execution trace. v0.1.0 is
planned as the first tagged release. It packages the platform engineering work and the
completed research phases, whose results were negative.

> **Release status (2026-12-03).** No `v0.1.0` tag or GitHub release has been created yet.
> CI run #8 passed on commit `47cdaa4`. Creating a tag still needs the project owner's
> approval, and the tagged commit should have a green CI run.

## Platform

- **Investigation agent.** Four experiment arms: `baseline`, `structured`, `coverage`, and
  `coverage_verification` (coverage plus deterministic verification). They run over a
  DuckDB evidence store, with a step-based runtime and an explicit execution lifecycle.
- **Tool runtime.** A validated tool registry and bounded concurrency and queueing.
  Per-attempt timeouts are cooperative: a best-effort interrupt, then the handler is
  abandoned. Retry is bounded, with backoff, for retryable failures only, and
  cancellation is cooperative. SQL is checked against a read-only policy.
- **Inference backends.**
  - `fixture` is the default. It is deterministic and needs no model.
  - `llama` runs a local GGUF model through llama.cpp, with bounded, cooperative
    inference timeouts.
  - An `ollama` backend is included. It is unit-tested only and has not been run
    against a live Ollama server.
- **API.** A FastAPI service.
  - Versioned `/v1` routes plus the legacy unversioned routes.
  - Async runs and policy-checked queries.
  - Safe error mapping: 502, 503 and 504, with a request ID.
  - Opt-in API-key authentication and owner-scoped runs.
  - Optional rate limiting, request-size limits and security headers.
- **Python SDK.** `evident.sdk.EvidentClient`, with typed exceptions.
- **Observability.** Persistent per-run execution traces, and a Streamlit dashboard
  with Investigation, Experiment results and Execution traces tabs.
- **Evaluation.** A reproducible experiment runner (`evident-experiment`) that records
  seeds and hashes.

See [`api_reference.md`](api_reference.md) for the API and SDK contract, and
[`demo.md`](demo.md) for a walkthrough with screenshots.

## Quality

- 347 tests: unit, integration and security.
- GitHub Actions CI runs on Python 3.12 and 3.13: lock check, ruff format, ruff lint,
  pytest and pip-audit.
- Latest CI result: run #8 (commit `47cdaa4`), workflow status success. On both Python
  3.12 and 3.13, the frozen dependency install, lockfile check, ruff format and ruff lint
  passed, and pytest reported 346 passed and 1 skipped, with 1 known Starlette/httpx
  deprecation warning. The skipped test is the real-model smoke test; it is skipped as
  expected because CI has no local GGUF model.
- `pip-audit` in run #8 still reports the diskcache 5.6.3 advisory and exits 1. The step is
  non-blocking, so the audit did **not** pass; the advisory remains open (see below).
- GitHub Actions warns that `actions/checkout@v4` and `astral-sh/setup-uv@v5` target the
  deprecated Node.js 20. This is a maintenance item, not a test failure.
- Locally, at `47cdaa4` with a GGUF model installed, all 347 tests pass.
- Earlier CI result: run #7 (commit `35a21f8`, 329 tests at the time): 328 passed and 1
  skipped on both versions, for the same reason.

## Research results (historical, synthetic data only)

- **Phase 11:** structured arms scored about 0 on answer correctness with a 1.5B model.
  Hypothesis not supported.
- **Phase 12:** typed extraction plus validation was dominated by the structured and
  baseline arms, at about 3× the token cost. Hypothesis not supported.
- **Phase 13: NO-GO.** The evaluator passed its validation battery, but the
  adaptive-verification pilot failed the pre-registered performance floor (task
  completion 0.375 < 0.60 in every arm).

EVIDENT is presented as a reproducible negative-result framework, **not** as a positive
reliability result. All experiments are synthetic and local. None of them reproduce an
official benchmark. Full reports are under `experiments/revisions/`.

## Notable fixes before this release

- The dashboard's execution-trace view showed an empty stored trace for every run.
  `_fetch_trace` now unwraps the API response, and a regression test runs against the
  real app (debt item D49).
- A llama.cpp prompt cache is now forbidden. The rule is enforced fail-closed and by
  tests, as a guard for PYSEC-2026-2447.
- `EVIDENT_API_KEYS` given as a plain key or a comma-separated list crashed the API at
  startup; only the JSON-list form worked. Both documented forms now work, and malformed
  JSON is rejected with a clear error (`f60b580`).
- When a setting was rejected at startup, the error echoed the rejected value. For a
  malformed `EVIDENT_API_KEYS` that could print API keys to the console or logs. Rejected
  values of every `EVIDENT_*` setting are now hidden from errors, and regression tests
  check this (`45d3f96`).

## Security and risk status

- **NOT SECURITY-CLEARED.** `diskcache 5.6.3`, a dependency of `llama-cpp-python 0.3.38`,
  is affected by PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v, which has no
  fixed release. EVIDENT never creates a diskcache store or prompt cache, so the advisory
  is unreachable through its code paths, but the advisory remains open. `pip-audit`
  reports it on every CI run.
- **Authentication is opt-in and off by default.** There is no RBAC and no TLS. Run the
  API on loopback only.
- **Risks R1 and R4 are accepted for local educational/portfolio demonstration only.**
  See [`product/risk_acceptance_v0.1.0.md`](product/risk_acceptance_v0.1.0.md).
  This is not a production approval.
- **Third-party material.**
  `experiments/revisions/phase11/reference/diagchain/source.zip` is a pinned copy of
  DiagChain (commit `60e04064`). The archive contains an MIT `LICENSE` for DiagChain's
  code. According to DiagChain's own notice (not independently confirmed), its derived
  data keeps upstream terms: CC BY 4.0, CDLA-Permissive-2.0, MIT, and the MITRE ATT&CK
  terms of use. Attribution is incomplete, and licensing for public redistribution has
  not been resolved. See the draft [`../THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md).

## Not verified in this release

- Docker and Compose runtime. The files exist, but no container was built or run.
- A real-model run of the query loop. The real-model smoke test does pass locally.
- The `ollama` backend against a live server.
- Official benchmarks, GPU, real corpora, and load or capacity behaviour.

## Known limitations

- Synthetic scenarios only. Verification is lexical and rule-based, not semantic.
- Single process: job state, rate limiting and trace coordination are in memory or local.
- Timeouts are cooperative. A blocking model or tool call cannot be force-killed.

Full lists: [`development/KNOWN_ISSUES.md`](development/KNOWN_ISSUES.md),
[`product/risk_register.md`](product/risk_register.md) and
[`product/technical_debt_register.md`](product/technical_debt_register.md).
