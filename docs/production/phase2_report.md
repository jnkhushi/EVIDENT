# Phase 2 report — trusted proxies, real termination, process isolation

Date: 2026-12-04 · Branch: `hardening/v0.2.0` (base `3d5d00f`, Phase 1) · Plan: `phase2_plan.md`
Author: implementing agent. Self-review only; **no external audit or penetration test occurred**.

**Production readiness: NOT READY · Public release: NOT CLEARED · Security: NOT CLEARED**

## 1. Inspected

- How the client address is derived: `api/security.py`, `api/main.py`, and uvicorn's own
  proxy-header handling when started through `evident-api` (`main()`).
- Tool execution and timeouts: `runtime/executor.py`, `runtime/service.py`,
  `storage/sql_tool.py`, `storage/query_policy.py`.
- Inference timeouts: `inference/reliability.py`, `inference/backends.py` (llama.cpp, Ollama).

## 2. Findings (measured before changing anything)

| ID | Finding | Evidence |
|---|---|---|
| P2-F1 | **Spoofed `X-Forwarded-For` evaded the failed-login lockout on the real server.** `main()` ran uvicorn with `proxy_headers=True` and `forwarded_allow_ips` = loopback, so for loopback peers the client address came from the header. | Real server on loopback, old code: 8 wrong-key requests, each with a different spoofed header → 401 ×8, never throttled. Same requests without the header → 401, 401, 401, 429, 429. |
| P2-F2 | Docs and the Phase 1 threat model said forwarded headers were "always ignored". True only for the app object / `TestClient`. | Documentation error; corrected (§3). |
| P2-F3 | A policy-allowed recursive CTE was stopped by DuckDB's cooperative interrupt (504 after 2.51 s, `abandoned = 0`). Worked for this query; not a guarantee. | Probe through `/v1/query`. |
| P2-F4 | Per-query DuckDB had no `memory_limit` / `threads`. | `sql_tool.py`. **Still true in thread mode** (development only). |
| P2-F5 | llama.cpp generation cannot be interrupted. | `reliability.py` checks the deadline only after `generate` returns. **Unchanged.** |
| P2-F6 | Ollama used a fixed 600 s HTTP timeout. | `backends.py`. Fixed (§3). |
| P2-F7 | Jobs live in memory; no crash recovery. | `api/jobs.py`. **Unchanged; deferred.** |

## 3. Changed

**A. Trusted proxies (P2-F1, P2-F2).**
- `main()` now runs uvicorn with `proxy_headers=False, forwarded_allow_ips=""`, `server_header=False`.
  An ambient `FORWARDED_ALLOW_IPS=*` has no effect (tested against a real server).
- New `EVIDENT_TRUSTED_PROXIES` (addresses/CIDRs). `*`, `/0` and hostnames are refused at startup.
- `X-Forwarded-For` is read only when the TCP peer is trusted. Exactly one header, ≤ 2 KiB,
  ≤ 20 hops, read right to left, skipping trusted hops; the first untrusted hop is the client.
  Any malformed entry → fall back to the peer. `Forwarded` and `X-Real-IP` are never used.
- Production with `EVIDENT_TLS_TERMINATED_BY_PROXY=true` refuses to start without trusted proxies.
- Rate-limit identity uses the API key only when authentication is enabled, so rotating made-up
  keys no longer gives a fresh window.
- Correction notes added (original text kept): `threat_model.md`, `phase1_security_report.md`,
  `docs/product/stage1_1_security_hardening_report.md`, `docs/api_reference.md`, `README.md`.

**B. Process isolation with OS termination (P2-F3, P2-F4).**
- `EVIDENT_TOOL_ISOLATION=process` (default; **required in production**) runs the SQL tool in a
  pool of worker processes (`runtime/process_pool.py`, `runtime/worker.py`, `runtime/oslimits.py`).
- The parent validates the SQL and reads the scenario's records (bounded); the worker re-checks
  the policy and runs DuckDB in memory with `memory_limit`, `threads`, external access off,
  extension auto-install/auto-load off, and the configuration locked.
- Timeout or cancel → the worker is terminated by the OS and replaced. Windows: Job Object kill
  (`TerminateJobObject`). POSIX: SIGTERM, then SIGKILL of the process group after the grace period.
  Results say `terminated: true` (and the method) instead of `abandoned`.
- Limits. Windows: Job Object memory cap, active-process limit 1 (no child processes),
  kill-on-close. POSIX: `RLIMIT_AS`, `RLIMIT_NOFILE`, `RLIMIT_CORE=0`, `RLIMIT_FSIZE`, and a
  parent-death signal.
