# EVIDENT release-blocking risk register

Date: 2026-11-29 (status reviews: 2026-12-02, 2026-12-03 — rows are annotated, not deleted)
Likelihood/Impact: L/M/H. "Release-blocking" = must be resolved or explicitly accepted before any external/production exposure.

| ID | Risk | L | I | Mitigation | Blocking? |
|---|---|---|---|---|---|
| R1 | No authentication/authorization on API | H | H | API-key auth + RBAC + loopback default; do not expose publicly until done. 2026-12-02: opt-in API-key auth, constant-time compare, owner-scoped jobs, rate limiting, and refusal to start on a non-loopback host without keys are implemented and tested (Stage 1/1.1, `/v1` in Stage 4.4). Auth is **off by default** and there is no RBAC or TLS. 2026-12-03: residual risk **accepted in writing for local educational/portfolio demonstration only** (loopback, synthetic data) — see [`risk_acceptance_v0.1.0.md`](risk_acceptance_v0.1.0.md). Not production-approved. | YES (mitigated, not cleared; accepted for local demo only, 2026-12-03) |
| R2 | Synchronous API blocks under long generations (DoS) | H | M | Async endpoints + job queue + timeouts. 2026-12-02: implemented — work runs in a thread pool, bounded `/runs` job model, execution deadlines and cooperative cancellation (Stage 1.1, 2.2, 4.1, 4.2). Timeouts remain cooperative (R14, R15). | RESOLVED (2026-12-02) |
| R3 | No CI gate (regressions ship) | H | M | Add lint+test+audit pipeline. 2026-12-02: `.github/workflows/ci.yml` runs on every push and pull request (py3.12 and py3.13: lock check, ruff format, ruff lint, pytest, non-blocking `pip-audit`); run #4 for `1b6f1b9` green. | RESOLVED (2026-12-02) |
| R4 | `diskcache 5.6.3` PYSEC-2026-2447, no fix | H | M | Keep NOT SECURITY-CLEARED; avoid disk cache; re-audit on upstream fix. 2026-12-02: reachability review found no diskcache store is ever created; "no prompt cache" now enforced in `LlamaCppBackend` (fail-closed) and by `tests/security/test_no_disk_cache.py`; the guard was confirmed against a real `llama_cpp.Llama` 0.3.38 object (local GGUF smoke test passed, `cache is None`). Advisory itself still open; pip-audit reports no fixed version. 2026-12-03: residual risk **accepted in writing for local educational/portfolio demonstration only** — see [`risk_acceptance_v0.1.0.md`](risk_acceptance_v0.1.0.md). Advisory remains open and visible in CI; NOT SECURITY-CLEARED. | YES (security; accepted for local demo only, 2026-12-03) |
| R5 | No observability (cannot detect/operate failures) | M | H | Local TraceStore + lifecycle/metrics (Stage 3/3.1); local trace-aware dashboard (Stage 4.3); dashboard/JSONL/OpenTelemetry still open for remote ops | NO (for ops) |
| R6 | Tool layer has no timeout/retry/rate-limit | M | H | Registry + cooperative timeout (interrupt + abandon + recovery) + bounded retry/concurrency (Stage 2.2). 2026-12-03 review against code and tests: `ToolExecutor` (`src/evident/runtime/executor.py`) enforces a per-attempt timeout bounded by the execution deadline, best-effort interrupt and abandonment, bounded retry with exponential backoff and jitter for retryable failures only, input/output byte caps, and bounded concurrency/queue admission (`CapacityError` → 503); it is wired from `EVIDENT_TOOL_*` settings in `runtime/service.py` and covered by `tests/unit/test_runtime_executor.py` (19 tests) and `tests/unit/test_runtime_registry.py` (6 tests). **Not implemented:** time-window rate limiting of tool calls (admission is concurrency/queue-based only), hard kill of a hung handler (R14), and sandboxing; tracked in D5. | PARTIAL — mitigated for timeout/retry/concurrency; tool rate-limit and sandbox open (2026-12-03). Original status: YES (Stage 2.2) |
| R7 | Per-query in-memory DB rebuild (perf/DoS) | M | M | Cache/pool; bound rows; benchmark | NO (P1) |
| R8 | Verification lexical, overfit to synthetic gold | H | M | Pluggable verifiers; evaluator v2; human adjudication | NO (research) |
| R9 | No DB migrations/backup | M | M | Migration hook + backup runbook | NO (P1) |
| R10 | README/docs stale → misrepresentation | M | L | Update docs (MVP) | NO |
| R11 | Single-host, no capacity/load data | M | M | Load/soak test | NO (P2) |
| R12 | No license/secret scanning in CI | M | M | Add to CI | NO (P2) |
| R13 | Residual trace-store robustness gaps (NEW-01–NEW-06) | L | L | Recorded as P3 debt (D31–D36); local-only, no external exposure | NO |
| R14 | Inference timeout is cooperative; a hung model call holds a concurrency slot (Stage 4.2) | M | M | Bounded concurrency, deadline checks, no replacement threads; shutdown drains active inference before backend close; documented as D37/D39 | NO (P2) |
| R15 | Bounded shutdown can expire with inference still active; backend remains open by design (Stage 4.2.1) | M | M | Admission closes first, active calls drain, incomplete shutdown is logged and backend is not closed underneath a call; no hard kill | NO (P2) |

## Release-blocking set (must clear or formally accept)
R1, R2, R3, R4. Until these are resolved or accepted in writing, EVIDENT must remain loopback-only and **not** production-ready or security-cleared.

Status 2026-12-02: R2 and R3 are resolved (evidence in their rows). R1 (auth is opt-in only) and
R4 (diskcache advisory, no upstream fix) remain open. No written acceptance of R1 or R4 exists yet;
that decision belongs to the project owner. EVIDENT remains loopback-only and **NOT
SECURITY-CLEARED**.

Status 2026-12-03: the project owner accepted R1 and R4 in writing **for local
educational/portfolio demonstration only** ([`risk_acceptance_v0.1.0.md`](risk_acceptance_v0.1.0.md)).
Both risks remain open. EVIDENT is **NOT PRODUCTION-APPROVED** and **NOT SECURITY-CLEARED**;
any non-loopback, shared or production exposure still requires R1 and R4 to be resolved.