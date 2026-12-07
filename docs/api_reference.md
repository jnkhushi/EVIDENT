# EVIDENT API and Python SDK reference

Version: 0.1.0 (pre-release). Source of truth: `src/evident/api/main.py`, `src/evident/api/v1.py`,
`src/evident/api/models.py`, `src/evident/sdk/client.py`. The pinned contract tests are
`tests/integration/test_api_v1_contract.py`.

> **Not security-cleared.** The API is designed for loopback use. Authentication is opt-in and
> off by default. See [Security](#security-notes).

## Running the API

```bash
uv run evident-api            # serves http://127.0.0.1:8000 (EVIDENT_API_HOST / EVIDENT_API_PORT)
```

Interactive OpenAPI documentation is served by FastAPI at `/docs`, and the schema at
`/openapi.json`. The default backend is the deterministic `fixture` backend
(`EVIDENT_BACKEND=fixture`), which needs no model; use `llama` with a local GGUF for real
inference.

## Conventions

- **Versioning.** All supported routes live under `/v1`. The unversioned legacy routes remain for
  backward compatibility and share the same implementation (see [Legacy routes](#legacy-routes)).
- **Authentication.** When `EVIDENT_API_KEYS` is set, every `/v1` route requires a key, sent as
  `X-API-Key: <key>` or `Authorization: Bearer <key>`. Keys are compared in constant time.
  Without keys configured, requests run as the principal `local`.
- **Ownership.** Runs and traces belong to the principal that created them (a SHA-256 of the key,
  never the raw key). Another principal's run returns `404`, not `403`.
- **Rate limiting.** When `EVIDENT_RATE_LIMIT_PER_MINUTE` > 0, excess requests get `429` with a
  `Retry-After` header. The limiter is in-memory and single-process.
- **Request IDs.** Every response carries `X-Request-ID`. Error bodies repeat it.
- **Errors.** Error bodies have one shape, and never contain stack traces or exception messages
  from generation:

  ```json
  {"detail": "generation failed", "request_id": "3f2a9c..."}
  ```

- **Request bodies** are JSON, limited to `EVIDENT_MAX_REQUEST_BYTES` (default 65536). Unknown
  fields are rejected.

## Status codes

| Code | Meaning | Typical `detail` |
|---|---|---|
| 200 | Success | — |
| 202 | Run accepted (`POST /v1/runs`) | — |
| 400 | SQL rejected by the read-only query policy, or invalid `Content-Length` | policy message |
| 401 | Auth enabled and key missing or invalid (`WWW-Authenticate: ApiKey`) | `invalid or missing API key` |
| 404 | Unknown scenario, unknown or foreign run, or trace unavailable | `unknown scenario_id`, `unknown run_id`, `trace not available` |
| 413 | Body larger than `EVIDENT_MAX_REQUEST_BYTES` | `request body too large` |
| 422 | Request validation failed | `validation error` |
| 429 | Rate limit exceeded (`Retry-After` header) | `rate limit exceeded` |
| 500 | Unexpected server error | `internal server error` |
| 502 | Generation failed, or a synchronous run ended failed or cancelled | `generation failed` |
| 503 | Tool capacity or job queue exhausted | `tool capacity exhausted`, `job queue is full` |
| 504 | Execution deadline or SQL query timeout reached | `execution timed out`, `query timed out` |

## `/v1` endpoints

All `/v1` routes require the API key when auth is enabled, and are rate-limited when the limiter
is on.

| Method | Path | Body | Success | SDK method |
|---|---|---|---|---|
| GET | `/v1/health` | — | 200 `{"status": "ok"}` | `get_health()` |
| GET | `/v1/arms` | — | 200 `{"arms": [...]}` | `get_arms()` |
| GET | `/v1/scenarios` | — | 200 list of scenarios | `get_scenarios()` |
| POST | `/v1/investigate` | `scenario_id`, `arm?`, `seed?` | 200 investigation result | `investigate()` |
| POST | `/v1/investigate_query` | `scenario_id`, `seed?` | 200 investigation result | `investigate_query()` |
| POST | `/v1/query` | `sql`, `scenario_id` | 200 query result | `query()` |
| POST | `/v1/runs` | `scenario_id`, `arm?`, `seed?` | 202 `{"run_id", "status": "pending"}` | `create_run()` |
| GET | `/v1/runs/{run_id}` | — | 200 run record | `get_run()` |
| GET | `/v1/runs/{run_id}/trace` | — | 200 `{"run_id", "trace"}` | `get_run_trace()` |
| DELETE | `/v1/runs/{run_id}` | — | 200 `{"run_id", "status"}` | `cancel_run()` |

### Request fields

| Field | Type | Rules | Default |
|---|---|---|---|
| `scenario_id` | string | 1–128 characters; must be a loaded scenario, else 404 | required |
| `arm` | string | one of `baseline`, `structured`, `coverage`, `coverage_verification` | `coverage_verification` |
| `seed` | integer | — | `1337` |
| `sql` | string | 10–8192 characters; a single read-only `SELECT`/`WITH` over the `evidence` table | required |

The bundled synthetic dataset (`data/synthetic`) provides six scenarios: `sec-credential-task`,
`sec-lateral-admin`, `sec-staging-transfer`, `sql-scan-stats`, `sql-policy-fallback`,
`sql-join-duplicates`.

### Response shapes

**Scenario** (`GET /v1/scenarios` items): `scenario_id`, `domain` (`security` or `sql`),
`question`, `evidence_count`. Gold answers and evidence metadata are never exposed.

**Investigation result** (`/v1/investigate`, `/v1/investigate_query`):

| Key | Content |
|---|---|
| `trace` | The `InvestigationTrace`: `scenario_id`, `arm`, `steps` (tool calls), `observed_evidence_ids`, `generations`, `raw_output(s)`, `output` (conclusion, claims, dismissals, timeline), `schema_valid`, `coverage`, `verification`, `repair_attempts` |
| `metrics` | Per-run metrics such as `coverage_rate`, `attribution_accuracy`, `citation_precision`, `citation_recall`, `answer_correct`, token counts |
| `execution` | `execution_id`, `agent`, `state` (`completed`), `error`, `events`, `request_id`, `duration_ms`, `metrics`, `trace_persisted`, `trace_error`, evidence-id lists, `dropped_events` |

A synchronous investigation that ends `timed_out` returns 504; one that ends `failed` or
`cancelled` returns 502.

**Query result** (`/v1/query`): `columns`, `rows`, `row_count`, `truncated`, `latency_ms`,
`evidence_ids`.

**Run record** (`GET /v1/runs/{run_id}`): `run_id`, `owner`, `status`, `scenario_id`, `arm`,
`seed`, `created_at` (Unix seconds), `result` (when finished), `error`, `trace_written`.

### Run lifecycle

```text
POST /v1/runs ──► pending ──► running ──► completed
                     │           ├──────► failed      (error: "timeout", "failed", ...)
                     │           └──────► cancelled
                     └──(cancel)────────► cancelled
```

- `DELETE /v1/runs/{run_id}` on a `pending` run returns `cancelled` immediately.
- On a `running` run it returns `cancelling`. Cancellation is cooperative: it is observed at step
  boundaries, between query-loop iterations and around tool and model calls. A blocking model or
  tool call cannot be interrupted, so poll `GET /v1/runs/{run_id}` until the status is terminal.
- On a finished run it returns the existing terminal status.
- Finished runs are kept for `EVIDENT_JOB_TTL_SECONDS` (default 3600) in memory; they do not
  survive a restart. Persisted traces are kept under `EVIDENT_TRACE_STORE_DIR` subject to the
  retention settings.

## Python SDK

`evident.sdk` is a small synchronous client over `httpx`. It is importable without a running
server, performs **no automatic retries** (so non-idempotent calls are never duplicated), and never
includes the API key in exceptions or `repr`.

```python
import time

from evident.sdk import EvidentAPIError, EvidentClient, EvidentConnectionError

with EvidentClient("http://127.0.0.1:8000", api_key=None, timeout=30.0) as client:
    print(client.get_health())                       # {"status": "ok"}
    scenarios = client.get_scenarios()               # list[dict]

    result = client.investigate("sec-credential-task", arm="coverage_verification")
    print(result["metrics"])

    run = client.create_run("sql-join-duplicates", arm="structured")
    while (status := client.get_run(run["run_id"])["status"]) in {"pending", "running"}:
        time.sleep(0.5)
    print(status, client.get_run_trace(run["run_id"])["trace"].keys())

try:
    EvidentClient("http://127.0.0.1:9").get_health()
except EvidentConnectionError as exc:              # transport failure: status_code == 0
    print("unreachable:", exc)
except EvidentAPIError as exc:                     # HTTP error status
    print(exc.status_code, exc.detail, exc.request_id)
```

### Methods

All methods accept a keyword-only `timeout` (seconds) that overrides the client default.

| Method | Returns |
|---|---|
| `get_health()` | `dict` |
| `get_arms()` | `dict` (`{"arms": [...]}`) |
| `get_scenarios()` | `list[dict]` (`[]` if the server returns a non-list body) |
| `investigate(scenario_id, *, arm="coverage_verification", seed=1337)` | `dict` |
| `investigate_query(scenario_id, *, seed=1337)` | `dict` |
| `query(sql, scenario_id)` | `dict` |
| `create_run(scenario_id, *, arm="coverage_verification", seed=1337)` | `dict` (`run_id`, `status`) |
| `get_run(run_id)` | `dict` |
| `get_run_trace(run_id)` | `dict` (`run_id`, `trace`) |
| `cancel_run(run_id)` | `dict` (`run_id`, `status`) |
| `close()` | closes the HTTP client; also used by `with` |

### Exceptions

| Exception | When | Attributes |
|---|---|---|
| `EvidentAPIError` | The API returned a status ≥ 400 | `status_code`, `detail`, `request_id`, `body` |
| `EvidentConnectionError` (subclass of `EvidentAPIError`) | No HTTP response was received | `status_code` is `0` (a sentinel), `request_id` is `None` |
| `EvidentTimeoutError` (subclass of `EvidentConnectionError`) | The request timed out | as above |

Because the connection errors subclass `EvidentAPIError`, a single `except EvidentAPIError` also
catches transport failures; catch `EvidentConnectionError` first to tell them apart.

## Legacy routes

The unversioned routes predate `/v1` and remain for compatibility. They share the `/v1`
implementation and error mapping, with two documented differences:

| Legacy route | `/v1` equivalent | Difference |
|---|---|---|
| `GET /health` | `GET /v1/health` | Legacy is **public** (for probes); `/v1` requires the key and is rate-limited |
| `GET /arms` | `GET /v1/arms` | Legacy is **public**; `/v1` requires the key and is rate-limited |
| `GET /scenarios`, `POST /investigate`, `POST /investigate_query`, `POST /query`, `POST /runs`, `GET /runs/{id}`, `GET /runs/{id}/trace`, `DELETE /runs/{id}` | same path under `/v1` | none |

New integrations should use `/v1` or the SDK.

## Configuration

Settings are read from `EVIDENT_*` environment variables or a `.env` file
(`src/evident/config/settings.py`). The API-relevant ones:

| Variable | Default | Purpose |
|---|---|---|
| `EVIDENT_API_HOST` / `EVIDENT_API_PORT` | `127.0.0.1` / `8000` | Bind address. A non-loopback host without API keys is refused at startup |
| `EVIDENT_API_KEYS` | empty (auth off) | JSON list or comma-separated keys. Startup fails for a key shorter than the minimum or made of one repeated character. **Refused in production** (since Stage 3C): use `EVIDENT_API_KEY_SHA256` or `EVIDENT_API_KEYS_FILE` |
| `EVIDENT_API_KEY_MIN_LENGTH` | `8` | Minimum accepted key length |
| `EVIDENT_RATE_LIMIT_PER_MINUTE` | `0` (off) | Requests per identity per 60 s |
| `EVIDENT_API_WORKERS` | `1` | Must be `1`. Values above 1 are refused at startup in every profile (Stage 3C): the setting was never passed to the server, and jobs, rate limits and tool workers are per-process |
| `EVIDENT_MAX_REQUEST_BYTES` | `65536` | Request body limit |
| `EVIDENT_BACKEND` | `fixture` | `fixture`, `llama` or `ollama`. Production refuses `llama` (diskcache advisory) and `fixture` (canned test responses) |
| `EVIDENT_JOB_MAX_CONCURRENT` / `EVIDENT_JOB_QUEUE_LIMIT` | `4` / `16` | Async run capacity |
| `EVIDENT_JOB_TIMEOUT_SECONDS` | `300` | Upper bound for a run |
| `EVIDENT_EXECUTION_DEADLINE_SECONDS` | `300` | Deadline for one execution (must be ≤ job timeout) |
| `EVIDENT_TOOL_TIMEOUT_SECONDS` | `30` | Per-attempt SQL tool timeout (must be ≤ execution deadline) |
| `EVIDENT_TRACE_STORE_DIR` | `var/traces` | Persisted trace location |

The dashboard uses `EVIDENT_API_URL` (default `http://127.0.0.1:8000`) and `EVIDENT_API_KEY`.

## Security notes

- EVIDENT is **NOT SECURITY-CLEARED**. The transitive dependency `diskcache 5.6.3` is affected by
  PYSEC-2026-2447 / CVE-2025-69872 with no fixed release. EVIDENT never creates a diskcache store
  or attaches a llama.cpp prompt cache; `LlamaCppBackend` enforces this and fails closed, and
  `tests/security/test_no_disk_cache.py` guards it.
- Authentication is off by default. Configure `EVIDENT_API_KEYS` and terminate TLS at a reverse
  proxy before any non-loopback exposure. Forwarded client-IP headers are ignored.
  *Correction (Phase 2, `hardening/v0.2.0`):* the sentence above was incomplete. The app object
  ignored them, but `evident-api` ran uvicorn with its default proxy handling, which trusted
  `X-Forwarded-For` from loopback peers. `main()` now disables that, and `X-Forwarded-For` is
  read only when the direct peer is listed in `EVIDENT_TRUSTED_PROXIES`.
- Timeouts are cooperative: a blocking model or tool call cannot be force-killed in-process.
  *Phase 2:* with `EVIDENT_TOOL_ISOLATION=process` (the default on `hardening/v0.2.0`) SQL tool
  calls run in a worker process that is killed on timeout or cancel. llama.cpp inference is
  still in-process and cooperative.
