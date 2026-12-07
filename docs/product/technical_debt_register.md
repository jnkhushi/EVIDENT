# EVIDENT prioritized technical debt register

Date: 2026-11-29 (status reviews: 2026-12-02, Stage 4.4.1; 2026-12-02, post-push documentation correction)
Priorities: P0 release-blocking, P1 high, P2 medium, P3 low. No code changed.

Status convention (added in Stage 4.4.1): rows are never deleted. A resolved row keeps its
original text and its priority cell is replaced with `RESOLVED (stage)` or `PARTIAL (stage)`,
verified against the code on 2026-12-02. New items found after 2026-11-29 are appended below
the original table.

| ID | Area | Debt | Impact | Priority |
|---|---|---|---|---|
| D1 | API | Synchronous endpoints block the event loop; long generations tie up workers | Concurrency/throughput, timeouts | RESOLVED (Stage 1.1: work runs via `run_in_threadpool`; async `/runs` job model) |
| D2 | Auth | No authentication/authorization on API | Cannot expose beyond loopback | RESOLVED (Stage 1/1.1: optional API keys, constant-time compare, owner-scoped jobs; still loopback-default, not security-cleared) |
| D3 | CI | No `.github/` pipeline (lint/test/audit) | Regressions, no gate | RESOLVED (2026-12-02: `.github/workflows/ci.yml` ran green on py3.12 and py3.13 for `77e0bcf` and `1b6f1b9`; lint, format, lock check and pytest gate; `pip-audit` is intentionally non-blocking. Coverage, secret and license scanning remain absent — see D15 and R12) |
| D4 | Observability | Local JSON `TraceStore`, lifecycle events, metrics, and local trace-aware dashboard landed (Stage 3/3.1 and 4.3); no structured log pipeline, JSONL or OpenTelemetry | Cannot operate/debug at scale | P1 (partial) |
| D5 | Tool layer | Registry + timeout/retry + bounded concurrency landed (Stage 2/2.1); distributed rate-limit/sandbox open | Safety/reliability gaps | P1 (partial) |
| D6 | Agent | Monolithic synchronous `run()`; no step abstraction/durable state/cancellation | Extensibility, recovery | RESOLVED (Stage 4.1 step runtime + cooperative cancellation; durable state remains open under D20) |
| D7 | DB | Per-query in-memory DuckDB rebuild; single-file, no migrations/pooling | Performance, data mgmt | P1 |
| D8 | Error recovery | No retry/backoff/circuit-breaker; coverage-only repair | Resilience | PARTIAL (Stage 2 tool retries, Stage 4.2 transient-only inference retries with bounded backoff; no circuit breaker) |
| D9 | Docs | README stale re: experiments; no API ref/architecture/onboarding | Onboarding | P1 |
| D10 | Verification | Lexical/rule-based, tied to synthetic gold metadata | Generalization | P2 |
| D11 | Model adapters | Only 3 backends; no hosted providers; no per-call timeout/retry | Provider coverage | P2 |
| D12 | Evaluation | Synthetic only; no official benchmark adapters; no CI benchmark | External validity | P2 |
| D13 | Performance | No load/soak/throughput benchmark; single-host | Capacity unknown | P2 |
| D14 | Security | `diskcache` PYSEC-2026-2447 unresolved (transitive via `llama-cpp-python`; no fixed release) | Supply-chain risk; not reachable today (no diskcache store is created), guarded by the fail-closed prompt-cache check in `LlamaCppBackend` and `tests/security/test_no_disk_cache.py` (2026-12-02) | P1 (security) — open |
| D15 | Tests | No coverage measurement/gate | Coverage unknown | P3 |
| D16 | API | No versioning/SDK/pagination/job model | Integration ergonomics | PARTIAL (Stage 4.4/4.4.1: `/v1` router, sync Python SDK, async run/job model; no pagination or run listing) |
| D17 | Tool runtime | In-process handlers cannot be hard-killed; timeout is cooperative + abandon; abandoned slots recover on handler exit (Stage 2.2) | A hung handler pins a worker until it returns | P1 |
| D18 | Shutdown | Waits for active **and** abandoned handlers plus active inference; storage/backend close is skipped if any remain after the drain timeout (Stage 2.2/4.2.1) | Process may exit with open DB/backend handles | P2 |
| D19 | Architecture | Runtime unified in `ExecutionService`; no cross-process coordination | Single-process only | P2 |
| D20 | Lifecycle | `CANCELLED`/`TIMED_OUT` reachable; query-loop cancellation propagates (Stage 2.2); no durable run store | State lost on restart | P2 |
| D21 | Capacity | Abandoned-aware admission + exactly-once recovery (Stage 2.2); no orphan pending jobs | None known | P3 |
| D22 | Tool layer | Output schema + serialized-byte sizing; SQL tool serialized for safe interruption (Stage 2.2); no sandbox | SQL throughput capped at 1; isolation risk | P2 |
| D23 | Provenance | Local JSON `TraceStore` with owner-scoped retention and lifecycle events (Stage 3/3.1); local dashboard added (Stage 4.3); no JSONL/OpenTelemetry and no cross-process coordination | Persistent local audit trail; no centralized audit | P2 |
| D24 | Tool layer | `ScenarioSQLTool` serializes queries to make interruption connection-specific | Concurrent SQL calls queue and may hit tool timeout | P2 |
| D25 | Tool runtime | Admission-to-submit is not atomic; a thread admitted before another's abandonment may submit to a saturated pool (bounded by queue + deadline) | Brief queueing, then timeout; no unbounded growth | P3 |
| D26 | Shutdown | Queued (admitted, not yet active) callers are not drained; they fail on a shut-down pool without touching storage | None known; no storage access | P3 |
| D27 | Observability | `_submit` failure during shutdown is not recorded as a tool event | Minor trace gap | P3 |
| D28 | Tool layer | `ToolErrorCategory.CAPACITY` is unused; capacity is raised as `CapacityError` | Dead enum member | P3 |
| D29 | Observability | Trace writes use atomic replace but no `fsync` or explicit restrictive file permissions; a process crash can lose the last write | Minor durability gap | P3 |
| D30 | Observability | Trace retention is per owner and process-local; multiple processes sharing a root are not coordinated | Cross-process audit gaps | P3 |
| D31 | Observability | NEW-01: a non-ASCII `owner` value in a trace file can raise an unhandled `TypeError` in `TraceStore.read` | Local malformed trace can produce a 500 instead of 404 | P3 |
| D32 | Observability | NEW-02: per-file retention `unlink()` failures are swallowed and cleanup may still report success | Retention degradation can be hidden; disk growth unnoticed | P3 |
| D33 | Observability | NEW-03: invalid/corrupt JSON files are not retention-managed | Corrupt files can accumulate indefinitely | P3 |
| D34 | Observability | NEW-04: a running job cancelled by shutdown has no guaranteed terminal trace if the engine does not write one | Lifecycle gap for running shutdown cancellations | P3 |
| D35 | Observability | NEW-05: stale temporary files remain until the configured age threshold | Crash loops can accumulate temp files temporarily | P3 |
| D36 | Observability | NEW-06: Stage 3 documentation must retain interruption-cleanup and disk-bound caveats; the overclaims were corrected in Stage 3.1 | Future docs may overstate durability/bounds | P3 |
| AUD-01 | Agent | Stage 4.1 audit: `Step.run` catches only `Exception`; a `BaseException` such as `KeyboardInterrupt` can leave misleading `SUCCESS` step metadata | Misleading diagnostics during process interruption | P3 |
| AUD-02 | Agent/Observability | Stage 4.1 audit: failed-run step metadata is held only in the local `RunContext` and is discarded when `run_with_steps()` raises | Step spans are unavailable for failed runs; persistence is deferred | P3 |
| AUD-03 | Tests | Stage 4.1 audit: committed tests do not cover every cancellation/deadline boundary or concurrent isolation | Future boundary regressions could go undetected | P3 |
| AUD-04 | Docs | Stage 4.1 audit: the completion report said 203 formatted files; the independent check reported 204 | Documentation count drift only | P3 (informational) |
| D37 | Inference | Stage 4.2: model timeout is cooperative; a blocking call holds one inference concurrency slot until it returns | A hung backend can reduce effective inference capacity | P2 |
| D38 | Evaluation | Stage 4.2: the evaluation runner intentionally uses the raw backend, not `ReliableInferenceBackend` | Evaluation does not exercise retry/timeout wrapper behavior | P3 |
| D39 | Shutdown | Stage 4.2.1: shutdown admission and inference draining are bounded; a permanently blocked call can outlive the deadline and keep the backend open | Process may exit with open handles; no hard kill is possible in-process | P2 |

