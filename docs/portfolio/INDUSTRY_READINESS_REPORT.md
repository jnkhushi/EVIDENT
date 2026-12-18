# EVIDENT industry-readiness report

Date: 2026-12-07 · Prepared by an automated engineering session. This is **not** an independent
security review and **not** legal advice.

This report has two parts:

- **Part A** is the final release report for this public repository.
- **Part B** is the assessment made in the original evidence repository. Part B's references to
  branches, commits, history and "this repository" mean that repository.

# Part A — Public release report

## A1. Conclusion: **NOT READY**

This snapshot removes the two largest exposures of the original repository: the third-party
archive, and the personal e-mail address in commit metadata. Its tests pass on Windows and Linux
from a clean clone. Material blockers still remain:

| # | Blocker | Kind | Why it blocks |
|---|---|---|---|
| B1 | The redistribution terms of the DiagChain-derived Phase 11 outputs that remain here (§A6, §A12.2) have not been legally reviewed. | Legal | No legal clearance exists. None is claimed. On 2026-12-08 `smoke_metrics.json` was found to contain one reference-label fragment from DiagChain's AutoLabel-derived ground truth (CC BY 4.0 per DiagChain's notice). The attribution was completed, but its sufficiency is unreviewed. |
| B2 | `diskcache 5.6.3` (CVE-2025-69872) has no fixed release, and CI installs it through the optional `llama` extra. | Security (dependency) | The vulnerability is unresolved. It is only mitigated. |
| B3 | Streamlit Community Cloud deployment has not been tested on the platform. | Deployment | Compatibility cannot be claimed from local measurements. |
| B4 | No independent security, legal or research review has been done. | Review | Required before any claim of security or readiness. |
| B5 | Until the owner makes it private, the original repository remains public, with the archive and the personal e-mail address in its history. | Exposure (owner action) | This snapshot does not remove anything from that repository. |
| B6 | CI has not run on this repository, because nothing has been pushed. | Verification | Local results only. |
| B7 | ~~CI uses mutable action tags on Node.js 20, with a non-blocking audit.~~ **Fixed locally on 2026-12-08 (§A10); not yet run on GitHub.** | Security (supply chain) | Cannot be closed until the hardened workflow's first GitHub run passes (B6). No secret scanning in CI. |

The second review on the same day (§A9) narrowed B1 and B2 to specific questions and bounds, and
added B7. It cleared none of them. **The conclusion stays NOT READY.** CONDITIONALLY READY would
need at least: B1 answered by a legal reviewer, B3 tested on the platform, B6 and B7 resolved by a
green CI run of the hardened workflow, and B4 started. On 2026-12-08 the hardened workflow was
applied with the owner's approval (§A10). That fixes B7 locally, but B7 and B6 stay open until
the workflow passes on GitHub. **The conclusion stays NOT READY.** The final release-preparation
audit (§A11) found no new blocker. It also gives the publication and deployment steps, and
separates what was verified locally from what still needs GitHub, Streamlit or reviewers.

**Ready to publish?** Yes, as a public **research snapshot** labelled NOT READY, provided the
original repository is made private first (B5). Compared with the original repository, publishing
it removes exposure and adds none.

## A2. Identity of this snapshot

- **Folder:** the owner's local snapshot folder; its path is not recorded here.
- **Branch:** `main`.
- **Commits:**
  - `da4ea92` is the snapshot. It is a single commit with no parent.
  - `a572247` adds Part A of this report and changes nothing else.
  - The commits after it come from the second review (§A9.1). None touches a protected file.
- **Source:** the tree of commit `a402161` of the evidence repository (branch
  `hardening/v0.2.0`), exported with its stored bytes (`core.autocrlf=false`).
- **Author and committer of every commit:** `jnkhushi
  <225810605+jnkhushi@users.noreply.github.com>`, a GitHub noreply address. No other identity
  appears.

**Differences from `a402161`**, checked blob by blob against the evidence repository:

| Change | Path |
|---|---|
| Excluded | `experiments/revisions/phase11/reference/diagchain/source.zip` (third-party archive) |
| Added | `docs/research/diagchain_reference.md` (upstream URL, commit and SHA-256, and how to verify) |
| Edited | `README.md` (snapshot status, third-party section) |
| Edited | `THIRD_PARTY_NOTICES.md` (the archive is not distributed) |
| Edited | `docs/portfolio/INDUSTRY_READINESS_REPORT.md` (this report) |
| Edited | `tests/integrity/protected_blobs.json` (223 entries) |
| Edited | `tests/integrity/test_protected_artifacts.py` (expects 223) |

**History checks:**
- `git rev-list --all --objects` finds no path under `reference/diagchain`.
- The largest object is about 1 MB.
- The excluded archive was 11.4 MB.

## A3. Test, lint and integrity results

| Run | Platform | Result |
|---|---|---|
| Fresh clone of `da4ea92`, `uv sync --frozen --extra dev --python 3.12` | Windows 11, Python 3.12.13 | Run 1: **615 passed, 1 failed, 8 skipped** (see below). Run 2: **616 passed, 8 skipped, 0 failed** (7 min 30 s). |
| Fresh clone of `da4ea92`, same install | Linux (WSL 2, Ubuntu), Python 3.12 | **621 passed, 3 skipped, 0 failed** (3 min 16 s). |
| Results for the final commit | Both | See §A3.1. |

**Skipped tests, with reasons:**
- **Windows (8):**
  - no local GGUF model (1);
  - `diskcache` not installed because the `llama` extra was not selected (1);
  - the Linux-only `PR_SET_PDEATHSIG` test (1);
  - POSIX file-mode tests (5).
- **Linux (3):**
  - no GGUF model (1);
  - `diskcache` not installed (1);
  - a Windows-only check (1).

**The one Windows failure (run 1):** `tests/integration/test_lab_hosted.py::test_starts_on_loopback_with_auth_and_restarts`.
- The run took 69 min 51 s instead of about 7 min.
- Its traceback was **not captured**: the output was filtered to summary lines.
- Windows' power log shows no sleep or resume event in that window, so the cause is **unknown**.
- The test then passed:
  - 3 of 3 times on its own in that clone;
  - 10 of 10 times on its own in the evidence repository, with identical source;
  - in the full run 2.
- Two steps of the test are timing-sensitive on Windows: a 10 s wait for the killed API process,
  and removal of the old data directory.
- It is recorded as an **unexplained, unreproduced failure**. No test or timeout was changed.

**Other checks:**

| Check | Result |
|---|---|
| `ruff check .` | Clean (Windows and Linux) |
| `ruff format --check src tests` | Clean |
| `uv lock --check` | Clean (88 packages resolved) |
| Integrity tests (`tests/integrity`, 4 tests) | Pass on both platforms |
| Protected blobs | 223 of 223 identical to the evidence repository; the manifest matches the evidence repository's blob IDs |
| Relative documentation links (75, outside `experiments/`) | 0 broken |
| Type checking | **Not available.** No type checker is configured. Adding one changes the protected `pyproject.toml` and needs approval. |
| Secret and personal-data scan of the tree and metadata | No credentials, tokens, private keys, secret hashes or personal e-mail addresses. Local paths: see §A5. |

### A3.1 Final commit

Results for the commit that added Part A were given in that session's handover; that commit
changed only this file. Results for the current commit are in §A9.8.

## A4. Clean-install verification

On Windows and Linux, a fresh `git clone` of this repository was installed with
`uv sync --frozen --extra dev --python 3.12`. Both installs succeeded from the lockfile, and the
full suites passed (§A3). Caches and environments were kept on D: (Windows) or in the WSL home
directory.

