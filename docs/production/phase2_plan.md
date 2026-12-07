# EVIDENT — Phase 2 plan: client identity, termination, isolation, resource limits

Date: 2026-12-04 · Base: `hardening/v0.2.0` @ `3d5d00f` · Status: **PLAN ONLY — no Phase 2 code written**
Self-assessment by the implementing agent; not an independent review.

## 0. Findings from preparation (measured, read-only probes in scratch storage)

| ID | Finding | Evidence | Severity |
|---|---|---|---|
| **P2-F1** | **Uvicorn trusts `X-Forwarded-For` from loopback by default and rewrites the client address before EVIDENT sees it.** Any client connecting from `127.0.0.1`/`::1` can choose its own address and evade the Phase 1 failed-login throttle and IP-keyed rate limits. Uvicorn's `FORWARDED_ALLOW_IPS` environment variable can widen this trust further (for example to `*`). | Live `evident-api` (dev profile, loopback, failed-auth limit 3): 8 wrong keys, each with a different spoofed `X-Forwarded-For` → `401×8`, never throttled. Without the header → `401,401,401,429,429`. Source: `uvicorn/config.py` defaults `proxy_headers=True`, `forwarded_allow_ips="127.0.0.1,::1"`. | **High** — Phase 1 throttling is bypassable in the real server. |
| P2-F2 | Phase 1 code comment and `threat_model.md` say forwarded headers are "always ignored". **That is false for the real server**; it was only true under the test client, which bypasses uvicorn. | As above. | Documentation error; must be corrected. |
| P2-F3 | A policy-allowed recursive CTE (`n < 2e9`) passes the SQL policy. With `tool_timeout=2s`, the API returned `504` after 2.51 s and **no handler was left running**, so DuckDB's own interrupt stopped it. This is cooperative interruption that worked for this query, **not** a hard kill. | Probe via `/v1/query`; `executor.abandoned == 0` at 0 s and 1 s after the response. | Informational: existing behaviour measured, not assumed. |
| P2-F4 | The per-query in-memory DuckDB has **no `memory_limit` or `threads` limit**, so a crafted query can consume host memory and CPU until the timeout. | `sql_tool.py`: `duckdb.connect(":memory:")` with defaults. | Medium (DoS). |
| P2-F5 | **llama.cpp inference cannot be interrupted at all.** `create_chat_completion` runs in-process to completion (up to `max_tokens`); the deadline is checked only after it returns. A timed-out generation keeps its CPU threads and a semaphore slot. | `inference/reliability.py` and `backends.py`. | High for the llama backend (already refused in production). |
| P2-F6 | Ollama uses a fixed 600 s HTTP timeout, not the remaining execution deadline. Whether the Ollama server stops generating when the client disconnects is **unverified** (no live Ollama). | `backends.py: OllamaBackend(timeout=600.0)`. | Medium; external verification needed. |
| P2-F7 | Queued and running jobs live in memory and are lost on restart; there is no crash recovery. | `api/jobs.py`. | Medium; not in the priority list. Proposed for Phase 2b. |

## 1. Threat analysis (Phase 2 scope)

