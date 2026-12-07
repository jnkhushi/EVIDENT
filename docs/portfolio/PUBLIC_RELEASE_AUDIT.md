# EVIDENT public-release security audit

Date: 2026-12-07 · Audited ref: `hardening/v0.2.0` at `08594c0` (also on `origin`), plus `main`,
the tag `v0.1.0` and all history · Auditor: automated review in a development session, **not**
an independent security review.

> **Correction (2026-12-07, later the same day).** This audit assumed the GitHub repository was
> private. It is **public**: its code page and its Actions run pages load without signing in.
> The history findings below (H1, M1, L1) are therefore **current public exposures**, not risks of
> a future release. Follow-up work and the final status are in
> [`INDUSTRY_READINESS_REPORT.md`](INDUSTRY_READINESS_REPORT.md).

**Verdict: public release is NOT safe yet.** No credential, key or token was found anywhere in
the history. But the repository's history permanently contains material that needs a legal or
owner decision before the repository can be made public (§2, H1 and M1). A clean test run does
not establish security clearance. Nothing in this audit is legal advice.

## 1. Scope and method

- **Refs:**
  - local `main` and `hardening/v0.2.0`;
  - `origin/main` and `origin/hardening/v0.2.0`;
  - the annotated tag `v0.1.0`.
  - There is no stash. The history has 31 commits, all reachable from `HEAD`, with one root
    commit, no merges and no deleted files.
  - There are 13 unreachable local blobs. They are not pushed, and a scan found no secret-like
    content in them.
- **History scan:** every line ever added in any commit (329,597 lines, `git log -p --all
  --text`) was matched against these patterns:
  - email addresses;
  - Windows and POSIX home paths, and the local project path;
  - GitHub, AWS, OpenAI and Slack token formats;
  - private keys and PBKDF2 hash values;
  - `key`/`secret`/`password`/`token` assignments;
  - private IP ranges.

  The current working tree was scanned again after the fixes.
- **Dependencies:** `uv export --frozen` was audited with `pip-audit 2.10.1` (`--no-deps`
  `--disable-pip`) for two sets:
  - the runtime set: 50 packages, `--no-dev`, no extras;
  - the full set: 87 packages, all extras, which include the dev tools and `llama`.
- **Licences:** `LICENSE`, `THIRD_PARTY_NOTICES.md`, and the DiagChain archive's members.
  The archive was read in place and never modified.
- **Code:** reviewed for:
  - authentication and key comparison;
  - bind address;
  - shell, eval and pickle use;
  - raw-HTML rendering in the lab;
  - the public-mode gate and budgets;
  - process isolation and the worker lifecycle;
  - the CI workflow.
- **Documentation:** `README.md`, `docs/portfolio/`, `docs/product/` and the lab's pages, checked
  for unsupported claims and stale status.

## 2. Findings

Severity reflects risk **for a public release**. "Fixed" means a change in this working tree
with a test or other check named in §4. Locations are given without reproducing sensitive
values.

### High

**H1. Third-party archive with unresolved licensing and possible personal data is in every
commit.**
- **Location:** `experiments/revisions/phase11/reference/diagchain/source.zip`. It is 11.4 MB,
  added in the root commit `1787106`, and is one of the 224 protected artifacts.
- **Evidence:** see `THIRD_PARTY_NOTICES.md` §1, items 1–5:
  - the attribution for CC BY 4.0, CDLA-Permissive-2.0, MIT (SecRL, OTRF) and MITRE ATT&CK
    material is incomplete;
  - the right to redistribute has not been legally reviewed;
  - the archive holds email-like strings in 99 members. Most are fictitious Microsoft demo
    domains, but three are distinct `microsoft.com` addresses, at least one name-shaped;
  - it holds 39 distinct third-party Windows user names in `c:\users\…` paths;
  - many members contain IP-address-like strings.

  Whether any of these identify real people is unknown.
- **Exploitability:** none technically. The risk is legal and privacy exposure through
  redistribution once the repository is public.
- **Remediation:** this needs legal clarification or an owner decision. It cannot be fixed
  automatically. Options:
  1. obtain a legal review of the redistribution and complete the attribution;
  2. publish a new public repository that excludes the archive and refers to it by upstream
     URL, commit and SHA-256 (a private repository keeps the original);
  3. rewrite history to remove it.

  Options 2 and 3 change what is published, not the preserved private evidence. Option 3
  rewrites history and was not done.

### Medium

**M1. Personal email address in all commit metadata.**
- **Location:** author and committer of all 31 commits, and the tagger of `v0.1.0`. The name is
  `jnkhushi`; the address is a personal Gmail address, not a GitHub "noreply" address.
