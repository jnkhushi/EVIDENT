# EVIDENT — final project review

Date: 2026-12-05 · Reviewed commit: `993c3faf330dae2552f6c0d9064e21bcd9855614` on
`hardening/v0.2.0` · Reviewer: the implementing agent (a **self-review, not an independent audit**).
This is a read-only review: no code, test or other document was changed for it.

**Summary of verdicts**

| | Area | Verdict |
|---|---|---|
| A | Research and engineering project completion | **GO** |
| B | Local developer usability | **GO** (Windows; Linux under WSL 2) |
| C | Restricted demo readiness | **NO-GO today**; **CONDITIONAL GO** after P2–P5 |
| D | Production readiness | **NO-GO** |
| E | Public release readiness | **NO-GO** |
| F | Research claims and benchmark validity | **CONDITIONAL GO** for the negative results as scoped; **NO-GO** for any benchmark or real-world claim |

---

## 1. Evidence checked

**Repository state** (checked with git, this review):

| Check | Result |
|---|---|
| Branch and HEAD | `hardening/v0.2.0` at `993c3fa…` |
| Working tree | clean (nothing modified, staged or untracked) before this report was written |
| HEAD commit contents | exactly 3 added files: `final_hardening_assessment.md`, `PORTFOLIO_HANDOFF.md`, `DEPLOYMENT_PLAN.md` |
| Parent | `f906e2a…` |
| History `main..HEAD` | `3d5d00f` → `3c6b7d2` → `6056d61` → `75bce6c` → `f906e2a` → `993c3fa` |
| `main` and `v0.1.0` | both at commit `2724568843925459939136fd084df9605620e9cf`; tag object `a5f61fa…`; only one tag exists |
| Upstream | none configured for `hardening/v0.2.0`. The only remote-tracking refs are `origin/main` and `origin/HEAD`, both at `2724568` |
| Push, merge, tag, release, deploy | none found in local refs. The remote itself was not queried (no network call), so the remote state is **unverified** beyond the local remote-tracking refs |
| Protected artifacts | 224 of 224 byte-identical to the Phase 0 SHA-256 manifest; none missing or added |
| Protected paths changed since `v0.1.0` | none (`git diff main..HEAD` empty for `experiments/`, `data/`, `.github/`, `scripts/`, `pyproject.toml`, `uv.lock`, `Dockerfile`, `compose.yaml`, `LICENSE`, `THIRD_PARTY_NOTICES.md`) |

**Experiment evidence** (checked against raw artifacts, this review):
- Phase 13: recomputed from `experiments/revisions/phase13/results/runs/phase13-pilot-20261129T170953Z/results.json`.
  - 64 units: 16 scenarios × 4 policies, 64 unique pairs, `synthetic: true`.
  - The file's SHA-256 (`8b385f92…`) matches the run manifest.
  - Per-arm conclusion correctness, task completion and false refusal match the final report
    exactly. `adaptive_fallback`: correctness 0.375, completion 0.375, false refusal 0.000.
    The other three arms: correctness and completion 0.188.
  - Schema-invalid units: 3 per arm. The fallback fired 3 times. Verification was activated
    13 times (`always_on`) and 3 times (`adaptive`, `adaptive_fallback`).
- Phase 11 and Phase 12: final reports read. Their headline numbers match the README and the
  handoff. The raw results were **not** recomputed in this review.
- Dependency advisory: the Phase 12 pip-audit record lists `diskcache 5.6.3` with
  PYSEC-2026-2447 (aliases CVE-2025-69872, GHSA-w8v5-vhqr-4h9v) and no fix version.
  `diskcache 5.6.3` is still the installed version. pip-audit was **not re-run** (it needs a
  network query), so the advisory's current upstream status is **unverified**; nothing
  indicates it is resolved.

**Source cross-checks** (this review):
- **Production profile:** refuses the `fixture` and `llama` backends, thread isolation, and
  `EVIDENT_API_WORKERS > 1` (`api/security.py`).
- **Secret files:** `check_secret_file` returns immediately when `os.name != "posix"`, so Windows
  ACLs are not checked, as the documents say.
- **TLS:** `tls_options` is called only from `main()` (`api/main.py`), so TLS policy applies only
  through `main()`, as the documents say.