- Workers start with a minimal environment allowlist (no `EVIDENT_*`), in isolated mode (`-I`),
  in a private temporary directory, with no database handle.
- Length-prefixed frames with a byte cap; oversize or malformed output → kill.
- A worker start that runs past the call's deadline is reported as `timeout`; the half-started
  process is killed and counted in `stats["start_failures"]`.
- `EVIDENT_TOOL_ISOLATION=thread` keeps the v0.1.0 cooperative behaviour for development.

**C. Ollama deadline (P2-F6).**
- `ReliableInferenceBackend` publishes the call's deadline and cancel event (`call_budget`).
- `OllamaBackend` now uses Ollama's streaming API. Each network wait is capped at
  `min(configured timeout, remaining deadline)`, and a watchdog closes the response the moment
  the deadline passes or the run is cancelled.
- An expired or cancelled budget sends no request at all.

## 4. Files

Modified:
- Source: `src/evident/api/main.py`, `src/evident/api/security.py`, `src/evident/config/settings.py`,
  `src/evident/inference/base.py`, `src/evident/inference/backends.py`,
  `src/evident/inference/reliability.py`, `src/evident/runtime/executor.py`,
  `src/evident/runtime/service.py`, `src/evident/runtime/types.py`, `src/evident/storage/sql_tool.py`.
- Tests: `tests/security/test_production_profile.py`.
- Docs and config: `.env.example`, `README.md`, `docs/api_reference.md`,
  `docs/product/stage1_1_security_hardening_report.md`,
  `docs/production/phase1_security_report.md`, `docs/production/threat_model.md`.

New:
- Source: `src/evident/runtime/oslimits.py`, `src/evident/runtime/process_pool.py`,
  `src/evident/runtime/worker.py`.
- Tests: `tests/security/test_trusted_proxies.py`, `tests/runtime/hostile_worker.py` (test-only),
  `tests/runtime/test_process_termination.py`, `tests/integration/test_sql_isolation.py`,
  `tests/unit/test_ollama_deadline.py`.
- Docs: `docs/production/phase2_plan.md`, `docs/production/phase2_report.md`.

Not touched: `experiments/`, `data/`, `.github/`, `scripts/`, `pyproject.toml`, `uv.lock`, the
DiagChain archive. No tests were removed or skipped.

## 5. Commands and exact results (Windows 11, Python 3.12.13, local only)

| Command | Result |
|---|---|
| `ruff format --check src tests` · `ruff check src tests` | 104 files formatted · All checks passed |
| `uv lock --check` | Resolved 88 packages; lockfile unchanged |
| `pytest -q` (default, process isolation), final code | **442 passed**, 1 warning (Starlette/httpx deprecation), 0 skipped (a local GGUF model is installed, so the smoke test ran) |
| `pytest -q` with `EVIDENT_TOOL_ISOLATION=thread`, final code | **442 passed**, 1 warning |
| `tests/runtime` ×10 before the race fix (below) | 2 of 10 runs failed |
| `tests/runtime` ×15 after the race fix | **15 of 15 passed** (20 tests each) |
| Protected-file hashes vs Phase 0 manifest | 224 files, aggregate `d854b62e…434b032e`, **identical** |
| Worker processes left after the suites | 0 |
| `git diff --check` | exit 0 (line-ending notices only) |

**Bug found during verification (P2-F8, fixed).** A full thread-mode run failed once (2 failed,
1 error), and a 10× loop of `tests/runtime` reproduced it in 2 of 10 runs. The cause was a race
in the new code: pool shutdown and the calling thread both called `terminate()` on the same busy
worker. The first call closed the Windows Job; the second saw no Job, took the POSIX branch, and
raised `AttributeError: module 'os' has no attribute 'killpg'`, killing the calling thread. On
POSIX the same race could have sent `killpg` to a recycled process-group ID.

Fix: `terminate()` now runs once under a per-worker lock, branches on the platform rather than on
the Job's state, and returns the recorded method on later calls. Regression test:
`test_terminate_is_idempotent_and_thread_safe` (sequential double call, then 4 concurrent calls).
It was written after the fix and not run against the old code; the original failure is the
captured traceback above.