- **Evidence:** `git log --all --format='%ae %ce'` shows one distinct address, already present
  on the remote, which is public (see the correction at the top).
- **Exploitability:** making the repository public reveals the address to anyone (spam,
  correlation). This is not a code vulnerability.
- **Remediation:** an owner decision. Either accept it, or publish from a fresh repository whose
  commits use a noreply address, or rewrite history (not done; it would also change every commit
  hash and the tag). Future commits can use a GitHub noreply address; that is a git identity
  setting, which this audit did not change.

**M2. `diskcache 5.6.3`: PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v (unresolved).**
- **Location:** a transitive dependency of `llama-cpp-python 0.3.38`, pulled in only by the
  optional `llama` extra (`uv.lock`). It is installed in CI (`--extra llama`) and in full
  development installs.
- **Evidence:**
  - `pip-audit` on the full set reports it with **no fixed version** available;
  - the runtime set (50 packages) has **no known vulnerabilities** and does not include
    `diskcache`.
- **Exploitability:** the issue is arbitrary code execution through pickle, for an attacker who
  can write to a diskcache directory that the application reads. EVIDENT never imports
  `diskcache`. It never attaches a llama.cpp prompt cache, and it refuses to run if one exists.
  The production profile refuses the `llama` backend. `tests/security/test_no_disk_cache.py`
  enforces all of this. The hosted lab does not install the extra.
- **Remediation:** keep the guards, keep `pip-audit` visible in CI, and upgrade when upstream
  publishes a fix. Do not swap in an alternative without compatibility evidence. Not fixable
  now.

### Low

**L1. Local absolute paths in protected artifacts and old document versions.**
- **Location:** 37 protected files under `experiments/`, with paths to the project folder and
  `C:\Users\<account>\AppData\…`, all from the root commit. Earlier versions of 4 documents also
  contained them (`docs/development/PROGRESS.md`, `docs/product/stage3_1_remediation_report.md`,
  `docs/product/stage4_1_completion_report.md`,
  `docs/product/stage4_architecture_and_implementation_plan.md`).
- **Current tree:** no non-protected file at `HEAD` contains a real local path.
- **Exposure:** the folder layout and the Windows account name (a generic device-maker
  default), but no credentials.
- **Remediation:** accept, or exclude the files through the same fresh-repository or rewrite
  decision as H1 and M1. The protected artifacts must not be edited.

**L2. API-supplied text inserted into raw HTML on the lab's home page.**
- **Location:** `src/evident/lab/app.py`, `page_home`: the health and scenario cards, which use
  `unsafe_allow_html=True`.
- **Exploitability:** visitors cannot reach it today. The text comes from the lab's own loopback
  API (health errors and scenario domains). It would become XSS if a future change reflected
  user input into those messages.
- **Status:** **fixed.** The values are now passed through `html.escape`; see the test in §4.