In the evidence repository, a fresh Windows clone had failed in 173 tests (160 failures and 13
errors). Git's default line-ending conversion had changed the three hash-verified dataset files.
The repository's `.gitattributes` prevents this (Part B, R1), and
`tests/integrity/test_dataset_checkout.py` guards it.

**Not verified:** the `--extra llama` install on a clean Windows machine.

## A5. Residual finding L1: local paths in 37 protected files

These 37 protected experiment files contain absolute paths from the machine that produced them:

- 57 occurrences of the project folder path;
- one occurrence of a generic device-default Windows account name in an `AppData` path.

They contain no e-mail address, credential, or third-party data. They are kept byte-for-byte,
because they are protected research artifacts and must not be edited. Removing them would change
the recorded evidence, which needs a separate, explicit decision.

- `experiments/artifacts/final_inventory.json`
- `experiments/revisions/phase11/artifacts/baseline_inventory.json`
- `experiments/revisions/phase11/artifacts/final_checks.json`
- `experiments/revisions/phase11/artifacts/final_inventory.json`
- `experiments/revisions/phase11/results/capability_1_5b.json`
- `experiments/revisions/phase11/results/runs/20261128T174733Z-affdd55f/checkpoint.json`
- `experiments/revisions/phase11/results/runs/20261128T174733Z-affdd55f/manifest.json`
- `experiments/revisions/phase11/results/runs/20261128T174733Z-affdd55f/results.json`
- `experiments/revisions/phase12/analysis/audit_phase12-full-20261129T131939Z-6e515d62.json`
- `experiments/revisions/phase12/analysis/audit_phase12-pilot-20261128T195015Z-6e515d62.json`
- `experiments/revisions/phase12/analysis/audit_phase12-pilot-20261128T204514Z-6e515d62.json`
- `experiments/revisions/phase12/analysis/dependency_reachability_phase12.json`
- `experiments/revisions/phase12/analysis/dependency_security_phase12.md`
- `experiments/revisions/phase12/results/capability_1_5b.json`
- `experiments/revisions/phase12/results/capability_attempt1_prompt_v1.json`
- `experiments/revisions/phase12/results/capability_attempt2_prompt_v2.json`
- `experiments/revisions/phase12/results/capability_attempt3_metadata_hints.json`
- `experiments/revisions/phase12/results/capability_attempt4_value_examples.json`
- `experiments/revisions/phase12/results/corrected_pilot/runs/phase12-pilot-20261128T204514Z-6e515d62/checkpoint.json`
- `experiments/revisions/phase12/results/corrected_pilot/runs/phase12-pilot-20261128T204514Z-6e515d62/manifest.json`
- `experiments/revisions/phase12/results/corrected_pilot/runs/phase12-pilot-20261128T204514Z-6e515d62/results.json`
- `experiments/revisions/phase12/results/prompt_v3/capability_1_5b.json`
- `experiments/revisions/phase12/results/prompt_v4/capability_1_5b.json`
- `experiments/revisions/phase12/results/prompt_v4_enforced/capability_1_5b.json`
- `experiments/revisions/phase12/results/prompt_v5/capability_1_5b.json`
- `experiments/revisions/phase12/results/prompt_v6/capability_1_5b.json`
- `experiments/revisions/phase12/results/runs/phase12-full-20261129T131939Z-6e515d62/checkpoint.json`
- `experiments/revisions/phase12/results/runs/phase12-full-20261129T131939Z-6e515d62/manifest.json`
- `experiments/revisions/phase12/results/runs/phase12-full-20261129T131939Z-6e515d62/results.json`
- `experiments/revisions/phase12/results/runs/phase12-pilot-20261128T195015Z-6e515d62/checkpoint.json`
- `experiments/revisions/phase12/results/runs/phase12-pilot-20261128T195015Z-6e515d62/manifest.json`
- `experiments/revisions/phase12/results/runs/phase12-pilot-20261128T195015Z-6e515d62/results.json`
- `experiments/revisions/phase12/results/runs/phase12-pilot-20261129T130048Z-6e515d62/checkpoint.json`
- `experiments/revisions/phase12/results/runs/phase12-pilot-20261129T130048Z-6e515d62/manifest.json`
- `experiments/revisions/phase12/results/runs/phase12-pilot-20261129T130048Z-6e515d62/results.json`
- `experiments/revisions/phase13/results/runs/phase13-pilot-20261129T170953Z/manifest.json`
- `experiments/revisions/phase13/results/runs/phase13-pilot-20261129T170953Z/results.json`

## A6. Provenance, licensing and research limitations

**DiagChain archive:**
- It is not distributed here.
- Origin: <https://github.com/abrahaamm/DiagChain>, commit `60e04064f9b3cf59505ee159379cf851956b8394`.
  Both are publicly reachable.
- DiagChain's own code is under the MIT licence. Its derived data, by its own notice, keeps
  upstream terms: CC BY 4.0, CDLA-Permissive-2.0, MIT and the MITRE ATT&CK terms of use.
- The attribution is incomplete. Real personal data is possible: e-mail-like strings, including
  three `microsoft.com` addresses, and 39 third-party user names.
- **Redistribution rights have not been established**, so the archive is excluded.
- How to obtain and verify it: `docs/research/diagchain_reference.md`.

**DiagChain-derived outputs that remain:**
- the Phase 11 smoke-check outputs (4 files);
- `diagchain_execution_inventory.json`.

They are EVIDENT outputs, but their redistribution terms are open (`THIRD_PARTY_NOTICES.md` §2;
blocker B1).

**Dataset:** `data/synthetic` is EVIDENT-authored, synthetic, MIT-licensed, and verified by
SHA-256 at load time. It is not an official benchmark.

**Research results:**
- Phase 11 and Phase 12 did not support their hypotheses.
- Phase 13 is **NO-GO**:
  - task completion was 0.375 against a pre-registered floor of 0.60;
  - the adaptive_fallback CI touches 0.
- All runs used small local CPU models on synthetic data.
- Nothing here shows that agents are reliable.
- The statistics have not been independently re-derived.

**Reproducibility:**
- The Phase 11 reproduction needs the archive, fetched from upstream; GitHub code archives are
  not guaranteed to stay byte-stable.
- Real-model runs need the pinned GGUF model, downloaded by `scripts/download_model.py`.

## A7. Architecture and security summary

The architecture is unchanged from Part B §2:
- a policy-checked, read-only SQL tool running in killable, memory-capped worker processes
  (resource isolation, **not a sandbox**);
- four strategy arms with deterministic verification;
- a FastAPI `/v1` service with digest-only keys, owner-scoped runs and a production profile;
- the six-page Streamlit lab on the deterministic **fixture** backend, which does no live model
  inference.

**Security status:**

| Item | Status |
|---|---|
| Critical or high code vulnerability | None found by this self-review (Part B §3). |
| Raw-HTML injection hardening | Fixed and tested. |
| Hosted gate, budgets and session isolation | Implemented and tested; residual limits are in `PUBLIC_DEPLOYMENT.md` §3.1. |
| H1 (archive) | Removed from this repository; still present in the original. |
| M1 (personal e-mail) | Removed from this repository; still present in the original. |
| M2 (`diskcache` CVE-2025-69872) | Open, with no upstream fix. See below. |
| L1 (local paths) | Accepted residual, §A5. |
| L5 (CI actions pinned by tag, deprecated Node 20) | Fixed locally on 2026-12-08 (SHA-pinned, Node 24, blocking audits; §A10). Not yet run on GitHub. |
| Independent security review | Not done (B4). |

**About M2:**
- `diskcache`'s last release was in 2023.
- `llama-cpp-python` 0.3.38, the latest, still requires it.
- It is absent from the runtime dependency set (`pip-audit`: no known vulnerabilities in 50
  packages).
- EVIDENT never creates a diskcache store, and refuses to run if a llama.cpp prompt cache is
  attached (`tests/security/test_no_disk_cache.py`).
