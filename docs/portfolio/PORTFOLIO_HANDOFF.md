# EVIDENT — portfolio handoff

Date: 2026-12-05 · State described: branch `hardening/v0.2.0` at `f906e2a` (updated from
`75bce6c`); `main` and tag `v0.1.0` at `2724568`.
Source of truth: [`docs/production/final_hardening_assessment.md`](../production/final_hardening_assessment.md),
plus the phase reports and experiment reports it cites. Where evidence is missing, this document
says so.

**Status: implementation frozen · Production readiness NOT APPROVED · Public release NOT CLEARED ·
Not security-certified · Not independently audited · pip-audit NOT PASSED**

---

## 1. Project overview

**What EVIDENT is.** EVIDENT (Evidence-Verified Intelligence for Efficient Tool Agents) is a
local-first research and engineering framework for evidence-grounded, tool-using AI agents. An
agent investigates a scenario and produces a conclusion that cites evidence records. The
conclusion is then scored deterministically for correctness, citation coverage and
verifiability.

**The problem it investigates.** Small local language models used as tool agents often:
- give answers that look well cited but are wrong;
- cite evidence that does not support the claim;
- hang or fail inside tool calls.

EVIDENT asks whether structure, evidence coverage and deterministic verification make such agents
more reliable, and measures the answer rather than assuming it.

**Why this matters.**
- An agent's answer is only as trustworthy as the evidence behind each claim, and the tool calls
  that fetched it.
- In security-investigation settings, a confident unsupported claim is worse than a refusal.
- A tool call that cannot be stopped can take down the service.

The project treats both properties as things to measure:
- evidence verification, through a validated evaluator;
- tool-agent reliability, through bounded, killable tool execution.

**Honest headline.** The research hypotheses were **not supported**: Phases 11 and 12 were
negative, and Phase 13 was NO-GO. EVIDENT is presented as a reproducible negative-result
framework with a validated evaluator, plus a hardened local platform, not as a positive
reliability result.

## 2. Technical architecture

### 2.1 Components (as built, `src/evident/`)

| Component | Responsibility |
|---|---|
| `api/` (`main.py`, `v1.py`, `security.py`, `jobs.py`, `keys.py`) | FastAPI service: versioned `/v1` and legacy routes, async runs, authentication, rate limits, trusted-proxy client resolution, production-profile checks, TLS options, key helper |
| `runtime/` (`service.py`, `engine.py`, `executor.py`, `registry.py`, `process_pool.py`, `worker.py`, `oslimits.py`) | Execution service with an explicit run lifecycle; tool registry and executor (timeouts, retry, bounded concurrency); SQL worker-process pool with OS termination |
| `agents/` | Four-arm investigation agent (step runtime: retrieve → generate → verify → repair → finalize) and a query-loop agent that proposes read-only SQL |
| `inference/` | Backend abstraction (`fixture`, CPU `llama.cpp`, `ollama`); schema-constrained generation; reliability wrapper with deadline propagation and cancellation |
| `storage/` | DuckDB evidence repository; SQL tool; `query_policy.py` (sqlglot-based read-only policy: one SELECT/WITH, allowlisted table, function denylist, row caps) |
| `verification/`, `evidence/`, `evaluation/` | Coverage and verification, evidence handling, reproducible experiment runner with seeds and hashes |
| `observability/traces.py` | Local, owner-scoped execution traces with retention |
| `sdk/client.py`, `dashboard.py` | Python SDK (`EvidentClient`); Streamlit dashboard |

### 2.2 Agent execution and evidence verification

```
Client / SDK ─► FastAPI (/v1) ─► auth · rate limit · body limit · request id
            └─► ExecutionService ─► RuntimeEngine (CREATED → RUNNING ⇄ WAITING_FOR_TOOL → terminal)
                  ├─► agent steps: retrieve → generate → verify → repair → finalize
                  │     ├─► SQL tool (policy-checked, read-only) ─► worker process ─► DuckDB (in memory)
                  │     └─► ReliableInferenceBackend ─► fixture | llama.cpp | Ollama
                  └─► TraceStore (trace, lifecycle events, metrics)
```

