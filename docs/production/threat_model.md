# EVIDENT threat model (Phase 1)

Date: 2026-12-04 · Branch: `hardening/v0.2.0` (base `2724568`, tag `v0.1.0`)
Author: implementing agent. This is a self-review, **not** an independent security audit.
Status: **NOT SECURITY-CLEARED** · **NOT PRODUCTION-APPROVED**

## Assets

- API keys and the principals they identify.
- Investigation runs, execution traces and results, each owned by one principal.
- The evidence store (DuckDB) and the synthetic dataset.
- Host resources: CPU, memory, threads, disk (traces, database).
- Model weights and inference backends.

## Trust boundaries

1. Client → API (HTTP). Untrusted: all request headers, bodies, query SQL.
2. API → tool runtime (SQL tool) → DuckDB. SQL is untrusted and passes a read-only policy.
3. API → inference backend (in-process llama.cpp, or Ollama over HTTP to an operator-set URL).
4. Model output → agent. Model output is untrusted data, never executed.
5. Operator → configuration (environment, `.env`, key file, TLS files). Trusted.
6. Dashboard (Streamlit) → API, using an operator-configured key.

## Deployment profiles

| Profile | Behaviour |
|---|---|
| `development` (default), `test` | Unchanged from v0.1.0: auth optional on loopback; non-loopback bind refused without auth; docs on. |
| `production` (`EVIDENT_ENV=production`) | Refuses to start unless: auth is configured; TLS is configured (certificate + key served by uvicorn, or an explicit TLS-terminating-proxy declaration); request rate limit > 0; failed-auth limit > 0; backend is not `llama`. Docs (`/docs`, `/redoc`, `/openapi.json`) off unless explicitly enabled. HSTS sent. |

## Threats and status

Legend: **Fixed (P1)** = changed and tested in Phase 1 · **Verified** = pre-existing control re-checked · **Open** = not addressed; owner phase in brackets · **N/A** = surface does not exist.

