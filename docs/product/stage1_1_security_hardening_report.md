# Stage 1.1 completion report — Security Hardening

Date: 2026-11-29
Scope: Stage 1.1 only. Fixes the Critical/High/Medium findings from the independent Stage 1 audit. Phases 10–13 artifacts, results, manifests, reports and hashes preserved byte-for-byte. No commit, push, visibility change, or remote change. No `.github/workflows/` changes. No Stage 2 work.

> **Correction (2026-12-04, Phase 2 of the production-readiness program, branch `hardening/v0.2.0`).** This report says forwarded client-IP headers are "always ignored". That held for the FastAPI app (and for `TestClient`, which the test `test_forwarded_ip_header_is_ignored` uses), but not for the real server: `evident-api` (`main()`) started uvicorn with its default `proxy_headers=True` and `forwarded_allow_ips` of `127.0.0.1`, so behind a local reverse proxy the client address came from `X-Forwarded-For` and a client could rotate it to evade per-address limits. Fixed on `hardening/v0.2.0`; see `docs/production/phase2_report.md`. The original text below is kept unchanged.

## 1. Findings and resolutions

### C1 — Secure deployment defaults (Critical)
- **Resolution:** `validate_security_config()` (`src/evident/api/security.py`) runs at `create_app()` and raises `ConfigurationError` when `api_host` is non-loopback and `api_keys` is empty. Loopback (127.0.0.0/8, localhost, ::1) with no keys keeps local-dev behavior. Key strength is validated at startup (min length, no single-character keys).
- **Files:** `src/evident/api/security.py`, `src/evident/api/main.py`, `src/evident/config/settings.py`, `src/evident/exceptions.py`.
- **Tests:** `test_non_loopback_without_keys_refuses_startup`, `test_non_loopback_with_keys_is_allowed`, `test_short_api_key_rejected`.

### C2 — Job ownership isolation (Critical)
- **Resolution:** Jobs store an `owner` derived from `principal_identity()` = `SHA-256(api_key)` (non-reversible; raw key never stored). `RunManager.get(run_id, owner)` returns `None` on mismatch/expiry, and the endpoint maps that to `404` (no existence leak). Auth-disabled local dev uses principal `local`.
- **Files:** `src/evident/api/security.py` (`principal_identity`), `src/evident/api/jobs.py`, `src/evident/api/main.py`.
- **Tests:** `test_job_ownership_isolation` (owner 200, other key 404, anonymous 401), `test_anonymous_local_job_access`.

### C3 — Bounded job execution (Critical)
- **Resolution:** `RunManager` now has `max_concurrent` workers, `queue_limit` (excess → `CapacityError` → `503`), per-run `timeout_seconds` (`asyncio.wait_for` → `failed/timeout`), `result_max_bytes` cap (`failed/result_too_large`), `ttl_seconds` expiry (expired → `404`), `CancelledError` handling (`cancelled`), and `shutdown()` that cancels/awaits workers and marks in-flight runs failed. Wired into lifespan with `start()`/`shutdown()`.
- **Files:** `src/evident/api/jobs.py`, `src/evident/api/main.py`, `src/evident/config/settings.py`.
- **Tests:** `test_capacity_rejection`, `test_timeout_marks_failed`, `test_result_size_cap`, `test_ttl_expiry`, `test_shutdown_cancels_running`, plus API lifecycle.

### H1 — Rate limiting (High)
- **Resolution:** `SlidingWindowRateLimiter` is memory-bounded (`rate_limit_max_identities`, evicts expired then oldest), concurrency-safe (lock), and single-process. `api_workers>1` with rate limiting is rejected at startup. Forwarded client-IP headers are **always ignored** (identity uses `request.client.host`); the `trusted_proxy` setting was removed as inert.
- **Files:** `src/evident/api/security.py`, `src/evident/config/settings.py`.
- **Tests:** `test_rate_limit_returns_429_with_retry_after`, `test_forwarded_ip_header_is_ignored`, `test_rate_limiter_is_memory_bounded`, `test_multiworker_with_rate_limit_rejected`.

### H2 — Request body limits (High)
- **Resolution:** Middleware enforces `max_request_bytes` via `Content-Length` fast path and, when absent (chunked), by bounded buffering capped at `max_request_bytes` with replay; over-limit → `413`.
- **Files:** `src/evident/api/main.py`.
- **Tests:** `test_oversized_body_rejected` (Content-Length), `test_oversized_chunked_body_rejected` (no Content-Length).

