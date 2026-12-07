# Stage 1 completion report — Secure API Engineering

Date: 2026-11-29
Scope: Stage 1 only (API hardening). Phases 10–13 artifacts, results, manifests, reports and hashes preserved. No commit, push, visibility change, or remote change performed. No application architecture rewrite.

## 1. Changes made
- **API-key authentication (opt-in, off by default).** New `APIKeyAuthenticator` verifies a key presented via `X-API-Key` or `Authorization: Bearer`, using `secrets.compare_digest` (constant time). When no keys are configured the API keeps the historical loopback/no-auth behavior, so existing clients and tests are unaffected.
- **Authorization boundaries.** Protected endpoints (`/scenarios`, `/investigate`, `/investigate_query`, `/query`, `/runs`, `/runs/{id}`) require a valid key when auth is enabled. `/health` and `/arms` remain public for monitoring.
- **Rate limiting (opt-in, off by default).** Thread-safe per-identity sliding-window limiter (API key, else client IP) returns `429` with `Retry-After`.
- **Request validation & safe errors.** `extra="forbid"` request models retained; oversized bodies (`EVIDENT_MAX_REQUEST_BYTES`) rejected with `413`; validation failures return a generic `422`; unexpected exceptions return a generic `500` and are logged server-side without leaking internals.
- **Security headers.** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`.
- **Asynchronous handling.** Endpoints are `async`; blocking agent/SQL work runs via `run_in_threadpool`, so long generations no longer block the event loop. Existing synchronous endpoints keep the same paths and response shapes.
- **Async job model.** `POST /runs` (202) starts an investigation in the background; `GET /runs/{id}` returns `pending|running|completed|failed` plus the result. Process-local in-memory store (durable store is future work).
- **Secure configuration.** New settings read from environment only (`EVIDENT_API_KEYS`, `EVIDENT_RATE_LIMIT_PER_MINUTE`, `EVIDENT_MAX_REQUEST_BYTES`); no secrets are hardcoded or logged.

## 2. Files modified / added
Modified:
- `src/evident/config/settings.py` — security settings + comma/JSON `api_keys` parser.
- `src/evident/api/main.py` — async endpoints, auth/rate-limit deps, security headers, error handlers, `/runs` endpoints.
- `README.md` — API security section, capabilities, security status.

Added:
- `src/evident/api/security.py` — authenticator, rate limiter, dependencies, identity helper.
- `src/evident/api/jobs.py` — `RunManager` async job store.
- `tests/security/test_api_security.py` — 7 security tests.
- `tests/integration/test_api_jobs.py` — 3 job tests.
- `docs/product/stage1_completion_report.md` — this report.

## 3. Security controls implemented
| Control | Status |
|---|---|
| API-key authentication (constant-time) | Implemented, opt-in |
| Authorization on protected endpoints | Implemented |
| Per-identity rate limiting + `Retry-After` | Implemented, opt-in |
| Request body size limit (413) | Implemented |
| Generic validation (422) and internal (500) errors | Implemented |
| Security response headers | Implemented |
| Async execution (no event-loop blocking) | Implemented |
| Secrets from env only, never logged | Implemented |
| Security-focused automated tests | Implemented (10 tests) |

## 4. Tests and exact results
- Focused (security + jobs + api): `13 passed, 3 warnings` (warnings were deprecated Starlette constants; replaced with stable numeric codes; final focused run clean).
- Full suite: `pytest -q` → **109 passed, 1 warning** (known Starlette/httpx TestClient deprecation). Baseline was 99; +10 new tests.
- Ruff format: `ruff format src tests` → 5 files reformatted; `ruff format --check src tests` → **60 files already formatted (PASS)**.
- Ruff lint: `ruff check src tests` → **All checks passed (PASS)**.
- Lockfile: `uv lock --check` → **Resolved 88 packages, up to date (PASS)**.
- Dependency audit: `pip-audit` → **2 findings in 1 package** (`diskcache 5.6.3`, PYSEC-2026-2447 / CVE-2025-69872, `fix_versions: []`) — known, unresolved, **not suppressed**.

## 5. Known limitations and unresolved vulnerabilities
- **NOT SECURITY-CLEARED.** `diskcache 5.6.3` (transitive via `llama-cpp-python 0.3.38`) has no fixed release; advisory remains open. The direct llama.cpp path does not build a disk cache, but the package is installed.
- Auth is **off by default**; production exposure requires configuring `EVIDENT_API_KEYS` and terminating TLS in front of the app (no TLS in-process).
- Rate limiter and job store are **process-local/in-memory**; no multi-worker or durable state.
- No RBAC, audit log, or per-key quotas/expiry yet.
- `POST /runs` result is only retrievable while the process lives.
- CI not executed end-to-end on a remote (no push authorized); `workflow` OAuth scope is a **deferred, documented limitation** (see below).

## 6. Deferred `workflow` OAuth permission
The active GitHub CLI OAuth token has scopes `gist, read:org, repo` but **not `workflow`** (the fresh login requested default scopes). This does not affect Stage 1 local work or pushes that do not touch `.github/workflows/*`. It is documented as a known limitation; no further device flow was initiated per instruction.

## 7. Preservation
- No Phase 10–13 result, manifest, report, or hash was modified. A test side-effect that touched `experiments/results/llama_smoke.json` was reverted with `git checkout --` to preserve the historical artifact.
- `.gitignore` unchanged; no artifacts deleted.

## 8. Git status (no commit/push)
```
 M README.md
 M src/evident/api/main.py
 M src/evident/config/settings.py
?? src/evident/api/jobs.py
?? src/evident/api/security.py
?? tests/integration/test_api_jobs.py
?? tests/security/test_api_security.py
```
HEAD remains `1787106d4c59e9063432f7b3c41d7b474b572ae7` (unchanged). Nothing committed or pushed.

## 9. Remaining work (future stages)
- Stage 2: structured logging, metrics, `TraceStore`.
- Stage 3: tool registry + per-tool timeout/retry.
- Stage 4: step-based agent runtime.
- Stage 5: evidence/verification ports.
- Stage 6: DB migrations, load/soak test, API reference, contribution guide.
- Security follow-ups: TLS termination, secret manager integration, per-key quotas/expiry, audit log, resolve `diskcache` advisory when a fix exists.

Stage 1 is complete. Stage 2 not started.