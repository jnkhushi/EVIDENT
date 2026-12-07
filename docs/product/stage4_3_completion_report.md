# EVIDENT Stage 4.3 completion report — Trace-aware developer dashboard

Date: 2026-11-30
Scope: Stage 4.3 only. Adds local trace inspection to the existing Streamlit developer dashboard using existing API contracts and TraceStore. No commit, push, dependency, API contract, workflow, or historical research change. Phases 10–13 artifacts and protected paths were not modified.

## 1. What was implemented

Extended `src/evident/dashboard.py` with a third "Execution traces" tab.

### Execution discovery
- The API does not expose a private run-listing endpoint, and no such endpoint was added.
- The dashboard provides a run-ID input and "Load trace" button. Users enter a run ID/execution ID returned by the API or shown after an investigation.
- Empty history is handled gracefully: when no run ID is entered, the dashboard shows an informational state and does not call the API.

### Execution detail
- Displays run metadata from `GET /runs/{run_id}`: status, scenario, arm, seed, start/finish times, duration, run-level error, trace persistence status, and trace error.
- Does not display API keys, raw secrets, internal credentials, or sensitive environment values.
- Does not display the raw owner hash; ownership is enforced by the API.

### Timeline
- Displays persisted `lifecycle` events in timestamp order using `GET /runs/{run_id}/trace`.
- Shows kind, timestamp, and redacted lifecycle data only.
- Explicitly states that step-level history is not persisted in the stored trace; it does not reconstruct a fictional timeline.

### Tool activity
- Displays persisted `events` where `tool` is present: tool name, outcome, duration, attempt, retry decision, error category, redacted input/output metadata, and evidence references.
- Does not expose raw tool inputs or outputs.

### Evidence and provenance
- Shows `partial_evidence_ids` (retrieved, not necessarily verified), `verified_evidence_ids` (verified), and tool-event `evidence_refs` (referenced).
- Explicitly states that a trace reference is not proof of verification.

### Trace failure states
- Non-crashing UI states for trace not found, missing/expired/corrupt/oversized/inaccessible traces, persistence failures (`trace_persisted=false` / `trace_error`), API errors, API timeouts, unauthorized access, and empty traces.
- A 404 is never used to reveal whether another owner's run exists; it is shown as "not found or unavailable."
- `Unauthorized or missing API key.` is shown for 401 without run-ID enumeration.

## 2. Data flow and API contracts

Dashboard → API client → API endpoints → TraceStore

Existing contracts reused:
- `GET /scenarios`
- `POST /investigate` (investigation tab shows `execution_id`, `trace_persisted`, `trace_error`)
- `GET /runs/{run_id}` (run metadata, owner-scoped by `RunManager`)
- `GET /runs/{run_id}/trace` (trace record, owner-scoped by `TraceStore`)

No new API endpoint was added. No trace-listing endpoint was created. The dashboard supports optional `EVIDENT_API_KEY` client authentication via `X-API-Key`; raw keys are never stored or displayed.

Trace data contract:
- One JSON file per execution under `trace_store_dir`.
- Owner-scoped reads; different owners receive no record.
- Corrupt, oversized, malformed, or unreadable records are ignored and reported as unavailable.
- Lifecycle events and tool events are persisted; step spans are not persisted.
- Evidence references are available at trace level and in tool events.

## 3. What the dashboard can and cannot currently display

Can display:
- Executions known by run ID.
- Run status, timestamps, duration, scenario, arm, seed, and safe error summaries.
- Persisted lifecycle events chronologically.
- Persisted tool-call events with outcomes, durations, attempts, retry decisions, and redacted metadata.
- Evidence retrieved, verified, and referenced.
- Trace persistence status and failure reasons.

Cannot display:
- A list of executions without knowing a run ID.
- Executions owned by another principal.
- Step-level history not persisted in the trace.
- Raw tool inputs/outputs, prompts, secrets, or credentials.
- Whether a trace reference alone proves verification.

## 4. Security and ownership protections

- Reuses existing API-key authentication and run ownership isolation.
- No public trace-listing endpoint.
- No new endpoint that lists private executions.
- 404 responses are non-disclosing about other users' runs.
- `EVIDENT_API_KEY` is read only from the environment and used in request headers; it is not logged or displayed.
- Bounded request timeouts (10 seconds for trace calls; 30 seconds default; 600 seconds for investigation submission).
- Existing rate limits and security controls are unchanged.
- EVIDENT remains **NOT SECURITY-CLEARED**. The dashboard is local-first and must not be exposed publicly without the API's auth/TLS assumptions.

## 5. Tests and validation results

New tests: `tests/unit/test_dashboard_traces.py` (17 dashboard tests). Existing dashboard entrypoint test preserved.

| Check | Result | Exit |
|---|---|---|
| `pytest -q` | **260 passed, 1 warning** in 51.83s | 0 |
| `ruff format --check .` | **212 files already formatted** | 0 |
| `ruff check .` | **All checks passed** | 0 |
| `uv lock --check` | **Resolved 88 packages** | 0 |
| `pip-audit` | **2 findings**: `diskcache 5.6.3`, `PYSEC-2026-2447`, no fix | 1 |

The dependency advisory remains visible and unsuppressed.
Validation was automated via pytest; no manual browser validation was performed.

## 6. Known limitations and follow-up work

- No safe run-listing mechanism exists in the API; discovery requires a known run ID.
- The dashboard is single-process/local-first and calls the API over HTTP.
- TraceStore is local JSON with per-owner retention; invalid/corrupt files and stale temp files are not count-bounded.
- Step-level spans are held only in memory during execution and discarded when `run_with_steps()` raises; they are not persisted.
- No JSONL, OpenTelemetry, distributed trace backend, or durable run store.
- No `fsync` or explicit restrictive file permissions are claimed.
- Follow-up: safe run listing only if an authorized, owner-scoped endpoint is explicitly designed and tested; structured log pipeline/JSONL/OpenTelemetry remain open.

## 7. Release-readiness assessment

**Tested through automated tests only.** Not production readiness or security clearance.

**EVIDENT IS NOT SECURITY-CLEARED.** The unresolved `diskcache 5.6.3` / `PYSEC-2026-2447` advisory remains visible and unsuppressed.
