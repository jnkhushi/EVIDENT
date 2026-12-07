# Phase 3, stage 3C report — production-configuration integrity

Date: 2026-12-04, final review 2026-12-05 · Branch `hardening/v0.2.0` (base `6056d61`, which
includes the separate Phase 2 worker-recovery fix) · Self-review, **not** an audit.

**Production readiness: NOT READY · Public release: NOT CLEARED · Security: NOT CLEARED**
**pip-audit: NOT PASSED** (diskcache PYSEC-2026-2447, unchanged by this stage)

## 1. Scope (as approved)

Stage 3C of the proposed Phase 3 plan. That plan is kept outside the repository, because the
planning task was read-only. Findings addressed: S-08, part of S-11, S-12, S-18.

## 2. Changed

| Finding | Before | Now |
|---|---|---|
| S-08 fixture backend | Production refused only `llama`; `EVIDENT_BACKEND=fixture` (canned responses) was accepted | Refused in production. Development and test unchanged. |
| S-11 plaintext keys | Production accepted plaintext `EVIDENT_API_KEYS` | Refused in production, even alongside digests. The message names the setting, never the key. |
| S-11 secret-file permissions | Not checked | Production, POSIX: the key-digest file and the TLS private key must be owned by the service user or root and not writable by group or others. The TLS key must also not be readable by others; group read is allowed for `root:ssl-cert 0640`. The key file is re-checked on every reload and fails closed. **Windows: not applicable; ACLs are not checked.** |
| S-12 TLS minimum | uvicorn/OpenSSL defaults | `minimum_version = TLSv1_2` set explicitly through uvicorn's `ssl_context_factory`. A stricter minimum is never lowered. Startup fails closed if the installed uvicorn lacks the hook. |
| S-18 `EVIDENT_API_WORKERS` | Validated but never passed to the server (inert) | Values > 1 refused in every profile, with the reason. |

Files:
- `src/evident/api/security.py`
- `src/evident/api/main.py`
- `tests/security/test_production_profile.py`: the production helper now sets `backend="ollama"`. A fixture backend is still injected in code; no assertion changed.
- `tests/security/test_production_config_integrity.py` (new, 32 test cases)
- `.env.example`, `README.md`, `docs/api_reference.md`, `docs/production/threat_model.md` (a Stage 3C section; earlier text kept)
- `docs/production/phase3c_report.md` (this report)

Not touched: `experiments/`, `data/`, `.github/`, `scripts/`, `pyproject.toml`, `uv.lock`.

## 3. Tests added

- **Fixture backend:** refused in production; still allowed in development; production with a
  real backend setting starts.
- **Plaintext keys:** refused, alone or next to digests; the key does not appear in the error;
  development still accepts them.
- **API workers:** `EVIDENT_API_WORKERS=2` refused with rate limiting off and on.
- **File-permission rules:** a 12-case table on the pure function, which runs on every OS.
- **Real-file POSIX tests (5)** — **skipped on Windows; they run on Linux CI only, which has not happened yet**:
  - writable key file refused, and the path is not in the error;
  - a 0600 key file accepted;
  - development unchanged;
  - runtime fail-closed when the file becomes writable, recovery when fixed;
  - world-readable TLS key refused.
- **Windows:** a test that the check is a documented no-op.
- **TLS:**
  - unit tests of the minimum;
  - startup fails closed when the installed uvicorn has no `ssl_context_factory` (added in the
    final review);
  - `uvicorn.Config(**tls_options).load()` yields a context with minimum TLS 1.2, which is
    the exact path `main()` uses;
  - a loopback handshake (no uvicorn server). A *control* server without the policy
    negotiated TLS 1.1 on this host; the hardened server refused TLS 1.1 and accepted TLS 1.2.
  - These tests create a throwaway self-signed certificate with the `openssl` CLI (none is
    committed) and skip with a stated reason where `openssl` is unavailable. Locally they ran
    using Git for Windows' `openssl`.

## 4. Commands and results (Windows 11, Python 3.12.13, local only)

### Final review, on base `6056d61` (2026-12-05)

| Check | Result |
|---|---|
| Full suite, default (process) mode | **480 passed, 7 skipped**, 2 warnings |
| Full suite, `EVIDENT_TOOL_ISOLATION=thread` | **480 passed, 7 skipped**, 2 warnings |
| Stage 3C focused tests (`test_production_config_integrity.py`, `test_production_profile.py`, `test_api_hardening.py`) | 65 passed, 7 skipped |
| The 2 TLS tests, re-run with Git for Windows' `openssl` on `PATH` | 2 passed (uvicorn context minimum TLS 1.2; TLS 1.1 refused, 1.2 accepted, control server negotiated 1.1) |
| `ruff check .` | all checks passed |
| `ruff format --check src tests` | clean |
| `ruff format --check .` | 1 file would be reformatted: `docs/api_reference.md`, a code block not changed by this stage (also flagged at `6056d61`) |
| `uv lock --check` | 88 packages, unchanged |
| `git diff --check` | exit 0 |
| Protected artifacts (224) | unchanged |

