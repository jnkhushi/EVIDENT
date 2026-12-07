# EVIDENT — final hardening assessment (v0.2.0 hardening branch)

Date: 2026-12-05 · Branch `hardening/v0.2.0` at `75bce6cb1e23253ca4ce52bc9da7cbe6d4258748`
**Updated 2026-12-05** for commit `f906e2a75e11a8d51b3e23ca34160a3607d6ab7d` (Linux worker fixes
and canonical timestamps; see §3.6). Statements about `75bce6c` below describe that commit.
Author: the implementing agent. This is a **self-assessment, not an independent audit** or a
penetration test. All results are local runs on one Windows 11 laptop (Python 3.12.13) unless
stated otherwise. Linux results come from WSL 2 (Ubuntu 26.04, Python 3.12.16) on the same laptop;
they are local runs, not CI.

**Production readiness: NOT READY · Public release: NOT CLEARED · Security: NOT CLEARED ·
pip-audit: NOT PASSED · Phase 13: NO-GO (unchanged)**

## 1. Executive summary

Five hardening commits were made on `hardening/v0.2.0` on top of `v0.1.0`. They add:
- a production profile with digest-only API keys, key rotation and revocation, failed-auth
  throttling and TLS;
- trusted-proxy client resolution;
- SQL tool execution in OS-terminated worker processes;
- deadline-bound Ollama calls;
- a fix for worker recovery after a kill;
- stricter production configuration checks;
- fixes for two Linux worker defects found in the first Linux run, and canonical UTC timestamps
  in SQL results (`f906e2a`).

Each change has tests. At `f906e2a`, both full suites (process and thread isolation) pass locally
on Windows and on Linux under WSL 2 (§3.6). The evidence has clear limits:
- **The branch has never run in CI.** It has not been pushed. The POSIX code paths were run
  locally on Linux (WSL 2, Ubuntu 26.04): at `75bce6c` the worker paths failed there, and they
  pass after `f906e2a`. macOS has not been tested.
- **One intermittent test failure remains:** the shutdown test depends on worker start-up time in
  process mode (§3.6). Shutdown behaviour is not fully verified.
- **No container has been built or run.** Docker is not installed on this host. The shipped image
  cannot start the API as configured (Phase 0 finding D1, still present).
- **pip-audit does not pass.** The diskcache advisory is open for any install with the `llama`
  extra; production refuses that backend.
- **There is no live-tested real-model backend for production.** Ollama was tested only against a
  fake local server.
- **Public release is structurally blocked.** The owner's personal e-mail is in every commit's
  metadata, and third-party licensing of archived material is unresolved.

Conclusion:
- **Portfolio project:** credible, with the limitations disclosed.
- **Production:** not ready.
- **Public release:** not cleared.

## 2. Repository and commit verification (read-only, 2026-12-05)

| Check | Result |
|---|---|
| Branch / HEAD | `hardening/v0.2.0` / `f906e2a75e11a8d51b3e23ca34160a3607d6ab7d` (this assessment was first written at `75bce6c`) |
| Milestones, oldest first (`git log main..HEAD`) | `3d5d00f` (2026-12-04) → `3c6b7d2` (2026-12-04) → `6056d61` (2026-12-05) → `75bce6c` (2026-12-05) → `f906e2a` (2026-12-05); each is the parent of the next |
| `main` and tag `v0.1.0` | both `2724568843925459939136fd084df9605620e9cf`; tag object `a5f61fa…` (unchanged since Phase 0) |
| Working tree / index | after `f906e2a`: nothing staged; the only untracked files are this assessment and the two `docs/portfolio/` documents |
| Upstream | none: the branch has never been pushed |
| Protected artifacts | 224 files (`experiments/`, `data/`, `.github/`, `scripts/`, `pyproject.toml`, `uv.lock`), 0 mismatches against the Phase 0 SHA-256 manifest |
| Unchanged since `v0.1.0` | `Dockerfile`, `compose.yaml`, `.dockerignore`, `.github/`, `pyproject.toml`, `uv.lock`, `LICENSE`, `THIRD_PARTY_NOTICES.md`, `experiments/`, `data/`, `scripts/` (`git diff main..HEAD` empty for these paths) |