1. A scenario's evidence is retrieved with read-only SQL.
2. The model generates a structured, cited answer.
3. Coverage and verification checks run; they are rule-based and lexical, not semantic.
4. A bounded repair step can follow.
5. The trace and metrics are stored and returned.

### 2.3 Security and reliability architecture (hardening branch)

- **Production profile** (`EVIDENT_ENV=production`) refuses to start unless all of these hold:
  - authentication by key digests only;
  - TLS: served with a 1.2 minimum, or a declared TLS-terminating proxy with trusted proxies;
  - rate limits and a failed-auth limit;
  - process isolation;
  - a backend other than `fixture` or `llama`.
- **Keys:** SHA-256 digests in configuration or a reloadable file (rotation and revocation without
  restart, failing closed); failed-auth throttling per client.
- **Client resolution:** `X-Forwarded-For` is honoured only from configured trusted proxies.
- **Tool isolation:** SQL runs in worker processes that the OS terminates on timeout or cancel:
  - Windows: Job Object kill;
  - POSIX: SIGTERM, then SIGKILL of the process group;
  - memory caps (Windows Job Object; Linux `RLIMIT_DATA`, default 1 GiB) and a minimal
    environment;
  - on Linux, workers are launched from one long-lived thread, so the parent-death signal kills
    them when the API process dies, not when a short-lived starting thread exits.

  **This is resource isolation, not a security sandbox.**
- **Recovery:** warmed spare workers, replaced in the background after a kill, within a fixed
  pool size.
- **Deadlines:** a job timeout, an execution deadline and per-tool timeouts are validated as a
  hierarchy. Ollama calls are bounded by the remaining deadline.

### 2.4 Technologies present in the repository

- **Language and tooling:** Python 3.12/3.13, `uv` with a lockfile (88 packages), `ruff`,
  `pytest`, `hypothesis`, `pip-audit`.
- **Service and data:** FastAPI, Uvicorn, Pydantic and pydantic-settings, DuckDB, sqlglot, httpx,
  psutil, Streamlit, pandas, plotly, pyarrow, jsonschema.
- **Models:** `llama-cpp-python` (optional, CPU) with Qwen2.5 GGUF models (0.5B for the smoke test,
  1.5B in the experiments); Ollama over HTTP.
- **Operating system:** Windows Job Objects (via ctypes) and POSIX `setrlimit` and process groups.
  Tested on Windows 11 and on Linux under WSL 2 (Ubuntu 26.04); macOS untested.
- **Delivery:** GitHub Actions CI (Python 3.12 and 3.13); a Dockerfile and Compose file that are
  **present but not verified**.

## 3. Engineering achievements

### 3.1 Five hardening commits (all on `hardening/v0.2.0`, never pushed)

| Commit | Milestone | Key result |
|---|---|---|
| `3d5d00f` | Phase 1: production profile, digest keys with rotation, auth throttling, TLS | Live HTTPS check on loopback: 200 with key, 401 without, HSTS present, plain HTTP refused, key absent from logs. Wrong-key probe went from 30 × 401 (never throttled) to 10 × 401 then 429. 378 tests passed. |
| `3c6b7d2` | Phase 2: trusted proxies, process-isolated SQL tool with OS termination, deadline-bound Ollama | Measured and closed an `X-Forwarded-For` spoofing bypass of the login throttle on the real server. Long query killed at 1.507–1.582 s, with no worker left. 442 tests passed in each isolation mode at the time. |
| `6056d61` | Worker-recovery reliability fix | Post-kill recovery failure went from 24/35 to 0/35 isolated runs (§3.2) |
| `75bce6c` | Stage 3C: production configuration integrity | Fixture backend and plaintext keys refused in production. POSIX secret-file checks. TLS 1.2 minimum verified by real handshakes. Fails closed on an incapable Uvicorn. Multi-worker setting refused. |
| `f906e2a` | Linux worker fixes; canonical timestamps | The first Linux run (WSL 2) found two worker defects at `75bce6c` (26 failures in process mode, 12 in thread mode). Fixed: a long-lived launch thread for the parent-death signal, and `RLIMIT_DATA` instead of `RLIMIT_AS`. SQL timestamps are canonical UTC (`+00:00`) in both modes. Linux 491 passed / 2 skipped in each mode; Windows 487 passed / 6 skipped. |