Note on thread mode: the first thread-mode run gave 8 failures. All came from tests that relied on
the *default* isolation, which the ambient variable overrode: 6 production-profile tests (production
now refuses thread mode) and 2 process-specific tests. A targeted re-run also showed the
memory-heavy query adding about 583 MB to the API process in thread mode — that is P2-F4, still
present in thread mode. Fix: those tests now pin `tool_isolation="process"` explicitly; no assertion
was weakened. After that, thread mode gave 440 passed (442 with the two tests added later).

**Measurements** (`TestClient`, in-process, N=200 sequential `/v1/query` calls after 10 warm-up
calls, one scenario's retrieval SQL). These are local measurements on one laptop, **not**
capacity or latency claims.

| Mode | Run | p50 ms | p95 ms | max ms |
|---|---|---|---|---|
| thread | 1 | 51.26 | 76.56 | 177.19 |
| process | 1 | 58.25 | 73.75 | 181.36 |
| thread | 2 | 42.62 | 50.74 | 71.72 |
| process | 2 | 55.04 | 66.37 | 73.44 |

Process isolation added roughly 7–12 ms at p50 in these runs; p95 was within the noise between runs.

Long query (recursive CTE, `tool_timeout=1.5 s`, grace 0.5 s), 5 runs per mode:
- Thread mode: 504 after 2.005–2.039 s. This is a cooperative DuckDB interrupt.
- Process mode: 504 after 1.507–1.582 s; the worker PID was gone, and in run 2 the pool stats
  were 5 spawned / 5 terminated / 0 crashed.
- In run 1 the stats were 4/4 with 214 calls instead of 5/5 with 215. This could not be
  reproduced in two later runs, which each showed one spawn and one kill per query.
- The likely cause is a worker start that ran past the call's deadline: that returns 504 without
  counting a call. Such starts are now counted as `start_failures`, with a test; the cause of the
  run-1 case is unconfirmed.

Pool smoke test (Windows):
- Warm-up 0.66 s.
- Job limits: memory 1 GiB, active processes 1, flags 9480.
- No `EVIDENT_*` in the worker environment.
- Simple query 78 ms; long query killed at 1.52 s.
- Memory-heavy query → `resource_limit` after about 57 s (no timeout set in that probe).
- Shutdown left 0 processes.

## 6. Remaining vulnerabilities

- **diskcache PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v**: still open for every
  install with the `llama` extra; no fixed release. pip-audit was **not** passed and is not claimed
  as passed. Production refuses the llama backend.
- **llama.cpp inference cannot be interrupted** (P2-F5); a timed-out generation keeps its threads.
- **Thread mode** (development only) still has no DuckDB memory limit and only cooperative interrupts.
- The Streamlit dashboard has no authentication of its own.

## 7. Remaining risks

- **Process isolation is not a sandbox.** The worker runs as the same OS user with the same
  filesystem and network rights; protection rests on the SQL policy plus DuckDB's
  external-access setting. No seccomp, AppArmor, namespaces, containers or a low-privilege user.
- **The POSIX paths have not been run.** `setrlimit`, the parent-death signal and process-group
  kill are untested locally; their tests run in CI, which needs a push that was not authorized.
- **Ollama:** tested only against a fake local server. Whether a real Ollama server stops
  generating when the client disconnects is **unverified**. Cancel during the wait for response
  headers is bounded by the timeout, not immediate.
- **Trusted proxies:** correctness depends on the operator's proxy appending to
  `X-Forwarded-For`. A wrongly listed proxy address re-opens spoofing.
- Jobs are in memory (P2-F7); there is no RBAC or per-scenario authorization; the rate limiter
  is single-process.
- Each SQL call now copies the scenario's records to the worker. That is fine for the synthetic
  dataset; large evidence sets would need streaming or a read-only database file.

## 8. Blocked by external dependencies

- CI on Linux (POSIX isolation paths) needs authorization to push the branch.
- A real Ollama server, to verify stop-on-disconnect.
- A real reverse proxy and host, to verify the trusted-proxy deployment end to end.
- An independent security review by a qualified reviewer.

## 9. Production status

**NOT READY.** Phase 2 closes the proxy-lockout bypass and makes SQL tool calls killable on
Windows (verified locally). The items in §6–§8 remain.

## 10. Public status

**NOT CLEARED.** Nothing was published, pushed, tagged or released. Legal review of third-party
material is still outstanding.

## 11. Next action

- Owner approval to commit the Phase 2 files listed in §4 on `hardening/v0.2.0`.
- Then, with separate authorization, push the branch so CI runs the POSIX paths.
- Phase 2b candidates: llama inference in a supervised worker, persistent jobs.