The 7 skips: the 5 POSIX real-file tests (Windows), and the 2 TLS tests, which skip when no
`openssl` is on `PATH` (as in these full-suite runs); they passed in the separate run above.
Warnings: Starlette's `httpx` deprecation (pre-existing) and `ssl.TLSVersion.TLSv1` deprecation
from `test_harden_tls_context_raises_the_minimum` (test-only; it sets TLS 1.0 on purpose).
The final review found no test for the startup refusal when the installed uvicorn lacks
`ssl_context_factory` (`tls_options`; `pyproject.toml` allows `uvicorn>=0.30`). One test was
added: `test_tls_options_refuse_a_uvicorn_without_the_context_hook`. It passed, along with
`test_production_config_integrity.py`, `test_production_profile.py`, `test_api_hardening.py` and
`test_trusted_proxies.py` with `openssl` on `PATH`: 99 passed, 5 skipped (POSIX). The full suites
above ran before this test was added.

### Original stage run, on base `3c6b7d2` (2026-12-04)

| Check | Result |
|---|---|
| ruff format / ruff check | 105 files formatted / all checks passed |
| `uv lock --check` | 88 packages, unchanged |
| Full suite, default (process) mode, run 1 | **2 failed**, 466 passed, 5 skipped. The names of the two failures were not captured: the output was truncated by my script. |
| Full suite, default mode, run 2 | **468 passed, 5 skipped** |
| Full suite, `EVIDENT_TOOL_ISOLATION=thread` | **468 passed, 5 skipped** |
| Security + runtime + Ollama + SQL-isolation subsets ×6 | 5 of 6 runs green; 1 run: `test_long_query_worker_is_killed_and_pool_recovers` failed (see §5) |
| Leftover worker processes | 0 |
| Protected artifacts (224) | aggregate `d854b62e…434b032e`, identical to Phase 0 |
| `git diff --check` | exit 0 |

The 5 skips are the POSIX real-file tests, expected on Windows.

## 5. Worker recovery after a kill (Phase 2 code; fixed in a separate commit)

During this stage, `tests/integration/test_sql_isolation.py::test_long_query_worker_is_killed_and_pool_recovers`
failed intermittently: after the long query's worker was killed, the follow-up `SELECT 1`
returned 504 instead of 200 (line 104). No Stage 3C change touches the pool or the executor.

This was investigated and fixed separately, in commit `6056d619f40acfe141ca8cba4b3144a351adca72`
(not part of Stage 3C). The hypothesis first written in this section was only partly right.
Established cause:
- `run_sql` gave the whole call a deadline of `tool_timeout_seconds` (1.5 s in this test), and
  a replacement worker's cold start (~0.9 s) plus its first query (~0.47 s, the first evidence
  insert in a fresh DuckDB) used up that budget, so the healthy new worker was killed too.
  Under CPU load this repeated on every request.

The fix (see the commit message): the worker warms DuckDB before reporting ready; the pool keeps
`EVIDENT_TOOL_WORKER_MIN_IDLE` (default 1) warmed spare workers, replaced in the background after a
kill; `run_sql` gets a bounded start-up allowance on top of the operation timeout; a start aborted
by pool shutdown is not counted as a start failure.

Verified (Windows, local), comparing the commit's parent with the fix applied:
- the test above: base 24 of 35 runs failed (9/20 quiet, 15/15 with 6 CPU-burner processes);
  with the fix 0 of 35, and 0 of 35 again on the final code;
- the new recovery tests (`tests/runtime/test_pool_recovery.py`,
  `tests/integration/test_sql_worker_recovery.py`): 0 of 35 runs failed;
- no leftover worker processes; the pool never exceeded its size.

Still open (not caused by Stage 3C, not fixed by `6056d61`):
- `tests/integration/test_api_reliability.py::test_shutdown_does_not_close_backend_with_active_inference`
  fails intermittently on both the base and the fix (`backend.entered.wait(2.0)` is False: the
  run does not reach the model within 2 s, which includes starting the first SQL worker). Isolated
  runs: base 23/35, fix 13/35. Full suites: fix 4 of 7 runs, base 1 of 6. The
  difference between those two measurements is unexplained.
- `tests/unit/test_api_versioning.py::test_versioned_run_lifecycle` fails occasionally on both
  (run still `running` after ~2 s of polling): base 7/35, fix 1/35 isolated runs.
- With a warmed spare, each app start launches one extra worker process; test suites start about
  2.8× as many worker processes as before.
- Start-up and first-query latency were measured in earlier experiments only, not re-measured
  on the final commit.

## 6. Remaining

- **S-11 (still partial):** no key expiry, no scopes, no audit log of key use. Windows ACLs are
  not checked.
- **S-12 (still partial):** no cipher policy beyond OpenSSL defaults; no certificate hot-reload.
- **POSIX real-file tests:** not yet executed (need Linux CI; push not authorized).
- **TLS through `main()` only:** EVIDENT's TLS settings (and the TLS 1.2 minimum and the
  fail-closed uvicorn check) apply when the API is started with `main()`. Running the app with
  the uvicorn CLI bypasses them (behaviour unchanged from before this stage).
- **The intermittent failures still open** in §5 (shutdown with active inference, versioned run
  lifecycle).
- **All other register items are unchanged:** diskcache, llama, Docker, CI audit, jobs, dashboard
  and the public-release blockers.

## 7. Status

Production readiness **NOT READY**. Public release **NOT CLEARED**. Nothing committed, pushed,
tagged or released by this stage.
