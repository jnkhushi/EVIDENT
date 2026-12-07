# EVIDENT Stage 4.4.1 — Independent read-only audit report

Date: 2026-12-02
Auditor: a separate read-only review agent with no access to the implementer's working
context. It was given the defect descriptions, the claimed change set, and the pre-4.4.1
hash baseline. It was not allowed to modify the repository, run Git, sync or install
dependencies, or run formatters in write mode.
Scope: the Stage 4.4.1 change set as it stood when the audit started, with 37 contract tests.
The follow-ups listed in section 6 were made after the audit and were re-checked separately,
as described there.

## 1. Verdict

**B — APPROVED WITH MINOR FINDINGS.** No material findings. Both defects are fixed, which
the auditor confirmed with its own probes against the real application. Legacy status codes,
bodies and headers are preserved, and no exception text reaches clients.

Conditions: correct the completion report's file table and its "All 10 SDK methods" claim.
Optionally, add an end-to-end 504 test. The security status is unchanged: **NOT
SECURITY-CLEARED** (`diskcache 5.6.3` / PYSEC-2026-2447 open).

## 2. Method

- Read in full: `api/main.py`, `api/v1.py`, `api/models.py`, `sdk/client.py`,
  `tests/integration/test_api_v1_contract.py`, the fake-clock section of
  `tests/unit/test_inference_reliability.py`, and the three changed or new documents.
- Compared `main.py` against the committed HEAD version, extracted read-only from `.git`
  objects, and against the earlier Stage 4.4 diff.
- Probed independently with a script outside the repository: `TestClient` +
  `create_app(Settings(...), backend=FixtureBackend())`, temporary DB and trace dirs.
- Compared the repository against the pre-4.4.1 baseline hash manifest before and after its
  own runs. The repository was unchanged by the audit.

## 3. Commands and results (auditor's runs)

| Command | Result | Exit |
|---|---|---|
| Hash snapshot vs baseline | Exactly the 9 claimed files added or changed; none under `experiments/`, `data/`, `.github/`, `pyproject.toml`, `uv.lock` | 0 |
| Full pytest (`-B -p no:cacheprovider`) | 314 passed, 1 warning (Starlette httpx deprecation) | 0 |
| Fake-clock test, 5 repeats | 5/5 passed | 0 |
| `ruff format --check --no-cache src tests` | 91 files already formatted | 0 |
| `ruff check --no-cache src tests` | All checks passed | 0 |
| `uv lock --check` | Resolved 88 packages | 0 |
| `pip-audit --skip-editable` | `diskcache 5.6.3` PYSEC-2026-2447 (listed twice), no fix | 1 |
| Auditor probe script | All checks as expected | 0 |

## 4. Contract verification (auditor probes)

**Defect A**
- `/v1/investigate_query` returns 200 for `{scenario_id, seed}` and with the default seed.

**Validation parity, legacy vs v1 (identical on every case)**
- `seed` values `"7"`, `7.0` and `true` are accepted (pydantic lax mode).
- These return 422: `seed` `7.5` and `null`, an extra `arm`, an extra `sql`, a 129-character
  id, an integer id, a `[]` body, and malformed JSON.
- An unknown scenario returns 404.

**Defect B, on all four routes**
- Timeout → 504, Capacity → 503, Generation → 502 and an unexpected `ValueError` → 500.
- Bodies are generic, `request_id` equals `X-Request-ID`, security headers are present, and
  the injected marker text never leaked.

**OpenAPI**
- `GET /openapi.json` returns 200.
- `/v1/investigate_query` references `V1InvestigateQueryRequest` (`scenario_id`, `seed`).

**Auth, with keys configured**
- `/v1/investigate_query` returns 401 with no key or a wrong key, and also for an invalid body
  sent without a key. It returns 200 with the valid key.
- `/health` and `/arms` are public. `/v1/health` returns 401.

**Run routes**
- 404 parity holds. `DELETE /v1/runs/x` returns 405, which is unchanged.

**Imports and routing**
- No circular import: `v1` imports `main` lazily inside handlers, and `main` imports `v1`
  inside `create_app`. No route overlap.