### H3 — Error information leakage (High)
- **Resolution:** Generic client bodies: `422` "validation error", `502` "generation failed", `500` "internal server error", each with `request_id` and `X-Request-ID`. Details logged server-side only (type + path + correlation id; traceback at debug). No request bodies/headers logged.
- **Files:** `src/evident/api/main.py`.
- **Tests:** `test_internal_error_is_generic`, `test_generation_error_is_generic` (assert secrets absent, request id present).

### Medium
- **Health minimized:** `/health` → `{"status":"ok"}` (`main.py`); test updated.
- **Key strength:** validated at startup (C1).
- **TLS/proxy:** documented in README deployment assumptions.
- **Headers guaranteed:** assignment (not `setdefault`) in `main.py`.
- **Graceful shutdown:** `RunManager.shutdown()` in lifespan finally.
- **Limiter memory:** bounded + eviction (H1).
- **422 compatibility:** generic `detail` retained; field-level detail intentionally omitted (documented).

## 2. Files changed
Modified: `README.md`, `src/evident/api/main.py`, `src/evident/config/settings.py`, `src/evident/exceptions.py`, `tests/integration/test_api.py`, `tests/integration/test_llama_smoke.py`.
Added: `src/evident/api/security.py`, `src/evident/api/jobs.py`, `tests/security/test_api_hardening.py`, `tests/security/test_api_security.py`, `tests/integration/test_api_jobs.py`, `docs/product/stage1_1_security_hardening_report.md`.

## 3. Tests and exact results
- Focused (hardening + jobs + security + api): **30 passed, 1 warning**.
- Full suite: `pytest -q` → **126 passed, 1 warning** (known Starlette/httpx TestClient deprecation). Baseline 109 → +17.
- `ruff format --check src tests` → **PASS** (61 files formatted).
- `ruff check src tests` → **All checks passed**.
- `uv lock --check` → **PASS** (88 packages, up to date).
- `pip-audit` → **2 findings** (`diskcache 5.6.3`, PYSEC-2026-2447, `fix_versions: []`) — known, **not suppressed**.

## 4. Artifact preservation
`git diff --quiet HEAD -- experiments` and `-- data` both exit `0`; `git status --porcelain -- experiments data` empty → **artifacts unchanged**. The llama smoke test was changed to write to `tmp_path`, so test runs no longer mutate `experiments/results/llama_smoke.json`. Sampled manifest SHA256 re-verification (data/synthetic, Phase 10/12/13 runs) passed earlier and nothing has touched those files since.

## 5. Remaining limitations
- Rate limiter and job store are **in-memory, single-process**; multi-worker rate limiting is rejected, and job state is lost on restart. A shared store (DB/Redis) is future work and intentionally not introduced.
- Rate-limiter identity table is bounded; when full, expired then oldest identities are evicted, so a flood of distinct identities can evict another identity's window (accepted limitation of the bounded in-memory design).
- No in-process TLS; requires a reverse proxy. Forwarded client-IP headers are always ignored.
- Jobs store full results in memory (bounded per result and by TTL, not by total memory).
- No RBAC, per-key quotas/expiry, or audit log.
- `GET /runs/{id}` returns 404 for non-owners (by design).

## 6. Deployment assumptions
- Bind loopback for local dev; for any non-loopback exposure set `EVIDENT_API_KEYS`.
- Terminate TLS at a trusted reverse proxy; forwarded client-IP headers are always ignored.
- Run a single worker when rate limiting is enabled (`EVIDENT_API_WORKERS=1`).
- Tune `EVIDENT_JOB_*` and `EVIDENT_MAX_REQUEST_BYTES` to capacity.

## 7. Outstanding vulnerabilities
- `diskcache 5.6.3` / PYSEC-2026-2447 (no fixed release) remains open. **EVIDENT is NOT SECURITY-CLEARED.**
- No security clearance or production-readiness claim is made.

## 8. Git status (no commit/push)
```
 M README.md
 M src/evident/api/main.py
 M src/evident/config/settings.py
 M src/evident/exceptions.py
 M tests/integration/test_api.py
 M tests/integration/test_llama_smoke.py
?? docs/product/stage1_completion_report.md
?? src/evident/api/jobs.py
?? src/evident/api/security.py
?? tests/integration/test_api_jobs.py
?? tests/security/test_api_hardening.py
?? tests/security/test_api_security.py
?? docs/product/stage1_1_security_hardening_report.md
```
HEAD remains `1787106d4c59e9063432f7b3c41d7b474b572ae7` (unchanged). Nothing committed or pushed.

Stage 1.1 complete. Stage 2 not started.