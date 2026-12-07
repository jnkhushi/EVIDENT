# EVIDENT industry-readiness report

Date: 2026-12-07 · Branch `hardening/v0.2.0` · Base commit `08594c0` (also on `origin`) plus the
local commits listed in §14 · Prepared by: an automated engineering session. This is **not** an
independent security review and **not** legal advice.

> **Public snapshot note.** This report was written in the original evidence repository. The owner
> then chose history Option A (§5): this public repository is a fresh single-commit snapshot of
> commit `a402161`, authored with a GitHub noreply identity. It **excludes** the DiagChain archive,
> which is referred to by URL, commit and SHA-256 in `docs/research/diagchain_reference.md`. Here
> the protected set is 223 files. The status below is unchanged: legal review, the local-path
> finding (L1), the diskcache advisory, platform deployment and independent review remain open.

## Final status: **NOT READY**

Release-blocking criteria remain open (§12):

- the public repository's history contains a third-party archive whose redistribution rights are
  not established and which may contain third-party personal data;
- personal data in commit metadata has not been addressed or accepted by the owner;
- an unfixed dependency advisory remains in an optional extra;
- deployment on the target platform has not been verified;
- no independent review has been done.

The engineering work that could be done safely is done and is verified below. The remaining items
need the owner's decisions, legal review or external access.

## 1. What EVIDENT is (unchanged)

EVIDENT (Evidence-Verified Intelligence for Efficient Tool Agents) is a local-first framework that
measures how tool-using agents behave under four execution strategies:

- baseline;
- structured execution;
- coverage;
- coverage + verification.

It records every tool call, checks answers against their evidence deterministically, and keeps its
negative results. Phase 11 and Phase 12 did not support their hypotheses, and Phase 13 is a
recorded **NO-GO**.

The Reliability Lab is a demonstration that runs on a deterministic **fixture** backend. It does
not perform live language-model inference, and every page says so.

## 2. Final architecture

| Layer | Modules (`src/evident/`) | Responsibility |
|---|---|---|
| Data | `ingestion`, `storage` | Hash-verified synthetic dataset; read-only SQL policy (sqlglot), scenario-isolated in-memory DuckDB. |
| Tool runtime | `runtime` | Tool registry and executor; `WorkerProcessPool` runs SQL in separate worker processes that the OS can kill and memory-cap (resource isolation, **not a sandbox**). |
| Agents | `agents`, `inference`, `reliability`, `evidence`, `verification` | Four strategy arms, a bounded query loop, inference backends (fixture, llama.cpp, Ollama), repair, coverage and deterministic verification. |
| Evaluation | `evaluation` | Experiment runner, metrics, paired bootstrap statistics, manifests. |
| Service | `api`, `sdk`, `observability` | FastAPI `/v1` with async runs, key authentication (digests only), owner-scoped runs and traces, rate limits, production profile; Python SDK; trace store. |
| Demonstration | `lab` | Six-page Streamlit lab (Home, Playground, Execution Explorer, Comparison Studio, Reliability & Policy, Transparency); local launcher; public mode with access-code gate, budgets and an embedded loopback API (`streamlit_app.py`). |

Further reading:

- [`docs/architecture/overview.md`](../architecture/overview.md);
- [`docs/production/threat_model.md`](../production/threat_model.md);
- [`PUBLIC_DEPLOYMENT.md`](PUBLIC_DEPLOYMENT.md).

This program made no architectural changes. All of its changes were targeted.

## 3. Security findings and remediation

The baseline is [`PUBLIC_RELEASE_AUDIT.md`](PUBLIC_RELEASE_AUDIT.md). "Fixed" means changed here,
with a test that fails on the earlier code.

