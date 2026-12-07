# EVIDENT Stage 4.4.1 completion report — Targeted API and SDK remediation

Date: 2026-12-02
Scope: fix two defects in the uncommitted Stage 4.4 `/v1` API, add real-application contract
tests, settle smaller API inconsistencies without breaking changes, and correct documentation.
No commit, push, dependency, lockfile, CI, or research-artifact change.

## 1. Defects fixed

### Defect A — `POST /v1/investigate_query` rejected the SDK payload (422)

- **Cause:** the route was typed with `V1QueryRequest`, a subclass of the direct-SQL model
  `SQLToolInput` (`sql` required, min length 10). The legacy route uses `QueryLoopRequest`
  (`scenario_id`, `seed`). The SDK sends `{scenario_id, seed}`, so every SDK call failed
  validation.
- **Fix:** new `V1InvestigateQueryRequest(QueryLoopRequest)` in `src/evident/api/models.py`,
  used by `v1_investigate_query`. `V1QueryRequest` now backs only `/v1/query`, which
  previously used the bare `QueryRequest` alias. That is the same model, so `/v1/query` is unchanged.
- **Reproduction before the fix:** `TestClient` against the real app returned legacy 200 and
  v1 **422** for `{"scenario_id": "sec-credential-task", "seed": 1337}`.

### Defect B — `/v1/investigate*` returned 500 for expected execution failures

- **Cause:** the v1 handlers called `run_in_threadpool` directly, without the legacy
  `TimeoutError`/`CapacityError`/`GenerationError` mapping, so these reached the generic
  500 handler.
- **Fix:** a single shared helper, `main._execute_sync(request, func, *args)`, runs the
  work in the threadpool and maps `TimeoutError`, `CapacityError` and `GenerationError` to
  504 `execution timed out`, 503 `tool capacity exhausted` and 502 `generation failed`.
  It is now used by all four routes: legacy `/investigate`, legacy `/investigate_query`,
  `/v1/investigate` and `/v1/investigate_query`. This replaces two duplicated legacy
  blocks. Details are fixed generic strings, so exception text is never returned. Any
  other exception still reaches the existing generic 500 handler.
- **Reproduction before the fix:** with a backend raising `GenerationError`, legacy
  returned **502** and v1 returned **500**.
- **Behavioural side effect on legacy routes (logging only):** legacy `/investigate_query` now
  also logs `execution timed out [<request id>]` on timeout, as `/investigate` already did.
  Status codes and bodies are unchanged; tests confirm this.

### Small clean-ups inside the same handlers

- Removed redundant state lower-casing from `v1_investigate` and `v1_investigate_query`.
  `_execution_payload` already emits the canonical lowercase state through `_outcome_status()`.
- `/v1/query` now reads the correlation id with `main._correlation_id(request)` (safe
  default `-`) instead of `request.state.correlation_id`.
- `POST /v1/runs` is typed `V1InvestigateRequest` (identical fields and validation to the
  previous `InvestigateRequest`).

## 2. Smaller inconsistencies — decisions

| Finding | Decision | Change |
|---|---|---|
| Cancel route: legacy `DELETE /runs/{id}`, v1 `DELETE /v1/runs/{id}/cancel` | **Owner approved aligning v1 with legacy** (v1 never released). | v1 is now `DELETE /v1/runs/{id}`; `/cancel` suffix removed (404); SDK `cancel_run` updated; `test_cancel_route_matches_legacy` |
| `/health`, `/arms` public; `/v1/health`, `/v1/arms` authenticated and rate-limited | Matches the Stage 4.4 documented intent ("every `/v1` route" protected); legacy `/health` remains the unauthenticated liveness probe. Loosening v1 would weaken security. | None; pinned by `test_health_and_arms_auth_contract` |
| `get_scenarios()` returns `{"data": [...]}` | **Owner approved returning a plain list** (SDK never released). | Returns `list[dict[str, Any]]`, identical to `GET /v1/scenarios`; asserted in the SDK contract test |
| `EvidentConnectionError.status_code == 0` | Changing to `None` or a new hierarchy breaks `except`/attribute users. | Docstring documents the `0` sentinel and the subclass caveat |
| Fake-clock test patched global `time.monotonic` and `time.sleep` | Test-only. The global patch leaked into every thread and library during the block. | Now patches only `evident.inference.reliability.time` with a namespace (fake `monotonic`/`sleep`, real `perf_counter`) |

