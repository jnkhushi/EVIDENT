# EVIDENT final product handoff: interactive reliability lab

Date: 2026-12-05
Branch: `hardening/v0.2.0` (local; not pushed, merged, tagged or released)
Scope: the interactive Streamlit lab built on the existing `/v1` API and the preserved research
artifacts. The runtime, API, security hardening and research artifacts are unchanged.

## 1. What was built

`src/evident/lab/` turns the previous three-tab dashboard into a six-page interactive lab:

| Module | Role |
|---|---|
| `app.py` | Streamlit pages: Home, Playground, Execution explorer, Comparison studio, Reliability and policy, Transparency. Dark theme. |
| `catalog.py` | Read-only loader for the recorded experiments: per-arm headline metrics with sample sizes, recorded paired differences, and an exploratory scenario-clustered paired bootstrap. Drops machine-specific fields (model paths). |
| `client.py` | `/v1` client: key sent only as a header, fixed safe error messages, the key-derived `owner` field removed, client-side deadline for polling. |
| `policy.py` | Labelled SQL examples, a local policy preview using the API's own `validate_select`, and the `restricted` lab mode. |
| `explain.py` | Turns a run record into pass/fail checks, a headline, tool-call rows (metadata only) and generation rows. Missing fields are reported as "not recorded", never guessed. |
| `__main__.py` | `python -m evident.lab`: starts a loopback API and the UI with a fresh in-memory key, then stops both. |

`src/evident/dashboard.py` stays the Streamlit script (`evident-dashboard` still works). Its
`main()` now renders the lab; the original three-tab view is kept as `legacy_main()` together
with its tested helpers. `run()` adds the theme flags; the existing entry-point test is unchanged
and passes.

## 2. What works (verified)

Verified in a live browser session against the loopback API (fixture backend, process isolation),
and by automated tests:

- **Playground:** async runs for each of the four strategies or all four at once; live status
  polling that stops when the runs finish; cancellation through `DELETE /v1/runs/{id}`; the
  synchronous query-loop agent; a live side-by-side for runs sharing a scenario and seed.
  Unsupported options (free-text questions, model choice, Phase 12/13 research arms) are
  disabled, and their tooltips say why.
- **Execution explorer:** five checks (schema, coverage, verification, task completion, answer
  rule-correctness) with a one-line headline; a timeline chart of the recorded tool and
  inference calls; tool-call metadata (isolation mode, termination); claims, citations,
  generations and repairs; verification issues; evidence sets; the stored lifecycle trace.
- **Comparison studio:** one experiment at a time (3 research phases, 3 pilot runs, 2 fixture
  harness checks), never pooled; filters by domain, scenario, arm and metric; per-arm bars with n;
  recorded paired differences with 95% CIs (forest plot); an exploratory bootstrap for the
  filtered view. The bootstrap reproduces the recorded Phase 12 interval
  (typed_validation − structured: −0.1875, CI [−0.375, −0.031]) and the Phase 13 report interval
  (adaptive_fallback − structured: +0.1875, CI [0.000, 0.375]). Phase 13 is shown as NO-GO, and
  adaptive_fallback as not a success.
- **Reliability and policy:** the policy preview and real API calls. In the live session:
  - `DROP TABLE` was rejected with HTTP 400 `policy_rejected`.
  - A runaway recursive query returned HTTP 504 after 5.03 s (tool timeout 5 s), and the
    recovery query then returned HTTP 200.
  - The authentication demo returned 401 without the key and 200 with it.
  - In the cancellation demo, the API answered `cancelling` and both runs ended `cancelled`.
- **Home and Transparency:** recorded and live numbers kept separate, each with its provenance;
  architecture, methods, limitations, reproduction commands, and the open `diskcache` advisory.
- **Secrets and paths:** a scan of the rendered page text found no drive paths, home paths,
  model file paths or owner hashes. The API key never reaches the browser: Streamlit runs the
  Python on the server and only rendered elements are sent to the page.

## 3. Tests

New tests (all passing):

| File | Covers |
|---|---|
| `tests/unit/test_lab_catalog.py` | Artifacts present and unchanged by loading (hashes); Phase 13 NO-GO numbers; bootstrap reproduces recorded intervals; no machine paths; fixture labelling; filters; edge cases. |
| `tests/unit/test_lab_client.py` | Safe error mapping (no detail leak on 500), key only in the header, owner stripping, URL-encoded run IDs, client deadline, malformed traces. |
| `tests/unit/test_lab_policy_explain.py` | Every labelled example matches the real validator; restricted mode; explanation checks and headline; metadata-only tool rows. |
| `tests/unit/test_lab_launcher.py` | Loopback binding; inherited keys dropped; only the digest goes to the API; fixture backend and process isolation pinned; busy ports refused; stale data cleanup. |
| `tests/unit/test_lab_app.py` | Every page rendered headlessly with Streamlit `AppTest`: no exceptions, NO-GO and synthetic labels visible, offline API degrades to clear messages, restricted mode blocks custom SQL, missing artifacts handled. |
| `tests/integration/test_lab_api.py` | The lab client against the real API in process isolation: run lifecycle, explanation, stored trace, cancellation, 404, query-loop agent, every policy example, 504 kill and recovery, 401. |