| Area | Threat | Status | Evidence / residual risk |
|---|---|---|---|
| Authentication | Service exposed without auth | **Fixed (P1)** | `production` refuses to start without auth, even on loopback. Development keeps the v0.1.0 behaviour. |
| Authentication | Online key guessing | **Fixed (P1)** | Before: unlimited 401s (probe: 30 wrong keys, all 401, never throttled). Now: per-address failed-attempt limit (default 10/min); after it, 429 **before** the key is checked, so a correct guess is not observable. |
| Authentication | Lock-out of legitimate users behind a shared address | **Open [P2]** | Forwarded headers are deliberately ignored. Behind a reverse proxy every client shares the proxy's address, so one attacker can trigger the failed-auth limit for everyone. Needs trusted-proxy support (`X-Forwarded-For` from configured proxy addresses only). **Blocks production behind a proxy.** |
| Key management | Plaintext keys in configuration | **Fixed (P1)** | `EVIDENT_API_KEY_SHA256` and `EVIDENT_API_KEYS_FILE` hold SHA-256 digests only; `python -m evident.api.keys new` generates a key (32 random bytes) and its digest. Plaintext `EVIDENT_API_KEYS` still accepted. |
| Key management | Rotation / revocation needs restart | **Fixed (P1)** | Key file re-read every `EVIDENT_API_KEYS_FILE_RELOAD_SECONDS` (default 2 s). Tested: add → both valid; remove → old key 401 without restart. Invalid or missing file at runtime → file keys rejected (fail-closed); at startup → refuses to start. Errors never echo file content. |
| Key management | Raw key retained in memory as rate-limit identity | **Fixed (P1)** | Limiter identity is now `key:` + SHA-256. |
| Key management | Key expiry, per-key scopes, audit of key use | **Open [P5]** | Not implemented. |
| Authorization | Cross-principal access to runs/traces/cancel | **Verified** | Owner-scoped (`principal_identity` = key digest); other owners get 404. Existing tests plus new test that ownership is identical for plaintext and digest configuration. |
| Authorization | Roles / RBAC; per-scenario permissions | **Open [P2/P3]** | All valid keys have equal rights; every principal can read every scenario and query the shared evidence store. |
| Sessions | Session fixation/hijack | **N/A** | Stateless key auth; no sessions or cookies in the API. |
| Dashboard | Streamlit UI has no authentication of its own and uses an operator key | **Open [P6]** | Anyone who can reach the dashboard acts with its key. Keep it on loopback or behind an authenticating proxy. |
| Transport | Plaintext HTTP | **Fixed (P1)** | `EVIDENT_TLS_CERTFILE`/`EVIDENT_TLS_KEYFILE` served by uvicorn; files must exist; both or neither. Live check on loopback with a throwaway self-signed certificate: HTTPS 200 with key, HSTS present, plain HTTP refused. Proxy mode is a declaration the service cannot verify. No minimum TLS version/cipher policy beyond uvicorn/OpenSSL defaults. |
| Information exposure | API docs reveal surface in production | **Fixed (P1)** | Off by default in `production`. |
| Information exposure | Parser/DuckDB error text in responses | **Verified** (no change needed) | Initially suspected; testing showed the tool executor already maps every rejected query to `policy_rejected`. Regression test added for both profiles and both routes. |
| Information exposure | Secrets in startup errors | **Verified** | `hide_input_in_errors` (v0.1.0) plus new tests: invalid digests and key-file lines are not echoed. Live server log did not contain the key. |
| Information exposure | Secrets/PII inside traces and logs | **Open [P3]** | Traces store owner digests, not keys; trace content (evidence, model output) not yet reviewed for retention/sensitivity. |
| Input validation | Malformed/oversized bodies | **Verified** | Pydantic models; generic 422; body limit middleware (413). |
| SQL | Injection / writes / exfiltration via `/query` | **Verified** | sqlglot + DuckDB read-only policy, table allowlist, function denylist; existing tests in `tests/security/`. |
| Command execution | `subprocess`/`eval`/`exec`/`pickle`/`yaml.load` | **Verified** | None in `src/` (grep, 2026-12-04). |
| Path traversal | Trace file paths | **Verified** | Execution IDs must match `[a-f0-9]{32}`; owner checked with `hmac.compare_digest`. Other paths come from operator configuration only. |
| Archives | Unsafe extraction | **N/A** | No archive extraction in `src/`. |
| SSRF | Server-side requests to attacker-chosen URLs | **Verified** | Only the operator-configured Ollama URL; `trust_env=False`; no request field carries a URL. |
| Uploads | Malicious files | **N/A** | No upload endpoint. |
| Resource exhaustion | Request floods | **Verified** | Per-identity sliding-window limit; `production` requires it. In-memory, single process (multi-worker with limits refused). |
| Resource exhaustion | Runaway tool/model calls | **Open [P2]** | Timeouts are cooperative; a blocking call cannot be killed; no process isolation or sandbox. |
| Jobs | Job state lost on restart; no crash recovery | **Open [P2]** | In-memory `RunManager`. |
| Dependencies | diskcache PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v | **Mitigated for production, not resolved** | See next section. |
| Dependencies | Supply chain of CI and image | **Partly mitigated [P6/P8]** | CI actions are pinned by commit SHA since 2026-12-08 (first green GitHub run on 2026-12-09). Still open: the Dockerfile ignores `uv.lock`; the base image is not digest-pinned. |
| Containers | Root user, no limits, image cannot start as shipped | **Open [P6]** | Phase 0 findings D1–D6. |
| Secrets | Vault/KMS integration; key-file permission checks | **Open [P6]** | Key file is a plain file; permissions are not checked. |
| Backup/recovery | Loss of DuckDB/traces | **Open [P5]** | No procedure yet. |

## diskcache advisory — verified facts (2026-12-04)

Sources fetched: OSV `PYSEC-2026-2447`, GitHub advisory `GHSA-w8v5-vhqr-4h9v`, PyPI JSON for
`diskcache` and `llama-cpp-python`, upstream `llama-cpp-python` `pyproject.toml`. The NVD page
for CVE-2025-69872 returned no content and was not used.

- **Vulnerability:** diskcache through 5.6.3 uses pickle by default; an attacker with write access
  to the cache directory can get code execution when the application reads the cache
  (CWE-502/CWE-94). GitHub: moderate, CVSS v4 5.2, local vector.
- **Fix:** none. OSV lists `last_affected 5.6.3`; GitHub lists patched versions "None"; 5.6.3 is
  the latest release on PyPI.
- **Why EVIDENT has it:** `llama-cpp-python` declares `diskcache>=5.6.1` as a mandatory
  dependency (PyPI metadata and upstream `pyproject.toml`). In `uv.lock`, diskcache is reached
  only through `llama-cpp-python`, which EVIDENT installs only with the `llama` extra.
- **Measured:** `uv export --frozen` of the base dependency set (no extras, 50 packages) →
  `pip-audit -r … --no-deps`: "No known vulnerabilities found", exit 0. The same with
  `--extra llama`: diskcache 5.6.3 PYSEC-2026-2447 (listed twice), exit 1.
- **Decision implemented:** the `production` profile refuses `EVIDENT_BACKEND=llama`. A
  production install should omit the `llama` extra, so diskcache is not installed at all.