## 5. Findings

| # | Severity | Location | Finding | Recommendation |
|---|---|---|---|---|
| 1 | Minor | `stage4_4_1_completion_report.md`, file table | Listed this audit report as new before it existed | Write the file or remove the row |
| 2 | Minor | `stage4_4_1_completion_report.md`, test table | "All 10 SDK methods" claimed, but the test called 9 (`get_run_trace` missing) | Add `get_run_trace` or correct the claim |
| 3 | Minor (test gap) | `test_execution_errors_map_identically` | Patching the service method skips `_raise_for_sync`. The patching itself is acceptable (per-instance monkeypatch, real routing and handlers). No test drove a real `TIMED_OUT` → 504, and 503 is covered only by patching. Not tautological: the tests fail with either defect present. | Add a real-deadline 504 test |
| 4 | Info | `api/main.py` (`_execute_sync`) | Legacy `/investigate_query` now also logs "execution timed out". Log-only, and disclosed. | None |
| 5 | Info | Fake clock | Correct. `reliability.py` uses only `monotonic`, `sleep` and `perf_counter`, all of which the namespace provides. The backoff is deterministic (0.05 s against a 0.03 s deadline). Only the module's `time` name is patched. | None |
| 6 | Info | `v1.py`, `client.py` | Two claims could not be checked against a prior version: that the SDK changes are docstring-only, and that the v1 lower-casing was removed. The pre-4.4.1 files were never committed and the baseline holds only hashes. The current code is consistent with both claims. | Commit Stage 4.4 / 4.4.1 so future audits can diff |
| 7 | Info | Repository | The CRLF claim checks out: 125 CRLF-only files, all under `experiments/` or `data/`. The 38 root `.txt` files (D48) and `.github/workflows/ci.yml` (D3) exist. | None |
| 8 | Info | `/query`, `/v1/query` | A 400 response returns `str(QueryPolicyError)` as its detail. This predates 4.4.1 and is unchanged. | Consider a review in a future security pass |

## 6. Post-audit follow-ups (implementer)

| Finding | Action | Verification |
|---|---|---|
| 1 | Wrote this report | File exists |
| 2 | Added a `get_run_trace` call on a completed run to `test_sdk_full_contract_against_real_app`. The "All 10 SDK methods" claim is now accurate. | Test passes |
| 3 | Added `test_real_execution_deadline_is_504` (4 cases): a real slow backend with a 0.2 s execution deadline, no patching. 503 is still covered only by patching; recorded as a limitation in the completion report. | 41/41 contract tests pass; the timing-sensitive tests passed 5/5 repeats |

The implementer's final validation after the follow-ups:

| Command | Result | Exit |
|---|---|---|
| Full pytest | 318 passed, 1 warning | 0 |
| Contract tests | 41 passed | 0 |
| `ruff format --check` | 91 files already formatted | 0 |
| `ruff check` | All checks passed | 0 |
| `uv lock --check` | 88 packages | 0 |
| `pip-audit --skip-editable` | diskcache PYSEC-2026-2447 open | 1 |

The independent auditor's re-check of these follow-ups is recorded in section 7.

## 7. Auditor re-check of follow-ups

The same independent auditor re-checked the follow-ups under the same read-only rules. It
made no repository modifications.

**Re-check verdict: A — APPROVED. No material or minor findings remain.** The security
status is unchanged: **NOT SECURITY-CLEARED** (`diskcache 5.6.3` / PYSEC-2026-2447 open;
no dependency change, so pip-audit was not re-run by the auditor. The implementer's final run
reported exit 1 with this finding).

