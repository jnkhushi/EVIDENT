# EVIDENT Reliability Lab: public interactive deployment

Date: 2026-12-05, updated 2026-12-07 (§7.5) and 2026-12-11 (open demo, §2.1) · Status:
**prepared and tested locally; not deployed.** There is no public URL yet. Section 6 lists exactly
what is needed from the owner to deploy.

This guide covers the interactive lab only (`src/evident/lab`). It does not make the API public,
and it is not a production deployment: the live backend is EVIDENT's deterministic fixture,
which the `production` profile deliberately refuses.

## 1. Platform

**Streamlit Community Cloud**, chosen because it is free, serves HTTPS on a `*.streamlit.app`
address, runs Streamlit natively, and can make an app from a private repository public.
Facts checked on the official documentation on 2026-12-05:

- Free. One app from a private repository at a time; that app can be made public.
- Builds from a GitHub repository. Secrets are entered in the app's Advanced settings, as
  `secrets.toml` content, and never committed.
- Runs `streamlit run` from the repository root. `.streamlit/config.toml` must be at the root.
- Uses **the first dependency file found**: `uv.lock` comes before `requirements.txt`. This
  repository's `uv.lock` (unchanged) is what will be installed; no second dependency file was
  added, because it would be ignored. The project package itself must be installed too (as
  `uv sync` does by default). The SQL workers need it, and `streamlit_app.py` refuses to start
  without it. Whether the platform installs it was not verified.
- Default Python 3.12 (the project needs 3.12 or 3.13). Debian 11.
- Resource limits "as of February 2024": about 690 MB to 2.7 GB of memory and up to 2 cores. The
  limits may change without notice. Apps with no traffic for 12 hours go to sleep; a visitor can
  wake them.
- The platform **overrides** some settings, whatever `config.toml` says:
  `server.enableXsrfProtection = false`, `browser.gatherUsageStats = true`,
  `client.showErrorDetails = false`, `server.runOnSave = true`.
  In Streamlit 1.67, `showErrorDetails = false` means "stacktrace", so tracebacks would reach
  visitors. `streamlit_app.py` therefore sets `client.showErrorDetails` to `"none"` at runtime,
  which Streamlit allows for this option. This is tested locally, but not yet on the platform.

Rejected options:

- Hugging Face Docker Spaces need a paid plan.
- Render's free web service (0.1 CPU, 512 MB, spins down) is too small for Streamlit, the API and
  a SQL worker.
- Anything that needs a purchase was out of scope.

## 2. Architecture on the host

```
browser ──HTTPS──► Streamlit Community Cloud ──► streamlit_app.py (public mode)
                                                   │  access-code gate (or open demo), limits
                                                   │  HTTP + in-memory X-API-Key
                                                   ▼
                                     EVIDENT /v1 API on 127.0.0.1:<random port>
                                     development profile · fixture backend · auth · rate limit
                                                   │
                                                   ▼
                                     SQL worker processes (policy re-check, timeout kill)
```

- `streamlit_app.py` is the only public entry point. It **forces** public mode, whatever the
  environment says, and points the lab at this checkout's `data/` and `experiments/`.
- `evident.lab.hosted` starts the unchanged API as a child process. It binds to loopback on a
  random free port, so the platform cannot route traffic to it. A fresh random key is created for
  each start and kept only in memory; the child receives only its SHA-256 digest.
- The API's own security controls stay on: key authentication, rate limit, authentication-failure
  limit, body size limit, SQL policy, and process-isolated workers. Nothing in the API was changed
  or weakened.

### 2.1 Access modes

The hosted lab has two access modes, chosen with one setting, `EVIDENT_LAB_ACCESS`, in the
platform's Secrets (or the environment, which wins):

| Mode | Setting | Who can open the lab |
|---|---|---|
| **Access code** (default) | absent, or any value other than `open` | Only people with the code. Without a valid `EVIDENT_LAB_ACCESS_CODE_HASH`, no page renders. |
| **Open demo** | `EVIDENT_LAB_ACCESS = 'open'` | Anyone with the URL, without a code. Meant for a public recruiter demo. |

Only the exact value `open` (case and surrounding spaces ignored) opens the demo. Anything else,
including a typo, `true`, `1`, a non-text value or a Secrets store that cannot be read, keeps the
gate. The open demo skips **only** the gate. Everything else in this document still applies,
because it depends on public mode, which `streamlit_app.py` always forces, and not on the gate:

- curated SQL only, refused on the server otherwise;
- per-session and global budgets;
- the loopback API with its in-memory key; inherited `EVIDENT_API_URL` / `EVIDENT_API_KEY` are
  ignored;
- the fixture backend; no language model can be selected or configured from outside;
- run-ID isolation between browser sessions;
- hidden tracebacks; neither access setting is passed to the API process.

In public mode there is no privileged or administrative function behind the gate, so opening it
exposes nothing beyond the demo. Covered by `tests/security/test_lab_open_demo.py`.

## 3. Security requirements and how each one is met

| Requirement | Control | Evidence |
|---|---|---|
| HTTPS | Provided by the platform on `*.streamlit.app`. | Not verifiable until deployed (§7). |
| Authentication | Access-code mode (the default; an open demo skips this row, §2.1). `evident.lab.gate`: every page sits behind an access code. Only a salted PBKDF2-SHA256 hash is configured (600,000 iterations by default; at least 200,000 accepted), compared with `hmac.compare_digest`. The gate fails closed: without a valid hash, no page renders. Unlock lasts for the browser session (at most 8 h). The code never appears in a URL. | Unit tests; live check below. |
| Brute-force protection | Per session: 5 wrong codes lock the session for 60 s, doubling on each further lockout up to 15 min. Globally, every verification takes a token from one of two buckets that refill continuously: a session's first attempt uses the first-attempt bucket (20 at once, then 1 per 15 s); later attempts use the retry bucket (10 at once, then 1 per 30 s). Guessing is therefore bounded to 30 attempts at once and 6 per minute sustained across all sessions, the same rate as the earlier fixed window. Refused attempts are turned away before any PBKDF2 work. | Unit tests (`test_global_guessing_rate_stays_bounded`, lockout and escalation tests); app tests. |
| Gate availability | Repeating wrong codes drains only the retry bucket and quickly locks the attacker's own session, so new visitors still get in. A wait is never longer than one refill interval (15 s for a first attempt), instead of the earlier 5-minute global lockout. | `test_one_visitor_repeating_wrong_codes_cannot_lock_out_others`, `test_locked_out_visitor_does_not_block_another_visitor`. |
| Rate limiting | Enforced in the Streamlit server process, never in the browser. Per session over 10 min (global in brackets): 40 runs (600), 40 queries (600), 10 demos (120), 120 explorer look-ups (1,000), 300 automatic status polls (2,000), 20 cancellations (200), and 600 API requests of any kind (2,400, below the API's 3,000 per 10 min for the shared key). The API-request budget is charged inside the lab's HTTP client before each request is sent, so anything not covered by a specific budget is still metered. Status polling is limited to one poll per 2 s by the server, whatever the browser's timer asks for, and stops 180 s after a run was submitted. The sidebar health check is reused for 15 s. The timeout demo runs one at a time per process. | `tests/unit/test_lab_visitor_limits.py` (real app code against a fake API that counts requests actually sent). |
| Request limits | SQL text up to 4,000 characters; API body up to 16 KB; `maxUploadSize` 1 MB (the lab has no upload control); `maxMessageSize` 50 MB. | Config test. |
| Resource controls | Hosted API settings: 2 concurrent jobs, queue of 8, 120 s job timeout, 60 s execution deadline, 5 s tool timeout, at most 2 SQL workers with the default 1,024 MB cap (not lowered: on Linux it is `RLIMIT_DATA`, and a warmed-up worker uses about 509 MB of data segment) and DuckDB limited to 128 MB, tool output up to 256 KB, traces up to 200 files kept for 1 h. No warm spare worker (`EVIDENT_TOOL_WORKER_MIN_IDLE=0`), and workers idle for 60 s are stopped (`EVIDENT_TOOL_WORKER_IDLE_TIMEOUT_SECONDS=60`). Bounded API restarts: 3 per 10 min. | `test_hosted_settings_are_valid_and_tighter_than_defaults`; `tests/runtime/test_pool_idle_reaping.py`; `test_lazy_pool_with_idle_timeout_starts_stops_and_recovers`. |
| Credentials stay server-side | The API key exists only in server memory and is sent only as a header to 127.0.0.1. The access-code hash lives in the platform's secret store. Run records shown to visitors have the key-derived owner removed. No secret file is in the repository; `.streamlit/secrets.toml` is git-ignored. | Rendered-page scan: no key, hash, code, path or e-mail. |
| No arbitrary SQL | Public mode sends only the 9 curated examples. The check runs on the server inside `_send_query`, so a forged click on the disabled button still sends nothing. The API checks the policy again, and so does the worker. | `test_custom_sql_is_refused_server_side_in_public_mode`; live check. |
| No filesystem access or code execution | There is no control or endpoint for files, shell commands or uploads. File-reading SQL functions are deny-listed, and the worker disables DuckDB external access. The API is not reachable from outside. | Policy example tests; listening-socket check. |
| Honest labelling | Every page carries a banner: "Deterministic demonstration execution … No language model is called." Each run shows backend `fixture`. Recorded results are labelled historical. | Live check. |

Not claimed: production readiness, sandboxing (process isolation is resource isolation, not a
sandbox), security certification, or legal clearance. The `diskcache` advisory PYSEC-2026-2447 /
CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v remains open; `diskcache` is not in the runtime dependency
set exported from `uv.lock`.

### 3.1 Security audit of the public-mode code (2026-12-06)

| Area | Finding | Status |
|---|---|---|
| Authentication bypass | The gate runs in `main()` before `st.navigation`, so every page and deep link goes through it. Unlock state is server-side session state; no widget key can set it. Streamlit's `/_stcore` and `/media` endpoints serve no lab data, static serving is off, and the lab has no upload widget. | No bypass found. |
| Fragment reruns after expiry | The run monitor fragment can keep polling for up to the fragment's lifetime after the 8 h unlock expires. The next full rerun shows the gate. | Accepted (low). |
| Brute force | Throttling is checked before hashing, so refused attempts cost no PBKDF2 work. | OK. |
| Gate denial of service | Was: the global failure cap (30 per 5 min) locked out every visitor while one attacker kept failing. Now (2026-12-07): two continuously refilling global buckets, one for first attempts and one for retries, plus an escalating per-session lockout (§3). One visitor, or one browser tab, repeating wrong codes can no longer lock others out. **Residual:** a script that opens a new Streamlit session for every guess can still use up the first-attempt bucket while it keeps going, delaying other new visitors by up to about 15 s per attempt; it still cannot guess faster than 6 per minute. Streamlit gives no trustworthy client address (`st.context.ip_address` comes from the WebSocket connection, may be the platform's proxy, and is documented as spoofable), so the gate does not key on one. | Mitigated; residual risk documented. If it happens: rotate the code or make the app private. |
| Rate-limit bypass | Per-session budgets reset with a new browser session, but a new session must enter the access code again, and the global budgets do not reset. In an open demo a new session needs no code, so the global budgets are the only bound. | Accepted; global caps bound it. |
| Open demo (added 2026-12-11) | `EVIDENT_LAB_ACCESS=open` skips the gate only. Parsing fails closed; every other control is keyed on public mode. **Residual:** anyone, including crawlers and scripts, can open sessions and use up the global budgets, so real visitors may see "Usage limit reached"; more concurrent sessions raise memory use towards the platform limit (§8). | Accepted for a public demo; revert by removing the setting and rebooting. |
| Unmetered actions | Was: explorer look-ups, status polling, health checks and cancellation were not budgeted. Now (2026-12-07): every API request the lab sends is charged to the visitor's session before it is sent; look-ups, polls and cancellations have their own budgets; polling is paced and stopped by the server; health checks are cached; the cancel button is checked again on the server. | Fixed; covered by `tests/unit/test_lab_visitor_limits.py`. |
| Cross-visitor run access (found 2026-12-07) | All visitors share the lab's one API key, so the API cannot tell their runs apart: anyone who knew another visitor's run ID could open it in the explorer. Run IDs are 128-bit random and the content is fixture output, so the exposure was small. In public mode the explorer now opens only run IDs started in the same browser session, checked on the server before any request. | Fixed; `test_explorer_refuses_run_ids_from_other_sessions`. |
| Secret exposure | The API key lives only in memory and goes only to 127.0.0.1. The access-code hash is no longer passed to the API child process (fixed). Tracebacks are hidden at runtime despite the platform override (fixed). | Fixed; platform behaviour unverified. |
| Unsafe API access | The API binds to loopback on a random port; docs are off; custom SQL is refused on the server; all other inputs come from fixed options. | OK. |
| Process cleanup | On normal exit the API child and its data directory are removed (with a retry for Windows file locks). A force-killed process leaves both behind; the data directory is removed at the next start, and the platform's container restart ends orphaned processes. | OK on Windows; Linux and platform unverified. |
| Hosting compatibility | Every locked runtime wheel supports glibc 2.28 or lower; Debian 11 has 2.31 (pyarrow 26.0.1 needs the most, 2.28). The worker memory cap was restored to the Linux-measured default (fixed). Python 3.12 is the platform default. | Checked on Linux (WSL, glibc 2.43): see §7.2. Debian 11 itself was not run. |
| Package installation (found on Linux) | SQL workers start in isolated mode (`python -I`), which ignores `PYTHONPATH`. With the project package not installed, the UI and API came up but every run failed with `tool_policy`. The `src/` path fallback in `streamlit_app.py` was removed; the entry point now refuses to start unless `evident` is installed. Worker isolation was not changed. | Fixed; tested on Linux and in a unit test. |
| Memory (found on Linux) | Was: Streamlit 238 MB, API 188 MB, two SQL workers 166 and 165 MB, about 757 MB resident, held for the life of the process because used workers never left the pool. Now (2026-12-07): no warm spare, and the pool stops workers that have been idle for 60 s (a new, opt-in `idle_timeout` in `WorkerProcessPool`; the library default is unchanged). Measured on Linux with the full app: **416 MB** idle, **724 MB** while four runs execute, **419 MB** 75 s later (§7.5). Worker isolation, the 1,024 MB worker cap, timeout kills, cancellation and recovery are unchanged and re-tested. | Reduced. Peak use (about 724 MB) is still above the platform's quoted 690 MB lower figure for the minute after heavy use; see §8. |

## 4. Health checks and restart behaviour

- **Platform health:** Streamlit serves `/_stcore/health`; Community Cloud uses it. A stopped or
  crashed app is restarted from the app menu (**Reboot app**).
- **Embedded API:** started on the first page view, then health-checked (`GET /v1/health` with
  the key) before any page uses it, with a 90 s deadline. The sidebar shows "API connected" or the
  reason it is unavailable. If the API process exits, the next page view starts a new one with a
  new port and key; after 3 restarts in 10 minutes it stops trying and the pages say so.
- **Cleanup:** the API and its data directory are removed on normal exit. A directory left by a
  killed process is removed at the next start, once its owning process no longer exists.
- **Sleep:** after 12 hours without traffic the platform puts the app to sleep. Waking it starts a
  new process: session runs and stored traces from before are gone (they live in a temporary
  directory).

## 5. Rollback and emergency steps

All of these are actions on the owner's own Community Cloud account and GitHub repository:

1. **Take the app offline immediately:** in the app's Settings → Sharing, make it private, or
   delete the app. Deleting removes the URL; the repository is unaffected.
2. **Lock everyone out:** remove `EVIDENT_LAB_ACCESS` if set (an open demo), replace
   `EVIDENT_LAB_ACCESS_CODE_HASH` with a new hash (§6, step 2), save, then **Reboot app**. The
   reboot ends the sessions that are already open.
3. **Roll back code:** on the deployment branch, `git revert <bad commit>` and push. Community Cloud
   redeploys the branch head. Never force-push.
4. **Restart a stuck app:** **Reboot app**. The embedded API and its temporary data start fresh.

## 6. What the owner must do to deploy (not done)

Nothing below has been done. Each step needs the owner's account, approval or credentials.
Platform facts were re-read from Streamlit's documentation on 2026-12-08.

1. **Push the reviewed snapshot** to the new public repository (`INDUSTRY_READINESS_REPORT.md`
   §A11), and wait until its first CI run is green. Deploy from `main` at that commit.
2. **Choose the access mode (§2.1).** For an open demo, skip to step 3 and use the open-demo
   secret in step 4. For access-code mode, **choose a code and create its hash locally.** The code
   is read twice without echo and never written anywhere:

   ```bash
   uv run python -m evident.lab.gate
   ```

   - Use at least 12 characters (enforced); a long random phrase is better.
   - Keep the code; share it only with intended reviewers.
   - Treat the printed hash as a secret too: anyone holding it can guess codes offline. Paste it
     only into the platform's Secrets field. Do not commit it, put it in an issue, or put it in a
     chat.
3. **Sign in at share.streamlit.io with GitHub.** This is a GitHub OAuth authorization that only
   the owner can give, and it needs admin rights on the repository.
4. **Create the app** with these settings:

   | Setting | Value |
   |---|---|
   | Repository / branch | the new public repository, `main` |
   | Main file path | `streamlit_app.py` (repository root) |
   | Python version (Advanced settings) | **3.12**. It cannot be changed later without deleting and redeploying the app. |
   | Secrets (Advanced settings), access-code mode | one line: `EVIDENT_LAB_ACCESS_CODE_HASH = 'pbkdf2_sha256$600000$...$...'` |
   | Secrets (Advanced settings), open demo | one line: `EVIDENT_LAB_ACCESS = 'open'` (no hash needed) |
   | Custom subdomain | optional |

   - Do not add a `requirements.txt`: the platform installs from `uv.lock`, and a second
     dependency file would conflict with it.
   - `.streamlit/config.toml` is already in the repository and holds no secrets.
5. **Restrict the app at once.** An app deployed from a public repository is public by default.
   In the app's Settings → Sharing, choose "Only specific people can view this app" until §7.4
   passes. In access-code mode the code protects every page either way; in an open demo this
   restriction is the only thing keeping the app private until it is checked.
6. **Run the post-deployment checks (§7.4)** and record the actual results.
7. **Make the app public** (Settings → Sharing) only after every check passes.

## 7. Verification

### 7.1 Done locally on 2026-12-05 (Windows 11, Python 3.12, loopback only)

The hosted entry point was run exactly as the platform would run it:
`streamlit run streamlit_app.py`, from the repository root, with a throwaway access-code hash in
the environment, on 127.0.0.1:8521. The browser session observed:

- A deep link (`/playground`) without the code showed only the gate. A wrong code was rejected.
  After 5 wrong codes, even the correct code got "Too many attempts" until the 60 s lockout
  passed. Then the correct code unlocked the lab.
- The fixture banner appeared on every page, and the sidebar showed "public demo" mode and the
  deterministic fixture backend.
- Home showed the embedded API online, 6 scenarios, and the recorded Phase 13 NO-GO card.
- Playground: "Run all four strategies" completed, and the live side-by-side rendered. The
  explorer showed checks, a timeline and backend `fixture` for one of those runs.
- Reliability:
  - the curated SELECT returned HTTP 200 with 3 rows;
  - the curated `DROP TABLE` returned HTTP 400 `policy_rejected`;
  - custom SQL left the Send button disabled, with "Restricted mode" shown;
  - the timeout demo got HTTP 504 after 5.16 s, then a recovery query got HTTP 200 in 0.27 s;
  - the authentication demo got 401 without the key and 200 with it;
  - in the cancellation demo, 2 runs completed and 2 cancelled runs ended `cancelled`.
- Comparison studio: NO-GO and "adaptive_fallback is not a success" visible. Transparency: the
  open advisory and "not a security sandbox" visible.
- The page text contained no drive or home paths, no temporary-directory names, no e-mail
  addresses, no access code and no hash.
- Listening sockets: the UI on 127.0.0.1:8521 and the API on 127.0.0.1 at a random port; nothing
  on other interfaces.
- After the server was force-stopped, no listeners or processes remained. The next start removed
  the leftover data directory.

Automated tests:
- `tests/unit/test_lab_public.py`: gate, throttling, limits, hosted settings, the gate inside the
  running app, the hosted entry point forcing public mode, and the config.
- `tests/integration/test_lab_hosted.py`: the real API under the supervisor, covering loopback,
  401, 400, 504 then recovery, crash restart with a new key, the restart budget, and cleanup.

Full suite on Windows, `python -m pytest`:

- Before the audit fixes: **587 passed, 6 skipped**, on an idle machine (593 collected: the
  previous 558 plus 35 new). The 6 skips are the usual platform skips.
- After the audit fixes (2026-12-06): **586 passed, 1 failed, 6 skipped**. The failure is
  `test_shutdown_does_not_close_backend_with_active_inference`. That test expects a run to reach
  inference within 2 s, after a SQL worker process has started. Another project's Streamlit server
  was running on the machine at the time (about 38% CPU). The same test then failed 10 of 10 times
  against an exact export of the committed HEAD, which has none of this work, and 10 of 10 times
  against the working tree. So it is a timing sensitivity that predates this work, not a
  regression. It passed when run alone earlier the same day. Earlier, busier runs also had one
  timing failure in `test_pool_never_holds_more_than_size_workers`.
- Targeted lab tests (all lab unit and integration files plus the dashboard tests): **101 passed**.
- **Final run (after the Linux-found fix), 2026-12-06:**
  - Windows full suite: **587 passed, 1 failed, 6 skipped** (594 collected). The failure is
    again `test_shutdown_does_not_close_backend_with_active_inference`. Other projects' Python
    processes were running on the host at the time.
  - Windows targeted lab tests: **102 passed**.
  - Linux full suite: **590 passed, 1 failed, 3 skipped**, with the same failure. Repeated
    10 times on Linux, alternating trees run by run: working tree 10/10, unchanged HEAD 9/10.
    It is intermittent in both trees.
  - Ruff clean; all 224 protected artifacts unchanged.
- The live browser test in §7.1 ran before two audit fixes: the worker memory cap was then still
  512 MB, and error details were not yet hidden at runtime. Both fixes are covered by automated
  tests; the browser test was not repeated.
- `ruff check` and `ruff format --check` are clean.
- All 224 protected artifacts match their recorded hashes.

### 7.2 Linux (WSL 2, Ubuntu 26.04, glibc 2.43, Python 3.12.13), 2026-12-06

Approved by the owner. uv 0.11.28 (the same version as on Windows) was installed from PyPI into a
bootstrap virtual environment. Python 3.12 and the locked packages were installed with
`uv sync --frozen`. The source was a fresh LF clone of HEAD `db034ce` plus the uncommitted
deployment changes, as a GitHub checkout would be.

- **Full suite, first run:** 589 passed, 1 failed, 3 skipped. The failure,
  `test_inference_reliability.py::test_cancellation_during_backoff_stops_retry`, then passed
  10 of 10 times on the working tree and 10 of 10 on a clean HEAD clone: an intermittent failure
  in code this work does not touch. All lab tests passed, including the hosted-API integration
  tests (loopback, 401, 400, 504 then recovery, crash restart, cleanup).
- **Hosted app, project package not installed** (`uv sync --no-install-project`, no
  `PYTHONPATH`, empty environment):
  - with the old path fallback, the UI and API started but **all four runs failed with
    `tool_policy`**, because the isolated SQL workers could not import `evident`;
  - after the fix, the page shows only "the `evident` package is not installed, so the lab is
    closed".
- **Hosted app, package installed** (`uv sync --frozen --no-dev --no-editable`), run as
  `streamlit run streamlit_app.py` from the repository root with an empty environment and a
  throwaway access code:
  - a deep link showed only the gate, a wrong code was rejected, and the right code unlocked the
    lab with "API connected";
  - all four strategies completed, and the side-by-side rendered;
  - curated SELECT: 200, 3 rows. `DROP TABLE`: 400 `policy_rejected`. Timeout demo: 504 after
    5.06 s, then recovery 200 in 0.03 s, with the 1,024 MB `RLIMIT_DATA` worker cap. Auth demo:
    401 / 200. Cancellation: 2 completed, 2 cancelled;
  - the page text had no paths, code, hash or e-mail;
  - listening sockets were the UI and the API, both on 127.0.0.1 only;
  - memory: about 757 MB resident in total (§3.1);
  - after SIGTERM to Streamlit, the API, both workers, the data directory and the listeners were
    all gone.
- The Windows browser session reached the WSL app through WSL's localhost forwarding; nothing was
  bound to a non-loopback address.

### 7.3 Not done

- **Debian 11 (the platform's OS).** WSL runs Ubuntu 26.04 with glibc 2.43. Compatibility with
  glibc 2.31 is supported only by the wheel-tag check in §3.1.
- **Community Cloud itself.** Not done:
  - how it installs from `uv.lock`, and in particular whether the project package is installed
    (the app now refuses to start if it is not);
  - behaviour within the platform's memory and CPU limits;
  - HTTPS;
  - the effect of the platform's settings overrides.

### 7.4 Post-deployment checks (to run on the public URL, then record)

1. The URL is HTTPS, and the certificate is valid for `*.streamlit.app`.
2. **Access-code mode:** a private window shows only the gate. A wrong code is rejected; 5 wrong
   codes lock that session, and a second private window can still enter with the right code
   meanwhile. **Open demo:** a private window, and a deep link such as `/playground`, open the lab
   directly with no code field; the Secrets contain only `EVIDENT_LAB_ACCESS = 'open'`.
3. With the code, or directly in an open demo: the sidebar shows "API connected" and the fixture
   banner is visible.
4. A playground run completes; "Run all four strategies" shows the side-by-side.
5. Reliability:
   - the curated SELECT returns 200;
   - `DROP TABLE` returns 400;
   - custom SQL cannot be sent;
   - the timeout demo returns 504, then 200;
   - the authentication demo returns 401, then 200;
   - the cancellation demo shows the actual statuses.
6. Page text shows no paths, keys or hashes. The app logs (owner view) show no secrets.
7. Repeating an action past its budget shows "Usage limit reached".
8. The explorer refuses a run ID that was not started in the same browser session.
9. **Startup and install:**
   - the build log (Manage app → logs) shows the install from `uv.lock`;
   - the app does not show the "`evident` package is not installed" message, so the project
     package was installed;
   - no `diskcache` appears in the build log, so the `llama` extra was not installed.
10. **Memory:** Community Cloud's documentation describes no memory graph for owners. Instead:
    - run "Run all four strategies" in two sessions at once;
    - watch the logs (Manage app → logs; downloadable from the log menu);
    - confirm the app does not show "This app has gone over its resource limits";
    - confirm the owner's **Manage app** button does not turn red;
    - repeat after about a minute.

    If the limit is hit: **Reboot app**, keep the app private, and record it. Local Linux peak:
    about 724 MB, against a quoted 690 MB lower limit.
11. **Recovery:** **Reboot app** (Manage app → ⋮ → Reboot app). The gate shows again, "API
    connected" returns, and a run completes.
12. **Shutdown:** making the app private, or deleting it (workspace → ⋮ → Delete), takes it
    offline. Rotating the hash (§5, step 2) and rebooting locks everyone out.
13. **Production profile:** not applicable to the hosted lab, which by design runs its embedded API
    on loopback in the development profile with the fixture backend. The production profile's
    refusals are verified by tests (fixture backend refused: `test_production_config_integrity.py`;
    llama refused: `test_production_profile.py`), not on the platform.

If any check fails, keep the app private and fix the problem before making it public.

### 7.5 Remediation of the three open risks, 2026-12-07 (not committed)

Starting point: commit `7dc7907`. Measurements were taken on Linux (WSL 2, Ubuntu 26.04, Python
3.12.13) with the project installed non-editable, as on the platform. The lab was bound to
127.0.0.1 only and stopped afterwards. Tests ran on Windows and Linux.

**Memory.** Resident set size (RSS) and proportional set size (PSS), from `/proc`.

Embedded API alone (`HostedAPI`, scripted sequence):

| Stage | Before (spare worker, no reaping) | After (no spare, 60 s idle stop) |
|---|---|---|
| Idle after start | 359-361 MB RSS / 257-259 MB PSS (API + spare) | 200 MB RSS / 177 MB PSS (API only) |
| After two queries | 350-352 MB | 351 MB |
| 3 s after a timeout kill | 347-348 MB (spare replaced) | 185 MB (not replaced) |
| After two concurrent runs | 514-515 MB (API + 2 workers) | 516 MB |
| After 70-75 s idle | 515 MB (workers kept) | 186 MB (workers stopped) |

Full app (Streamlit + API + workers, browser session through the gate):

| Stage | Total RSS | Total PSS | Processes |
|---|---|---|---|
| Unlocked, idle | 416 MB | 331 MB | Streamlit 217, API 199 |
| Four strategies running | 724 MB | 471 MB | Streamlit 232, API 186, workers 151 and 153 |
| 75 s later | 419 MB | 334 MB | Streamlit 232, API 187 |

The earlier figure for the same full app after runs was about 757 MB, and it did not go down.
The price is latency. Measured on the API path, the first query after a pause took 1.54-2.60 s,
against 0.08-0.60 s with a warm worker; the extra time is worker start-up. It is not charged to the
query's timeout. Through the API path, the timeout demo still returned 504 after 5.06 s, the next
query returned 200, a cancelled run ended `cancelled`, and stopping the supervisor left no
processes.

**Access gate.** Live on Linux:
- after 5 wrong codes, one session showed "Too many attempts. Try again in 58 s";
- meanwhile a second browser session entered the right code and reached the lab;
- reloading the page started a new session and asked for the code again.

Unit and app tests cover:
- the escalating lockout;
- an hour of one-session hammering that leaves new visitors unaffected;
- new sessions failing their first attempt without exhausting the retry lane;
- the global bound of 30 attempts at once and 6 per minute;
- refusals doing no PBKDF2 work;
- a bounded session table.

**Per-visitor limits.** Live on Linux, the explorer refused a run ID that this session had not
started. The other budgets are tested in `tests/unit/test_lab_visitor_limits.py`. Those tests run
the real app code against a fake API that counts the requests actually sent. They cover:
- the request budget, with refused requests never sent;
- a separate budget per browser session;
- health-check reuse;
- poll pacing despite rapid reruns;
- the poll cut-off at 180 s and the poll budget;
- pausing the monitor;
- the look-up budget;
- the cross-session run-ID refusal;
- the cancel re-check and budget.

**Tests.**
- New and changed tests:
  - `tests/runtime/test_pool_idle_reaping.py` (8);
  - `tests/integration/test_sql_worker_recovery.py` (one new test: lazy start, idle stop, 504 then
    200);
  - `tests/unit/test_lab_public.py` (gate tests rewritten for the new design, plus 2 app tests);
  - `tests/unit/test_lab_visitor_limits.py` (9).
- Full suite on Linux: **615 passed, 3 skipped, 0 failed**.
- Full suite on Windows: **609 passed, 1 failed, 8 skipped** (618 collected).
  - Two of the skips were the `openssl` certificate tests, because openssl was not on PATH for that
    run. Re-run with openssl: 27 passed, 5 POSIX-only skips.
  - The failure is `test_shutdown_does_not_close_backend_with_active_inference`, the same
    timing-sensitive test as before. It also failed 3 of 3 times against a clean export of HEAD
    `7dc7907`, which has none of this work, and it passes on Linux.
- `ruff check`: clean. `ruff format --check`: clean except `docs/api_reference.md`. That file is
  unchanged by this work (identical to HEAD) and is reported by the installed Ruff 0.17.6.
- All 224 protected artifacts match their recorded hashes (aggregate `d854b62e…`).

## 8. Remaining limitations

- Live runs are deterministic fixture output, not a language model. That is by design, and the
  site says so on every page.
- The API runs in the `development` profile on loopback, because `production` refuses the fixture
  backend. This is a demonstration deployment, not a production one.
- Shared state is per process: the limiter, throttle and runs reset when the app restarts or
  sleeps. Limits are per browser session, so they can be reset by opening a new session (which
  needs the access code again); the global caps remain. Someone who has the code can still use
  up a global budget and slow others down; the global caps bound the load, not fairness.
- A script that opens a new session for every guess can delay other new visitors at the gate
  while it keeps going (by up to about 15 s per attempt). It cannot guess faster than 6 codes per
  minute. There is no trustworthy client address to throttle on.
- Memory falls back to about 420 MB a minute after use, but peaks at about 724 MB while runs
  execute (measured on Linux, not on the platform). The first query after a quiet minute pays a
  worker start-up of about 1.5-2.6 s.
- Reloading the browser page starts a new Streamlit session, which asks for the code again.
- One shared access code, not per-user accounts. Rotating it means a new hash and a reboot.
- **Open demo (§2.1):** no one is authenticated. Anyone, including crawlers and scripts, can open
  sessions, use up the global budgets and add memory load; the per-session budgets reset with each
  new session. Peak memory with several active visitors has not been measured on the platform.
  If abuse or resource-limit restarts happen, remove `EVIDENT_LAB_ACCESS` and reboot (access-code
  mode), or make the app private.
- Community Cloud disables Streamlit's XSRF protection. The lab has no upload endpoint, which is
  what that protection covers.
- The platform's resource limits are not guaranteed. Under memory pressure the app may slow down
  or be restarted.
- The hosting provider (Streamlit / Snowflake) operates the platform, its logs and its
  telemetry. No visitor data is collected by the lab; entered access codes are not stored.