- The production profile refuses the `llama` backend.
- CI installs the extra and reports the advisory.

**Streamlit Community Cloud** (facts recorded from its documentation on 2026-12-05, in
`PUBLIC_DEPLOYMENT.md` §1; re-checked on 2026-12-07, see §A9.5):
- Python 3.12 on Debian 11.
- Installs from `uv.lock` with uv. The documentation does not say whether extras or the project
  package are installed. A default `uv sync` installs neither extra, so `diskcache` would not be
  installed. **Unverified on the platform.**
- Memory limits stated "as of February 2024": about 690 MB to 2.7 GB.
- Locally on Linux, the embedded API alone used:
  - 187–200 MB idle;
  - 517 MB with two SQL workers.
- With Streamlit, earlier full-app measurements were about 416 MB idle and 724 MB at peak. That
  peak is above the platform's lower figure.
- **Compatibility is not established** until the app runs on the platform (B3).

## A8. Actions still required from the owner

1. **Make the original repository private**: on GitHub, `jnkhushi/EVIDENT` → Settings → General →
   Danger Zone → Change visibility.
   - This stops new exposure of the archive and the personal e-mail address.
   - Existing forks, clones and caches cannot be recalled. GitHub Support can be asked to purge
     cached views.
2. **Create a new, empty public repository.** Add no README, licence or `.gitignore`. To reuse
   the name `EVIDENT`, rename the original first.
3. **Push this snapshot**, or authorize the session to push it:
   from the snapshot folder, `git remote add origin <new URL>`, then `git push -u origin main`.
4. **Read the first CI run** of the new repository and record it (B6, B7). Both matrix jobs
   (Python 3.12 and 3.13) must pass. The all-extras audit step must show the `diskcache` warning
   annotation. The Actions log must show no Node 20 deprecation warning.
5. **Legal review** of `THIRD_PARTY_NOTICES.md` §2, the remaining DiagChain-derived outputs (B1).
   The two questions to put to the reviewer are listed there and in §A9.3.
6. **Decide on L1:** keep the 37 files as recorded (recommended, §A9.6), or approve an explicit
   evidence-changing redaction.
7. ~~Approve the `.github/` change~~ **Done on 2026-12-08** (§A10). Still optional and needing
   approval:
   - a secret-scanning step, a new third-party action that needs its own SHA verification;
   - a type checker in `pyproject.toml`;
   - GitHub settings that only the owner can change: branch protection requiring the CI checks,
     Dependabot alerts and security updates for Actions and pip, and "Require actions to be
     pinned to a full-length commit SHA" if the account's plan offers it.
8. **Deploy and verify on Streamlit Community Cloud** (`PUBLIC_DEPLOYMENT.md` §6, rollback §5),
   pointing it at the new repository.
9. **Commission an independent security and research review** (B4).

The evidence repository (`hardening/v0.2.0` at `a402161`, 5 commits ahead of its remote) and its
local backups (a mirror of the remote, a bundle of all refs, and ref lists) are preserved unchanged.

## A9. Second release-engineering review (2026-12-07)

A second review of this snapshot, starting from `a572247` with a clean tree. It is still an
automated self-review, not an independent one. No protected file, the evidence repository or its
backups were changed. Nothing was pushed, published or deployed, and repository visibility was not
touched.

### A9.1 Changes

| Commit | Change |
|---|---|
| `b8ed235` | `tests/security/test_dependency_exposure.py`: reads `uv.lock` and fails if `diskcache` enters the runtime closure or the `dev` or `models` extras, or is reachable through anything other than `llama-cpp-python`. A simulated regression made both tests fail. |
| `a0c6b4c` | `THIRD_PARTY_NOTICES.md` §2: exact content of each DiagChain-derived file, re-checked upstream terms, the MITRE ATT&CK notice its terms require, AutoLabel provenance with a precautionary CC BY 4.0 attribution, and two questions for legal review. |
| `0472cf1` | `docs/proposals/ci_hardening.md`: findings C1–C6 and a complete pinned-SHA workflow. **Not applied.** |
| `fe0bf82`, `ce092bf` | `SECURITY.md` supported versions match this snapshot; `CONTRIBUTING.md` says 223 protected files; the threat model's repository and CI rows match this snapshot; the README notes that the `llama` extra pulls in `diskcache` and stops calling the snapshot single-commit. |
| this commit | This section and the A1, A2, A7 and A8 updates. |

### A9.2 Dependency finding M2: `diskcache` (CVE-2025-69872)

- **Path:** `evident[llama]` → `llama-cpp-python` 0.3.38 (requires `diskcache>=5.6.1`) →
  `diskcache` 5.6.3. Nothing else depends on it.
- **Advisory:** GHSA-w8v5-vhqr-4h9v and PYSEC-2026-2447 (OSV), alias CVE-2025-69872. Affected
  versions run through 5.6.3, the last release (2023-08-31). **No fixed version exists.**
- **Can it be removed?** Not without dropping `llama-cpp-python`, the only backend for local GGUF
  inference. `llama_cpp/llama.py` imports its cache module, which imports `diskcache`
  unconditionally, so the package cannot be installed without it.
- **Can it be isolated?** Only partly. It is already absent from the runtime and hosted installs.
  Fully isolating it would mean changing CI's install line or `pyproject.toml`, both protected.
  The proposal in §A9.4 keeps it out of the blocking audit set while still reporting it.
- **Can it be replaced?** Not inside EVIDENT. The replacement would have to happen upstream in
  `llama-cpp-python`.
- **Mitigations:** EVIDENT never creates a cache store. The backend fails closed if a prompt cache
  is attached (`tests/security/test_no_disk_cache.py`). The production profile refuses the
  `llama` backend. The new exposure test keeps it out of the other dependency sets.
- **Audits run 2026-12-07** (`pip-audit` on `uv export --frozen`):
  - runtime set, 50 packages: no known vulnerabilities;
  - runtime + `dev` + `models`, 85 packages: no known vulnerabilities;
  - all extras, 87 packages: `diskcache 5.6.3`, PYSEC-2026-2447, no fix version.
- **Status: OPEN.** The finding is not suppressed and not described as harmless. It is bounded to
  installs that select the `llama` extra, including the current CI.

### A9.3 DiagChain provenance

- The archive itself is not in this repository (§A6).
- The material that remains is listed file by file in `THIRD_PARTY_NOTICES.md` §2:
  - four smoke-check outputs of DiagChain's software;
  - one inventory of the extracted package;
  - an EVIDENT-authored wrapper script with no DiagChain code.
- **Governing terms:**
  - DiagChain software: MIT, re-checked at the pinned commit;
  - the one ATT&CK technique named: MITRE ATT&CK terms of use, whose required notice is now
    reproduced;
  - the demo incident: traced to AutoLabel (CC BY 4.0). Only metadata, identifiers and metrics
    refer to it; no AutoLabel content is reproduced.
- **Attribution:** now complete for MIT and ATT&CK. The AutoLabel attribution is precautionary
  and does not name the creators, who were not verified.
- **Redistribution:** the licences found permit redistribution with notice. Whether the notices
  given are sufficient is a legal question. **No legal clearance is claimed.**
- **Questions for the legal reviewer:**
  1. Do metadata-only outputs that refer to the AutoLabel-derived incident need CC BY 4.0
     attribution? If so, is an attribution without creator names sufficient?
  2. Are the MIT and ATT&CK notices sufficient for public redistribution of these outputs?
- **Exclude or replace?** Not recommended now. The files are protected Phase 11 evidence, and the
  licences found allow redistribution with notice. If the reviewer answers either question "no",
  the fallback is to remove the 5 output files in a separate, approved, evidence-changing commit,
  with a pointer to `docs/research/diagchain_reference.md` for regeneration.