### 3.2 Worker recovery: diagnosis and measured improvement

- **Symptom:** after a long query's worker was killed, the next query timed out (504).
- **Root cause, established with instrumentation:**
  - The SQL call's whole 1.5 s budget had to cover a replacement worker's cold start (~0.9 s)
    plus its first query (~0.47 s, the first evidence insert in a fresh DuckDB).
  - The healthy new worker was killed too, and under CPU load this repeated on every request.
- **Fix:** warm DuckDB before the worker reports ready; keep a warmed spare; give a bounded
  start-up allowance separate from the operation timeout.
- **Comparison method:** a verified extraction of the base commit (383 files checked against git)
  against the same tree plus only the fix files.

| Isolated runs (20 quiet + 15 under 6 CPU-burner processes) | Base `3c6b7d2` | With fix |
|---|---|---|
| `test_long_query_worker_is_killed_and_pool_recovers` | 24/35 failed | **0/35** (and 0/35 again on final code) |
| `test_versioned_run_lifecycle` | 7/35 failed | 1/35 failed |
| `test_shutdown_does_not_close_backend_with_active_inference` | 23/35 failed | 13/35 failed (still open; see §3.3 and §6) |

**Recovery experiment:** 50 of 50 post-kill queries succeeded, quiet and loaded, against 0 of 50
loaded before the fix.

**Follow-up correction:** about 88 "start failures" per suite were traced to shutdown aborting
spare starts. They are now counted as cancellations, protected by a regression test that fails on
the earlier code.

### 3.3 Process isolation and its limits

**Verified on Windows:**
- OS termination by Job Object;
- memory cap; one active process per job;
- no `EVIDENT_*` variables in the worker environment;
- pool-size bound;
- no leaked workers.

**Verified on Linux (WSL 2, Ubuntu 26.04; local runs, not CI), at `f906e2a`:**
- termination of hung workers, including SIGKILL of the process group (a worker's child process
  is killed too);
- the `RLIMIT_DATA` memory cap stops a memory-heavy query, and a real worker starts and answers
  under the 1 GiB default;
- a worker started from a thread that has exited survives, and a worker dies when its parent
  process is killed;
- no leaked workers.

The first Linux run, at `75bce6c`, found these paths failing: workers started from short-lived
threads were killed by the parent-death signal, and `RLIMIT_AS` at 1 GiB stopped workers before
they were ready (a warmed worker reserves about 1.26 GB of address space). `f906e2a` fixed both.
Windows Job Object memory enforcement is unchanged.

**Limits:**
- Not a sandbox: same OS user, same filesystem and network rights.
- Linux was tested only locally under WSL 2: never in CI or on a production host. macOS is
  untested.
- `RLIMIT_DATA` does not count shared or file-backed memory.
- llama.cpp inference stays in-process and cannot be interrupted, which is why production refuses
  it.

### 3.4 Production configuration integrity (Stage 3C)

Verified on Windows:
- the refusals (fixture backend, plaintext keys, `EVIDENT_API_WORKERS > 1`);
- a TLS 1.2 minimum, checked by real loopback handshakes against a control server that did
  negotiate TLS 1.1;
- startup refusal when Uvicorn lacks the TLS hook, simulated with a stub.

The POSIX secret-file permission tests (5) are skipped on Windows. They **passed on Linux**
(WSL 2), both at `75bce6c` and at `f906e2a`. Windows ACLs are not checked.

### 3.5 Test results (final assessment)