- **Dashboard:** `dashboard.py` contains no authentication code.
- **Worker memory cap:** POSIX workers use `RLIMIT_DATA` (`runtime/oslimits.py`). Windows uses a
  Job Object committed-memory limit.
- **Test count:** 493 collected on Windows (487 passed + 6 skipped), consistent with Linux
  (491 passed + 2 skipped).

**Test results relied on.** These come from runs in this session on the tree committed as
`f906e2a`; they were not re-run for this review. Each was a single local run.
- Linux (WSL 2, Ubuntu 26.04): 491 passed, 2 skipped, 0 failed, in each isolation mode.
- Windows 11: 487 passed, 6 skipped, 0 failed.
- No leftover worker processes on either platform.

Earlier results (Phases 1–3C, the worker-recovery comparison) are taken from the phase reports
and the final hardening assessment. They were **not re-run** for this review.

**Inconsistencies found** (not fixed; this review changes no other file):
1. **"Sandboxed" wording.** `README.md` line 12 describes "a bounded tool runtime with a
   **sandboxed**, read-only SQL tool". This contradicts the rest of the documentation ("resource
   isolation, not a security sandbox"). The line dates from before the hardening branch (it is
   on `main`). `docs/product/existing_architecture_assessment.md` line 23 uses the same word.
2. **Stale test count.** `README.md` "Testing and CI" still says "347 tests"; 493 are collected
   now. The README's status line also still describes version 0.1.0.

Both are owner-approval documentation fixes (§7).

## 2. Verdicts

### A. Research and engineering project completion — **GO**
- **Evidence:**
  - Three pre-registered experiment phases (11–13) were completed, with raw outputs, manifests
    and hashes. The Phase 13 numbers were recomputed from raw results in this review.
  - Five hardening commits plus a documentation commit, each with tests. The full suites pass
    on Windows and on Linux (WSL 2).
- **Limitations:** the hypotheses were not supported, one test is intermittently
  timing-sensitive, and two documentation inconsistencies remain (§1).
- **Means:** the planned research and hardening work is finished and documented, and can be
  presented as a portfolio project.
- **Does not mean:** a positive research result, production readiness, or an external audit.

### B. Local developer usability — **GO** (Windows; Linux under WSL 2)
- **Evidence:**
  - Windows: a working `uv` virtual environment with 493 tests collected.
  - Linux: a fresh clone set up with `uv sync --frozen` and Python 3.12 ran the full suites.
  - The fixture backend needs no model and no GPU.
- **Limitations:**
  - The real-model path (`llama`) needs a separate GGUF download and carries the diskcache
    advisory.
  - macOS is untested.
  - The shipped Docker image cannot start as configured (Phase 0 finding D1) and was never
    built.
  - The README test count is stale.
- **Means:** a developer can clone, install, run the tests and run the API or dashboard
  locally.
- **Does not mean:** container-based setup works, or macOS is supported.

### C. Restricted demo readiness — **NO-GO today**; **CONDITIONAL GO** after P2–P5
- **Evidence:**
  - The architecture limits visitors to fixed synthetic scenarios: no uploads, no free text and
    no SQL. The API can stay on loopback (`DEPLOYMENT_PLAN.md` §0–§1).
  - P1 (Linux verification) was done locally under WSL 2.
- **Limitations:**
  - No demo container exists (P2), and resource use is unmeasured (P3).
  - Honest labelling (P4) and published-content review (P5) are not done.
  - Process isolation has not been confirmed inside a container.
  - The dashboard has no authentication; all visitors share one principal.
- **Means:** a fixture-only, dashboard-only demo is feasible after P2–P5, with separate owner
  approval for each step and for publication.
- **Does not mean:** a demo exists, any hosting was set up, or live-model output is shown.

### D. Production readiness — **NO-GO**
- **Evidence for the verdict** (blocking items in `final_hardening_assessment.md` §4–§5):
  - pip-audit does not pass (diskcache, for any `llama` install).
  - There is no live-verified production model backend. Production refuses `fixture` and
    `llama`; Ollama was tested only against a fake server.
  - CI has never run on this branch.
  - TLS policy applies only through `main()`.
  - No key expiry, scopes, audit log or RBAC.
  - Jobs and rate limits are in memory, in a single process.
  - The Docker image cannot start (D1–D6).
  - The dashboard has no authentication.
  - No independent security review, and no load or soak test.
