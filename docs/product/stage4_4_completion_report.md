# EVIDENT Stage 4.4 completion report — SDK, API Versioning & Developer Integration Experience

Date: 2026-12-02

> **Stage 4.4.1 correction (2026-12-02).** After this report was written, a state-recovery
> probe against the real application found two material defects that this report and its
> validation did not detect: (1) `POST /v1/investigate_query` used the direct-SQL body model
> and rejected the SDK payload with 422; (2) `/v1/investigate` and `/v1/investigate_query`
> returned 500 instead of the legacy 504/503/502 mapping. Both are fixed in Stage 4.4.1. See
> section 5 below and `stage4_4_1_completion_report.md`. Statements in sections 1–4 that
> say `V1QueryRequest` backs `/v1/investigate_query`, or that `/v1` has identical behaviour
> to legacy, were inaccurate when written and are superseded by section 5.

Scope: Stage 4.4 completion only. Documents and validates the already-implemented versioned API and lightweight Python SDK. No commit, push, dependency, API-contract, workflow, or historical research change. Phases 10–13 artifacts and protected paths (`experiments/`, `data/`, `.github/`) were not modified.

## 1. What was implemented (pre-existing, now validated)

Stage 4.4 was substantially implemented before this task. This report documents it, fixes one validation defect, completes the developer documentation, and runs the full validation gate.

### A. API versioning

**Files:** `src/evident/api/v1.py`, `src/evident/api/main.py`, `src/evident/api/models.py`, `src/evident/api/security.py`, `src/evident/api/jobs.py`.

A versioned router is mounted under `/v1` in `create_app()`:

```python
from evident.api.v1 import router as v1_router

application.include_router(v1_router)
```

The `/v1` router applies the same protections as the legacy routes:
- `protected = [Depends(require_api_key), Depends(enforce_rate_limit)]` on every `/v1` route.
- API-key authentication (`X-API-Key` or `Authorization: Bearer`), constant-time comparison, opt-in (disabled by default for loopback dev).
- Per-identity single-process sliding-window rate limiting (`429` + `Retry-After`).
- Security headers and `X-Request-ID` correlation ids applied by `api/main.py` middleware.

**Versioned endpoints:**
- `GET /v1/health` → `V1Health`
- `GET /v1/arms` → `V1Arms`
- `GET /v1/scenarios`
- `POST /v1/investigate` → `V1InvestigateResponse`
- `POST /v1/investigate_query` → `V1InvestigateResponse`
- `POST /v1/query`
- `POST /v1/runs` (202) → `V1RunCreateResponse`
- `GET /v1/runs/{run_id}` → `V1Run`
- `GET /v1/runs/{run_id}/trace` → `V1RunTrace`
- `DELETE /v1/runs/{run_id}/cancel` → `V1CancelResponse` *(changed to `DELETE /v1/runs/{run_id}` in Stage 4.4.1; see section 5)*

**Request/response schemas** (`src/evident/api/models.py`): `V1InvestigateRequest`, `V1QueryRequest`, `V1InvestigateResponse`, `V1Run`, `V1RunCreateResponse`, `V1RunTrace`, `V1CancelResponse`, `V1Health`, `V1Arms`. `V1InvestigateRequest` and `V1QueryRequest` inherit validation from the legacy `InvestigateRequest`/`QueryRequest` (`extra="forbid"`).

**No duplicated business logic:** `/v1` handlers delegate to the same `main._investigate`, `main._investigate_query`, `main._run_engine`, and `RunManager` used by the legacy unversioned endpoints. The legacy routes remain fully operational (`/health`, `/scenarios`, `/investigate`, `/investigate_query`, `/query`, `/runs`, `/runs/{id}`, `/runs/{id}/trace`, `DELETE /runs/{id}`, `/arms`).