| ID | Severity | Finding | Status |
|---|---|---|---|
| H1 | High | Third-party DiagChain archive with unresolved redistribution terms and possible third-party personal data, in every commit of a **public** repository (§5). | **OPEN.** Needs legal review or an owner decision. |
| M1 | Medium | Personal e-mail address in all commit and tag metadata, now public (§5). | **OPEN.** Needs an owner decision. |
| M2 | Medium | `diskcache 5.6.3` CVE-2025-69872 in the optional `llama` extra; no fixed release (§4). | **OPEN.** Mitigated by guards; cannot be fixed here. |
| L1 | Low | Local absolute paths in 37 protected artifacts and in old document versions. | **OPEN.** Tied to the H1/M1 decision. |
| L2 | Low | API text placed into raw HTML on the lab home page. | **Fixed** (earlier in this audit). |
| L2b | Low | **New:** the shared raw-HTML card helpers (`_card`, `_number_card`) and the experiment tags passed every argument through unescaped. Today's values come from the lab's own code, loopback API and repository artifacts, not from visitors, so this was hardening against a future injection path. | **Fixed.** The helpers escape every argument, and the one styled value (NO-GO) uses a fixed style flag. Test: `test_raw_html_helpers_escape_every_argument`; HEAD's helper was shown to render `<script>` unescaped. |
| L3 | Low | Stale README status. | **Fixed.** The README also states that the repository is public. |
| L4 | Low | Residual availability limits of the hosted gate and budgets. | Accepted and documented (`PUBLIC_DEPLOYMENT.md` §3.1). |
| L5 | Low | CI actions pinned to mutable tags; their Node 20 runtime is deprecated. | **OPEN.** `.github/` is a protected path, so this needs approval. |
| T1 | Reliability | Two Windows test failures and one unexplained Linux failure (§6). | **Fixed for the two identified tests.** The Linux one-off was not reproduced. |
| R1 | High (reproducibility) | **New:** a fresh Windows clone could not load the dataset. Git for Windows' default `core.autocrlf=true` converted the three hash-verified dataset files to CRLF, so SHA-256 verification failed: 160 failed and 13 errors in a clean-clone run of `08594c0`. CI (Linux) and existing checkouts did not show it. | **Fixed** (`5a00489`). `.gitattributes` marks exactly those three files `-text`; stored content is unchanged. Test: `tests/integrity/test_dataset_checkout.py` (fails without the attribute). A fresh clone then passed in full (§8.1). |

### Raw-HTML review (all `unsafe_allow_html` uses)

| Location in `app.py` | Content | Result |
|---|---|---|
| `_card`, `_number_card` | Titles, values, labels, provenance | Every argument escaped (new). |
| Hero and kicker on the home page | Constant strings | Safe. |
| Experiment tags (Comparison Studio) | Artifact metadata | Escaped (new). |
| `CSS` | Constant stylesheet | Safe. |

All other text goes through Streamlit's Markdown renderer, which does not render HTML. The
visitor-facing error text comes from `LabAPIError`, which carries only fixed or status-derived
messages.

### Areas reviewed with no new defect found

Evidence is in the existing tests and in `PUBLIC_DEPLOYMENT.md` §3.1:

- the gate (PBKDF2, constant-time compare, throttle before hashing);
- session isolation of runs in the explorer;
- server-side checks for custom SQL and cancel;
- per-visitor and global budgets;
- loopback-only API bind with random port and in-memory key;
- worker termination, cancellation and recovery (re-run in §7);
- path validation for trace IDs;
- no `shell=True`, `eval`, `exec`, `pickle` or `yaml.load` in `src/`.

## 4. Dependency audit (2026-12-07)

| Set (`uv export --frozen`) | Packages | `pip-audit` result |
|---|---|---|
| Runtime (no extras) | 50 | No known vulnerabilities. |
| All extras (dev, llama, models) | 87 | `diskcache 5.6.3` PYSEC-2026-2447 (CVE-2025-69872), no fix version. |

Further dependency facts:

- `uv lock --check` passes.
- The clean install from the lockfile (§8) installs neither `diskcache` nor `llama_cpp` without
  the `llama` extra.
- `diskcache`'s last PyPI release is 5.6.3, uploaded 2023-08-31. The package appears unmaintained.
- `llama-cpp-python` 0.3.38, the latest release, still requires `diskcache>=5.6.1`, so no
  compatible upgrade path exists.

**Can the `llama` extra be removed?** Not without losing documented functionality: local GGUF
inference and the real-model smoke test. Changing `pyproject.toml` and `uv.lock` also needs
approval, because they are protected. Current protections:

- the production profile refuses the `llama` backend;
- `tests/security/test_no_disk_cache.py`;
- `pip-audit` in CI, which reports the advisory and is not suppressed.