- **Residual:** the advisory remains open for any install with the `llama` extra (development,
  CI, local demos). There is no production-grade real-model backend: `ollama` is unit-tested only
  and not live-tested, and `fixture` is deterministic test data. CI still installs the `llama`
  extra and keeps reporting the advisory as a warning; since 2026-12-08 every other finding fails
  the build (`.github/scripts/audit_gate.py`). The advisory must not be suppressed.
- Upgrading is not possible (no fixed release). Removing diskcache from `llama-cpp-python`
  would require a fork or an upstream change and was not attempted.

## Phase 2 update (2026-12-04)

The table above is the Phase 1 record and is kept unchanged. Phase 2 changes and corrections:

- **Correction — forwarded headers (P2-F1, P2-F2).** Row "Lock-out of legitimate users behind
  a shared address" says forwarded headers are "deliberately ignored". That was true for the app
  object only. The real server (`evident-api` → `uvicorn.run`) used uvicorn's default proxy
  handling, which rewrote the client address from `X-Forwarded-For` for loopback peers. Measured
  on the old code (real server, loopback): 8 wrong-key requests, each with a different spoofed
  `X-Forwarded-For`, all returned 401 and none was throttled; without the header the limit
  applied (401, 401, 401, 429, 429).
  **Now:** `main()` passes `proxy_headers=False, forwarded_allow_ips=""`. EVIDENT resolves the
  client itself: `X-Forwarded-For` is used only if the TCP peer is in `EVIDENT_TRUSTED_PROXIES`
  (addresses/CIDRs; `*`, `/0` and hostnames refused); exactly one header, ≤ 2 KiB, ≤ 20 hops,
  read right to left skipping trusted hops; any malformed entry → the peer address. `Forwarded`
  and `X-Real-IP` are ignored. Production with `EVIDENT_TLS_TERMINATED_BY_PROXY=true` refuses to
  start without trusted proxies. Status of the lock-out row: **Fixed (P2)** for correctly
  configured proxies. Residual: if the proxy passes a client-supplied `X-Forwarded-For` through
  without appending, the left part is attacker-controlled; EVIDENT reads only the rightmost
  untrusted hop, which the proxy itself writes.
- **Rate-limit identity.** Unauthenticated requests carrying made-up keys were keyed per key, so
  rotating fake keys gave a fresh window each time. The identity is now the key only when
  authentication is enabled (the failed-auth limit, keyed by address, applies first).
- **Runaway tool calls (row "Runaway tool/model calls").** SQL tool calls: **Fixed (P2)** with
  `EVIDENT_TOOL_ISOLATION=process` (default; required in production). The worker is terminated
  by the OS on timeout or cancel (Windows Job Object kill; POSIX SIGTERM → SIGKILL of the
  process group), memory-capped (Job Object / `RLIMIT_AS`), DuckDB runs with `memory_limit`,
  `threads`, external access and extension loading disabled, and the environment carries no
  `EVIDENT_*` values. This is **resource isolation, not a sandbox**: same OS user, same
  filesystem rights. POSIX paths are tested in CI only (not run locally). Model calls: llama.cpp
  remains in-process and **not interruptible** (still refused in production); Ollama calls are
  bounded by the remaining deadline and the connection is closed on cancel — whether a real
  Ollama server stops generating on disconnect is **unverified**.
  *Correction (after the first Linux run):* the POSIX path has since been run on Linux (WSL 2,
  Ubuntu; macOS untested) and was failing. Workers started from short-lived threads were
  killed by `PR_SET_PDEATHSIG` (it fires when the starting thread exits), and `RLIMIT_AS` at the
  1 GiB default stopped a worker before it was ready (~1.26 GB virtual address space reserved,
  ~165 MB resident). Workers are now started from one long-lived thread, and the POSIX memory
  cap is `RLIMIT_DATA` at the same configured value. The rest of this entry is unchanged.
- **Still open:** job persistence (P2-F7), RBAC, per-scenario authorization.

## Phase 3, stage 3C update (2026-12-04)

Production-configuration integrity. The rows above are kept unchanged.

- **Fixture backend in production (S-08): Fixed (3C).** Production refused only `llama`, so a
  "production" service could serve canned fixture responses. `EVIDENT_BACKEND=fixture` is now
  refused. Code-level injection (`create_app(backend=...)`) remains a test seam, not a setting.
- **Plaintext keys in production (part of S-11): Fixed (3C).** `EVIDENT_API_KEYS` is refused in
  production; only digests are accepted. The refusal message does not echo the key.
- **Secret-file permissions (part of S-11): Fixed (3C) on POSIX, not applicable on Windows.**
  In production, the key-digest file and the TLS private key must be owned by the service user
  or root and must not be group- or world-writable. The TLS key must also not be
  world-readable (group read allowed for `root:ssl-cert 0640`). The key file is re-checked on
  every reload and fails closed. The POSIX tests run only on Linux/macOS (CI); locally only the
  pure rule table ran. Windows ACLs are **not** checked.