**L3. Stale or misleading public status in `README.md`.**
- **Location:** `README.md` line 5 said the hardening branch "has not been pushed" and named
  `993c3fa`. The testing section gave counts from several commits earlier ("lab tests have not
  been run on Linux"; "the branch has never run in CI"), and did not mention the hosted
  public mode.
- **Status:** **fixed** (documentation). No claim was strengthened: the README still says "not
  production-ready, not security-cleared, not approved for public release".

**L4. Residual availability limits of the hosted public mode (accepted; documented in
`PUBLIC_DEPLOYMENT.md` §3.1).**
- A script that opens a new session for every guess can delay other new visitors at the gate,
  but it is still bounded to 6 guesses per minute.
- Someone who has the access code can use up a global budget.
- The process isolation of SQL workers is resource isolation, **not a sandbox**: same OS user,
  same filesystem and network access.
- Model inference is not process-isolated.

**L5. CI actions pinned to mutable tags.**
- **Location:** `.github/workflows/ci.yml` uses `actions/checkout@v4` and
  `astral-sh/setup-uv@v5`.
- **Risk:** a compromised upstream tag would run in CI. Exposure is limited: the workflow has
  `permissions: contents: read` and no secrets, and it uses `pull_request`, not
  `pull_request_target`.
- **Remediation:** pin to commit SHAs in a separately approved change. `.github/` is a protected
  path, so it was not changed here.

### Informational

- **Secret scan:** no credential, API key, token, private key, password or stored access-code
  hash appears in any commit, in the tracked tree, or in the unreachable blobs. The
  `key=`/`secret=` hits are test fixtures such as `wrong-key-123456`. The private IP addresses
  are documentation and test examples (`10.0.0.x`). The `C:\Users\x\secret.py` string is a test
  that checks such paths are hidden.
- **Personal data in tracked text:** none in EVIDENT-authored content (no email addresses or
  phone numbers). Personal data appears only in the git metadata (M1) and possibly inside the
  DiagChain archive (H1).
- **Code review:**
  - API keys are compared in constant time (`secrets.compare_digest`);
  - the API binds to `127.0.0.1` by default;
  - `src/` contains no `shell=True`, `eval`, `exec`, `pickle.load` or `yaml.load`;
  - the hosted lab's API key lives only in memory, and the access-code hash is kept out of the
    API child process.
- **CI status for `hardening/v0.2.0`:** run #10 for `08594c0` succeeded on Python 3.12 and 3.13
  (read later on the public Actions page; see `INDUSTRY_READINESS_REPORT.md`).
- **Formatting:** `ruff format --check .` reports `docs/api_reference.md`, which is unchanged
  and outside CI's `src tests` scope. `ruff format --check src tests` is clean.

## 3. Remediation plan

| Item | Fixable here? | What is needed |
|---|---|---|
| L2 raw-HTML escaping | Yes, done | Test in §4. |
| L3 README accuracy | Yes, done | Review the wording. |
| H1 DiagChain archive | **No** | Legal review of redistribution and attribution, **or** an owner decision to publish without it (fresh public repository) or to rewrite history. |
| M1 personal email in metadata | **No** | Owner decision: accept it, use a fresh public repository with a noreply identity, or rewrite history. |
| L1 local paths | **No** (protected files) | Accept, or use the same decision as H1 and M1. |
| M2 diskcache advisory | **No** (no upstream fix) | Keep the guards; upgrade when a fix is released. |
| L5 CI action pinning | Not without approval (protected path) | A separate approved change. |
| L4 hosted residual risks | Accepted | An independent security review before calling the hosted lab secure. |
| CI result for the pushed branch | Owner | Read the Actions run on GitHub and record it. |

Nothing here rewrote history, pushed, changed visibility, deleted tags, or touched the 224
protected artifacts.

## 4. Fixes made in this audit (committed locally later; see `INDUSTRY_READINESS_REPORT.md` §14)

- `src/evident/lab/app.py`: `html.escape` applied to API-derived text in the home-page cards.
  The regression test `test_home_cards_escape_text_from_the_api` is in
  `tests/unit/test_lab_visitor_limits.py`. Against the unfixed `app.py` from `08594c0` it
  **fails**, because the raw `<img …>` markup is rendered; with the fix it passes.
- `README.md`: corrected the branch and push status, added the public-mode pointer, and
  refreshed the test summary. Statements whose result is unknown, such as the CI run, are
  marked as unknown.
- `THIRD_PARTY_NOTICES.md`: added the archive findings on email-like strings and user paths
  (H1) to unresolved item 4.
- This file.

## 5. Verification

- **Protected artifacts:** 224 of 224 match their recorded SHA-256 hashes; the aggregate is
  `d854b62ea10efafb1eb3a707843155208a81db05f6e9c2ab574eee85434b032e`.
- **Ruff:** `ruff check .` clean; `ruff format --check src tests` clean.
- **pip-audit:** runtime set: no known vulnerabilities (50 packages). Full set: one advisory,
  `diskcache 5.6.3` (M2), with no fix available.
- **Rescan of the changed files:** no email addresses, local paths, tokens or hashes.
- **Test suites (working tree with the audit fixes):**
  - Windows: 611 passed, 2 failed, 6 skipped. `test_shutdown_does_not_close_backend_with_active_inference` also fails on clean HEAD. `test_versioned_run_lifecycle` (`tests/unit/test_api_versioning.py`) failed 5 of 5 runs in isolation on both the working tree and a clean HEAD export, then passed on a sixth run. It is timing-sensitive and pre-existing; it is not caused by the audit change.
  - Linux (WSL): first run 615 passed, 1 failed, 3 skipped (the failing test was not captured); a full re-run passed: 616 passed, 3 skipped. The one-off failure is unexplained and is treated as an intermittent test.
  - **Follow-up (same day):** the two Windows failures were traced to a fixed 2 s wait that also had to
    cover the start-up of the first SQL worker process (measured at 1.3–3.3 s). The waits now use the
    worker start-up limit; the full suites then passed on Windows and Linux. The unexplained first
    Linux failure was not captured and could not be reproduced. See `INDUSTRY_READINESS_REPORT.md` §6.
  - A passing suite does not establish security clearance.