| Commit | Subject | Size |
|---|---|---|
| `3d5d00f` | production profile, hashed key storage with rotation, auth throttling and TLS | 9 files, +980/−24 |
| `3c6b7d2` | trusted-proxy client resolution, process-isolated SQL tool with OS termination, deadline-bound Ollama calls | 27 files, +3072/−94 |
| `6056d61` | don't charge worker cold start to the query deadline; keep a warmed spare | 8 files, +736/−69 |
| `75bce6c` | stage 3C production configuration integrity | 9 files, +718/−24 |
| `f906e2a` | correct Linux worker limits and lifecycle; normalize timestamps | 10 files |

## 3. Milestones: implementation and test evidence

Legend:
- **Verified (Windows):** a test or probe executed and passed on this Windows host.
- **Verified (Linux, WSL 2):** a test executed and passed locally on Linux under WSL 2 (Ubuntu
  26.04). Not CI, and not a production Linux host.
- **POSIX, not run** (used in the original assessment at `75bce6c`): Linux/macOS-only code that
  had not run. On Linux this no longer applies (§3.6); macOS remains untested.
- **Simulated:** exercised against a stand-in (a fake server, or a stubbed dependency).
- **Not demonstrated:** claimed or designed, with no executed evidence.

### 3.1 Phase 1 — `3d5d00f` (report: `phase1_security_report.md`)

**Implemented:**
- `EVIDENT_ENV` profiles. Production refuses to start without authentication, TLS (served, or a
  declared TLS-terminating proxy), a request rate limit, a failed-auth limit, and a backend other
  than `llama`.
- Digest-only keys (`EVIDENT_API_KEY_SHA256`, `EVIDENT_API_KEYS_FILE`), with the file reloaded
  every 2 s for rotation and revocation, failing closed. A `python -m evident.api.keys` helper.
- A failed-authentication throttle per client address; API docs off in production; HSTS.

**Tested:**
- 31 new tests in `test_production_profile.py`. Full suite: **378 passed** (baseline 347).
- A live HTTPS server on loopback with a throwaway self-signed certificate:
  - 200 with the key, 401 without it;
  - HSTS present, `/openapi.json` 404, plain HTTP refused;
  - the key did not appear in the logs.
- Probes before and after: 30 wrong keys were all 401 before the change; after it, 10 × 401 and
  then 429.

**Status:**
- **Verified (Windows):** the profile checks, digest keys, reload, throttling and served TLS.
- **Not demonstrated:** deployment behind a real reverse proxy or with a CA-issued certificate.

**Known issue, fixed later:** the throttle could be evaded with spoofed `X-Forwarded-For` behind a
local proxy. It was measured in Phase 2 (P2-F1) and fixed in `3c6b7d2`.

### 3.2 Phase 2 — `3c6b7d2` (report: `phase2_report.md`)

**Implemented:**
- **Trusted proxies.** Uvicorn proxy headers are off; EVIDENT reads `X-Forwarded-For` only from
  `EVIDENT_TRUSTED_PROXIES` peers, with strict parsing.
- **SQL tool in a worker-process pool**, with OS termination on timeout or cancel:
  - Windows: a Job Object kill;
  - POSIX: SIGTERM, then SIGKILL of the process group;
  - memory caps; a minimal environment; DuckDB with external access and extension loading off.
- **Ollama via streaming**, with each wait capped by the remaining deadline and a watchdog that
  closes the connection.

**Tested:**
- Full suites at the time: **442 passed** in process mode and in thread mode.
- `tests/runtime` ×15: 15 of 15 passed after a race fix found during verification (P2-F8).
- A real server on loopback showed the spoofing fixed.
- Long query killed at 1.507–1.582 s in process mode; 0 worker processes left.

**Later evidence on this exact commit**, from the corrected comparison during the reliability
work (a verified extraction of all 383 files at `3c6b7d2`, 2026-12-04/05):
- **Full suites:** 3 quiet runs and 3 with 6 CPU-burner processes. 3 of the 6 runs had failures.
  Each run passed 438–441 tests, with 1 skipped.