| Threat | Current state | Target control |
|---|---|---|
| Spoofed client address (`X-Forwarded-For`, `X-Real-IP`, `Forwarded`) to evade throttling or pollute logs | Bypassable (P2-F1) | Uvicorn proxy handling **off**. EVIDENT resolves the client itself and accepts forwarded addresses **only** when the TCP peer is in an explicit `EVIDENT_TRUSTED_PROXIES` list. |
| One attacker locking out all users behind a shared proxy | Open (Phase 1 report) | Per-real-client throttling via trusted-proxy resolution. Production with proxy TLS **requires** trusted proxies. |
| Hung or CPU-bound tool call holding a worker forever | Cooperative only (works for DuckDB's interrupt, not guaranteed) | Tool runs in a **separate OS process**; on timeout or cancel the process is terminated, then killed, and a replacement worker starts. |
| Memory exhaustion by a query | Unbounded (P2-F4) | DuckDB `memory_limit` and `threads` per connection, **plus** an OS-enforced memory cap on the worker process. |
| Hung or slow model generation | Not interruptible (P2-F5) | llama in a supervised worker process (killable, model reloaded after a kill). Ollama: per-request timeout = remaining deadline. |
| Secrets reachable from tool code | The tool runs in the API process with every environment variable and the database handle | Worker started with a **scrubbed environment** (no `EVIDENT_API_*`, TLS or key-file values), `python -I`, a private temporary working directory, no database handle (the parent passes bounded rows). |
| Zombie or orphan processes after crash or shutdown | N/A today (threads) | Workers in a kill-on-close Job Object (Windows) or their own process group plus a parent-death check (Linux). Shutdown kills all workers. Tests assert no surviving children. |
| Output flooding from a worker | N/A | Length-prefixed frames with a hard byte cap; oversize → kill + `output_too_large`. |
| Malicious or compromised worker returning forged results | N/A | Results validated against the tool's output model; the worker cannot reach the database or secrets. A process boundary is **not** a sandbox against a determined code-execution attacker (see residual). |

**Honest scope.** These are **process isolation and resource limits, not a security sandbox.** Without seccomp, namespaces, AppArmor or a container (Linux) or AppContainer/low-integrity tokens (Windows), a worker that achieves arbitrary code execution can still use the network and read files the user account can read. A real sandbox is a Phase 6 container concern (read-only filesystem, no network for workers, dropped capabilities) and must be verified there.

## 2. Implementation plan (ordered)

### Step A — client identity and trusted proxies (priority 1)

1. **Disable uvicorn's proxy handling explicitly** in `evident.api.main.main()`: `proxy_headers=False`, `forwarded_allow_ips=""`. `FORWARDED_ALLOW_IPS` is then ignored. Add `server_header=False` as well.
2. **New setting `EVIDENT_TRUSTED_PROXIES`**: a list of IP addresses or CIDR ranges (IPv4 and IPv6), validated with `ipaddress`. Hostnames and `*` are rejected; the default is empty.
3. **New `client_address(request)`** algorithm in `api/security.py`:
   - Peer = the TCP peer from the ASGI scope.
   - If the peer is **not** in the trusted proxies, the client is the peer. All forwarding headers are ignored.
   - If the peer **is** trusted:
     - Parse `X-Forwarded-For` (only that header; `Forwarded` and `X-Real-IP` are ignored and documented as such).
     - Walk the entries **right to left**, skipping trusted-proxy addresses. The first untrusted, syntactically valid IP is the client.
     - If the header is absent or empty, or a malformed entry is hit before an untrusted one, the client is the peer (fail-safe: no spoofing, possibly coarse).
     - Multiple `X-Forwarded-For` headers are rejected and treated as absent.
     - The header is capped at 2 KiB and 20 hops.
   - Addresses are normalised (IPv4-mapped IPv6 → IPv4).
4. **Use it everywhere an address is used**: the failed-auth limiter, the IP-keyed rate limiter, and access-log identity (logs should show the resolved client and the peer).
5. **Production rule**: `tls_terminated_by_proxy=true` requires a non-empty `EVIDENT_TRUSTED_PROXIES`, otherwise refuse to start. A non-empty list with direct TLS is allowed (for example a TCP load balancer).
6. **Correct P2-F2**: fix the docstrings and `threat_model.md`.

### Step B — process-isolated tool execution with hard termination (priorities 2 and 4)

1. **New `evident/runtime/worker.py`**: a worker entry point run as `python -I -m evident.runtime.worker`.
   - It reads length-prefixed JSON requests on stdin and writes length-prefixed JSON responses on stdout.
   - It serves a **fixed allowlist** of operations defined in code (today: `scenario_sql`).
   - There is no dynamic import, module path or code from the request.
2. **New `evident/runtime/process_pool.py`**: a `WorkerProcessPool` of N long-lived workers, N = `tool_max_concurrent`.
   - One request per worker at a time.
   - On a timeout or a set cancel event: send terminate, wait `tool_kill_grace_seconds` (default 1 s), kill, reap, record `killed=true`, spawn a replacement.
   - A worker that crashes or returns a malformed frame is replaced, and the call fails with `tool_error`.
   - Shutdown kills all workers and asserts none survive.
3. **`ScenarioSQLTool` split**:
   - The parent does the bounded database read (as today).
   - The worker builds the in-memory DuckDB and runs the policy-checked SQL.
   - The policy runs in the parent **and** again in the worker (defence in depth).
   - DuckDB is set with `SET memory_limit = '<tool_worker_duckdb_memory_mb>MB'` and `SET threads = <n>`; `enable_external_access=false` where supported (version-checked; recorded if unsupported).
4. **`ToolExecutor` integration**:
   - Add an isolation mode: `EVIDENT_TOOL_ISOLATION=process|thread`. The default is `process`; `thread` is kept for tests and debugging.
   - Production **refuses** `thread`.
   - The "abandoned handler" concept stays for thread mode only. In process mode a timed-out attempt is **killed**, and only then is the slot freed.
   - Results report `terminated: true|false` and the termination method (`interrupt`, `terminate` or `kill`), so a report can never call a cooperative stop a kill.
5. **OS resource limits on workers**:
   - **Linux (CI):**
     - `preexec_fn` → `resource.setrlimit` for `RLIMIT_AS` (memory), `RLIMIT_CPU` (CPU seconds), `RLIMIT_NOFILE` and `RLIMIT_CORE=0`;
     - `start_new_session=True` for process-group kill.
     - Parent-death safety: the worker exits when stdin closes; on Linux also `prctl(PR_SET_PDEATHSIG)` via `ctypes`.
   - **Windows (this host):**
     - a Job Object via `ctypes` (stdlib only), with `JOB_OBJECT_LIMIT_PROCESS_MEMORY`, `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` and `JOB_OBJECT_LIMIT_ACTIVE_PROCESS=1` (the worker cannot spawn children);
     - `CREATE_NO_WINDOW`.
   - **If a limit cannot be applied, the worker does not start** (fail-closed), and the reason is reported.
   - **Environment**: an explicit allowlist (`PATH`, `SYSTEMROOT`, `TEMP`/`TMP`, `PYTHONHASHSEED`), plus a private temporary working directory removed after exit.
6. **Per-tool time-window rate limit** (R6 gap): `ToolSpec.rate_limit_per_minute`, enforced in the executor with the existing sliding-window limiter, keyed by (tool, owner). It returns `rate_limited`, which is not retried.

### Step C — inference termination (priority 2)

1. **Ollama**: per-request `httpx` timeout = min(configured, remaining deadline). On cancel, close the in-flight response.
   - Whether the server-side generation stops is **unverified** and stays labelled so until tested against a live Ollama.
2. **llama.cpp**: optional `EVIDENT_INFERENCE_ISOLATION=process`, which runs `LlamaCppBackend` inside a dedicated worker process using the same pool and limit machinery.
   - Timeout or cancel → kill the worker, then reload the model lazily on the next call. Reload cost is measured and reported.
   - Thread mode remains the default for local demos (no reload cost). Its timeouts stay documented as **cooperative and not terminating**.
   - Production still refuses `llama` (Phase 1 decision, diskcache).
3. **Fixture backend**: unchanged; it is deterministic and instantaneous.

### Step D — documentation corrections

- `threat_model.md` and `phase1_security_report.md`: add correction notes for P2-F1 and P2-F2, keeping the original text.
- README API-security section: trusted proxies, isolation modes, and exactly what is and is not terminated.
- `.env.example`: the new settings.
- A Phase 2 report with measured termination latencies and per-call overhead.

### Deferred to Phase 2b (needs separate approval)

- Persistent job state and crash recovery (P2-F7).
- Idempotency keys.
- RBAC.

## 3. Proposed file changes

| File | Change |
|---|---|
| `src/evident/config/settings.py` | `trusted_proxies`, `tool_isolation`, `tool_kill_grace_seconds`, `tool_worker_memory_mb`, `tool_worker_cpu_seconds`, `tool_worker_duckdb_memory_mb`, `tool_worker_duckdb_threads`, `inference_isolation`; validators |
| `src/evident/api/security.py` | Trusted-proxy client resolution; production rule for proxy TLS |
| `src/evident/api/main.py` | Uvicorn `proxy_headers=False`, `forwarded_allow_ips=""`, `server_header=False`; access-log identity |
| `src/evident/runtime/worker.py` | **new**: worker entry point and fixed operation allowlist |
| `src/evident/runtime/process_pool.py` | **new**: supervised worker pool, terminate/kill/respawn, framing, limits |
| `src/evident/runtime/oslimits.py` | **new**: Linux rlimits and Windows Job Object (ctypes), environment scrubbing |
| `src/evident/runtime/executor.py` | Process mode, termination reporting, per-tool rate limit |
| `src/evident/runtime/types.py` | `ToolResult.terminated` and termination method; `ToolSpec.rate_limit_per_minute` |
| `src/evident/runtime/service.py` | Wire the pool, shutdown ordering |
| `src/evident/storage/sql_tool.py` | Split the parent read from worker execution; DuckDB limits |
| `src/evident/inference/backends.py` | Ollama deadline-derived timeout; llama-in-worker adapter |
| `src/evident/inference/reliability.py` | Pass the remaining deadline to the backend |
| `tests/security/test_trusted_proxies.py` | **new** |
| `tests/security/test_uvicorn_proxy_headers.py` | **new**: runs the real `evident-api` server |
| `tests/runtime/test_process_termination.py` | **new** |
| `tests/runtime/hostile_worker.py` | **new**: test-only worker with hang, spin, allocate, flood, fork, ignore-SIGTERM, crash behaviours. Selected by passing a module path in test code only; **never** configurable through settings or the environment. |
| `tests/integration/test_sql_isolation.py` | **new** |
| Docs: `threat_model.md`, `phase1_security_report.md` (correction notes), `README.md`, `.env.example`, `docs/production/phase2_report.md` | updates / new |

No change to `pyproject.toml`, `uv.lock`, `experiments/`, `data/`, `.github/` or `scripts/`. No new dependencies: `ctypes`, `subprocess` and `resource` are stdlib; `psutil` is already a dependency and is used in tests to verify that processes are gone.

## 4. Test strategy

Every termination test asserts on the **operating system's** view, not only on the API response:

- the worker PID no longer exists (`psutil.pid_exists` is false, or `Popen.poll()` is not None);
- the process is not a zombie;
- no child processes of the test process remain after the test.

### A. Client identity

| Case | Expected |
|---|---|
| Untrusted peer sends `X-Forwarded-For: 1.2.3.4` | Identity = peer; header ignored |
| Trusted peer, `X-Forwarded-For: spoofed, real` | Identity = `real` (rightmost untrusted) |
| Chain of two trusted proxies | Both skipped; first untrusted hop used |
| Malformed entries, empty header, more than 20 hops, header over 2 KiB, duplicate headers, IPv6, IPv4-mapped IPv6, CIDR match | Fail-safe to the peer, or correct normalisation |
| Behind a trusted proxy: attacker exhausts the failed-auth limit | Only the attacker's resolved address is throttled; another client through the same proxy still authenticates (**the lockout fix**) |
| Production with proxy TLS and no trusted proxies | Refuses to start |
| **Real server** (`evident-api` subprocess on loopback): spoofed `X-Forwarded-For` from an untrusted peer | Throttling applies (regression for P2-F1); `FORWARDED_ALLOW_IPS=*` in the environment has no effect |

### B. Hard termination (hostile worker module, process mode)

| Behaviour | Assertion |
|---|---|
| `time.sleep(∞)` | Timeout → process gone within timeout + grace + 1 s; next call succeeds on a new worker |
| Pure-Python busy loop (ignores everything) | Killed; CPU no longer consumed (psutil) |
| C-level blocking (a native call that ignores interrupts) | Killed |
| Ignores SIGTERM (Linux) | Escalates to SIGKILL; reported method = `kill` |
| Allocates memory past the cap | OS limit hit → worker dies → `resource_limit`; host process unaffected |
| Exceeds CPU seconds (Linux `RLIMIT_CPU`) | Killed by the OS |
| Floods stdout past the byte cap | Killed; `output_too_large` |
| Tries to spawn a child | Windows: refused by the Job Object; Linux: the child is in the worker's process group and is killed with it. Test asserts no survivor |
| Crashes mid-call | `tool_error`; replacement worker spawned |
| Cancel event set mid-call (`DELETE /v1/runs/{id}`) | Worker killed within grace; run `cancelled`; trace records `terminated=true` |
| API shutdown with busy workers | All workers gone; zero surviving children |
| Worker environment | Contains no `EVIDENT_API_KEYS`, key-file, digest or TLS variables |

### C. SQL isolation (real DuckDB)

- The P2-F3 recursive CTE: killed or interrupted, with the method reported.
- A memory-heavy cross join: stopped by DuckDB `memory_limit` → `policy_rejected` or `resource_limit`, with host RSS bounded.
- Normal queries: same results as thread mode (equivalence test over all synthetic scenarios).

### D. Inference

- A fake slow backend in a worker: killed on timeout and on cancel.
- Ollama with a mock HTTP server: timeout follows the remaining deadline; the connection is closed on cancel. **Labelled "tested with mocks", not live.**
- llama in a worker: marked `llama`; runs only locally where the model exists; measures kill latency and reload cost. **Not run in CI.**

### E. Regression and quality gates

- The full existing suite passes in both `thread` and `process` mode (parametrised fixture).
- Ruff, lock check, protected-hash check.
- CI on Linux exercises rlimits; this Windows host exercises Job Objects. Each report states which OS verified which control. **A control verified on only one OS is reported as such.**
- Overhead measurement: p50/p95 latency of `/v1/query` in thread vs process mode (N = 200, local) — a measurement, not a capacity claim.

## 5. Risks and trade-offs

- **Per-call overhead.** IPC and row serialisation add latency; mitigated by long-lived workers. Process spawn cost (likely hundreds of milliseconds on Windows) is paid only after a kill. It will be measured, not assumed.
- **Two OS code paths** (Job Object vs rlimits) double the testing surface; each is tested on its own OS only.
- **llama reload cost after a kill** could be seconds and around 1 GiB; that is why process isolation stays opt-in for llama.
- **Not a sandbox** (see §1). Phase 6 must add container-level isolation and verify it.
- The **fail-safe for proxy-header parse errors** falls back to the proxy address, which can reintroduce coarse throttling for malformed traffic. That is acceptable: it is never spoofable.

## 6. Acceptance gates for Phase 2

1. The P2-F1 real-server regression test passes, and the proxy-lockout test passes.
2. Every hostile-worker behaviour in §4B ends with **no surviving process**, verified through the OS.
3. Reports and traces distinguish `interrupted` (cooperative) from `terminated`/`killed`.
4. The full suite is green in both isolation modes; protected hashes are unchanged.
5. The documentation corrections for P2-F1 and P2-F2 are committed with the fix.

**Status:** production readiness **NOT READY** · public release **NOT CLEARED**.