The new `SECURITY.md` and `CONTRIBUTING.md` tell users to leave the extra out unless they need it.
**The finding remains open.**

## 5. Licensing, provenance and Git history exposure

**The repository is public.** `https://github.com/jnkhushi/EVIDENT` and its Actions run pages load
without signing in (checked 2026-12-07). Every finding below is a current exposure, not a future
one.

### DiagChain archive

- **Path:** `experiments/revisions/phase11/reference/diagchain/source.zip`, 11.4 MB, protected.
- **Origin:** <https://github.com/abrahaamm/DiagChain> at commit
  `60e04064f9b3cf59505ee159379cf851956b8394`. Both the repository and the commit are publicly
  reachable today. The repository page shows the MIT licence, and its `LICENSE` at that commit
  reads "Copyright (c) 2026 DiagChain Authors".
- **Hash:** the archive's SHA-256 matches the one recorded in `benchmark_reproducibility.json`.
  Re-downloading the upstream zip to re-confirm the hash was **not** done (downloads need
  approval).
- **Contents compared with `THIRD_PARTY_NOTICES.md`:** they match. The archive's own `LICENSE`
  (MIT) and `NOTICE.md` say that the derived data keeps upstream terms: CC BY 4.0,
  CDLA-Permissive-2.0, MIT, and the MITRE ATT&CK terms of use. The attribution for those is
  incomplete (notices §1, items 1–3).
- **Personal data:**
  - the archive contains email-like strings in 99 members, including three distinct
    `microsoft.com` addresses;
  - it contains 39 distinct `c:\users\…` user names.
  - Whether these identify real people is unknown.
- **Is redistribution authorized?** **Not established.** DiagChain's MIT licence covers its own
  code. The derived data's licences generally allow redistribution, but only with attribution
  that is incomplete here, and the personal-data question is open. No legal clearance is claimed.
- **Is it essential?** No code in `src/`, `tests/` or `scripts/` reads it. It is Phase 11
  reference evidence, and its upstream source is public and pinned by commit and SHA-256.
  Referring to it by URL and hash would preserve reproducibility without redistributing it.
- **Conclusion:** under this program's rule ("if redistribution rights cannot be established, the
  archive must not remain in the release candidate"), **the archive must not be in a release
  candidate.** It cannot be removed here: it is a protected artifact, and removing it from a
  public history means rewriting that history.

### Commit identity (M1)

- All 31 commits and the `v0.1.0` tag carry the maintainer's personal Gmail address. It is now
  public.
- This is a genuine privacy concern: the address is harvestable and links the account to the
  person. It is not a code vulnerability.
- Options:
  - (a) accept it;
  - (b) use a GitHub noreply address for future commits, which is a git config change that this
    program did not make;
  - (c) rewrite history.
- Rewriting does not remove copies already cloned, forked or cached.

### Local paths (L1)

- 37 protected artifacts and earlier versions of 4 documents contain local paths: the project
  folder and a generic device-default Windows account name.
- They contain no credentials.

### Credentials

- No credential, key, token, private key or access-code hash was found in any commit, the tree or
  the unreachable blobs. The full scan is in the audit, and the changed files were rescanned for
  this report.

### History-cleanup plan (prepared, **not executed**; needs explicit approval)

1. **Back up first:**
   - a `git clone --mirror` of `origin` to D:;
   - a `git bundle create evident-full.bundle --all`;
   - a record of every ref and its hash (`git show-ref`).
2. **Choose one option.**
   - **Option A (recommended): fresh public repository.** Make the current repository private,
     or keep it as the evidence archive. Publish a new repository from a single squashed commit:
     exclude `source.zip`, add a pointer file with its URL, commit and SHA-256, and author the
     commit with a noreply identity. The existing history and protected artifacts stay intact in
     the private copy. No force-push is needed.
   - **Option B: rewrite in place.** Use `git filter-repo --invert-paths --path
     experiments/revisions/phase11/reference/diagchain/source.zip` plus a mailmap to a noreply
     identity, then force-push all branches and re-create `v0.1.0`. Every commit hash changes,
     the CI history and tag references break, and existing clones keep the old data. The
     protected-artifact baseline and `tests/integrity/protected_blobs.json` would need a recorded,
     approved update.