### A9.4 CI (`.github/workflows/ci.yml`; assessment of 2026-12-07, applied in §A10)

Findings, from `docs/proposals/ci_hardening.md`:
- **C1:** `actions/checkout@v4` and `astral-sh/setup-uv@v5` are mutable tags.
- **C2:** both run on the deprecated Node.js 20.
- **C3:** the whole `pip-audit` step is `continue-on-error`, so a *new* vulnerability would not
  fail the build either.
- **C4:** checkout keeps its token in `.git/config` (`persist-credentials` defaults to true).
- **C5:** the uv version is not pinned.
- **C6:** the integrity gates run inside the general pytest step, not as a named step.

Already good: `permissions: contents: read`, no secrets, `pull_request` (not
`pull_request_target`), and frozen installs.

**Immutable SHAs are available**, verified on 2026-12-07:
- `actions/checkout` v7.0.1 = `3d3c42e5aac5ba805825da76410c181273ba90b1` (Node 24);
- `astral-sh/setup-uv` v10.4.2 = `36300bab3f61b84e19f32b6bd26b7897f3c7e951` (Node 24).

The proposed workflow parses (10 steps). Its blocking audit set (85 packages) is clean locally.
Applying it changes a protected file and its manifest entry, so it needs owner approval (B7).

### A9.5 Streamlit Community Cloud readiness (not deployed)

| Check | Result |
|---|---|
| Entry point | `streamlit_app.py` at the root forces public mode, refuses to start if the `evident` package is missing, and sets `client.showErrorDetails = "none"` at runtime. |
| Secrets | `.streamlit/secrets.toml` and `secrets/` are git-ignored. Only `.streamlit/config.toml` is tracked, and it holds no secrets. No key, certificate or `.env` file is tracked. |
| Access-code gate | Salted PBKDF2 hash; fails closed with no hash configured; lockout and global guessing limits. Tested. |
| Visitor isolation | Run IDs are scoped to the browser session; per-session and global budgets; one visitor cannot lock out another. Tested. |
| Production profile | Refuses the `fixture` backend (`test_production_config_integrity.py`) and the `llama` backend (`test_production_profile.py`). The hosted lab does not use the production profile: it runs a loopback-only API on the fixture backend, and says so. |
| Fixture labelling | The lab states "Deterministic demonstration execution" and "No language model is called". |
| Targeted tests | Hosted, gate, public-mode, production-profile, disk-cache and exposure tests: **127 passed, 6 skipped** (Windows; the skips are POSIX file modes and `diskcache` not installed). |
| Platform facts, re-read 2026-12-07 | `uv.lock` has top priority. The docs do not say whether extras or the project package are installed. Default Python 3.12; Debian 11. Memory about 690 MB–2.7 GB "as of February 2024". Apps sleep after 12 h without traffic. The platform overrides `enableXsrfProtection` to false and `runOnSave` to true (already in `PUBLIC_DEPLOYMENT.md` §1). |
| Cold start (Linux, WSL 2, loopback) | Health endpoint after **2.6 s**. Server tree **72 MB** RSS before any session. No errors logged. The full-session peak (about 724 MB with two SQL workers, Part B §9) was not re-measured. The local browser could not reach the WSL loopback port, and the bind was not widened to make it reachable. |

Required configuration on the platform:
- set `EVIDENT_LAB_ACCESS_CODE_HASH` in the app's Secrets;
- choose Python 3.12;
- after deploying, confirm that the project package was installed and that `diskcache` was not.

Compatibility is **not claimed** until a hosted test (B3). The memory peak may exceed the
platform's lower limit.

### A9.6 L1 assessment: local paths in 37 protected files

- **What is exposed:**
  - the project folder path;
  - the virtual-environment interpreter and package paths under it;
  - the model file path under it;
  - one user-profile tool path containing a generic device-default account name.
- **Not present:** a real name, e-mail address, host name, credential or token.
- Four `file:///` links in `dependency_security_phase12.md` point at the original machine. They
  are dead links in this repository.
- **Risk: low.** The paths reveal a drive layout, a folder naming habit and a Windows account
  name. They give no access, and the account name identifies no person.
- **Options:**
  - **Retain (recommended).** Keeps the recorded Phase 11–13 evidence byte-identical, including
    the Phase 13 NO-GO manifests and results.
  - **Exclude the files.** Removes core results and manifests, so the research claims could no
    longer be checked here.
  - **Redact with approval.** Removes the paths, but changes recorded evidence. It would also
    need a manifest update and a documented, separately reviewed commit.

### A9.7 Research integrity and documentation

- Phase 13 (`adaptive_fallback`) is **NO-GO** in the README, CONTRIBUTING, the lab catalogue
  tests and this report.
- The lab separates recorded experiment results from fixture runs, which it labels as harness
  checks.