- **Intermittent failures**, all timing-related:
  - `test_long_query_worker_is_killed_and_pool_recovers`: the follow-up query after a kill
    returned 504. **24 of 35 isolated runs** failed (9/20 quiet, 15/15 loaded).
  - `test_shutdown_does_not_close_backend_with_active_inference`: 23 of 35 isolated runs failed.
  - `test_versioned_run_lifecycle`: 7 of 35 isolated runs failed.

**Status:**
- **Verified (Windows):** trusted-proxy handling, Job Object termination, memory caps, deadline
  handling.
- **POSIX, not run** at the time: `setrlimit`, the parent-death signal, process-group kill.
  *Update:* the first Linux run (WSL 2) found the worker path failing on this code; after the
  fixes in `f906e2a` these are **Verified (Linux, WSL 2)** (§3.6).
- **Simulated:** Ollama deadline and cancel, against a fake local server only.
- **Not demonstrated:** whether a real Ollama server stops generating on disconnect; trusted-proxy
  deployment behind a real proxy.

### 3.3 Worker recovery reliability fix — `6056d61`

**Root cause (established):**
- The direct SQL call's whole budget (`tool_timeout_seconds`, 1.5 s in the test) had to cover a
  replacement worker's cold start (~0.9 s) plus its first query (~0.47 s, the first evidence
  insert in a fresh DuckDB).
- So the healthy new worker was killed too. Under CPU load this repeated on every request.

**Implemented:**
- The worker warms DuckDB before reporting ready.
- The pool keeps `EVIDENT_TOOL_WORKER_MIN_IDLE` (default 1) warmed spares, replaced in the
  background, never exceeding the pool size.
- `run_sql` gets a bounded start-up allowance on top of the operation timeout.
- A start aborted by pool shutdown is counted as `starts_cancelled`, not as a start failure, and
  does not trigger the retry pause.

**Tested** (base = verified `3c6b7d2` tree; fix = that tree plus only the 8 fix files):

| Test (isolated runs) | Base | Fix |
|---|---|---|
| `test_long_query_worker_is_killed_and_pool_recovers` | 24/35 failed | **0/35**; 0/35 again on the final code |
| `test_shutdown_does_not_close_backend_with_active_inference` | 23/35 failed | 13/35 failed |
| `test_versioned_run_lifecycle` | 7/35 failed | 1/35 failed |
| New recovery tests (`test_pool_recovery.py`, `test_sql_worker_recovery.py`), final code | — | 0/35 failed |

**Further evidence:**
- **Recovery experiment:** 50 of 50 post-kill follow-up queries succeeded quiet and loaded, against
  0 of 50 loaded before the fix.
- **First-query latency** after a start: ~0.47 s → ~0.03 s. Measured during development and not
  re-measured on the final commit.
- **Full suites, fix tree:**
  - 6 runs: 3 green; failures only in the shutdown test (3 runs) and the versioned-run test (1 run).
  - Final code in the working tree: 479 passed / 7 skipped / 1 failed (the shutdown test), and
    thread mode 480 passed / 7 skipped.
- **Accounting correction:** 86–91 per-suite "start failures" were traced to shutdown aborting
  spare starts. A regression test fails on the previous code (`start_failures` 1, expected 0).
- **Leaks and pool size:** no worker leaks were recorded by the probe; the pool-size bound test
  passed.

**Status:**
- **Verified (Windows):** recovery after a kill, quiet and under synthetic CPU load.
- **Open:**
  - `test_shutdown_does_not_close_backend_with_active_inference` still fails intermittently on
    both the base and the fix. Isolated runs favour the fix (13/35 against 23/35), but full suites
    do not (fix 4 of 7 runs, base 1 of 6). **The difference is unexplained.** It is reported as an
    open intermittent failure, neither a regression nor a flake. *Update:* the failing step was
    later traced to the test's 2-second wait covering the first worker's start-up (§3.6).
  - The warm spare starts about 2.8× as many worker processes per test suite (about 171 against
    60).

### 3.4 Stage 3C — `75bce6c` (report: `phase3c_report.md`)

**Implemented:**
- Production refuses the fixture backend and plaintext `EVIDENT_API_KEYS`, even alongside digests.
- POSIX ownership and mode checks for the key-digest file (at startup and on every reload, failing
  closed) and for the TLS private key.