3. **Verify:**
   - `git log --all -- <archive path>` is empty;
   - an e-mail scan of all metadata shows only noreply addresses;
   - the integrity test is updated in the same commit, with the reason;
   - the full suites and CI pass.
4. **Ask GitHub Support to purge cached views and pull-request refs** if the old data must
   disappear from GitHub's caches. Forks and clones cannot be recalled.

Legal review of `THIRD_PARTY_NOTICES.md` is needed under either option if any DiagChain-derived
files, such as the smoke outputs or the inventory, stay published.

## 6. Test reliability investigation

**`test_versioned_run_lifecycle` and `test_shutdown_does_not_close_backend_with_active_inference`
(Windows).**
- **Reproduced:** 1 failure in 3 paired runs, each with a full traceback. One test failed at
  `assert 'running' in {...}`; the other at `assert backend.entered.wait(2.0)`.
- **Clean HEAD:** both also fail on a clean export of `08594c0`.
- **Root cause, measured by instrumenting the pool:**
  - a run's first tool call waits for a SQL worker process to start;
  - `_spawn` took **3.1–3.3 s** and whole runs **1.3–3.4 s** on this Windows i3 laptop;
  - both tests allowed about 2 s (40 × 50 ms polls, or `entered.wait(2.0)`).
- **Product impact:** none. The product's own limit is `tool_worker_startup_timeout_seconds = 30`.
- **Fix:** the tests wait against that 30 s limit, measured with `time.monotonic()`.
  - There are no new sleeps, and the assertions are unchanged.
  - The same pattern in `test_sdk_full_contract_against_real_app` (100 × 50 ms) was fixed the
    same way.
- **Evidence:**
  - Windows: 5 repeated runs of the three files, 61/61 each time. The third run's 2 h 10 min wall
    time coincides with a machine suspend: the system clock jumped by the same amount while it
    ran.
  - Linux: 3 repeated runs, 61/61 each time.
  - Both full suites (§7).

**The first Linux failure** (one test, 2026-12-07, name not captured):
- It was not reproduced in 2 full Linux runs or in the repeated runs above.
- The most likely candidate is the same worker-start pattern, but **this is not proven**. It is
  recorded as an unexplained one-off.

## 7. Test, lint and integrity results (this program)

| Check | Windows 11 (Python 3.12) | Linux, WSL 2 Ubuntu (Python 3.12) |
|---|---|---|
| Full suite | 614 passed, 6 skipped, 0 failed (620 tests), plus 2/2 integrity tests run separately | **619 passed, 3 skipped, 0 failed** (622 tests) |
| Skips | 5 POSIX file-mode tests and 1 Linux-only `PR_SET_PDEATHSIG` test | No local GGUF model; `diskcache` not installed; 1 Windows-only test |
| `ruff check .` | Clean | — |
| `ruff format --check src tests` | Clean | — |
| Protected artifacts | 224/224 byte-identical, aggregate `d854b62ea10efafb1eb3a707843155208a81db05f6e9c2ab574eee85434b032e` | — |

Each suite ran alone, with no competing test processes. The two openssl-dependent tests ran on
Windows because openssl was on `PATH`.

**New automated gates:** `tests/integrity/test_protected_artifacts.py` (below) and
`tests/integrity/test_dataset_checkout.py` (R1).

About `test_protected_artifacts.py`:
- It pins all 224 protected paths to their committed git blob IDs, which are the same on every
  platform.
- It fails if a protected file is added, removed or changed in a commit, or modified in the
  working tree.
- It runs inside the existing `pytest` CI step, so `.github/` did not need to change.
- It was shown to fail when a manifest entry was altered.

**Not in place:**
- **Type checking.** There is no type checker in the project or in CI, and adding one would add
  a dependency.
- **Secret scanning in CI.** A scanner would need a `.github/` change or a new dependency; the
  scan was run manually here.

Both need approval.

## 8. CI and clean-environment installation

**CI run #10** (commit `08594c0`, push to `hardening/v0.2.0`):
- status **success** on Python 3.12 and 3.13;
- each job took about 2.5 min;
- every step succeeded: checkout, uv install, frozen dependency install, lockfile check, ruff
  format, ruff lint, pytest, pip-audit;