- `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, the threat model and the notices were compared
  with the code and the tests above. Their inconsistencies were fixed in §A9.1.
- Reports that describe the original repository are marked as such in the README.

### A9.8 Verification of the final commit

These runs used fresh clones of `ce092bf`, the last code or test commit. This report commit
changes only this file.

| Run | Platform | Result |
|---|---|---|
| `uv sync --frozen --python 3.12 --extra dev`, full `pytest` | Windows 11, Python 3.12.13 | **618 passed, 8 skipped, 0 failed** (5 min 9 s) |
| Same install, full `pytest` | Linux (WSL 2), Python 3.12.13 | **623 passed, 3 skipped, 0 failed** (3 min 22 s) |

- **Skips:**
  - Windows: no GGUF model (1), `PR_SET_PDEATHSIG` is Linux-only (1), `diskcache` not installed
    (1), POSIX file modes (5);
  - Linux: no GGUF model (1), `diskcache` not installed (1), a Windows-only check (1).
- **Other checks:**
  - `ruff format --check src tests` and `ruff check src tests`: clean on both platforms;
  - `uv lock --check`: clean (88 packages);
  - the integrity tests ran in both full suites and passed;
  - `git diff a572247..HEAD` over every protected path and `tests/integrity` is empty.
- **Not run:** the `llama` extra on a clean machine; the full suites on Python 3.13; a hosted
  deployment.

## A10. CI hardening applied (2026-12-08)

The owner explicitly approved applying `docs/proposals/ci_hardening.md` and updating the
protected-file inventory. **The hardened workflow has not run on GitHub**, because nothing has been
pushed. Every result below is local.

### A10.1 Commits

| Commit | Files |
|---|---|
| `daf4c42` ci: pin actions by SHA on Node 24 and make dependency audits blocking | `.github/workflows/ci.yml` (changed, protected); `.github/scripts/audit_gate.py` (new, protected); `tests/integrity/protected_blobs.json`; `tests/integrity/test_protected_artifacts.py`; `tests/security/test_ci_workflow.py` (new) |
| `ededf00` docs: describe the hardened CI and the authorized-change procedure | `docs/proposals/ci_hardening.md`, `README.md`, `SECURITY.md`, `docs/production/threat_model.md`, `CONTRIBUTING.md` |
| this commit | this report |

### A10.2 The workflow

| Requirement | Before | After |
|---|---|---|
| Immutable action references | `actions/checkout@v4`, `astral-sh/setup-uv@v5` | `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1`, `astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2` |
| Node runtime | `node20` (deprecated) | `node24` for both, read from each `action.yml` at the pinned commit |
| Token permissions | `contents: read` for the workflow | `permissions: {}` for the workflow; `contents: read` for the job only |
| Persisted checkout credentials | Default (`true`) | `persist-credentials: false` |
| uv version | Latest at run time | `0.11.28`, with `require-checksums: true` |
| Python coverage | 3.12 and 3.13 | Unchanged |
| Integrity verification | Inside `pytest` only | A named `pytest -q tests/integrity` step, and inside `pytest` |
| Dependency audit | One `continue-on-error` step: no finding could fail CI | Two blocking steps (below) |
| Job timeout | None (6 h platform default) | 45 min |

**How the SHAs were verified (2026-12-08):**
- `git ls-remote` against `github.com/actions/checkout` and `github.com/astral-sh/setup-uv`. Both
  tags are lightweight and point straight at the commits above. Both are the latest releases.
- `runs.using` and the input names were read from the `action.yml` at each pinned commit.
- The uv 0.11.28 `x86_64-unknown-linux-gnu` checksum bundled in setup-uv
  (`e490a646…0224`) equals the `.sha256` file published with the uv release.

**Dependency audits:**
1. **Runtime + `dev` + `models`:** plain `pip-audit`, with no exceptions. Any finding fails the
   build.
2. **All extras:** `pip-audit --format json`, then `.github/scripts/audit_gate.py`.
   - It reports `diskcache 5.6.3` / PYSEC-2026-2447 (aliases CVE-2025-69872,
     GHSA-w8v5-vhqr-4h9v) as a `::warning::` annotation on every run.
   - It **fails** on:
     - any other vulnerability, in any package;
     - a new diskcache advisory, or the known one for another diskcache version;
     - the known advisory once it has a fixed version;
     - a skipped package;
     - an empty or malformed report;
     - a pip-audit exit code that contradicts the report.
   - Nothing is passed to `--ignore-vuln`, and no step is `continue-on-error`.

### A10.3 Protected-file inventory

- **Baseline unchanged:** `blobs` in `protected_blobs.json` still holds the original 223 blob IDs,
  identical to the evidence repository at `a402161`. None was edited or removed.
- **The authorized change is explicit:** a new `authorized_changes` list records two entries.
  - `.github/workflows/ci.yml`: baseline `b95022f3…` → `fbe32d5b…`.
  - `.github/scripts/audit_gate.py`: new file (`null` → `41f5a4a1…`).
  - Each entry carries the owner's approval and the reason.
- **How the test now works:** the expected state is the baseline with those records applied. A
  record is rejected if:
  - its path is not protected;
  - its path is under `experiments/` or `data/`;
  - its baseline blob does not match;
  - it lacks an approval or a reason;
  - its blob is not a blob ID;
  - it is a duplicate.

  A separate test checks every research artifact directly against the baseline.
- **Tamper checks.** Each case is a real commit in a throwaway clone:

  | Case | Result |
  |---|---|
  | Unmodified commit | 12 of 12 integrity tests pass |
  | One injected step added to `ci.yml` | Fails: "protected files changed without an authorized change: ['.github/workflows/ci.yml']" |
  | New file `.github/workflows/extra.yml` | Fails: "files added under protected paths without an authorized change" |
  | A manifest record "authorizing" a change to a Phase 13 results file | Fails: "research artifacts cannot be changed" |

  Unit tests also cover a reverted workflow, a removed file and each invalid-record case.
- **Final state:** `git diff a572247..HEAD` over `experiments/`, `data/`, `.github/`, `scripts/`,
  `pyproject.toml` and `uv.lock` lists only the two authorized `.github` files. All 222 other
  baseline blobs and every research artifact are unchanged.

### A10.4 Verification

The working-tree changes were first committed in a scratch clone (`df195a9`, tree `414fbdd8…`).
Both suites ran from fresh clones of it. The final local commits have the **identical tree**
(`414fbdd8…`), so these results apply to them unchanged.

| Run | Result |
|---|---|
| Windows 11, Python 3.12.13, `uv sync --frozen --extra dev`, full `pytest` | **648 passed, 8 skipped, 0 failed** (5 min 35 s) |
| Linux (WSL 2), Python 3.12.13, same install, full `pytest` | **653 passed, 3 skipped, 0 failed** (3 min 49 s) |
| Linux, Python 3.13.14, uv 0.11.28, **every `run:` step of the new workflow, verbatim**, with CI's install (`--extra dev --extra llama`; `llama_cpp` 0.3.38 and `diskcache` 5.6.3 installed) | All steps passed: lock check; ruff format (131 files) and lint; integrity step 14 passed; `pytest` **654 passed, 2 skipped, 0 failed** (2 min 38 s); supported-set audit "No known vulnerabilities found"; all-extras gate: 86 packages, 0 blocking, 1 known and reported |
| Windows, the two audit commands with the gate | Supported set (85 packages): exit 0. All extras (87 packages): the gate reports the diskcache warning and exits 0 |
| Workflow YAML (`yaml.safe_load`, PyYAML in a throwaway environment) | Parses: triggers `push`, `pull_request`; `permissions: {}`; job `contents: read`; matrix 3.12/3.13; 10 steps |
| `ruff check` and `ruff format --check` on `src`, `tests` and `.github/scripts` | Clean |
| `uv lock --check` | Clean (88 packages) |

- **Why the counts changed:** they rise by 30 from §A9.8. That is 20 new workflow and gate tests
  plus 10 new integrity tests. No test was removed or weakened.
- **Skips:** as in §A9.8. In the Python 3.13 `llama` run, the diskcache guard test ran instead of
  skipping.
- **Not verified:**
  - any GitHub-hosted run, including action start-up on Node 24 and the cache;
  - `actionlint` or any other workflow linter (none installed; none downloaded);
  - Windows with the `llama` extra.

### A10.5 Ready for the first GitHub run?

**Yes, as far as local verification can show.** Every `run:` step passes locally with the exact
uv version, Python 3.13 and CI's install. The two actions are pinned to verified commits whose
inputs match the workflow.

What only GitHub can confirm:
- the Node 24 actions start on `ubuntu-latest`;
- the setup-uv cache and checksum verification work;
- both matrix jobs pass.

Until that run is green and recorded, B6 and B7 stay open.

### A10.6 Remaining blockers after this change

- **B1:** the DiagChain legal questions are unanswered.
- **B2:** the diskcache vulnerability has no upstream fix. It is reported in CI, not suppressed.
- **B3:** the app has not been tested on Streamlit Community Cloud.
- **B4:** no independent review has been done.
- **B5:** the original repository is still public.
- **B6** and **B7:** waiting for the first GitHub run.

**Conclusion: NOT READY.**

## A11. Final release-preparation audit (2026-12-08)

Audit only: no features, no architecture change. Nothing was pushed, published or deployed, and
repository visibility was not touched.

### A11.1 Snapshot verification

- **Start:** HEAD `7865aee` on `main` with a clean tree. History: 11 commits, one root. Only the
  noreply identity appears as author and committer. No tags and no remotes.
- **The three CI commits changed exactly what was intended:**
  - `daf4c42`: the two `.github` files, the manifest, the integrity test and the workflow test;
  - `ededf00`: five documents;
  - `7865aee`: this report.
- **Protected blobs,** checked independently of the test suite against the evidence repository's
  own tree at `a402161`:
  - all 223 baseline entries equal the evidence repository's blobs;
  - the only protected file of the evidence repository not in the baseline is the excluded
    DiagChain archive;
  - 222 baseline files are unchanged at HEAD, including all 218 research artifacts under
    `experiments/` and `data/`;
  - the only differences are `.github/workflows/ci.yml` (changed) and
    `.github/scripts/audit_gate.py` (added), each equal to its `authorized_changes` blob.
- **Evidence repository:** `hardening/v0.2.0` at `a402161`, clean. Its refs (`main` `2724568`,
  tag `v0.1.0` `a5f61fa`) match the recorded `local-refs.txt`.
- **Backups:**
  - `git bundle verify` reports a complete history;
  - the mirror's refs match `origin-refs.txt`;
  - no file in the backup folder changed after it was created.

### A11.2 GitHub-facing audit

| Check | Result |
|---|---|
| Relative links in 58 Markdown files outside `experiments/`, including `#anchors` | 76 links, 0 broken |
| Badges | None used, so none can break |
| Rendering (code fences, raw HTML, table shape) in README, SECURITY, CONTRIBUTING, notices, threat model, architecture docs, this report, `PUBLIC_DEPLOYMENT.md`, CI proposal | No issue |
| Secret scan of all 428 tracked files (private keys, GitHub, AWS, OpenAI or Anthropic and Slack tokens, assigned secrets, access-code hashes, personal e-mail) | None found |
| Local machine paths | Only in the 37 protected L1 files (§A9.6). The five other matches are deliberately generic (`c:\users\…` in descriptions; a fake test path) |
| `.env.example` | Defaults and commented placeholders only |
| Workflow action references | Re-resolved with `git ls-remote` on 2026-12-08: both tags still point to the pinned SHAs |
| Clone instruction in `docs/demo.md` | **Fixed:** it pointed to the original repository, which will become private. It now uses a placeholder |