- An explicit TLS 1.2 minimum through uvicorn's `ssl_context_factory`; startup fails closed if
  uvicorn lacks the hook.
- `EVIDENT_API_WORKERS > 1` is refused in every profile (the setting was never applied).

**Tested:**
- 32 cases in `test_production_config_integrity.py`.
- Security test files, with `openssl` on `PATH`: 99 passed, 5 skipped (the POSIX tests).
- A real loopback TLS handshake: TLS 1.1 refused, TLS 1.2 accepted, while an unhardened control
  server negotiated TLS 1.1.
- Uvicorn's loaded context has a TLS 1.2 minimum.
- Startup refuses a uvicorn without the hook (simulated with a stub `Config`).

**Status:**
- **Verified (Windows):** the backend, plaintext-key and worker-count refusals; the TLS minimum and
  handshake.
- **POSIX, not run** at the time: the 5 real-file permission tests, including fail-closed on
  reload. Only the pure rule table (12 cases) ran on Windows. *Update:* all 5 passed on Linux
  (WSL 2), both at `75bce6c` and in the final suites at `f906e2a` (§3.6).
- **Simulated:** an old uvicorn.
- **Not demonstrated:** Windows ACL checks (not implemented); TLS enforcement when the app is
  started with the uvicorn CLI instead of `main()`.

### 3.5 Final verification at HEAD `75bce6c`

This run happened during this assessment, on the committed tree, with Git for Windows' `openssl` on
`PATH` so that the TLS handshake tests run rather than skip. It is a single run of each mode.

| Check | Result |
|---|---|
| `pytest` full suite, process isolation (default) | **483 passed, 5 skipped, 0 failed**, 2 warnings, 221.6 s |
| `pytest` full suite, `EVIDENT_TOOL_ISOLATION=thread` | **483 passed, 5 skipped, 0 failed**, 2 warnings, 178.8 s |
| Skips (both modes) | the 5 POSIX secret-file tests in `test_production_config_integrity.py` |
| Warnings (both modes) | Starlette `httpx` deprecation (pre-existing); `ssl.TLSVersion.TLSv1` deprecation from a test that sets TLS 1.0 on purpose |
| Earlier on the same code (Stage 3C review, 2026-12-05) | `ruff check .` clean; `ruff format --check src tests` clean; `uv lock --check` unchanged (88 packages); `git diff --check` clean |

The intermittent shutdown test (§3.3) passed in this run. One green run does not close it.
This was a Windows run; for Linux results on this commit and the next, see §3.6.

### 3.6 Linux verification and fixes — `f906e2a`

**First Linux run, at `75bce6c`** (WSL 2, Ubuntu 26.04; the "P1" check from the deployment plan):
- Process mode: 26 failed, 460 passed, 2 skipped. Thread mode: 12 failed, 474 passed, 2 skipped.
- Lock check and lint passed. The 5 POSIX secret-file permission tests passed. No worker
  processes were left running.
- Two worker defects explained the failures:
  1. **Parent-death signal.** Linux sends `PR_SET_PDEATHSIG` when the *thread* that started the
     worker exits. Workers started from short-lived threads (background replacement) were killed
     right after start-up.
  2. **Memory cap.** `RLIMIT_AS` counts virtual address space. A warmed-up worker reserves about
     1.26 GB of it (about 165 MB resident), so with the 1 GiB default it never became ready.
- A third difference: SQL results wrote timestamps differently by isolation mode (thread mode
  `…Z`, process mode `…+00:00`) and in the host's local time zone.

**Implemented in `f906e2a`:**
- Workers are launched from one long-lived thread, so the parent-death signal is no longer tied
  to a short-lived replacement thread. It still fires when the API process dies.
- The POSIX memory cap is `RLIMIT_DATA` at the same configured value (default 1 GiB).
  `RLIMIT_DATA` does not count shared or file-backed memory, so it is a narrower measure than
  `RLIMIT_AS`; it is closer to the Windows committed-memory limit.
- Windows Job Object memory enforcement is unchanged.
- Timestamps in SQL results are canonical UTC text with a `+00:00` offset in both isolation
  modes, whatever the host's time zone. This changes the API's output on hosts not set to UTC
  (previously the local offset); the instant is the same.