65 new tests in total. Full-suite results on Windows are in §7.

## 4. How to launch

```bash
uv run python -m evident.lab                       # UI http://127.0.0.1:8501, API 127.0.0.1:8000
uv run python -m evident.lab --api-port 8010 --ui-port 8511 --tool-timeout 5 --open-browser
```

Ctrl+C stops both processes. The launcher refuses busy ports. It runs the API from a private
temporary directory, so a `.env` in the checkout is never read, and it removes that directory on
exit. A directory left by a force-killed launcher is removed on the next launch, once its
launcher process no longer exists.

To use the UI against an API you started yourself (for example one with a model backend):
set `EVIDENT_API_URL` and `EVIDENT_API_KEY` in the UI's environment and run `evident-dashboard`.

## 5. Deployment status

**No externally accessible deployment was made.** The lab runs on loopback only. A public
deployment would need a hosting account, a purchase or approval, and an authenticating proxy;
none of these was authorized, and this work created no accounts and bought nothing.

Facts a restricted deployment would have to account for:

- Streamlit has no user authentication. Anyone who can reach the UI can use the API through it,
  with the UI's key. Put the UI behind an authenticating reverse proxy (SSO or VPN), with TLS.
- Set `EVIDENT_LAB_MODE=restricted`, so only curated example queries can be sent.
- The `production` profile refuses the fixture backend. A shared demo with the fixture backend
  therefore runs in the development profile, and must not be described as a production deployment.
- The UI's key should come from a secret store, not a shell profile; the API should use
  `EVIDENT_API_KEY_SHA256` or `EVIDENT_API_KEYS_FILE`.
- `Dockerfile` and `compose.yaml` predate the lab. They do not copy `experiments/` (the lab then
  says the recorded results are not present) and do not configure keys. They were not changed or
  run: there is no Docker on the development host.
- Process isolation is resource isolation, not a sandbox, and the `diskcache` advisory
  (PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v) is still open.

None of this deployment path has been executed or verified.

**Update (same day):** a public path for the lab was then prepared and tested locally. It uses
Streamlit Community Cloud, an access-code gate (optional since 2026-12-11: an open demo skips
only the gate), an embedded loopback API and per-session limits. See
[`PUBLIC_DEPLOYMENT.md`](PUBLIC_DEPLOYMENT.md) §2.1. It has still not been deployed.

## 6. Known limitations

- Live runs use the deterministic fixture backend, so their output text is canned. The lab says
  so on every run. Recorded model results come from the preserved artifacts.
- The API has no run-list endpoint, so the playground lists only the runs started in the current
  browser session.
- Fixture runs finish in about 100 ms, so the cancellation demo may cancel a run outright, catch it
  running, or arrive after it completed. The table shows what happened.
- `pyproject.toml` (protected) declares `streamlit>=1.40`. The lab uses newer Streamlit features
  (top navigation, badges); `uv.lock` pins 1.67.0, which is what was tested.
- Streamlit's server logs a harmless `ConnectionResetError` on Windows when a browser tab
  disconnects, and its front end probes path-prefixed health URLs on deep links (404s). Neither
  affects the lab.
- Verified on Windows only. The new tests were not run on Linux (WSL) in this pass.

## 7. Verification record

Recorded on 2026-12-05, Windows 11, Python 3.12, from the working tree:

- Lint: `ruff check src tests` and `ruff format --check src tests` both clean; `git diff --check`
  clean.
- Full suite: `python -m pytest -q -rs` gave **552 passed, 6 skipped** (558 collected: the
  previous 493 plus 65 new). The 6 skips are the same platform skips as before: 5 POSIX file-mode
  tests and 1 Linux-only `PR_SET_PDEATHSIG` test. Git's bundled `openssl` was on `PATH`;
  without it, the 2 certificate tests also skip (549 passed, 8 skipped in an earlier run).
- Protected artifacts: all 224 files match their recorded SHA-256 hashes (0 mismatches, 0
  missing, 0 extra; aggregate hash unchanged).
- Interactive smoke test: the launcher started on 127.0.0.1:8010 (API) and 127.0.0.1:8511 (UI),
  and every page was exercised in a browser. Afterwards no lab processes or listening ports
  remained. The forced stop left one data directory; the stale-directory cleanup removed it.
- Not run in this pass: the Linux (WSL 2) suite, hosted CI, Docker.