### A11.3 Documentation audit

- **Fixture behaviour:** the README, CONTRIBUTING, the lab banner and `PUBLIC_DEPLOYMENT.md`
  state that the fixture backend calls no model.
- **Phase 13:** NO-GO everywhere it appears.
- **Known vulnerabilities:** `diskcache` is disclosed in the README, `SECURITY.md` and the threat
  model, with its path and the reason it is unfixed.
- **Claims:** a search for production, independent-review, certification, sandbox and
  live-inference claims found only negations and disclaimers.
- **Legal:** the README now says plainly that five DiagChain-derived outputs are in this
  repository, and points to the two open legal questions.
- **Deployment runbook:** `PUBLIC_DEPLOYMENT.md` §6 and §7.4 were corrected against Streamlit's
  documentation (re-read 2026-12-08):
  - an app from a public repository is public by default, so it must be restricted immediately;
  - Python cannot be changed after deployment;
  - owners get no memory graph, so memory is checked through logs and the over-limit message;
  - added checks for install, recovery, shutdown, and why the production profile does not apply to
    the hosted lab.

### A11.4 Publication handover (owner actions; not done)

**1. Make the original repository private** (or rename it, if the name `EVIDENT` is to be reused):
`jnkhushi/EVIDENT` → Settings → General → Danger Zone.

**2. Create an empty public repository** on GitHub. Add no README, licence or `.gitignore`.

**3. Push only `main`,** from a PowerShell prompt in the snapshot folder:

```powershell
git status --short          # must print nothing
git rev-parse HEAD          # must print the final commit given in the handover
git remote add origin https://github.com/<owner>/<new-repository>.git
git push -u origin main
git ls-remote origin        # expect exactly HEAD and refs/heads/main at that commit
```

- No tags exist, and no other branch is pushed.
- The push adds `.github/workflows/ci.yml`. With HTTPS and a personal access token, the token
  needs the `workflow` scope; Git Credential Manager's browser sign-in normally grants it.

**4. Repository settings** (Settings tab). Only the owner can apply these, and none affects the
code:

| Where | Setting |
|---|---|
| Actions → General → Actions permissions | Allow only the actions used: `actions/checkout` and `astral-sh/setup-uv`. If offered, enable "Require actions to be pinned to a full-length commit SHA". |
| Actions → General → Workflow permissions | "Read repository contents and packages permissions". Leave "Allow GitHub Actions to create and approve pull requests" off. |
| Actions → General → Fork pull request workflows | Require approval for outside contributors. |
| Security | Turn on private vulnerability reporting (`SECURITY.md` relies on it), Dependabot alerts, and secret scanning with push protection. |
| Rules → Rulesets, for `main` | Block force pushes and deletions. After the first run, require the status checks `quality (py3.12)` and `quality (py3.13)`. |

**5. Read the first CI run** and record it here (B6, B7):
- both jobs pass;
- the all-extras audit step shows the `diskcache` `::warning::` annotation;
- the log has no Node 20 deprecation notice.

**6. Deploy to Streamlit Community Cloud** following `PUBLIC_DEPLOYMENT.md` §6:
- main file `streamlit_app.py`;
- Python 3.12;
- one secret, `EVIDENT_LAB_ACCESS_CODE_HASH`;
- restrict viewers at once;
- run the 13 checks in §7.4;
- make it public only if all pass.

### A11.5 Final local verification

The verification target is `409e892`, the last commit before this report update. The report
commit changes only this file. Both fresh clones were confirmed to be at `409e892`.

| Run (fresh clone of `409e892`, `uv sync --frozen --python 3.12 --extra dev`) | Result |
|---|---|
| Linux (WSL 2), Python 3.12.13, full `pytest` | **653 passed, 3 skipped, 0 failed** (7 min 38 s, run at the same time as the Windows run) |
| Windows 11, Python 3.12.13, full `pytest`, run 1 (at the same time as the Linux run) | **646 passed, 2 failed, 8 skipped** (9 min 23 s; normally about 5.5 min) |
| Windows, the two failing tests alone, 10 times, same clone | **20 of 20 passed** |
| Windows, full `pytest` again, same clone, nothing else running | **648 passed, 8 skipped, 0 failed** (5 min 39 s) |

**The two failures in Windows run 1:**
1. `tests/integration/test_api_traces.py::test_trace_response_size_is_bounded`: `AssertionError:
   run did not finish`. The fixture run did not reach a terminal state within the test's 10 s
   poll.
2. `tests/unit/test_api_versioning.py::test_versioned_run_lifecycle`: `KeyError: 'run_id'`. The run
   was `completed`, but `GET /v1/runs/{id}/trace` returned 404 "trace not available".
   - The trace is written synchronously before the run's outcome is returned.
   - A failed trace write is logged and reported as `trace_error = "storage_error"`. By design it
     does not fail the run.
   - So the trace write most likely failed under load. A file briefly held by another process
     during the atomic replace on Windows is one possible reason.
   - No log line was captured, so **the cause is not established**.

**Assessment:**
- Neither test, nor the code under them, changed in this release cycle.
- `409e892` has the same code as the tree that passed 648/8 earlier on 2026-12-08 (§A10.4).
- Both failures appeared only while the machine was also running the Linux suite, and did not
  recur alone or in a repeat full run.
- They are recorded as **load-dependent, unexplained Windows failures**, like the one in §A3. No
  test, timeout or code was changed.
- **Open item:** if a missing trace for a completed run under load matters to users, investigate
  `TraceStore.write_result` on Windows.

**Quick checks on `409e892`:**
- `ruff check` and `ruff format --check` (`src`, `tests`, `.github/scripts`): clean.
- `uv lock --check`: clean (88 packages).
- `pip-audit`, runtime + `dev` + `models`: "No known vulnerabilities found".
- All-extras audit through the gate: 87 packages, 0 blocking, 1 known and reported
  (diskcache 5.6.3, PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v).
- Workflow YAML: parses, 10 steps.
- Links: 76 in 58 files, including anchors and image references, 0 broken.
- Rendering: clean.
- Secret and personal-data scan: clean.
- Integrity tests: 14 passed.
- Protected blobs: checked against the evidence repository (§A11.1).

### A11.5a What has been verified, and where