## 3. Files changed

| File | Git state before 4.4.1 | Change |
|---|---|---|
| `src/evident/api/main.py` | modified (Stage 4.4) | `_execute_sync` helper; legacy investigate routes use it |
| `src/evident/api/models.py` | modified (Stage 4.4) | `V1InvestigateQueryRequest` added; docstrings |
| `src/evident/api/v1.py` | untracked (Stage 4.4) | Correct request models; shared error mapping; correlation-id helper; cancel route `DELETE /v1/runs/{id}` |
| `src/evident/sdk/client.py` | untracked (Stage 4.4) | Docstrings; `cancel_run` path; `get_scenarios()` returns a list |
| `tests/unit/test_inference_reliability.py` | modified (Stage 4.4) | Module-scoped fake clock |
| `tests/unit/test_api_versioning.py` | untracked (Stage 4.4) | Cancel test uses `DELETE /v1/runs/{id}` |
| `tests/integration/test_api_v1_contract.py` | **new** | 41 real-application contract tests |
| `docs/product/stage4_4_completion_report.md` | untracked (Stage 4.4) | Correction banner + section 5 |
| `docs/product/technical_debt_register.md` | tracked | Status review; D40–D48 appended |
| `docs/product/stage4_4_1_completion_report.md` | **new** | This report |
| `docs/product/stage4_4_1_independent_audit_report.md` | **new** | Independent read-only audit |

No changes to `experiments/`, `data/`, `.github/`, `pyproject.toml`, `uv.lock`, or any of the
125 CRLF-only tracked files (all of which are under `experiments/` and `data/`).

## 4. New integration tests (`tests/integration/test_api_v1_contract.py`)

All tests use the real FastAPI app (`create_app` + `TestClient`, fixture backend, temp DB).
The SDK tests replace the SDK's `httpx.Client` with the `TestClient`, so SDK calls go through
real routing, validation, auth and handlers. No HTTP responses are mocked.

| Test | Cases | Covers |
|---|---|---|
| `test_v1_investigate_query_accepts_legacy_contract` | 1 | Defect A success, default seed |
| `test_investigate_query_validation_matches_legacy` | 8 | Missing/empty id, bad seed, SQL-shaped body → 422 on legacy and v1 |
| `test_unknown_scenario_is_404_on_both_versions` | 2 | 404 parity |
| `test_investigate_query_legacy_and_v1_are_equivalent` | 1 | Same trace, metrics (ex-latency), execution keys and state |
| `test_execution_errors_map_identically` | 16 | 504/503/502/500 on all four routes; generic body; no exception text leaked; security headers |
| `test_real_backend_generation_failure_is_502` | 4 | Defect B through a real failing backend, no patching |
| `test_real_execution_deadline_is_504` | 4 | Real `TIMED_OUT` outcome (slow backend, 0.2 s deadline) → 504 on all four routes, no patching |
| `test_sdk_full_contract_against_real_app` | 1 | All 10 SDK methods against the real app, including `get_run_trace` on a completed run |
| `test_sdk_surfaces_real_api_errors` | 1 | `EvidentAPIError` status/detail/request_id for 404, 502, 400 |
| `test_sdk_api_key_against_real_auth` | 1 | SDK key accepted; wrong key → 401, key not leaked |
| `test_health_and_arms_auth_contract` | 1 | Pinned auth contract |
| `test_cancel_route_matches_legacy` | 1 | v1 and legacy cancel parity (200, same keys, 404 unknown); old `/cancel` path → 404 |

Result: **41 passed** (exit 0). The two timing-sensitive tests, the real-deadline test and
the SDK run-to-completion test, passed in 5 of 5 repeated runs. `CapacityError` → 503 is
covered only by patching the execution-service method. The request still goes through real
routing and handlers, but no real capacity exhaustion is driven end to end.