- **Additional limitations:**
  - Worker isolation is **resource isolation, not a security sandbox**: same OS user, same
    filesystem and network rights.
  - `RLIMIT_DATA` does not count shared or file-backed memory.
  - Windows ACLs on secret files are not checked.
  - The shutdown test is intermittently timing-sensitive, so shutdown behaviour is not fully
    verified.
  - Linux was verified only locally under WSL 2, not in CI or on a production host; macOS is
    untested.
- **Means:** specific controls behave as designed in local tests.
- **Does not mean:** that production deployment is approved, or approvable without the work
  above.

### E. Public release readiness — **NO-GO**
- **Evidence:**
  - Third-party licensing of the DiagChain archive and derived files is unresolved, and
    `THIRD_PARTY_NOTICES.md` is a draft with no legal review.
  - Personal data is in the git metadata of every commit and in the `v0.1.0` tagger.
  - The archived history contains third-party paths and e-mail-like strings.
  - 36 protected files contain local absolute paths.
- **Limitations:** history rewriting is forbidden, so the only route is a separate repository
  with fresh history from a cleaned tree, after owner and legal decisions.
- **Means:** the repository must stay private as it is.
- **Does not mean:** the code quality is the obstacle; the blockers are licensing and privacy.

### F. Research claims and benchmark validity — **CONDITIONAL GO** (negative results as scoped); **NO-GO** (benchmark or real-world claims)
- **Evidence:**
  - **Phase 11:** the structured arms scored 0.000 answer correctness. Coverage raised evidence
    accounting (0.750 → 0.800, CI [−0.125, 0.250]) but not correctness.
  - **Phase 12:** 192 units. The typed arms reached 0.000–0.031 correctness against 0.219 for
    the structured arm. `typed_validation` was worse than structured: −0.188, CI [−0.375, −0.031].
  - **Phase 13:** the `adaptive_fallback` pilot **failed its pre-registered joint gate**. Task
    completion was 0.375 against a 0.60 floor; no arm passed. Its correctness gain over
    structured was +0.1875 with a 95% CI of [0.000, 0.375], which includes 0, so it is **not**
    a success. The decision was NO-GO.
- **Limitations:**
  - All scenarios are synthetic and small: 10–16 scenarios, 1–2 repeats.
  - One small CPU model (Qwen2.5-1.5B-Instruct Q4_K_M).
  - The evaluator is rule-based and lexical, with no human adjudication.
  - **Not official-benchmark reproductions and not real-world validation.**
- **Means (conditions for presenting them):** the negative results can be presented as
  reproducible, pre-registered findings for this model, prompt set and synthetic data, with the
  scope stated.
- **Does not mean:** evidence that the methods fail in general, evidence that they work, or any
  benchmark standing.

## 3. Recruiter handoff

**Is `PORTFOLIO_HANDOFF.md` sufficient?** Yes, as a detailed reference: it is evidence-linked,
states limitations, and matches the checked artifacts. It is long for a first read; this
report's §3–§6 is the short version. Before showing the repository itself, fix the README
"sandboxed" wording and the stale test count (§1), because a reviewer reading the README first
would meet both.

**Project description.** EVIDENT is a local-first framework for building and evaluating
tool-using AI agents whose answers must cite evidence. An agent retrieves evidence with
policy-checked, read-only SQL over DuckDB, answers with a local model, and is scored
deterministically. The project pairs three pre-registered experiments, which produced
documented negative results, with a security-hardened FastAPI service whose SQL tool runs in
OS-terminated, memory-capped worker processes.

**Engineering problems solved and decisions demonstrated:**
- **Hard-stopping tool calls.** In-process Python cannot be killed safely, so SQL moved to a
  worker-process pool. Workers run in Windows Job Objects, or on POSIX get a process-group kill
  plus `RLIMIT_DATA`. Requests and replies are length-prefixed frames, and workers get a
  minimal environment. This is described honestly as resource isolation, not a sandbox.