| Level | Status |
|---|---|
| **Verified locally** (Windows 11 and Linux on WSL 2, Python 3.12, fresh clones) | Full suites (above); lint, format, lockfile, audits, links, secret scan, protected blobs; hosted entry point cold start on loopback (§A9.5); the audit gate's behaviour; integrity tamper detection (§A10.3) |
| **Simulated CI** (Linux, Python 3.13.14, uv 0.11.28, every `run:` step of the workflow, CI's `--extra llama` install) | All steps passed, 654 passed / 2 skipped (§A10.4). This is a local simulation, not a GitHub run |
| **Verified on GitHub Actions** | **Nothing.** The hardened workflow has never run on GitHub. Nothing has been pushed |
| **Verified on Streamlit Community Cloud** | **Nothing.** The app has never been deployed |
| **Awaiting independent or legal review** | Security, research and legal reviews (B4); the two DiagChain legal questions (B1, `THIRD_PARTY_NOTICES.md` §2) |

### A11.6 Status

- **Public research snapshot: ready to publish**, labelled NOT READY for industry use. Two
  conditions:
  - the original repository is made private first (B5);
  - the first CI run is read before the repository is announced.

  Publishing it removes exposure compared with the original repository, and adds none.
- **Industry readiness: NOT READY.** Open blockers:
  - **B1:** legal questions on the DiagChain-derived outputs;
  - **B2:** `diskcache` advisory with no upstream fix;
  - **B3:** no Streamlit Community Cloud test;
  - **B4:** no independent review;
  - **B5:** the original repository is still public;
  - **B6** and **B7:** no GitHub CI run yet.

## A12. Pre-publication review and decision brief (2026-12-08)

**Scope.** A release-manager review of release candidate `7b3b168`. There was no feature or
code work. The only change is a factual correction to `THIRD_PARTY_NOTICES.md` §2, committed
together with this section. Nothing was pushed, published or deployed, and no visibility changed.

### A12.1 Statuses

| Scope | Status |
|---|---|
| Public research-project publication of this snapshot | **READY**, after the owner decides on the item below and makes the original repository private |
| The five DiagChain-derived Phase 11 outputs inside it | **BLOCKED pending legal clarification** *if* the owner requires legal sign-off before redistributing third-party-derived material. The licences found allow redistribution with notice, and the notices are now complete. Whether they are sufficient is the open legal question. |
| Industry or production use | **NOT READY** (B1–B7) |

### A12.2 DiagChain legal-review brief

**Files** (protected Phase 11 artifacts; unchanged):

| Path | Content (verified 2026-12-08 by reading every value) |
|---|---|
| `experiments/revisions/phase11/results/diagchain_smoke/smoke_prediction.json` | DiagChain's heuristic smoke prediction: one step "Command Execution", `T1059` "Command and Scripting Interpreter", tactic Execution, evidence IDs `E0029`…`E0040`, run metadata, `source_dataset: AutoLabel`, incident `python-demo` |
| `experiments/revisions/phase11/results/diagchain_smoke/smoke_metrics.json` | Computed metrics and DiagChain field names, **plus one reference (gold) label fragment**: `G02`, "Confirm execution context", Execution, `T1059.006` |
| `experiments/revisions/phase11/results/diagchain_smoke/smoke_metrics.csv` | The same metrics as one CSV row |
| `experiments/revisions/phase11/results/diagchain_smoke/smoke_trace.json` | Run configuration, one fixed task sentence (a template in DiagChain's MIT code), two search phrases, selected evidence IDs. No observation-card or log text |
| `experiments/revisions/phase11/analysis/diagchain_execution_inventory.json` | File names, byte counts and SHA-256 values of DiagChain package files, and of the log files from EVIDENT's DiagChain runs |

The EVIDENT-authored wrapper `experiments/revisions/phase11/scripts/run_diagchain_verify.py`
contains no DiagChain code.

**Provenance:**
- The files were produced by running DiagChain's MIT-licensed smoke pipeline (commit
  `60e04064`) on its demo incident `python-demo`.
- The reference fragment comes from DiagChain's `data/ground_truth/python-demo.gt.json`
  (`human_reviewed_reference`). Its wording is a fixed template in DiagChain's
  `generate_autolabel_attack_chain.py`.
- Upstream, the incident is "a synthetic FastAPI service".

**Licence evidence:**
- DiagChain `LICENSE`: MIT, "Copyright (c) 2026 DiagChain Authors".
- DiagChain `NOTICE.md`: the MIT licence "does not replace" third-party terms. It classifies
  "AutoLabel-derived benchmark material" as CC BY 4.0, and reproduces MITRE's ATT&CK notice.
- AutoLabel's Zenodo record (DOI `10.5281/zenodo.15540310`, v1, 2025-05-29) has licence
  `cc-by-4.0` and creators "Peng, Yihao" and "Yiming, Wu" (public metadata, read 2026-12-08).
- MITRE ATT&CK terms of use: royalty-free use, provided the copyright designation and licence are
  reproduced.

**Done in this repository:**
- the archive is excluded;
- MIT, ATT&CK and CC BY 4.0 attribution, including the creators, title, DOI, licence link and a
  statement of changes, is now in `THIRD_PARTY_NOTICES.md` §2.

**Personal data in the five files:** none found. No e-mail-like strings, IP addresses, user paths,
names or log lines.

**Correction:** the earlier §2 table omitted the reference-label fragment in
`smoke_metrics.json`. It now records it.

**Questions for a legal reviewer:**
1. Do these outputs need CC BY 4.0 attribution? They hold metadata, metrics and one
   AutoLabel-derived reference fragment. If so, is the attribution given sufficient?
2. Are the MIT and ATT&CK notices sufficient for public redistribution?

**Conservative options if permission cannot be established:**
- **(a) Publish as is.** The licences found permit redistribution with notice, and the notices
  are given. No clearance is claimed. This is the owner's risk decision.
- **(b) Wait.** Delay publication until a reviewer answers.
- **(c) Remove the five files.** This needs a separate, explicitly approved, evidence-changing
  commit. The integrity test deliberately forbids research-artifact changes through
  `authorized_changes`, so the baseline and test would also need a reviewed change. It would
  break the Phase 11 smoke record.

Deleting or redacting them is **not** recommended without a legal answer.

### A12.3 Original-repository exposure brief

**State on 2026-12-08:**
- `jnkhushi/EVIDENT` is publicly readable: anonymous `git ls-remote` works.
- Refs: `main` and tag `v0.1.0` at `2724568`; `hardening/v0.2.0` at `08594c0`.
- The page shows 0 stars, 0 watchers, 0 forks. Clone counts are visible only to the owner, under
  Insights → Traffic.

**What is exposed** (`PUBLIC_RELEASE_AUDIT.md` H1, M1, L1):
- **H1, the DiagChain archive** (11.4 MB), in the root commit and therefore in every commit:
  - unresolved redistribution terms;
  - e-mail-like strings in 99 members, including three distinct `microsoft.com` addresses;
  - 39 third-party Windows user names in `c:\users\…` paths;
  - IP-like strings.
- **M1:** the maintainer's personal e-mail address as author and committer of every commit, and
  as tagger of `v0.1.0`.
- **L1:** local machine paths in 37 protected files.

**Making it private (Settings → General → Danger Zone → Change repository visibility → Make
private → confirm):**
- **It would:**
  - stop anonymous viewing, cloning and API access;
  - hide it from search;
  - stop new forks;
  - leave the owner's access, history, tags and Actions history intact.
- **It would not:**
  - recall clones or downloads already made;
  - remove copies in third-party caches or archives (for example Software Heritage, search
    caches or mirrors, which were not checked);
  - remove the e-mail address from history.

  No forks are shown today. How a visibility change treats existing forks was not re-checked;
  read GitHub's dialog before confirming.
- **Why copies can't be recalled:** a clone is a complete, independent copy, and GitHub has no
  mechanism to reach it.
- **Alternatives:**
  - delete the repository (irreversible; the local bundle and mirror backups keep the history);
  - rewrite history (not recommended; it changes every hash and the tag).

  Neither recalls existing copies. GitHub Support can be asked to purge cached views.
- **Before choosing private, decide** whether the name `EVIDENT` is to be reused for the new
  repository. If so, rename the old one first (Settings → General → Repository name).

### A12.4 Technical risks carried forward (none closed)

| Risk | Status | Evidence |
|---|---|---|
| Windows failures under concurrent load: `test_trace_response_size_is_bounded`, `test_versioned_run_lifecycle` | **Open, unexplained** | 2 failures with the Linux suite running; 20/20 alone; full rerun alone 648 passed / 8 skipped (§A11.5). No test changed. |
| Completed run with no retrievable trace | **Open, cause unproven** | Trace write failures are logged and recorded as `storage_error`, and do not fail the run. No log line was captured. |
| `diskcache` 5.6.3, PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v | **Open, no upstream fix** | Only in the optional `llama` extra; reported on every CI run by the audit gate; refused by the production profile. |
| GitHub Actions | **Never run** | Local simulation only (§A10.4). |
| Streamlit Community Cloud | **Never run** | Local loopback only (§A9.5). |
| Independent security, research and legal review | **Not done** | B4, B1. |

## A13. Publication, first GitHub CI run, and open-demo option (2026-12-09 to 2026-12-11)

### A13.1 Owner decisions (2026-12-08)

- **DiagChain-derived outputs:** publish with the notices in `THIRD_PARTY_NOTICES.md` §2. No
  legal clearance is claimed; the questions in §A12.2 remain open (B1).
- **Original repository:** rename, then make private. Afterwards an anonymous `git ls-remote` of
  the renamed repository asked for credentials, which is consistent with it being private; its
  settings were not inspected from here.
- **New public repository:** `jnkhushi/EVIDENT`.

### A13.2 Publication (2026-12-09)

- The repository was confirmed public and empty (anonymous `git ls-remote` listed no refs).
- Only `refs/heads/main` was pushed, at `28427e5`. No tags, no other branches, no force-push.
  The original evidence repository was not pushed.
- Remote `HEAD` and `main` equal `28427e5`. A fresh clone has tree `fc81a31a…`, identical to the
  local snapshot, 428 files, with `.github/workflows/ci.yml` and `.github/scripts/audit_gate.py`,
  and no `requirements.txt`.

### A13.3 First GitHub Actions run: **success** (run 48328649109, 2 min 37 s)

| Step | `quality (py3.12)` | `quality (py3.13)` |
|---|---|---|
| Interpreter | CPython 3.12.13 | CPython 3.13.14 |
| `uv lock --check` | 88 packages resolved, pass | pass |
| `ruff format --check` / `ruff check` | 131 files formatted; all checks passed | same |
| `pytest -q tests/integrity` | 14 passed | 14 passed |
| `pytest -q` | 654 passed, 2 skipped | 654 passed, 2 skipped |
| Supported-set audit (`dev`, `models`) | No known vulnerabilities | same |
| All-extras audit gate | 86 packages; 0 blocking, 1 known and reported | same |

- Token permissions shown by the runner: Contents read, Metadata read.
- `persist-credentials: false`; uv 0.11.28 with `require-checksums: true`.
- Annotations: exactly one per job, the known `diskcache` warning (PYSEC-2026-2447,
  CVE-2025-69872, GHSA-w8v5-vhqr-4h9v). No Node 20 deprecation notice.
- 28 pytest warnings per job are Starlette and TLS deprecation warnings raised inside tests.

B6 and B7 (no GitHub CI run) are closed by this run.

### A13.4 Open-demo option (2026-12-11, owner request)

The owner asked for a public recruiter demo that opens without a code. Implemented as the
smallest change, approved before implementation:

- `EVIDENT_LAB_ACCESS`, read from the environment, then Streamlit Secrets. Only the exact value
  `open` (case and surrounding spaces ignored) skips the gate in `gate.require_access()`; every
  other value, a non-text value or an unreadable Secrets store keeps the gate. The default is the
  access-code gate, unchanged.
- The setting is removed from the embedded API's environment, like the hash.
- No other control changed. Curated SQL, budgets, the loopback API and its in-memory key, the
  fixture backend, run-ID isolation and forced public mode in `streamlit_app.py` are keyed on
  public mode, not on the gate.
- Tests: `tests/security/test_lab_open_demo.py`. Mutation check: making the parser accept any
  value, or no longer removing the setting from the API environment, made 14 of its tests fail.
- Residual risk (`PUBLIC_DEPLOYMENT.md` §3.1 and §8): in an open demo anyone can open sessions
  and use up the global budgets, and peak memory with several visitors has not been measured on
  the platform.

### A13.5 What has been verified, and where (supersedes §A11.5a)

| Level | Status |
|---|---|
| **Verified locally** | As in §A11.5a, plus the open-demo tests and the full suite after that change |
| **Verified on GitHub Actions** | Commit `28427e5`: run 48328649109, both jobs green (§A13.3). The open-demo commit has not run on GitHub yet |
| **Verified on Streamlit Community Cloud** | **Nothing.** The app has not been deployed |
| **Awaiting independent or legal review** | Unchanged (B1, B4) |

The open-demo commit then ran on GitHub too: run 48631977279, both jobs green, with only the
known `diskcache` warning (2026-12-11).

## A14. Commit attribution rewrite (2026-12-18, owner request)

Every commit on `main` ended with a `Co-Authored-By` trailer naming Claude, which GitHub showed as
a contributor. At the owner's request the 16 commits were rewritten to remove only that trailer.
Each commit keeps its tree, author, committer, dates, time zones, message text and order; this was
checked commit by commit before the rewrite was pushed with a lease on the previous `main`. A
backup of the previous history (bundle and mirror) is kept outside the repository.

Commit IDs written in this report and elsewhere before this section refer to the previous
history. They map to the current history as follows:

| Previous | Current | Subject |
|---|---|---|
| `da4ea92` | `681bbac` | EVIDENT: public snapshot of the v0.2.0 hardening work |
| `a572247` | `8403c93` | docs: add the public release report (Part A) |
| `b8ed235` | `ef202aa` | test: keep diskcache out of the runtime, dev and models dependency sets |
| `a0c6b4c` | `1f528a1` | docs: record DiagChain-derived material and open legal questions |
| `0472cf1` | `9c72471` | docs: propose a pinned-SHA, Node 24 CI workflow (not applied) |
| `fe0bf82` | `596bfa2` | docs: align security, contributing and threat-model docs with the snapshot |
| `ce092bf` | `6f61cbb` | docs: stop calling the snapshot single-commit |
| `d2329b7` | `7f18e70` | docs: record the second release-engineering review in Part A |
| `daf4c42` | `425ff6d` | ci: pin actions by SHA on Node 24 and make dependency audits blocking |
| `ededf00` | `a37fdd7` | docs: describe the hardened CI and the authorized-change procedure |
| `7865aee` | `6b059c1` | docs: record the applied CI hardening in the readiness report |
| `409e892` | `68105ef` | docs: final release-preparation fixes for GitHub and Community Cloud |
| `7b3b168` | `cbd42fc` | docs: record the final release-preparation audit in the readiness report |
| `863def4` | `37d8659` | docs: correct the DiagChain-derived file record and complete attribution |
| `28427e5` | `a538d1f` | docs: add the pre-publication review and decision brief (A12) |
| `b57fc88` | `3ba2473` | feat(lab): optional open demo that skips only the access-code gate |

GitHub Actions runs 48328649109 and 48631977279 ran on the previous IDs `28427e5` and `b57fc88`,
whose trees are identical to `a538d1f` and `3ba2473`. Commit IDs of the original evidence
repository (for example `a402161`) are unaffected.

# Part B — Evidence-repository assessment (2026-12-07)

Written in the original repository before the snapshot was made. Status at that time:
**NOT READY**.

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