| Check | Result |
|---|---|
| `test_real_execution_deadline_is_504` | Sound. A real `_SlowBackend` sleeps 0.5 s against a 0.2 s execution deadline, with nothing patched. A real `TIMED_OUT` outcome reaches 504 through `_raise_for_sync` on all four routes. Margin is more than 2× the deadline; about 0.8–1.0 s per case. |
| `get_run_trace` coverage | Reasonable. The test waits for the run to finish (up to 5 s, checking every 0.05 s), asserts `completed`, then checks `run_id` and `execution_id` in the returned trace. Residual risk: the 5 s limit on a very slow CI runner. |
| `_settings` / `_client` `**overrides` | Correct; the fixed test settings still take precedence. |
| Contract file, 3 auditor runs | 41 passed, 1 warning, exit 0 each time (14–18 s) |
| Full suite | 318 passed, 1 warning (Starlette httpx deprecation), exit 0 |
| `ruff format --check --no-cache src tests` | 91 files already formatted, exit 0 |
| `ruff check --no-cache src tests` | All checks passed, exit 0 |
| Snapshot vs baseline | Exactly 10 files: the 9 earlier ones plus this report. Nothing under `experiments/`, `data/`, `.github/`, `pyproject.toml` or `uv.lock`. |
| This report (sections 1–6) | Faithful to the original findings, severities, commands and verdict; no overstatement. The 5/5 repeat figure is the implementer's and is labelled as such. The auditor ran 3 repeats. |
| Completion report | Accurate. Counts are correct (41 contract, 318 total, +41). "All 10 SDK methods" is now true. It discloses the 503 patch-only coverage and the timing of the 87-test focused run. |

Cosmetic notes (no action required for approval):
- In `stage4_4_1_completion_report.md` section 4, the before/after sentence mentions only
  200 and 502. The suite now also asserts 504.
- One table row in that section is long and unwrapped.

### Final verdict

**A — APPROVED** for Stage 4.4.1 code, tests and documentation, with no outstanding findings.
This is not a security clearance. The `diskcache` advisory remains open, and the owner
decisions D42 (cancel route) and D44 (`get_scenarios` shape) are still pending.
*(Superseded by section 8: the owner has since decided both, and they are implemented.)*

## 8. Second re-check: owner-approved contract changes

After verdict A, the owner approved two pre-release contract changes: v1 cancel moved to
`DELETE /v1/runs/{id}`, and SDK `get_scenarios()` now returns a plain list. **D42 and D44 are
therefore resolved**, and the "still pending" statement in section 7 is no longer current.
The same auditor re-checked these changes under the same read-only rules and modified
nothing.

**Re-check verdict: A — APPROVED.** No material or minor findings.

**Routes (real app, two API keys)**
- `GET` and `DELETE /v1/runs/{id}` both work on the same path, and OpenAPI shows both
  methods. `GET /v1/runs/{id}/trace` is unaffected.
- The old `DELETE /v1/runs/{id}/cancel` now returns 404. Legacy `DELETE /runs/{id}` still
  returns 200.
- The DELETE requires a key (no key or a bad key → 401).
- Owner isolation holds: the other owner's DELETE and GET both get 404.
- A repeat cancel returns 200 on both v1 and legacy. An unknown id returns 404.

**SDK against the real app**
- `get_scenarios()` returns a list of 6 scenarios, identical to the `GET /v1/scenarios` body.
- `cancel_run()` returns `{run_id, status}`. An unknown id raises `EvidentAPIError` 404.

**Scope**
- Only the DELETE path changed in `v1.py`.
- Only `cancel_run` and `get_scenarios` changed in `client.py`.

**Validation (auditor)**

| Check | Result |
|---|---|
| Full pytest | 318 passed, 1 warning, exit 0 |
| `ruff format --check` | 91 files already formatted, exit 0 |
| `ruff check` | All checks passed, exit 0 |
| `uv lock --check` | 88 packages, exit 0 |
| Snapshot vs baseline | Exactly 11 files; no protected paths touched |
| Stale references | No stale `/cancel` or `{"data": ...}` references in docs, README, src or tests |

**Informational notes**
1. This report's section 7 had become stale. It is addressed by this section and the note
   added to section 7.
2. `get_scenarios()` returns `[]` when a successful response is not a JSON list. *Implementer
   action:* documented in the method's docstring, with no behaviour change.
3. Unknown paths, including the removed `/cancel`, return Starlette's routing 404 `{"detail":
   "Not Found"}` with no `request_id`. This predates 4.4.1 and is not a regression.

**Status:** NOT SECURITY-CLEARED. `diskcache` PYSEC-2026-2447 remains open.