- **TLS policy (S-12): Partial → minimum enforced.** Served TLS sets
  `minimum_version = TLSv1_2` explicitly via uvicorn's `ssl_context_factory`. It fails closed if
  the installed uvicorn lacks that hook. A loopback handshake test shows TLS 1.1 refused and
  TLS 1.2 accepted, with a control showing this host can otherwise negotiate TLS 1.1. Still
  open: no cipher policy beyond OpenSSL defaults, no certificate hot-reload.
- **Inert `EVIDENT_API_WORKERS` (S-18): Fixed (3C).** Values above 1 are refused in every profile.

## Hosted Reliability Lab and repository exposure (2026-12-07)

The rows above are kept unchanged. This section covers the public-mode Streamlit lab
(`streamlit_app.py`), which did not exist when the table was written, and the repository itself.
Control details and tests are in `docs/portfolio/PUBLIC_DEPLOYMENT.md` §3 and §3.1.

| Area | Threat | Status | Evidence / residual risk |
|---|---|---|---|
| Dashboard | Row "Streamlit UI has no authentication" | **Mitigated for public mode in access-code mode; accepted in an open demo** | By default, public mode puts every page behind an access-code gate (salted PBKDF2-SHA256 hash, constant-time compare, per-session lockout, global guessing buckets). An operator can set `EVIDENT_LAB_ACCESS=open` for an open demo: only that exact value skips the gate, and no other control changes (curated SQL, budgets, loopback API key, fixture backend, run-ID isolation; `tests/security/test_lab_open_demo.py`). Public mode has no privileged function behind the gate. The local `python -m evident.lab` launcher still has no UI authentication and must stay on loopback. |
| Lab | Abuse of an open demo | **Accepted, residual** | Without a code, anyone (including scripts) can open sessions; per-session budgets reset with each session, so the global budgets are the only bound, and more concurrent sessions raise memory use. Revert by removing `EVIDENT_LAB_ACCESS` and rebooting. |
| Lab gate | Online guessing of the access code | **Mitigated** | At most 30 guesses at once and 6 per minute across all sessions; refused attempts cost no hashing. A weak code is still guessable over time: use a long random code and rotate it. |
| Lab gate | One visitor locking others out | **Mitigated, residual** | A script that opens a new session per guess can delay other new visitors by up to about 15 s per attempt. Streamlit offers no trustworthy client address. |
| Lab | Cross-visitor run access (shared API key) | **Fixed** | The explorer opens only run IDs started in the same browser session. |
| Lab | Resource exhaustion by an admitted visitor | **Mitigated** | Per-session and global budgets for every API request; server-side poll pacing; at most 2 SQL workers; idle workers stopped after 60 s. Someone with the code (anyone, in an open demo) can still use up a global budget. |
| Lab | Script injection through raw-HTML rendering | **Fixed** | The card helpers and experiment tags that use `unsafe_allow_html` escape every argument (`test_raw_html_helpers_escape_every_argument`, `test_home_cards_escape_text_from_the_api`). The remaining raw-HTML calls render constant strings only. Other text goes through Streamlit's Markdown renderer, which does not render HTML. |
| Lab | Secrets reaching visitors | **Mitigated** | The API key exists only in server memory and is sent only to 127.0.0.1; neither the access-code hash nor `EVIDENT_LAB_ACCESS` is passed to the API process; tracebacks are hidden. Platform behaviour is unverified until deployed. |
| Repository | Personal data and third-party material in public history | **Mitigated in this snapshot; residual open** | This repository is a snapshot with a single root commit: its history has no personal e-mail address (noreply identity only) and no third-party archive. Residual: the DiagChain-derived Phase 11 outputs have open redistribution questions (`THIRD_PARTY_NOTICES.md` §2), and 37 protected files record local machine paths with no name, e-mail or credential (`docs/portfolio/INDUSTRY_READINESS_REPORT.md` A5). The original repository, whose history has both issues, is separate and not part of this snapshot (`docs/portfolio/PUBLIC_RELEASE_AUDIT.md`, H1 and M1). |
| Supply chain | CI actions pinned by tag | **Mitigated; verified on GitHub Actions** | Since 2026-12-08: actions pinned to verified commit SHAs on Node 24, `permissions: {}` with `contents: read` for the job, no persisted checkout credentials, uv pinned with a required checksum, blocking audits. First GitHub run (2026-12-09, commit `28427e5`, now `a538d1f` after the attribution rewrite in `docs/portfolio/INDUSTRY_READINESS_REPORT.md` A14) passed on Python 3.12 and 3.13; the token had Contents and Metadata read only, and no Node 20 notice was shown. No secret scanning. See `docs/proposals/ci_hardening.md`. |