- **Fail-closed production profile.** It refuses unsafe configurations instead of warning about
  them: plaintext keys, the fixture or `llama` backend, thread isolation, inert multi-worker
  settings, and a Uvicorn that cannot enforce TLS.
- **Digest-only API keys** with reloadable rotation and revocation, and a failed-auth throttle.
- **Trusted-proxy client resolution.** A spoofed `X-Forwarded-For` bypass of the throttle was
  measured against the real server and closed.
- **Evidence-driven debugging:**
  - **Worker recovery:** a recovery death spiral was diagnosed with instrumentation against a
    verified base tree.
  - **First Linux run:** it exposed two platform-specific defects. Linux sends the parent-death
    signal when the starting *thread* exits, and `RLIMIT_AS` counts address space that DuckDB
    reserves but does not use. Both were fixed, with regression tests that fail on the old code.
- **Research discipline.** Pre-registered decision floors, deterministic and oracle controls, a
  validated evaluator (82-case battery), and NO-GO decisions kept rather than retuned.

**Strongest verified results** (all local, single laptop; not capacity or SLA claims):

| Result | Numbers | Environment and source |
|---|---|---|
| Worker-recovery fix | post-kill recovery test failed 24/35 isolated runs before, 0/35 after (0/35 again on the final code); 50/50 post-kill queries succeeded quiet and loaded, against 0/50 loaded before | Windows; final hardening assessment §3.3 (not re-run in this review) |
| Linux worker defects | at `75bce6c`: 26 failures (process mode), 12 (thread mode); at `f906e2a`: 0 | Linux under WSL 2, Ubuntu 26.04; this session |
| Full test suites at `f906e2a` | 491 passed / 2 skipped in each mode (Linux); 487 passed / 6 skipped (Windows) | single local runs; this session |
| OS termination of a long query | killed at 1.507–1.582 s with a 1.5 s timeout; no worker left | Windows; Phase 2 report |
| Throttle bypass closed | spoofed `X-Forwarded-For` evaded the login throttle before; fixed after | real loopback server; Phase 2 report |
| TLS 1.2 minimum | TLS 1.1 refused, TLS 1.2 accepted, while an unhardened control server negotiated TLS 1.1 | Windows loopback; Stage 3C report |
| Evaluator v2 | 82/82 agreement on a by-construction battery | Phase 13 report (not re-run) |
| Phase 13 pilot | best task completion 0.375 against a 0.60 floor: **NO-GO** | recomputed from raw results in this review |

**More than a basic RAG or tool-calling demo because:**
- tool execution is bounded and killable by the operating system, with recovery and pool-size
  limits;
- SQL is policy-checked (sqlglot) and re-checked inside the worker;
- the service has a fail-closed production profile;
- agent outputs are scored by a validated deterministic evaluator, against pre-registered
  floors, with controls;
- negative results are kept, with raw artifacts and hashes.

**Honest limitations a recruiter may ask about:**
- The hypotheses were not supported, and Phase 13 was NO-GO.
- Synthetic data and one small CPU model; not benchmark validation.
- Not production-ready.
- pip-audit is not passed (diskcache advisory, `llama` extra).
- Worker isolation is not a sandbox. `RLIMIT_DATA` limits only private memory, and Windows ACLs
  on secret files are not checked.
- One intermittent, timing-sensitive shutdown test; shutdown behaviour not fully verified.
- Linux was verified only locally under WSL 2, never in CI; macOS is untested.
- No container was ever built, and the repository is private for licensing and privacy reasons.
- This is a self-assessment, not an external audit.

## 4. Likely interview questions, with evidence-based answer points

1. **"Your experiments didn't work. What did you learn?"**
   - The decision floors were pre-registered. Phase 13's best arm passed 3 of 4 thresholds but
     reached only 0.375 task completion against 0.60, so it was NO-GO, with no retuning.
   - The failure analysis points to model capability and schema fragility (12 of 64
     schema-invalid outputs), not to the verification step.
   - The result is scoped to one 1.5B model on synthetic data.