The file filters one harness-only warning. Starlette's `TestClient` warns when it is given a
`timeout`, and the SDK always forwards one.

The fix was confirmed against the original defects. Before the fix, the same requests
returned 422 (Defect A) and 500 (Defect B). After the fix, the tests assert 200, and 502/504.

## 5. Validation (project `.venv`, CPython 3.12.13; run from repository root)

| Command | Result | Exit |
|---|---|---|
| `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` | **318 passed**, 1 warning | 0 |
| `… pytest … tests/integration/test_api_v1_contract.py` | 41 passed, 1 warning | 0 |
| Focused: contract + `test_api_versioning` + `test_sdk` + `test_inference_reliability` + `test_api` + `test_api_reliability` | 87 passed | 0 |
| `.venv\Scripts\ruff.exe format --check --no-cache src tests` | 91 files already formatted | 0 |
| `.venv\Scripts\ruff.exe check --no-cache src tests` | All checks passed | 0 |
| `uv lock --check` | Resolved 88 packages | 0 |
| `.venv\Scripts\pip-audit.exe --skip-editable` | `diskcache 5.6.3` PYSEC-2026-2447 (reported twice), no fix version | 1 |

The suite went from 277 to 318 tests: +41 new and none removed. The focused run (87) was
taken before the 4 audit follow-up tests were added. The single remaining
warning is the existing `StarletteDeprecationWarning` (httpx → httpx2) raised when
`fastapi.testclient` is imported.

## 6. Known limitations and remaining debt

- **Security:** `diskcache 5.6.3` / PYSEC-2026-2447 is **unresolved**. EVIDENT is **NOT
  SECURITY-CLEARED**.
- **Owner decisions:** D42 (cancel route) and D44 (`get_scenarios()` shape) were decided by
  the owner and implemented as pre-release contract changes. See section 7.
- **Git and CI:** Git is not installed on the development machine. Stages 1–4.3 are local
  commits that have not been pushed, Stage 4.4/4.4.1 is uncommitted, and CI has never run (D45).
- **Thread pool:** timeouts remain cooperative (D17, D37, D39). A timed-out investigation
  keeps its worker thread until the call returns.
- **Line endings:** the 125 CRLF-only differences are all in protected paths. They should be
  re-checked once Git is available.

> **Post-report update (2026-12-02).** The Git and CI limitation above is closed. Git for Windows
> (PortableGit) was installed; Stage 4.4/4.4.1 was committed as `a0fee10` and pushed with the
> earlier stage commits. The first CI runs failed on a missing optional import, fixed in `77e0bcf`;
> CI has been green since, including run #4 for `1b6f1b9`. The line-ending differences were
> re-checked with Git: they are working-copy CRLF conversions only (`core.autocrlf=true`) with no
> content change. Security status is unchanged: **NOT SECURITY-CLEARED**.

## 7. Owner-approved contract changes (after audit verdict A)

The owner approved two contract changes after the audit verdict. Both affect only the `/v1`
API and the SDK, neither of which has ever been released or committed. Legacy routes are
unchanged.

| Change | Before | After |
|---|---|---|
| v1 cancel route | `DELETE /v1/runs/{id}/cancel` | `DELETE /v1/runs/{id}`, same as legacy; old path → 404 |
| SDK `get_scenarios()` | `dict`: `{"data": [...]}` | `list[dict]`, identical to the `GET /v1/scenarios` body |

Validation after these changes:

| Command | Result | Exit |
|---|---|---|
| Focused: contract + `test_api_versioning` + `test_sdk` | 58 passed | 0 |
| Full pytest | 318 passed, 1 warning | 0 |
| `ruff format --check --no-cache src tests` | 91 files already formatted | 0 |
| `ruff check --no-cache src tests` | All checks passed | 0 |
| `uv lock --check` | Resolved 88 packages | 0 |
| `pip-audit --skip-editable` | `diskcache 5.6.3` PYSEC-2026-2447 | 1 |

The independent re-check of this change is recorded in section 8 of the audit report.