**Canonical status representation:** lifecycle status is serialized in lowercase canonical form (`"completed"`, `"failed"`, `"cancelled"`, `"timed_out"`) via `_outcome_status()`, shared by `/runs`, `_execution_payload` (legacy), and the `/v1` router. Legacy and versioned endpoints now expose the same representation.

**Compatibility and deprecation policy:** unversioned endpoints are preserved during the compatibility period; `/v1` is the stable versioned contract. No removal timeline is enforced in code; consumers should migrate to `/v1` at their own pace. There is no automated deprecation schedule or sunset header implemented — this is a documented limitation, not a guarantee.

### B. Lightweight Python SDK

**File:** `src/evident/sdk/client.py`.

The SDK is part of the `evident` package (no separate distribution). It imports without a running server and depends only on `httpx`, already a project dependency.

**`EvidentClient(base_url="http://127.0.0.1:8000", *, api_key=None, timeout=30.0)`:**
- Base URL configuration (trailing slash stripped).
- Secure API-key configuration: key sent only in `X-API-Key` request header; redacted in `__repr__` (`api_key=***`); never included in exceptions, logs, or serialization.
- Configurable per-request and default timeouts.

**Methods:**
- `investigate(scenario_id, *, arm="coverage_verification", seed=1337, timeout=None)` → `POST /v1/investigate`
- `investigate_query(scenario_id, *, seed=1337, timeout=None)` → `POST /v1/investigate_query`
- `query(sql, scenario_id, *, timeout=None)` → `POST /v1/query`
- `create_run(scenario_id, *, arm="coverage_verification", seed=1337, timeout=None)` → `POST /v1/runs` (202), returns `{"run_id", "status"}`
- `get_run(run_id, *, timeout=None)` → `GET /v1/runs/{run_id}`
- `get_run_trace(run_id, *, timeout=None)` → `GET /v1/runs/{run_id}/trace`
- `cancel_run(run_id, *, timeout=None)` → `DELETE /v1/runs/{run_id}/cancel` *(now `DELETE /v1/runs/{run_id}`; Stage 4.4.1)*
- `get_scenarios(*, timeout=None)` → `GET /v1/scenarios` *(returns a plain list since Stage 4.4.1)*
- `get_health(*, timeout=None)` → `GET /v1/health`
- `get_arms(*, timeout=None)` → `GET /v1/arms`

**Error handling (consistent):**
- `EvidentAPIError(status_code, detail, request_id, body)` — non-2xx responses; parses `detail`/`request_id` from the API body; never leaks the API key in `str()` or `repr()`.
- `EvidentConnectionError(EvidentAPIError)` — API unreachable.
- `EvidentTimeoutError(EvidentConnectionError)` — request timeout.

**Retry behavior:** No hidden retries are performed. Non-idempotent calls such as `POST /investigate` and `POST /v1/runs` are not duplicated automatically. Timeouts and connection failures are raised explicitly. Retry/backoff is a server-side concern (`ReliableInferenceBackend` for inference, `ToolExecutor` for tools), not the SDK.

**Context manager:** `EvidentClient` supports `with` (`__enter__`/`__exit__`) and an explicit `close()`.

### C. Developer documentation (this report)

This report serves as the Stage 4.4 developer documentation. Topics covered: SDK installation, usage example, authentication, run lifecycle, error handling, timeout behavior, retry behavior, versioned/legacy compatibility, deprecation policy, local development setup, supported features and limitations.

## 2. Validation results

Run against the project `.venv` (CPython 3.12.13, uv-managed), from the repository root:

| Check | Result | Exit |
|-------|--------|------|
| `pytest -q` (full suite) | **277 passed** | 0 |
| Focused: `tests/unit/test_api_versioning.py` | 8 passed | 0 |
| Focused: `tests/unit/test_inference_reliability.py` | 20 passed | 0 |
| Focused: `tests/unit/test_sdk.py` | 9 passed | 0 |
| `ruff format --check .` | 217 files already formatted | 0 |
| `ruff check .` | All checks passed | 0 |
| `uv lock --check` | Resolved 88 packages | 0 |
| `pip-audit` | **2 findings**: `diskcache 5.6.3`, `PYSEC-2026-2447`, no fix | 1 |