- Correction notes in `README.md` and `docs/production/threat_model.md`.

**Tested** (on the tree committed as `f906e2a`; only README wording changed after these runs):

| Check | Result |
|---|---|
| Linux full suite, process isolation | **491 passed, 2 skipped, 0 failed** |
| Linux full suite, thread isolation | **491 passed, 2 skipped, 0 failed** |
| Linux skips | the GGUF smoke test (no local model); one Windows-only test |
| Windows full suite | **487 passed, 6 skipped, 0 failed** |
| Windows skips | the 5 POSIX secret-file tests; the Linux-only parent-death test |
| Leftover worker processes | none, on either platform |
| `ruff check`, `ruff format --check src tests`, `git diff --check` | clean |

- New regression tests: a real worker answers a query under the default limits; a worker started
  from a thread that has exited survives; a worker dies when its parent process is killed
  (Linux only); timestamps are identical canonical UTC text in both modes. Each of the first two
  and the timestamp tests failed on the previous code on Linux; the parent-death test passes on
  both, as it guards a protection that must keep working.
- On Linux, the OS memory-cap test and the memory-heavy query test pass under `RLIMIT_DATA`, and
  the process-termination tests (including killing a worker's child process) pass.

**Shutdown test** (`test_shutdown_does_not_close_backend_with_active_inference`):
- It fails at the test's first wait: the background run must reach the model within 2 s. In
  process mode that includes the first worker's start-up. Measured start-up, 20 starts each:
  0.86–4.69 s on Linux (median 1.58 s), 1.45–4.42 s on Windows (median 2.69 s).
- Runs in isolation on the `f906e2a` code: Linux process mode 11 of 30 failed, Linux thread mode
  0 of 30, Windows 3 of 15. It also failed at `75bce6c` on Windows, on the same line. It passed in
  the final Linux and Windows full suites above.
- Pool counters were clean in every instrumented run (one start, one call, no failed or duplicate
  starts). **No product defect was established.** The test is unchanged, and the shutdown
  behaviour it checks is **not fully verified**.

**Not verified:** macOS; Linux in CI or on a production host; whether interval and binary column
values also differ between isolation modes (suspected from reading the code, not tested).

## 4. Unresolved risks (consolidated)

Classes:
- **P** = blocker for production deployment;
- **R** = blocker for public release;
- **D** = limitation to disclose in a portfolio presentation;
- **L** = low-priority follow-up.

An item can have several classes.

| # | Risk | Class | Evidence and rationale |
|---|---|---|---|
| 1 | **diskcache PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v.** pip-audit fails (exit 1) for any install with the `llama` extra. | P (for any llama-based deployment), D | No fixed release (threat model, 2026-12-04). The base set without extras audited clean in Phase 1. Production refuses `llama`. CI keeps reporting it as non-blocking. Not resolved; **pip-audit is not passed**. |
| 2 | **No live-tested production model backend.** Production refuses `llama` and `fixture`, which leaves Ollama, tested only against a fake server. Whether a real Ollama server stops generating on disconnect is unverified. | P, D | `phase2_report.md` §7. A production deployment would serve an unverified backend. |
| 3 | **The branch has never run in CI; Linux verified only locally.** The POSIX paths (process limits, the parent-death signal, process-group kill, secret-file permission checks) were first run on Linux under WSL 2, found failing at `75bce6c`, and pass after `f906e2a`. Not run in CI, on a production Linux host, or on macOS. | P, D | §3.6. No upstream; pushing was not authorised. Linux is the likely production platform. |
| 4 | **Windows ACLs on secret files not checked.** | D (P only for a Windows production host) | A documented no-op on Windows (`check_secret_file`). |
| 5 | **TLS policy applies only through `main()`.** Starting the app with the uvicorn CLI bypasses EVIDENT's TLS settings, the TLS 1.2 minimum and the uvicorn check. | P (needs a documented, enforced launch method), D | `tls_options` is called only in `main()`. This predates Stage 3C. |
| 6 | **No key expiry, scopes or key-use audit log**; no RBAC or per-scenario authorisation (all valid keys have equal rights). | P (multi-user), D | Threat model rows "Open [P5]" and "Open [P2/P3]". |
| 7 | **In-memory jobs and rate limiting**; single API process (more than one is now refused); no crash recovery. | P, D | `api/jobs.py` (P2-F7); Stage 3C refuses `EVIDENT_API_WORKERS > 1`. |
| 8 | **Docker image cannot start as shipped (D1)**, plus: runs as root (D2), ignores `uv.lock` (D3), base image not digest-pinned (D4), no limits or read-only filesystem (D5), wrong results path (D6). | P, D | Phase 0 static inspection. The `Dockerfile` and `compose.yaml` are unchanged since `v0.1.0`. Docker is not installed here, so no image was built. |
| 9 | **CI supply chain:** actions pinned by tag (`actions/checkout@v4`, `astral-sh/setup-uv@v5`), not by SHA; Node.js 20 deprecation warnings; pip-audit `continue-on-error`. | P (supply chain), L (the Node 20 warnings themselves) | `.github/workflows/ci.yml` (protected, unchanged). The Node 20 warnings were recorded in Phase 0 from CI run #9 on `v0.1.0`. |
| 10 | **SQL worker isolation is not a sandbox:** same OS user, same filesystem and network rights; protection rests on the SQL policy and DuckDB settings. | P (if hostile SQL is in scope), D | `phase2_report.md` §7. |
| 11 | **llama.cpp inference cannot be interrupted** (P2-F5). | D (production refuses llama) | `reliability.py` checks the deadline only after `generate` returns. |
| 12 | **Thread isolation mode** has no DuckDB memory limit and only cooperative interrupts. | L (development only; production refuses it) | Phase 2 P2-F4. |
| 13 | **Intermittent timing failures:** `test_shutdown_does_not_close_backend_with_active_inference` (process mode, Linux and Windows) and `test_versioned_run_lifecycle` (rare). | D, L | §3.3, §3.6. Both have a ~2 s budget that includes the first worker start, which measured 0.86–4.69 s. No product defect was established; the shutdown test is unchanged and its behaviour is not fully verified. Not hidden. |
| 14 | **Streamlit dashboard has no authentication**; it acts with an operator key. | P (if exposed), D | Threat model row "Dashboard", Open [P6]. |
| 15 | **Trace content not reviewed** for sensitive data or retention; no backup/recovery procedure. | P, L | Threat model rows Open [P3] / [P5]. |
| 16 | **Third-party licensing unresolved:** the DiagChain archive (11.4 MB) and derived files. `THIRD_PARTY_NOTICES.md` is a draft with open questions on CC BY 4.0, CDLA-Permissive-2.0 and upstream attribution. | R, D | `THIRD_PARTY_NOTICES.md` §1–§2. No legal review has occurred. |
| 17 | **Personal data in Git metadata and history:** the owner's personal e-mail is in all commit metadata and the `v0.1.0` tagger. The DiagChain archive in history contains third-party user paths and e-mail-like strings. 36 protected files contain local absolute paths. | R | Phase 0 §4 (commits up to `v0.1.0`). The five hardening commits use the same configured git identity, which has not been changed. Rewriting history is forbidden, so the only route is a separate repository with fresh history. |
| 18 | **No independent security review, penetration test, load or soak test, or deployment behind a real proxy with a CA certificate.** | P | External dependencies named in every phase report; none has occurred. |
| 19 | **Measurements are single-laptop:** latency and recovery numbers are local and not capacity claims. | D | Phase 2 §5, §3.3 here. |
| 20 | **`ruff format --check .` flags one code block in `docs/api_reference.md`.** | L | Pre-existing (also at `6056d61`); `src` and `tests` are clean. |

## 5. Production-readiness decision

**NOT READY for production deployment.** Blocking items: 2, 3, 5, 6, 7, 8, 9, 10 (if hostile SQL
is in scope), 14 (if exposed), 15, 18, and 1 for any llama-based setup. No test result here
supports a production claim. The test suites show that specific controls behave as designed on
one Windows host and, locally, on Linux under WSL 2 on the same machine.

## 6. Public-release decision

**NOT CLEARED for public release.**
- Items 16 (unresolved third-party licensing; no legal review) and 17 (personal e-mail in the
  metadata of every commit; third-party personal-looking data in archived history) block
  publishing this repository as it is.
- Under the program's rules (no history rewrite, `v0.1.0` immutable), the only compatible route is
  a separate repository with fresh history from a cleaned tree. That needs explicit owner
  approval, a decision on the DiagChain archive, and legal review.

## 7. What can honestly be claimed (portfolio, CV, interview)

Verdict: **a credible local-first AI engineering and research portfolio project**, with these
claims supported by repository evidence:
- Designed and built an evidence-grounded investigation API (FastAPI) with an agent pipeline, a
  policy-checked read-only SQL tool over DuckDB, and an evaluation harness. Evidence: the `v0.1.0`
  code and tests (347 tests at baseline).
- Ran a documented, phase-gated security-hardening programme with a written threat model. Each
  phase report records findings measured before the change, exact results, corrections of its
  own earlier errors, and what remains open.
- Implemented:
  - digest-only API keys with zero-downtime rotation and revocation;
  - failed-auth throttling;
  - trusted-proxy client resolution (closing a measured `X-Forwarded-For` spoofing bypass);
  - a fail-closed production profile;
  - a TLS 1.2 minimum verified by real handshakes.
- Moved untrusted SQL execution into OS-terminated, memory-capped worker processes (Windows Job
  Objects; on Linux `RLIMIT_DATA` and process-group kill, tested locally under WSL 2).
- Diagnosed a worker-recovery death spiral with instrumentation, comparing against a verified base
  tree: 24/35 isolated runs failed before the fix, 0/35 after.
- Ran the POSIX paths on Linux for the first time, found two worker defects (a thread-scoped
  parent-death signal and an address-space memory cap that stopped workers starting), fixed them,
  and added regression tests that fail on the old code.
- Test suites at `f906e2a`, single local runs: Linux (WSL 2) 491 passed, 2 skipped in each
  isolation mode; Windows 487 passed, 6 skipped.

Must be disclosed with any of the above:
- local verification only: Windows, and Linux under WSL 2 on the same laptop; never in CI;
- macOS untested;
- no container was built;
- pip-audit not passed (diskcache, llama extra);
- no live real-model production backend;
- the SQL worker is resource isolation, not a sandbox;
- one intermittent test failure still open (shutdown test; timing-sensitive, behaviour not fully
  verified);
- self-assessed, not independently audited.

**Must not be claimed:** production-ready, security-cleared or audited, public-release-cleared,
legally cleared, scalable or high-availability, "sandboxed", "CI-verified", "macOS-verified", or
Linux-verified beyond local WSL 2 tests.

## 8. Remaining actions, in order of importance

1. **Run CI on Linux.** The POSIX tests now pass locally under WSL 2 (§3.6); CI has still never
   run. Push `hardening/v0.2.0` (needs owner authorisation) and record the results and any
   failures exactly.
2. **Decide the release route.** The owner chooses between keeping the repository private, or
   publishing a separate fresh-history repository from a cleaned tree. Decide the DiagChain
   archive's fate, and get qualified legal review of `THIRD_PARTY_NOTICES.md`.
3. **Fix the container path** (D1–D6): a startable image with digest keys, a non-root user,
   lockfile-based install, a digest-pinned base, limits, and the corrected results path. Verify it
   on a host with Docker.
4. **Verify a real model backend:** a live Ollama test of deadline, cancel and disconnect
   behaviour.
5. **Enforce the launch path for TLS** (`main()` only, or equivalent checks at app start), and
   document it.
6. **Resolve the intermittent shutdown-test failure.** The failing wait was traced to worker
   start-up time (§3.6), with no product defect found. Making the test independent of start-up
   is a test change that needs owner approval; until then, make no claim that shutdown behaviour
   is verified.
7. **Harden the CI supply chain:** pin actions by commit SHA; address the Node.js 20 warnings. Keep
   pip-audit visible.
8. **Close the remaining access-control gaps:** key expiry, scopes, key-use audit; RBAC or
   per-scenario authorisation; dashboard authentication.
9. **Make state durable:** persistent jobs and rate limiting suitable for more than one process;
   trace-content review, retention and backup.
10. **Get an independent security review**, plus a load or soak test on a production-like host.

Nothing in this assessment was pushed, tagged, released or deployed.