### Items added 2026-12-02 (Stage 4.4.1 state recovery and remediation)

| ID | Area | Debt | Impact | Priority |
|---|---|---|---|---|
| D40 | API | `/v1/investigate_query` used the direct-SQL body model, rejecting the SDK payload with 422 | SDK `investigate_query()` unusable | RESOLVED (Stage 4.4.1: `V1InvestigateQueryRequest`) |
| D41 | API | `/v1/investigate*` lacked legacy error mapping (Timeout/Capacity/Generation became 500) | Wrong status codes for clients | RESOLVED (Stage 4.4.1: shared `_execute_sync` for legacy and `/v1`) |
| D42 | API | Cancel convention differs: legacy `DELETE /runs/{id}`, v1 `DELETE /v1/runs/{id}/cancel` | Inconsistent contract | RESOLVED (Stage 4.4.1, owner-approved: v1 now `DELETE /v1/runs/{id}`; `/cancel` suffix removed pre-release) |
| D43 | API | `/health` and `/arms` are public; `/v1/health` and `/v1/arms` require the key and are rate-limited | Probes must use the legacy `/health` | P3 — documented intended contract (pinned by test) |
| D44 | SDK | `get_scenarios()` returns `{"data": [...]}` because the client wraps non-dict JSON | Surprising return shape | RESOLVED (Stage 4.4.1, owner-approved: returns `list[dict]`; pre-release SDK change) |
| D45 | Repo/CI | Git is not installed on the dev machine; Stages 1–4.3 are 6 local commits not pushed; CI has never run on them | No remote backup, no CI gate | RESOLVED (2026-12-02: Git for Windows (PortableGit) installed; all stages committed and pushed to `origin/main`; CI run #4 (`1b6f1b9`) green: 323 passed, 1 skipped per Python version. Git is not on `PATH`) |
| D46 | SDK | `EvidentConnectionError` subclasses `EvidentAPIError` with `status_code=0` sentinel | `except EvidentAPIError` also catches transport errors | P3 — documented in docstring; hierarchy unchanged |
| D47 | Tests | Starlette warns that `httpx`-based `TestClient` is deprecated (`httpx2`) | Future dependency upgrade needed | P3 |
| D48 | Repo | 38 ad-hoc tool-output `.txt` files in the repository root (untracked) | Clutter; risk of accidental commit | P3 — deletion awaits owner approval |

### Items added 2026-12-03 (demo walkthrough)

| ID | Area | Debt | Impact | Priority |
|---|---|---|---|---|
| D49 | Dashboard | `_fetch_trace` treated the `{"run_id", "trace"}` body of `GET /runs/{id}/trace` as the trace record; unit tests used hand-built fakes of the unwrapped record, so the defect went unnoticed | Execution traces tab showed an empty Stored trace (no state, agent, lifecycle or tool events) for every run | RESOLVED (2026-12-03, owner-approved: `_fetch_trace` unwraps `trace` and rejects malformed bodies; unit fakes now match the API body; `tests/integration/test_dashboard_api_trace.py` drives the real app. The old code fails 5 of the new tests) |

## Top 5 to address first
Historical list from 2026-11-29. Status on 2026-12-02: items 1, 2 and 5 are resolved (D3, D1, D2, D6);
items 3 and 4 are partial (D4, D5).

1. D3 CI gate (cheap, high leverage; protects everything else).
2. D1 async API + D2 API-key auth (unblocks safe external use).
3. D4 observability (logs/metrics/trace store) — prerequisite for operating the platform.
4. D5 tool registry + timeout/retry (turns the SQL guard into a real tool layer).
5. D6 step-based orchestrator (unblocks D8 recovery and future tools). D5 registry/timeout/retry landed in Stage 2A.