| Point | Result |
|---|---|
| `v0.1.0` baseline | 347 tests; CI run #8: 346 passed, 1 skipped (Python 3.12 and 3.13) |
| `75bce6c`, process isolation | **483 passed, 5 skipped, 0 failed** (single local Windows run) |
| `75bce6c`, thread isolation | **483 passed, 5 skipped, 0 failed** (single local Windows run) |
| `75bce6c`, Linux (WSL 2) | process 26 failed / 460 passed / 2 skipped; thread 12 failed / 474 passed / 2 skipped (the defects fixed in `f906e2a`) |
| HEAD `f906e2a`, Linux (WSL 2), process isolation | **491 passed, 2 skipped, 0 failed** (single local run) |
| HEAD `f906e2a`, Linux (WSL 2), thread isolation | **491 passed, 2 skipped, 0 failed** (single local run) |
| HEAD `f906e2a`, Windows | **487 passed, 6 skipped, 0 failed** (single local run) |
| Skips at `f906e2a` | Linux: the GGUF smoke test (no local model) and one Windows-only test. Windows: the 5 POSIX secret-file tests and the Linux-only parent-death test |
| Static checks at `f906e2a` | `ruff check` clean; `ruff format --check src tests` clean; `git diff --check` clean |

The `f906e2a` results come from the tree that was committed; only README wording changed after
these runs. **The hardening branch has never run in CI.**

## 4. Quantitative evidence

All numbers are local, on synthetic data, on one Windows 11 laptop running CPU-only (Linux numbers
from WSL 2 on the same laptop). **None is a
capacity, latency SLA or production claim.** The laptop's hardware specification (CPU model and
RAM) is **not recorded** in the assessment; only "CPU-only" and the thread settings are.

### 4.1 Research results (experimental, synthetic scenarios, not official benchmarks)

| Phase | Setup | Result |
|---|---|---|
| 11 | Qwen2.5-1.5B-Instruct Q4_K_M, CPU llama.cpp (2 threads, 2048 context); 10 scenarios × 2 repeats × 4 arms = 80 units | Structured answer correctness 0.000 against baseline 0.300. Coverage raised evidence accounting but not correctness. **Hypothesis not supported.** |
| 12 | Same 1.5B model | Typed extraction and validation had correctness 0.000–0.031 against 0.219 for the structured arm, at ~3× tokens. **Not supported.** A measurement defect was found and corrected with regression tests. |
| 13 | 16 scenarios × 4 policies × 1 repeat = 64 units; evaluator v2 passed an 82-case validation battery | Best task completion 0.375, below the pre-registered 0.60 floor in every arm. The best arm's correctness gain had a bootstrap CI that included 0 (n = 16). Latency 26–36 s per unit (CPU-only 1.5B). **NO-GO.** |

### 4.2 Platform measurements (experimental; Windows, except the Linux worker start-up figures)

- **SQL tool overhead** (Phase 2): N = 200 sequential in-process calls, 2 runs per mode.
  - Process isolation added roughly 7–12 ms at p50: thread 51.3 / 42.6 ms against process
    58.3 / 55.0 ms.
  - The p95 difference was within run-to-run noise.
- **Long-query kill:** thread mode (cooperative interrupt) 2.005–2.039 s; process mode (OS kill)
  1.507–1.582 s, with a 1.5 s timeout.
- **Worker recovery:** §3.2.
- **First query after a worker start:** ~0.47 s → ~0.03 s after the warm-up. This was measured
  during development and not re-measured on the final commit.
- **Worker processes per test suite:** about 171 with the warm spare against about 60 before.
  This is a real cost of the fix.
- **Worker start-up** (launch to ready, 20 starts each): Linux 0.86–4.69 s (median 1.58 s);
  Windows 1.45–4.42 s (median 2.69 s).

## 5. Portfolio presentation

### 5.1 CV description (concise)

