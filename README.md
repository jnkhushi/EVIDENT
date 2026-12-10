# EVIDENT

**Evidence-Verified Intelligence for Efficient Tool Agents** — a local-first research and engineering framework for building and evaluating evidence-grounded, tool-using AI agents.

> Status: research harness + early platform. **This public repository is a snapshot** (one root commit, then documented follow-up commits) of the `hardening/v0.2.0` work (commit `a402161` of the original evidence repository), published without the earlier history. The original repository, with the full history, the `v0.1.0` tag and the third-party DiagChain archive used in Phase 11, is kept separately and is not public. There is no v0.2.0 release. **Not production-ready, not security-cleared. Final status: NOT READY** — see [`docs/portfolio/INDUSTRY_READINESS_REPORT.md`](docs/portfolio/INDUSTRY_READINESS_REPORT.md), [Security](#security), [`docs/development/KNOWN_ISSUES.md`](docs/development/KNOWN_ISSUES.md) and the public-release audit in [`docs/portfolio/PUBLIC_RELEASE_AUDIT.md`](docs/portfolio/PUBLIC_RELEASE_AUDIT.md). Those reports describe the original repository; references there to commits, branches and history apply to it.

## What EVIDENT is

EVIDENT runs an agent over a set of evidence records, produces a cited conclusion, and scores it deterministically. Around that core it provides:

- a reproducible experiment harness (four arms) with manifests and hashes;
- a bounded tool runtime with a policy-checked, read-only SQL tool that, in the default process-isolation mode, runs in a separate worker process the operating system can terminate and memory-limit. This is resource isolation, **not a security sandbox**: the worker runs as the same OS user, with the same filesystem and network access as the API process;
- a step-based agent runtime with cooperative cancellation and deadlines;
- an authenticated, versioned FastAPI service (`/v1`) with an async run model and a Python SDK;
- a local trace store and an interactive Streamlit reliability lab for running, inspecting and comparing runs.

Everything runs locally on CPU. The research record (Phases 10–13) is preserved with raw outputs, manifests, and hashes, including its negative results.

## Architecture (as built)

```
src/evident/
  domain.py                 # Pydantic contracts (records, scenarios, traces, usage)
  config/settings.py        # pydantic-settings (EVIDENT_ env prefix)
  api/                      # main.py (app, legacy routes, error mapping), v1.py (/v1 router),
                            # models.py, security.py (auth, rate limit), jobs.py (async runs)
  sdk/client.py             # EvidentClient (sync httpx client)
  runtime/                  # service.py (ExecutionService), engine.py (lifecycle), registry.py,
                            # executor.py (timeout/retry/capacity), types.py
  agents/                   # runner.py (4-arm agent), steps.py (step runtime), query_loop.py,
                            # prompts.py, parser.py
  inference/                # base.py, backends.py (fixture/llama/ollama), reliability.py, structured.py
  storage/                  # repository.py (DuckDB), sql_tool.py, query_policy.py (sqlglot guard)
  observability/traces.py   # TraceStore (local JSON, owner-scoped, retention)
  ingestion/  evidence/  verification/  reliability/  evaluation/
  dashboard.py              # Streamlit entry point (delegates to lab/app.py)
  lab/                      # reliability lab: app.py (pages), catalog.py (recorded results),
                            # client.py (/v1 client), policy.py, explain.py, __main__.py (launcher)
  utils/                    # doctor.py, common.py
```

Request path:

```
Client / SDK ─► FastAPI (/v1 + legacy) ─► auth, rate limit, body limit, request id
            └─► ExecutionService ─► RuntimeEngine (CREATED → RUNNING ⇄ WAITING_FOR_TOOL → terminal)
                  ├─► InvestigationAgent steps: retrieve → generate → verify → repair → finalize
                  │     ├─► ToolExecutor ─► ScenarioSQLTool (read-only SQL over DuckDB)
                  │     └─► ReliableInferenceBackend ─► fixture | llama.cpp | Ollama
                  └─► TraceStore (persisted trace, lifecycle events, metrics)
Reliability lab (Streamlit) ─► API over HTTP; recorded results read from disk, read-only
```

Data flow: `Scenario` → read-only SQL retrieval → evidence records → prompt → structured generation → `InvestigationOutput` → coverage + verification → bounded repair → `InvestigationTrace` → metrics → API response / trace store / `results.json`.

The original target architecture and migration plan are in [`docs/product/target_architecture.md`](docs/product/target_architecture.md).

## Capabilities

- **Agents**: four-arm `InvestigationAgent` (baseline, structured, coverage, coverage+verification), refactored into explicit steps with cancellation and deadline checks at every boundary (Stage 4.1), and a `QueryLoopAgent` that proposes read-only SQL.
- **Tool runtime**: `ToolRegistry` with validated input and output models; `ToolExecutor` with per-attempt timeout, bounded retry with backoff, bounded concurrency and queue, byte caps, and abandoned-handler accounting (Stage 2–2.2).
- **Tool safety**: `query_policy.py` enforces a single SELECT/WITH, an allowlisted `evidence` table, a function denylist, and row/scenario caps.
- **Inference**: `InferenceBackend` abstraction with fixture, CPU llama.cpp, and Ollama backends; JSON-schema-constrained generation with validation; a reliability wrapper with deadline propagation, bounded concurrency, and transient-only retries (Stage 4.2).
- **API**: versioned `/v1` routes plus legacy routes, async run model (`POST /v1/runs`, poll, cancel, fetch trace), opt-in API-key auth, owner-scoped runs and traces, rate limiting, body limits, consistent error mapping (502/503/504), request IDs, and security headers.
- **SDK**: `evident.sdk.EvidentClient` — typed exceptions, no hidden retries, keys never logged.
- **Observability**: local `TraceStore` with lifecycle events, metrics, owner scoping, and retention (Stage 3/3.1).
- **Reliability lab**: interactive Streamlit app with live runs, an execution explorer, a comparison studio for recorded experiments, a SQL policy and failure-recovery explorer, and a transparency page. See [Interactive reliability lab](#interactive-reliability-lab).
- **Evaluation**: reproducible runner with seeds, run order, dataset/harness/model hashes, scenario-clustered bootstrap, deterministic and oracle controls.
- **Storage**: DuckDB evidence repository with scenario indexes.

## Quick start

Python 3.12 or 3.13. The default `fixture` backend is deterministic and needs no model.

```bash
uv sync --extra dev --extra llama   # same install as CI; llama pulls in diskcache (open advisory, see Security)
uv run evident-doctor               # checks Python, dataset, optional model
uv run pytest -q                    # the real-GGUF smoke test skips without a local model
uv run evident-api                  # http://127.0.0.1:8000, OpenAPI docs at /docs
uv run evident-dashboard            # lab UI only, http://127.0.0.1:8501; needs EVIDENT_API_URL/EVIDENT_API_KEY
uv run python -m evident.lab        # or: API + lab UI together on loopback (recommended)
uv run evident-experiment --backend fixture
```

For a step-by-step tour with screenshots, see [`docs/demo.md`](docs/demo.md). Call the API from Python while `evident-api` is running:

```python
from evident.sdk import EvidentClient

with EvidentClient("http://127.0.0.1:8000") as client:
    result = client.investigate("sec-credential-task", arm="coverage_verification")
    print(result["execution"]["state"], result["metrics"]["coverage_rate"])
```

Real-model inference: `uv sync --extra dev --extra llama --extra models` (note that `uv sync` removes extras you leave out), then `uv run python scripts/download_model.py` (downloads and verifies the pinned Qwen2.5-0.5B-Instruct Q4_K_M GGUF into `models/`), and set `EVIDENT_BACKEND=llama`. Docker/Compose files are present but their runtime is not verified (no Docker on the development host).

## Interactive reliability lab

One command starts a loopback-only API and the lab UI together:

```bash
uv run python -m evident.lab                 # UI at http://127.0.0.1:8501, API at 127.0.0.1:8000
uv run python -m evident.lab --api-port 8010 --ui-port 8511 --tool-timeout 5 --open-browser
```

The launcher generates a fresh random API key in memory for each launch, gives the API only its SHA-256 digest and the UI process the key, and never prints or stores it. The API runs with the deterministic **fixture** backend, process-isolated SQL tools, a rate limit and docs disabled. Its database and traces go to a temporary directory that is removed on exit; a directory left by a force-killed launcher is removed at the next launch. Ctrl+C stops both processes.

| Page | What it does (every control calls the real API or reads a preserved artifact) |
|---|---|
| Home | Project summary; recorded results computed from the preserved files, with their paths; live API status, kept separate. |
| Playground | Queues real async runs (`POST /v1/runs`) for any strategy, or all four at once; live status polling; cancellation (`DELETE /v1/runs/{id}`); the query-loop agent (`/v1/investigate_query`); a live side-by-side for runs that share a scenario and seed. Free-text questions, model selection and research-only arms are disabled, with the reason shown. |
| Execution explorer | Why a run passed or failed: schema, coverage, verification, completion and answer checks; a timeline of tool and inference calls; claims, citations, repairs and verification issues; the stored trace. The key-derived owner field is never shown. |
| Comparison studio | One recorded experiment at a time, never pooled: per-arm correctness, completion and schema validity with sample sizes; domain, scenario and arm filters; recorded paired differences with 95% CIs; an exploratory scenario-clustered bootstrap for the filtered view (it reproduces the recorded Phase 12 interval and the Phase 13 report interval). Phase 13 is shown as **NO-GO**; fixture runs are labelled harness checks. |
| Reliability and policy | A SQL policy explorer with labelled examples and a local preview from the same validator the API enforces; real failure demos: timeout with worker kill and recovery (HTTP 504, then 200), authentication (401 without the key), and queue cancellation. States plainly that process isolation is resource isolation, not a sandbox. |
| Transparency | Architecture, methodology, limitations, reproducibility commands, the security posture and the open `diskcache` advisory. |

Set `EVIDENT_LAB_MODE=restricted` for any shared setting: only the curated example queries can then be sent to the API. For a hosted demonstration, `streamlit_app.py` runs the lab in **public mode**: an access-code gate (or, with `EVIDENT_LAB_ACCESS=open`, an open demo that skips only the gate), curated SQL only, per-visitor usage budgets and an embedded loopback-only API. It has been tested locally on Windows and Linux only; it has not been deployed. See [`docs/portfolio/PUBLIC_DEPLOYMENT.md`](docs/portfolio/PUBLIC_DEPLOYMENT.md), [`docs/portfolio/FINAL_PRODUCT_HANDOFF.md`](docs/portfolio/FINAL_PRODUCT_HANDOFF.md) and the [demo guide](docs/portfolio/RECRUITER_DEMO_GUIDE.md).

## API and SDK

The full contract — routes, request and response shapes, status codes, run lifecycle, SDK methods and exceptions, and configuration — is in [`docs/api_reference.md`](docs/api_reference.md).

| Method | `/v1` path | Purpose |
|---|---|---|
| GET | `/v1/health`, `/v1/arms`, `/v1/scenarios` | Service status, experiment arms, scenarios |
| POST | `/v1/investigate`, `/v1/investigate_query` | Synchronous investigation (four-arm agent, or model-proposed SQL loop) |
| POST | `/v1/query` | Policy-checked read-only SQL over one scenario |
| POST | `/v1/runs` | Start an async investigation (202) |
| GET / DELETE | `/v1/runs/{id}` | Poll or cancel a run |
| GET | `/v1/runs/{id}/trace` | Persisted trace for a run |

Legacy unversioned routes remain for compatibility; `GET /health` and `GET /arms` stay public for probes.

## API security (Stage 1 / 1.1)

The API is hardened but **not security-cleared**. Controls are opt-in and backward compatible:

- **Secure startup (C1).** The app refuses to start when `EVIDENT_API_HOST` is non-loopback and no `EVIDENT_API_KEYS` are configured. Loopback development with no keys keeps the historical behavior.
- **Authentication (disabled by default).** Set `EVIDENT_API_KEYS` (JSON list or comma-separated; min length `EVIDENT_API_KEY_MIN_LENGTH`, default 8) to require a key on protected endpoints. Send it as `X-API-Key: <key>` or `Authorization: Bearer <key>`. Keys are compared in constant time; secrets are read from configuration/environment only and never logged.
- **Production profile (`EVIDENT_ENV=production`, `hardening/v0.2.0`).** Refuses to start without authentication, TLS (served, or a declared proxy plus `EVIDENT_TRUSTED_PROXIES`), rate limits and process isolation. Stage 3C added more refusals:
  - plaintext `EVIDENT_API_KEYS` (only digests via `EVIDENT_API_KEY_SHA256` or `EVIDENT_API_KEYS_FILE`);
  - `EVIDENT_BACKEND=fixture` (canned test responses) and `llama` (diskcache advisory);
  - on Linux and macOS, a key-digest file or TLS private key that is writable by group or others, owned by someone other than the service user or root, or (for the TLS key) readable by others. Windows ACLs are not checked.

  Served TLS enforces TLS 1.2 or newer. `EVIDENT_API_WORKERS > 1` is refused in every profile.
- **Job ownership (C2).** Every run is bound to a non-reversible SHA-256 principal derived from the credential (never the raw key). `GET /runs/{id}` enforces ownership and returns `404` for inaccessible jobs. With auth disabled (local dev) the principal is `local`.
- **Bounded async jobs (C3).** `EVIDENT_JOB_MAX_CONCURRENT`, `EVIDENT_JOB_QUEUE_LIMIT`, `EVIDENT_JOB_TIMEOUT_SECONDS`, `EVIDENT_JOB_RESULT_MAX_BYTES`, `EVIDENT_JOB_TTL_SECONDS`. Excess work → `503`; timeouts/cancellation/expiry are handled; shutdown drains tasks.
- **Rate limiting (H1, disabled by default).** `EVIDENT_RATE_LIMIT_PER_MINUTE` (0 = off) applies a bounded per-identity sliding window → `429` + `Retry-After`. In-memory and **single-process**: `EVIDENT_API_WORKERS>1` with rate limiting is rejected at startup. Identity is the API key when authentication is enabled and the key is valid, otherwise the client address. `X-Forwarded-For` is honoured **only** when the direct peer is listed in `EVIDENT_TRUSTED_PROXIES` (exact addresses or CIDRs; `*` and `0.0.0.0/0` are refused); the chain is read right to left, skipping trusted hops, and any malformed chain falls back to the peer. `Forwarded` and `X-Real-IP` are never used. *Correction (Phase 2):* this section previously said forwarded headers were "always ignored". That held for the app object, but `evident-api` (`main()`) ran uvicorn with its default proxy handling, which rewrote the client address from `X-Forwarded-For` for loopback peers, so a client behind a local proxy could rotate that header to evade the failed-login lockout. `main()` now disables uvicorn's proxy handling; the trusted-proxy rule above is the only path (`tests/security/test_trusted_proxies.py`). The identity table is bounded by `EVIDENT_RATE_LIMIT_MAX_IDENTITIES` (default 10000); when full, expired then oldest identities are evicted, so a flood of distinct identities can evict another identity's window (documented limitation).
- **Request limits (H2).** `EVIDENT_MAX_REQUEST_BYTES` (default 65536) rejects oversized bodies with `413`, including chunked requests with no `Content-Length` (bounded buffering).
- **Safe errors (H3).** Validation → generic `422`; generation → generic `502`; capacity → `503`; deadline → `504`; unexpected → generic `500`. Responses carry `X-Request-ID`; details stay server-side.
- **Security headers.** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` (always set).
- **Minimal health.** `GET /health` returns `{"status":"ok"}` only.

**Deployment assumptions:** terminate TLS at a reverse proxy and list that proxy in `EVIDENT_TRUSTED_PROXIES` (required in production with `EVIDENT_TLS_TERMINATED_BY_PROXY=true`), and make the proxy overwrite or append to `X-Forwarded-For` rather than pass a client-supplied value through unchanged; run a single worker when rate limiting is enabled; configure `EVIDENT_API_KEYS` for any non-loopback exposure.

## Runtime tool execution (Stage 2A)

`POST /runs` and the synchronous endpoints share one `ExecutionService` (`src/evident/runtime/`): a `ToolRegistry` (validated names, pydantic input **and** output models), a `ToolExecutor` (bounded concurrency/queue, per-attempt timeout, byte caps, bounded retry with backoff for explicit retryable failures), and a `RuntimeEngine` with an explicit lifecycle (`CREATED → RUNNING ⇄ WAITING_FOR_TOOL → COMPLETED|FAILED|CANCELLED|TIMED_OUT`). Overload fails fast (`503`) instead of queueing without limit. The existing `ScenarioSQLTool` is the first registered tool.

**Timeout guarantee (bounded, not a hard kill):** a timed-out call gets a best-effort cooperative interrupt (DuckDB `interrupt()`), then a short grace period. If the handler is still running it is marked **abandoned** and never retried. Abandoned handlers are counted exactly once and their slot is released only when the handler actually exits, so capacity recovers. Admission uses `max_concurrent - abandoned` real workers plus the queue limit; a saturated pool rejects new work (`503`) instead of queueing behind dead workers. In-process Python handlers cannot be hard-killed; this limitation is explicit.

**Cancellation:** `DELETE /runs/{id}` (owner-scoped) sets a cooperative cancel event observed at agent step boundaries, before/after tool calls, between query-loop iterations, and before final generation; a run is reported `cancelled` only after the execution unwinds. **Timeout hierarchy:** `job_timeout_seconds >= execution_deadline_seconds >= tool_timeout_seconds`, validated at startup. **SQL interruption:** `ScenarioSQLTool` serializes queries so an interrupt affects only the in-flight query, never unrelated executions (throughput is capped at one SQL query at a time).

Configurable via `EVIDENT_TOOL_TIMEOUT_SECONDS`, `EVIDENT_TOOL_MAX_CONCURRENT`, `EVIDENT_TOOL_QUEUE_LIMIT`, `EVIDENT_TOOL_MAX_ATTEMPTS`, `EVIDENT_EXECUTION_DEADLINE_SECONDS`, `EVIDENT_TOOL_SHUTDOWN_TIMEOUT_SECONDS` (see `docs/product/stage2_2_completion_report.md`). No sandbox or distributed rate limiting yet.

**Process isolation (Phase 2, v0.2.0 branch).** With `EVIDENT_TOOL_ISOLATION=process` (the default, and required in production) the SQL tool runs in a separate worker process. The worker gets the validated SQL and the scenario's records, re-checks the query policy, and runs DuckDB in memory with external access, extension loading and configuration changes disabled. On timeout or cancellation the worker is **terminated by the operating system** (Windows: a Job Object kill; Linux/macOS: SIGTERM, then SIGKILL of the process group after `EVIDENT_TOOL_KILL_GRACE_SECONDS`) and replaced; the result reports `terminated: true` instead of `abandoned`. Workers have a memory cap (Windows Job Object; POSIX `RLIMIT_AS`), cannot create child processes on Windows, and start with a minimal environment that carries no `EVIDENT_*` secrets. This is **resource isolation, not a security sandbox**: the worker runs as the same user with the same filesystem access. Only the Windows path is verified locally; the POSIX path has tests that run in CI, not yet executed. `EVIDENT_TOOL_ISOLATION=thread` keeps the cooperative behaviour above for development. Model inference is **not** process-isolated: the llama.cpp backend still runs in-process with cooperative timeouts, and the Ollama backend bounds each HTTP call by the remaining execution deadline and closes the connection on cancel (tested against a fake local server; whether a real Ollama server stops generating when the client disconnects is unverified).

**Correction (POSIX path, after the first Linux run).** The text above was written before the POSIX path had been run. It was then run on Linux (WSL 2, Ubuntu); macOS remains untested. Two defects were found and fixed: (1) workers started from short-lived threads were killed by `PR_SET_PDEATHSIG`, which fires when the *thread* that started the process exits, so workers are now started from one long-lived thread; (2) the memory cap used `RLIMIT_AS`, and a warmed-up worker reserves about 1.26 GB of virtual address space (about 165 MB resident), so with the 1 GiB default the worker failed before it was ready. The POSIX memory cap is now **`RLIMIT_DATA`** at the same configured value. The same run found that SQL results formatted timestamps differently by isolation mode and host time zone; both modes now return UTC text with a `+00:00` offset. **Known limitation:** `test_shutdown_does_not_close_backend_with_active_inference` fails intermittently in process mode on Linux and Windows, including at the earlier commit. Its 2-second wait for the run to reach the model also has to cover the start-up of the first worker, measured at 0.9–4.7 s on these machines. No product defect was found. **Update (2026-12-07):** the cause was confirmed on Windows (first-worker start-up measured at 1.3–3.3 s against the test's 2 s wait; `test_versioned_run_lifecycle` failed the same way). Both tests, and one SDK contract test with the same pattern, now wait up to the worker start-up limit (30 s, `tool_worker_startup_timeout_seconds`) instead of a fixed 2 s; their assertions are unchanged. They then passed in five repeated runs on Windows and three on Linux, and in full runs on both.

## Testing and CI

- Latest results (2026-12-07, working tree on top of `08594c0`, 622 tests): Linux (WSL 2): **619 passed, 3 skipped**; Windows 11: **616 passed, 6 skipped** (the 2 protected-artifact tests ran separately from the 620-test run). Skips are platform- or model-dependent (POSIX file modes, Linux-only `PR_SET_PDEATHSIG`, no local GGUF model, `diskcache` not installed). A fresh Windows clone with a frozen install (no `llama` extra) then passed in full (**616 passed, 8 skipped**) after a line-ending fix; before it, Git for Windows' default `core.autocrlf=true` broke the dataset's hash verification in new clones. CI run #10 for `08594c0` succeeded on Python 3.12 and 3.13; its `pip-audit` step exited 1 (the diskcache advisory) and is non-blocking. Details: [`docs/portfolio/INDUSTRY_READINESS_REPORT.md`](docs/portfolio/INDUSTRY_READINESS_REPORT.md).
- Earlier: at `08594c0`, 618 tests were collected; Linux (WSL 2, Ubuntu 26.04): **615 passed, 3 skipped**; Windows 11: **609 passed, 1 failed, 8 skipped**. The failure is the known timing-sensitive `test_shutdown_does_not_close_backend_with_active_inference` (below), which also fails on the earlier commit; 2 of the skips were openssl-dependent tests that pass when openssl is on `PATH`. These are single local runs, not CI.
- Earlier, with the reliability lab (2026-12-05), 558 tests were collected, 65 of them new lab tests. One local Windows 11 run: **552 passed, 6 skipped** (the same platform skips as below).
- 493 tests are collected at `993c3fa` (unit, integration, security). Latest results, single local runs on the tree committed as `f906e2a` (the later commit `993c3fa` changed only documentation): **Windows 11, 487 passed and 6 skipped**; **Linux under WSL 2 (Ubuntu 26.04), 491 passed and 2 skipped** in each isolation mode. No platform runs all 493: some tests are platform-specific, and the real-GGUF smoke test runs only when a local model is installed (it was skipped on Linux). The CI results below are for earlier commits; run #10 is recorded above.
- GitHub Actions (`.github/workflows/ci.yml`) runs on every push and pull request, on Python 3.12 and 3.13: `uv lock --check`, `ruff format --check`, `ruff check`, a named protected-artifact step, `pytest`, and two blocking `pip-audit` steps. Since 2026-12-08 (first green GitHub run on 2026-12-09) its actions are pinned to verified commit SHAs on Node 24, the job token is read-only and not persisted, and uv is pinned and checksum-verified. The runtime, `dev` and `models` dependencies must audit clean. The all-extras audit fails on any finding except the known diskcache advisory, which `.github/scripts/audit_gate.py` reports as a warning on every run and stops accepting once a fixed release exists. See [`docs/proposals/ci_hardening.md`](docs/proposals/ci_hardening.md).
- Latest CI result (run #8, commit `47cdaa4`): workflow status **success**. On both Python 3.12 and 3.13: frozen dependency install, lockfile check, ruff format and ruff lint passed; pytest reported 346 passed, 1 skipped (the real-GGUF smoke test, skipped as expected because CI has no local model), with 1 known Starlette/httpx deprecation warning. `pip-audit` still reports the diskcache 5.6.3 advisory (PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v) and exits 1; the step is non-blocking, so the audit did **not** pass and the advisory remains unresolved. GitHub Actions also warns that `actions/checkout@v4` and `astral-sh/setup-uv@v5` target the deprecated Node.js 20 (a maintenance item, not a test failure).
- Locally, at `47cdaa4` with a GGUF model installed, all 347 tests pass (the smoke test runs instead of being skipped).
- Earlier CI result (run #7, commit `35a21f8`, 329 tests at the time): 328 passed, 1 skipped (the real-GGUF smoke test; no model in CI) on both Python 3.12 and 3.13. `pip-audit` reported the diskcache advisory, as expected.

## Experimental findings (summary)

All experiments are synthetic and local; they are **not** official-benchmark reproductions. Full reports and raw data are under `experiments/revisions/`.

- **Phase 11** (`experiments/revisions/phase11/analysis/phase11_final_report.md`): structured arms scored ~0 answer correctness on a 1.5B model; coverage raised evidence accounting but not correctness. Hypothesis not supported.
- **Phase 12** (`experiments/revisions/phase12/analysis/phase12_final_report.md`): typed fact extraction + deterministic validation + constrained generation were dominated by structured/baseline arms (typed correctness 0.000–0.031 vs structured 0.219) and cost ~3× tokens. Hypothesis not supported. A JSON-extraction measurement defect was corrected with regression tests (`control_char_correction_addendum.md`).
- **Phase 13** (`experiments/revisions/phase13/analysis/phase13_final_report.md`): **NO-GO.** Evaluator v2 passed an 82-case validation battery, but the adaptive-verification pilot failed the pre-registered joint performance floor (task completion 0.375 < 0.60 in every arm). Documented negative result; no larger experiment launched.

EVIDENT is therefore presented as a reproducible negative-result framework with a validated evaluator, not as a positive reliability result.

## Security

**NOT SECURITY-CLEARED.** The installed transitive dependency `diskcache 5.6.3` (required by `llama-cpp-python 0.3.38`) is affected by **PYSEC-2026-2447 / CVE-2025-69872** with **no fixed release** on PyPI (latest is 5.6.3), and `pip-audit` reports it in CI on every run.

EVIDENT never creates a diskcache store or attaches a llama.cpp prompt cache. `LlamaCppBackend` clears any prompt cache after loading the model and refuses to run (fail-closed) if one remains; `tests/security/test_no_disk_cache.py` enforces this in source, in the backend, and at runtime through the API. The guard has been confirmed against a real `llama_cpp.Llama` object. This keeps the advisory unreachable today; it does not resolve it. `tests/security/test_dependency_exposure.py` fails if diskcache enters the runtime, `dev` or `models` dependency sets (a default `uv sync` installs none of the extras; Streamlit Community Cloud installs from `uv.lock` with uv, but its documentation does not say which extras it installs, so this is unverified on the platform).

The API is intended for loopback use: authentication is opt-in and off by default, there is no TLS or RBAC, and timeouts are cooperative. (On the `hardening/v0.2.0` branch: TLS and a production profile were added in Phase 1, and SQL tool calls are killable in Phase 2; there is still no RBAC, and inference timeouts remain cooperative.) See [`docs/product/risk_register.md`](docs/product/risk_register.md) and [`experiments/revisions/phase12/analysis/dependency_security.md`](experiments/revisions/phase12/analysis/dependency_security.md).

## Third-party material

EVIDENT's MIT `LICENSE` covers EVIDENT-authored code, documentation and the synthetic dataset. Phase 11 used a pinned copy of the third-party DiagChain repository (commit `60e04064`; SHA-256 recorded in `experiments/revisions/phase11/analysis/benchmark_reproducibility.json`) as reference material. **That archive is not distributed in this repository**; [`docs/research/diagchain_reference.md`](docs/research/diagchain_reference.md) explains how to obtain and verify it. The archive carries its own MIT licence for DiagChain's code. According to DiagChain's own notice, its derived data keeps upstream terms: CC BY 4.0, CDLA-Permissive-2.0, MIT and the MITRE ATT&CK terms of use. The archive's own attribution is incomplete. Five small Phase 11 outputs derived from DiagChain's software *are* in this repository; [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) §2 lists exactly what they contain, gives the MIT, MITRE ATT&CK and precautionary CC BY 4.0 notices, and states two open questions for legal review. Nothing here has been legally reviewed, and no legal clearance is claimed.

## Known limitations

- Synthetic scenarios only; no official-benchmark, real-corpus, or GPU results.
- Verification is lexical/rule-based, not semantic.
- Single process: job state, rate limiting, and trace coordination are in-memory or local.
- Timeouts for llama.cpp inference are cooperative; a blocking in-process model call cannot be force-killed. (SQL tool calls run in a killable worker process by default since Phase 2.)
- Docker/Compose runtime and a real-model query-loop run are not verified.

Full list: [`docs/development/KNOWN_ISSUES.md`](docs/development/KNOWN_ISSUES.md) and [`docs/product/technical_debt_register.md`](docs/product/technical_debt_register.md).

## Documentation

- Readiness and security: [`docs/portfolio/INDUSTRY_READINESS_REPORT.md`](docs/portfolio/INDUSTRY_READINESS_REPORT.md), [`docs/portfolio/PUBLIC_RELEASE_AUDIT.md`](docs/portfolio/PUBLIC_RELEASE_AUDIT.md), [`SECURITY.md`](SECURITY.md), [`docs/production/threat_model.md`](docs/production/threat_model.md).
- Contributing, test conventions and troubleshooting: [`CONTRIBUTING.md`](CONTRIBUTING.md).
- Release notes: [`docs/release_notes_v0.1.0.md`](docs/release_notes_v0.1.0.md). Risk acceptance (local demonstration only; not production-approved): [`docs/product/risk_acceptance_v0.1.0.md`](docs/product/risk_acceptance_v0.1.0.md).
- Demo walkthrough with screenshots (fixture backend): [`docs/demo.md`](docs/demo.md).
- API and SDK: [`docs/api_reference.md`](docs/api_reference.md).
- Product engineering: [`docs/product/`](docs/product/) — stage completion and audit reports (Stages 0–4.4.1), risk register, technical-debt register, roadmap, MVP definition, target architecture. The readiness and architecture assessments are dated 2026-11-29 snapshots with status notes.
- Research: [`docs/research/`](docs/research/) — gap, protocol, literature review.
- Development status: [`docs/development/PROGRESS.md`](docs/development/PROGRESS.md), [`docs/development/KNOWN_ISSUES.md`](docs/development/KNOWN_ISSUES.md).

## License

MIT. See `LICENSE`.