2. **"Why worker processes instead of timeouts in threads?"**
   - Python threads cannot be hard-killed.
   - Thread mode relies on cooperative interrupts: the long-query kill took 2.005–2.039 s in
     thread mode, against 1.507–1.582 s by OS kill in process mode.
   - Processes give OS-enforced memory caps and process-group or Job Object termination.
   - It is resource isolation, not a sandbox: same user, same filesystem rights.
3. **"Tell me about a hard bug."**
   - The worker-recovery death spiral: the 1.5 s budget had to cover a cold start (~0.9 s) plus
     the first query (~0.47 s). The fix was warm-up, a warmed spare, and a separate start-up
     allowance. Failures went from 24/35 to 0/35.
   - Or the Linux parent-death-signal defect: it fires on exit of the starting *thread*, so
     workers are now launched from one long-lived thread. A regression test shows a zombie
     worker on the old code.
4. **"How do you know your evaluator is right?"**
   - An 82-case by-construction battery (82/82 agreement), plus oracle (16/16) and
     deterministic controls.
   - Limits: rule-based and lexical, no human adjudication; the oracle is a ceiling, not proof.
5. **"Is it production-ready? What would you do next?"**
   - No. The blockers: the diskcache advisory, no live-verified model backend, no CI run, an
     unbuildable container, in-memory state, no RBAC, and no external review.
   - Next: CI on Linux, a working container, live Ollama verification, and making the shutdown
     test independent of worker start-up.

## 5. Resume entry

**EVIDENT — evidence-grounded AI agent framework and hardened local API** (personal project)
- Built a local-first platform for tool-using LLM agents (FastAPI, DuckDB, llama.cpp) with
  policy-checked read-only SQL and a deterministic, validated evaluator. Ran three
  pre-registered experiments on synthetic scenarios and reported their negative results
  (Phase 13: NO-GO against a pre-registered floor).
- Hardened the service in five commits:
  - digest-only API keys with rotation;
  - a trusted-proxy fix closing a measured throttle bypass;
  - a fail-closed production profile with a verified TLS 1.2 minimum;
  - SQL execution in OS-terminated, memory-capped worker processes.
- Diagnosed a worker-recovery failure (24/35 → 0/35 failing runs) and two Linux-only worker
  defects found on the first Linux run. Local test suites: 491 passed on Linux (WSL 2) and 487
  on Windows. Not production-deployed.

**Technologies (defensible from the repository):** Python 3.12, FastAPI, Uvicorn, Pydantic,
DuckDB, sqlglot, llama-cpp-python with Qwen2.5 GGUF models (CPU), Streamlit, httpx, pytest,
hypothesis, ruff, uv. Also Windows Job Objects (ctypes) and POSIX `setrlimit` and process
groups. GitHub Actions ran CI for `v0.1.0` only. Do **not** list Docker (never built) or any
cloud platform (nothing deployed).

## 6. What must not be claimed

Production-ready; security-certified or audited; public-release-cleared; legally cleared;
sandboxed; CI-verified (for the hardening branch); macOS-verified; Linux-verified beyond local
WSL 2 runs; shutdown behaviour fully verified; pip-audit passed; benchmark or real-world
validation; a successful Phase 13 or `adaptive_fallback` result; users, adoption, deployment or
performance at scale.

## 7. Next steps (each needs explicit owner approval)

1. **Fix the two documentation inconsistencies.** Replace "sandboxed" in `README.md` line 12
   (and `docs/product/existing_architecture_assessment.md` line 23) with resource-isolation
   wording, and update the README test count and status line.
2. **Decide on CI.** Pushing `hardening/v0.2.0` would give the first CI run of the branch;
   record the results exactly.
3. **Decide on the shutdown test.** Either make it wait for the first worker before timing the
   run, or keep it as a documented limitation.
4. **For a restricted demo:** complete P2–P5 in `DEPLOYMENT_PLAN.md` (container, resource
   measurement, labelling, content review), then approve hosting and publication separately.
5. **For any public release:** decide the release route (private, or a fresh-history repository
   from a cleaned tree), decide the DiagChain archive's fate, and get legal review of
   `THIRD_PARTY_NOTICES.md`.
6. **Re-check the diskcache advisory** with pip-audit when network access is approved.

Nothing was staged, committed, pushed, tagged, merged, deployed, published or released for this
review.