- the annotations show the `pip-audit` step exiting with code 1 (the non-blocking diskcache
  advisory), plus Node 20 deprecation warnings;
- logs need sign-in, so per-test counts were not read.

The working-tree changes in this report have **not** run in CI, because nothing was pushed.

**CI review** (`.github/workflows/ci.yml`, protected, not modified):
- `permissions: contents: read`;
- no secrets;
- `pull_request`, not `pull_request_target`;
- frozen installs;
- actions pinned to tags, not SHAs (L5).

Proposed, needs approval:
- pin `actions/checkout` and `astral-sh/setup-uv` to commit SHAs on Node 24-compatible releases;
- add the integrity test as a separate named step;
- add a secret-scanning step.

**Clean environment:** see §8.1.

### 8.1 Clean install from the lockfile (Windows, D:)

Fresh `git clone`s on D: (Git for Windows, `core.autocrlf=true`), installed with
`uv sync --frozen --extra dev --python 3.12` and a uv cache on D:. The install took about 30 s.
`evident-doctor` reported `python_supported: true`. Without `--python`, uv selected Python 3.13,
which is also supported.

| Clone at | Result |
|---|---|
| `08594c0` (before the R1 fix) | **160 failed, 437 passed, 8 skipped, 13 errors**: dataset hash verification failed (R1). |
| `26bcd7c` (after the fix) | **616 passed, 8 skipped, 0 failed** (624 tests). |

The skips are:
- no GGUF model;
- `diskcache` not installed (no `llama` extra);
- the Linux-only `PR_SET_PDEATHSIG` test;
- 5 POSIX file-mode tests.

The `--extra llama` install path, which CI uses, was not re-run in a clean Windows environment
here; CI runs it on Linux.

## 9. Performance and memory (Linux, WSL 2, hosted settings)

The installed (non-editable) package was used. The API was started by the real
`evident.lab.hosted.HostedAPI`, on loopback, with no warm spare worker and a 60 s idle timeout.

| Stage | API process tree RSS (PSS) |
|---|---|
| Idle after start | 200 MB (177) |
| After 2 queries, 1 worker | 350 MB (247) |
| After a timeout kill (HTTP 504 at 5.05 s) | 185 MB; worker killed, then a recovery query succeeded |
| After a cancel and 2 completed runs, 2 workers | 517 MB (330) |
| After 75 s idle | 187 MB (163): idle workers stopped |
| After stop | No leftover processes |

The Streamlit process was not re-measured in this program. It was 238 MB earlier
(`PUBLIC_DEPLOYMENT.md` §3.1). The earlier full-app figures (416 MB idle, 724 MB with four runs,
419 MB after idle) were measured through a browser and are consistent with these API figures
plus Streamlit.

The peak of about 700 MB is close to or above the lower memory figure that Streamlit Community
Cloud quotes. **Platform compatibility is unverified until the app runs on the platform.**

## 10. Research integrity

- All 224 protected artifacts are byte-identical, and the new integrity test guards them.
- The recorded results are unchanged:
  - Phase 11: hypothesis not supported.
  - Phase 12: typed pipeline dominated by structured and baseline arms.
  - Phase 13: **NO-GO**. The adaptive_fallback − structured correctness CI touches 0, and the
    joint floor was failed: 0.375 < 0.60.
- The lab recomputes the Phase 13 verdict and the Phase 12 bootstrap interval from the preserved
  files (`test_phase13_is_no_go_and_matches_its_report`,
  `test_bootstrap_reproduces_a_recorded_phase12_interval`).
- All datasets are synthetic and labelled as such. Fixture runs are labelled as harness checks.
- No result claims statistical significance that the recorded intervals do not support, and
  EVIDENT does not claim that agents are reliable.
- **Not done in this program:** an independent re-derivation of every experiment's statistics or a
  methodological peer review. Those need an independent reviewer.

## 11. Remaining risks

1. Public exposure of H1, M1 and L1 continues until the owner acts. Rewriting cannot recall
   existing clones or forks.
2. The `diskcache` advisory remains in any install with the `llama` extra, including CI.
3. Hosted lab:
   - deployment is unverified;
   - memory is close to platform limits;
   - a determined script can delay new visitors at the gate;
   - someone with the access code can exhaust the global budgets.