> **EVIDENT — local-first evidence-grounded AI agent platform (Python, FastAPI, DuckDB,
> llama.cpp).** Built an investigation agent and API with a deterministic evaluation harness. Ran
> pre-registered experiments whose hypotheses were not supported, reported as negative results.
> Hardened the service in five commits:
> - digest-only API keys with zero-downtime rotation;
> - trusted-proxy handling, closing a measured `X-Forwarded-For` throttle bypass;
> - OS-terminated, memory-capped SQL worker processes;
> - a fail-closed production profile with a TLS 1.2 minimum.
>
> Diagnosed a worker-recovery failure, cutting it from 24/35 to 0/35 runs. Found and fixed two
> Linux-only worker defects on the first Linux run. 491 tests pass on Linux (WSL 2) and 487 on
> Windows in local runs. Not production-deployed; not run in CI.

### 5.2 GitHub / portfolio description (longer)

> EVIDENT is a local-first framework for building and evaluating tool-using AI agents whose
> answers must be backed by cited evidence. An agent investigates a synthetic security scenario,
> retrieves evidence with policy-checked read-only SQL over DuckDB, generates a structured
> answer with a local model, and is scored deterministically on correctness, coverage and
> verifiability.
>
> The research side is deliberately honest. Three pre-registered experiment phases tested
> whether structure, coverage and verification improve small local models, and the hypotheses
> were not supported. The final phase was a documented NO-GO, with raw outputs, manifests and
> hashes preserved.
>
> The engineering side is a FastAPI service with an async run model, SDK, traces and a
> dashboard. It was hardened in five documented commits:
> - a fail-closed production profile with digest-only keys, rotation and throttling;
> - trusted-proxy client resolution;
> - SQL tool calls in OS-terminated, memory-capped worker processes;
> - a TLS 1.2 minimum;
> - a measured fix for a worker-recovery death spiral;
> - fixes for two Linux worker defects found on the first Linux run.
>
> Every phase report states what was verified, what was simulated and what remains open.
>
> Limits: tested locally on Windows and on Linux under WSL 2, never in CI; macOS untested; one
> intermittent timing-sensitive test; no container built; one open dependency advisory; not
> production-ready; not independently audited.

### 5.3 Five interview talking points

1. **Negative results as a deliverable.** Why pre-registered decision floors (task completion
   ≥ 0.60) and deterministic and oracle controls mattered. How Phase 13 became a NO-GO instead of
   a retuned "success". How a measurement defect in Phase 12 was found and corrected with
   regression tests.
2. **Cooperative timeouts versus OS termination.** Why in-process Python handlers cannot be
   hard-killed. The move to a worker-process pool with Windows Job Objects and POSIX
   process-group kill, length-prefixed frames and memory caps. Why this is resource isolation and
   not a sandbox. What the first Linux run taught: Linux sends the parent-death signal when the
   starting *thread* exits, and `RLIMIT_AS` counts address space that DuckDB reserves but does
   not use.
3. **Debugging a death spiral with evidence.** The first comparison was invalid because the base
   extraction was missing files; it was discarded and redone on a verified tree. Instrumentation
   pinpointed the cold-start and first-query cost, and the fix changed the budget model, not the
   test.
4. **Trusted-proxy security.** How Uvicorn's default proxy handling let a spoofed
   `X-Forwarded-For` evade the login throttle on the real server, although app-level tests
   passed. Right-to-left parsing that skips only configured proxies.
5. **Fail-closed configuration and honest TLS testing.** Refusing configurations instead of
   warning about them: plaintext keys, the fixture backend, an inert worker setting, a Uvicorn
   that cannot enforce TLS. Proving the TLS 1.2 minimum with a control server that does
   negotiate TLS 1.1, so the refusal means something.

## 6. Honest limitations

- **Production readiness: not approved.** There has been no deployment, load or soak test,
  independent security review, or deployment behind a real proxy with a CA certificate.
- **Public release: not cleared** (see below).
- **Linux tested only locally; macOS untested.** The branch has never run in CI. The POSIX paths
  (`setrlimit`, the parent-death signal, process-group kill, the 5 secret-file permission tests)
  pass locally on Linux under WSL 2 at `f906e2a`, after two worker defects were fixed. They have
  not run in CI, on a production Linux host, or on macOS.
