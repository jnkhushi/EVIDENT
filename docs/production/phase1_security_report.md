# Phase 1 — security remediation report

Date: 2026-12-04 · Branch `hardening/v0.2.0` from `2724568` (`v0.1.0`, unchanged) · **Uncommitted**
Self-review by the implementing agent, **not** an independent audit.
Threat model and per-threat status: [`threat_model.md`](threat_model.md).

## 1. Inspected

- API, security, settings, v1 router, trace store, SQL error path.
- The diskcache advisory, against OSV, GitHub Advisories, PyPI and upstream `llama-cpp-python`.
- `uv.lock` dependency graph.
- Live behaviour, probed with a test client and an HTTPS server on loopback.

## 2. Changed

- **Production profile.** `EVIDENT_ENV` is now validated (`development` | `test` | `production`).
  Under `production` the service refuses to start without all of the following:
  - authentication configured;
  - TLS (certificate and key served, or an explicit TLS-terminating-proxy declaration);
  - a request rate limit above 0;
  - a failed-authentication limit above 0;
  - a backend other than `llama`.

  Production also turns API docs off by default and sends HSTS whenever TLS is configured.
- **Key storage, rotation and revocation:**
  - `EVIDENT_API_KEY_SHA256` holds key digests instead of plaintext keys.
  - `EVIDENT_API_KEYS_FILE` is a digest file, re-read every 2 s by default, so keys can be
    rotated or revoked without a restart. It fails closed when the file is invalid or missing.
  - A helper, `python -m evident.api.keys new|digest`, generates keys and digests.
  - Rate-limit identities use the key digest instead of the raw key.
- **Failed-authentication throttling.** Failed attempts are counted per client address, 10 per
  minute by default. After that limit, the API returns 429 before checking the key.
- **TLS.** `EVIDENT_TLS_CERTFILE` and `EVIDENT_TLS_KEYFILE` are passed to uvicorn. Both files
  must exist, and they must be set together.
- **diskcache.** The production profile refuses the `llama` backend. A production install
  omits the `llama` extra, so diskcache is not installed at all.

## 3. Files

| File | Change |
|---|---|
| `src/evident/config/settings.py` | modified |
| `src/evident/api/security.py` | modified |
| `src/evident/api/main.py` | modified |
| `src/evident/api/keys.py` | new |
| `tests/security/test_production_profile.py` | new; 31 tests |
| `.env.example` | security section added |
| `docs/production/phase0_baseline_report.md` | new |
| `docs/production/threat_model.md` | new |
| `docs/production/phase1_security_report.md` | new |

`src/evident/api/v1.py` was edited and then restored; it has no net change. Protected files
were not touched: the aggregate sha256 over 224 files is still `d854b62e…`, identical to Phase 0.

## 4–5. Commands and exact results

| Check | Result |
|---|---|
| Probe before the change | 30 wrong-key or missing-key requests: all 401, never throttled. The raw key was stored as the limiter identity. `/docs` and `/openapi.json` returned 200 with auth on. |
| Same probe after the change | Same wrong key: 10 × 401. Random keys and missing keys: 429. Raw key in limiter: no. Development docs: still 200, by design. |
| `pytest -q` (local, Python 3.12.13) | **378 passed**, 1 known Starlette deprecation warning. Baseline was 347. |
| ruff format / ruff check / `uv lock --check` | clean / clean / clean, 88 packages. |
| `git diff --check` | clean. Only CRLF-conversion notices. |
| pip-audit, base set (no extras, 50 packages from `uv export --frozen`) | "No known vulnerabilities found", exit 0. |
| pip-audit, base plus `llama` extra | diskcache 5.6.3, PYSEC-2026-2447, listed twice, exit 1. **Not passed.** |
| pip-audit, full development venv | unchanged from Phase 0: exit 1, diskcache. |
| Live HTTPS run (`evident-api`, production profile, loopback port 8765, throwaway self-signed certificate) | HTTPS with key: 200, `strict-transport-security: max-age=31536000`. Without key: 401. `/openapi.json`: 404. Plain HTTP to the port: refused (curl 52). Without `-k`: certificate rejected (curl 60, expected for a self-signed certificate). The key did not appear in server logs. Process stopped and the private key deleted. |

### Findings corrected during Phase 1

- **My new key helper had a bug, now fixed and tested.** In PowerShell, `digest` hashed a
  piped UTF-8 byte-order mark together with the key, which gave a wrong digest.
- **A suspected leak was not real.** I suspected DuckDB error text reached clients. It does
  not: the executor already returns `policy_rejected`. I removed the redundant code I had
  added, and a regression test now guards the existing behaviour.

## 6. Remaining vulnerabilities

- **diskcache PYSEC-2026-2447** is still open for every install with the `llama` extra
  (development, CI and local demos). It has no fixed release.
- **The failed-authentication limit is per client address, and forwarded headers are
  ignored.** Behind a reverse proxy, every client shares the proxy's address, so a single
  attacker can lock out all users. **This blocks deploying production behind a proxy** until
  trusted-proxy support exists.
  *Correction (Phase 2):* "forwarded headers are ignored" was true only for the app object. The
  real server's uvicorn defaults trusted `X-Forwarded-For` from loopback peers, so spoofed
  headers could evade the limit behind a local proxy (measured; see
  `docs/production/phase2_report.md`). Both problems are addressed on `hardening/v0.2.0` by
  explicit trusted-proxy handling. This report's text is otherwise unchanged.
- **The Streamlit dashboard has no authentication of its own.**

## 7. Remaining risks

These are open; see the threat model for details.

- No RBAC or per-scenario authorization.
- Timeouts are cooperative; there is no sandbox and no hard kill.
- Job state lives in memory.
- The content of traces has not been reviewed.
- Key files are plain files, and their permissions are not checked.
- There is no key expiry.
- Supply chain: CI actions are pinned by tag; the Dockerfile ignores `uv.lock`.
- The Docker image cannot start as shipped (Phase 0 finding D1).
- No minimum TLS version is configured.
- There is no production-grade real-model backend: `ollama` has not been tested live.

## 8. Blocked by external dependencies

- An independent security review needs a qualified reviewer.
- Verifying deployment through a TLS-terminating proxy needs a real proxy and host.
- Container checks need Docker, which this host does not have.
- A trusted certificate authority certificate is needed for a real TLS deployment.

## 9–10. Status

- **Production readiness: NOT READY.**
- **Public release: NOT CLEARED.**
- Not security-cleared, not production-approved, and Phase 13 remains NO-GO.