4. Process isolation is not a sandbox. In-process llama.cpp inference cannot be force-killed.
5. CI supply chain: actions are tag-pinned, and their Node 20 runtime is deprecated.
6. There is no type checking or automated secret scanning in CI.
7. The unexplained first Linux test failure.

## 12. Acceptance criteria

| # | Criterion | Status | Evidence |
|---|---|---|---|
| 1 | No unresolved critical or high security vulnerability | **OPEN** | H1 is high (legal and privacy). No critical or high code vulnerability was found. |
| 2 | No unauthorized third-party material or personal data in the release candidate | **OPEN** | §5: the archive's redistribution is not established; possible personal data; personal e-mail in metadata. |
| 3 | Licensing and attribution adequately established | **OPEN** | `THIRD_PARTY_NOTICES.md` is a draft, with unresolved items 1–5. |
| 4 | Git history exposure addressed or explicitly accepted | **OPEN** | The plan is in §5; no owner decision yet. |
| 5 | Runtime and optional dependencies appropriately secured | **PARTIAL** | Runtime set clean; the optional `llama` set has M2 with guards. |
| 6 | Security-sensitive behaviour has regression coverage | **MET (for reviewed areas)** | Gate, budgets, isolation, policy, escaping and integrity tests (§3, §7). |
| 7 | Reproducible full Windows and Linux results | **MET** | §7 and §8.1: 0 failures on Windows (existing checkout and fresh clone) and on Linux; root causes of the earlier failures identified and fixed. The Linux one-off is unexplained. |
| 8 | CI checks passing | **PARTIAL** | Run #10 at `08594c0` succeeded. The local commits of this program are not pushed, so they have not run in CI. |
| 9 | Protected artifacts byte-identical | **MET** | 224/224; aggregate hash in §7; automated test. |
| 10 | Installation works from a clean environment | **MET (Windows, without the `llama` extra)** | §8.1: a fresh clone failed before the R1 fix and passed in full after it. CI exercises a clean Linux install on each push. |
| 11 | Lab works without misleading capability claims | **MET locally** | Fixture banner on every page; NO-GO shown. Lab tests: `tests/unit/test_lab_app.py`, `test_lab_public.py`, `test_lab_visitor_limits.py`; hosted integration test. |
| 12 | Deployment verified on the target platform | **OPEN** | Not deployed (not authorized). |
| 13 | Threat model and limitations documented | **MET** | `docs/production/threat_model.md` (new hosted-lab section), `SECURITY.md`, `PUBLIC_DEPLOYMENT.md`, `KNOWN_ISSUES.md`. |
| 14 | Independent review completed or identified as outstanding | **OUTSTANDING** | Security, legal and research reviews are all needed. |

## 13. Decisions needed from the owner

1. **H1, M1, L1:** choose history Option A (fresh public repository; recommended) or Option B
   (rewrite and force-push), or explicitly accept the exposure. As an interim step, consider
   making the repository private.
2. **Legal review** of `THIRD_PARTY_NOTICES.md` if any DiagChain-derived material stays public.
3. **Approve a `.github/` change:** SHA pinning, a Node 24-compatible action version, and
   integrity and secret-scan steps.
4. **Approve deployment** to Streamlit Community Cloud, to verify memory and behaviour on the
   platform. The steps are in `PUBLIC_DEPLOYMENT.md` §6, with rollback in §5.
5. **Commission an independent security and research review.**
6. **Approve pushing** the local commits so they run in CI.

## 14. Repository state at the end of this program

Local commits made by this program, on `hardening/v0.2.0` on top of `08594c0` (not pushed):

1. `0bd298a` fix(lab): escape every argument of the raw-HTML card helpers
2. `3e5774d` test: bound worker-dependent waits by the worker start-up limit
3. `5a00489` fix: check out hash-verified dataset files byte-for-byte on Windows
4. `26bcd7c` test: add an automated gate for the 224 protected artifacts
5. a final documentation commit containing this report

The exact final HEAD and working-tree status are given in the session's final report. `main`,
`origin/main` and `v0.1.0` are unchanged. Nothing was pushed, force-pushed, rebased or deployed.
No tag, branch or release was deleted, and repository visibility was not changed.