- **Dependency advisory.** diskcache PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v has
  no fixed release, so pip-audit fails for any install with the `llama` extra. Production refuses
  the llama backend. **pip-audit is not passed.**
- **No live-tested production model backend.** Ollama was tested only against a fake server.
  Whether it stops generating on disconnect is unverified.
- **Docker:**
  - the image cannot start as shipped;
  - it runs as root and ignores `uv.lock`;
  - the base image is not digest-pinned, and there are no resource limits;
  - the results path is wrong;
  - no image was ever built (no Docker on the host).
- **CI:**
  - actions are pinned by tag, not by SHA;
  - Node.js 20 deprecation warnings;
  - pip-audit is non-blocking (deliberately, so the advisory stays visible).
- **TLS policy applies only through `main()`.** Starting the app with the Uvicorn command line
  bypasses it.
- **Access control:** no key expiry, scopes, key-use audit or RBAC; the dashboard has no
  authentication of its own.
- **State:** jobs and rate limits are in memory, with a single API process; trace content has not
  been reviewed; there is no backup procedure.
- **Isolation:** the SQL worker is not a sandbox, and llama.cpp inference cannot be interrupted.
- **Open intermittent failure:**
  - `test_shutdown_does_not_close_backend_with_active_inference` fails intermittently in process
    mode on Linux and Windows. Its 2-second wait for the run to reach the model also covers the
    first worker's start-up (up to 4.69 s measured). Isolated runs at `f906e2a`: Linux 11 of 30
    failed in process mode and 0 of 30 in thread mode; Windows 3 of 15. It also failed at
    `75bce6c`. No product defect was established; the test is unchanged, and the shutdown
    behaviour it checks is **not fully verified**.
  - `test_versioned_run_lifecycle` fails rarely.
- **API timestamp format changed at `f906e2a`:** SQL results now return UTC text with a `+00:00`
  offset in both isolation modes. On hosts not set to UTC, clients previously saw the local
  offset.
- **Research scope:** synthetic scenarios, small CPU models, rule-based and lexical verification,
  no human adjudication. Results do not generalise.
- **Licensing:** the DiagChain archive and derived material have unresolved third-party terms
  (CC BY 4.0, CDLA-Permissive-2.0 and upstream attribution). `THIRD_PARTY_NOTICES.md` is a draft,
  and no legal review has occurred.
- **Git-history privacy:**
  - The owner's personal e-mail is in the author and committer metadata of every commit, including
    the five hardening commits, and in the `v0.1.0` tagger.
  - The archived DiagChain material in history contains third-party paths and e-mail-like strings.
  - Protected experiment files contain local absolute paths.
  - Under the program's rules (no history rewrite), this repository cannot be made public as it is.

**Must not be claimed:** production-ready, security-certified or audited, sandboxed, CI-verified,
macOS-verified, Linux-verified beyond local WSL 2 runs, shutdown behaviour fully verified, legally
cleared, scalable or highly available.

## 7. Future work (necessary follow-ups only, in priority order)

1. **Linux CI run.** The POSIX tests pass locally under WSL 2; CI has never run. Push the branch
   with owner authorisation, and record the results exactly.
2. **Release route.** Keep the repository private, or create a separate fresh-history repository
   from a cleaned tree. Decide the DiagChain archive's fate, and get qualified legal review of the
   third-party notices.
3. **Container path.** A startable, non-root, lockfile-based, digest-pinned image, verified on a
   host with Docker.
4. **Real model backend.** Live Ollama verification of deadlines, cancel and disconnect.
5. **TLS launch path.** Enforce or document `main()` as the only supported start-up.
6. **Intermittent shutdown test.** The failing wait was traced to worker start-up time, with no
   product defect found. Making the test independent of start-up needs owner approval; until
   then, make no claim that shutdown behaviour is verified.

Further items (CI action pinning, access control, durable state, an independent review) are listed
in the final assessment §8. They matter for production, not for presenting the project as a
portfolio piece.