The `diskcache` advisory remains visible and unsuppressed. EVIDENT is **NOT SECURITY-CLEARED**.

### Defect fixed during this task

`tests/unit/test_api_versioning.py::test_versioned_investigate_matches_legacy` failed because the legacy `_execution_payload` serialized lifecycle `state` as the raw enum value (`"COMPLETED"`) while `/v1` lowercased it (`"completed"`). Fixed `src/evident/api/main.py:_execution_payload` to use the shared `_outcome_status()` helper, so legacy and `/v1` both emit canonical lowercase status. Four integration tests in `tests/integration/test_api_reliability.py` that asserted the old uppercase legacy representation were updated to the corrected canonical lowercase form.

## 3. Supported features and limitations

**Supported:**
- Versioned (`/v1`) and legacy (unversioned) API with identical business logic.
- Optional API-key authentication and per-key rate limiting on both.
- Bounded async run submission (`POST /runs` → 202), polling, owner-scoped run and trace retrieval, cancellation.
- Trace retrieval from the local `TraceStore` (owner-scoped; no run-listing endpoint).
- Lightweight synchronous SDK with secure key handling, configurable timeouts, and explicit error classes.
- No hidden client-side retries.

**Limitations (documented, not resolved here):**
- SDK is synchronous; the async run lifecycle is server-side and polled via `get_run`.
- No public run-listing endpoint; trace discovery requires a known run ID.
- Rate limiting and job state are single-process/in-memory; `EVIDENT_API_WORKERS>1` with rate limiting is rejected at startup.
- No OpenAPI client generation, pagination, webhook streaming, or OTel.
- No automated deprecation schedule or sunset headers for the compatibility period.
- `diskcache 5.6.3` / `PYSEC-2026-2447` unresolved; not security-cleared; loopback-only default.

## 4. Preservation

- `experiments/`, `data/`, and `.github/` were not modified.
- Historical research results, frozen thresholds, manifests, and hashes preserved.
- No dependencies added, removed, or changed.
- No commits, pushes, branches, rebases, or amends performed.

## 5. Stage 4.4.1 corrections (current contract)

- `POST /v1/investigate_query` body is `V1InvestigateQueryRequest` (subclass of the legacy
  `QueryLoopRequest`): `scenario_id` (required, 1–128 chars), `seed` (default 1337); extra
  fields rejected with 422. `V1QueryRequest` backs only `POST /v1/query`.
- `/investigate`, `/investigate_query`, `/v1/investigate`, `/v1/investigate_query` share
  `main._execute_sync`: `TimeoutError` → 504 `execution timed out`, `CapacityError` → 503
  `tool capacity exhausted`, `GenerationError` → 502 `generation failed`, anything else →
  generic 500 `internal server error`. Exception messages are never returned.
- Run creation (`POST /v1/runs`) now uses `V1InvestigateRequest` (identical validation).
- Documented, intentionally unchanged: legacy `/health` and `/arms` are public, all `/v1`
  routes require the key when keys are configured; `EvidentConnectionError.status_code == 0`
  means no HTTP response was received.
- Owner-approved pre-release contract changes (v1 had never been released or committed):
  v1 cancel is now `DELETE /v1/runs/{run_id}`, matching legacy `DELETE /runs/{run_id}`. The
  `/cancel` suffix is removed and returns 404. SDK `get_scenarios()` now returns the
  scenario list as sent by `GET /v1/scenarios`, instead of `{"data": [...]}`.
- The SDK is now covered by real-application contract tests
  (`tests/integration/test_api_v1_contract.py`), not only mocked responses.
- Validation figures for 4.4.1 are in `stage4_4_1_completion_report.md`; section 2 above
  records the earlier Stage 4.4 run and is kept for history.
