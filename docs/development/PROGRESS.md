# Development progress

All entries are based on commands run in the EVIDENT workspace on 2026-11-28. A file existing is not treated as evidence that a capability ran.

## 2026-11-28 — environment and foundation

### Completed and measured

- Inspected the parent projects folder of the local Windows checkout before creating `<repo root>`; no unrelated project was modified.
- Host audit: Windows 11 Home Single Language 10.0.26300; Intel Core i3-1125G4 (4 physical / 8 logical cores); 7.74 GiB RAM; Intel UHD Graphics; no CUDA device or `nvidia-smi`.
- Storage audit: PowerShell reported C: 11.58 GiB and D: 62.36 GiB free. Python's decimal-unit audit reported D: 66.96 GB free. These are different measurements, not contradictory claims.
- Python 3.14.6 is globally installed; uv-managed CPython 3.12.13 is available and selected for the isolated `.venv` because local inference wheels support 3.12.
- Git 2.52.0.windows.1 is installed. Docker, WSL, Ollama, and `gh` were not available in the shell used for the audit.
- `uv lock` resolved 81 packages. `uv sync --extra dev` installed 79 packages into the project `.venv` after a transient DuckDB download timeout; the retry succeeded with `UV_HTTP_TIMEOUT=600`.
- Primary-source research completed for DiagChain, ExCyTIn-Bench, SecRespond, Spider, BIRD, Qwen2.5 GGUF, and llama-cpp-python. See `docs/research/literature_review.md`.
- Domain contracts, deterministic utility functions, configuration, package skeleton, initial unit tests, and cross-platform CI definition were implemented.

### Validation status

- Ruff lint: PASS (`All checks passed!`; 19 Python files checked).
- Ruff formatting: PASS (`19 files already formatted`).
- Pytest: PASS (`15 passed in 1.97s`).
- Package build: PASS; produced `dist/evident-0.1.0.tar.gz` and `dist/evident-0.1.0-py3-none-any.whl`.
- CI workflow: DEFINED for Windows and Ubuntu with Python 3.12; hosted CI has NOT RUN.
- Local model inference: NOT YET RUN.
- DuckDB ingestion: NOT YET RUN.
- API/dashboard: NOT YET RUN.

### Initial failures corrected

- First Ruff run found six style/format errors; they were fixed without relaxing lint rules.
- First pytest run had one failing logging test because it inspected an already JSON-escaped string. The test now parses the log record as JSON and checks fields; no assertion was removed or weakened.

## 2026-11-28 — reliability engine and investigation workflow

### Completed and measured

- Implemented hidden-gold scenario contracts, support-overlap claim accounting, citation/dismissal coverage, duplicate/unknown-citation checks, timeline checks, and required answer-term verification.
- Implemented baseline prose parsing, structured output, bounded coverage repair, and bounded coverage-plus-verification repair. Every raw generation, token usage, SQL step, and validation issue is preserved.
- Confirmed prompts and scenario listings exclude expected answers, gold claim text, support mappings, required-evidence lists, and evidence metadata.
- Reliability checkpoint: Ruff PASS; `61 passed, 1 deselected`.
- Workflow checkpoint after agent integration: Ruff PASS; `69 passed, 1 deselected`.
- Added a separate model-driven query loop with a three-query default limit, read-only policy enforcement, sanitized tool-result prompts, and no inclusion in the four-arm experiment.

## 2026-11-28 — dataset, storage, and evaluation

### Completed and measured

- Authored and manifested six synthetic scenarios and 18 evidence records. The manifest command reported `records=18 scenarios=6 verification=PASS`.
- Implemented SHA-256/byte-size dataset verification, DuckDB persistence, parameterized repository access, and scenario-isolated in-memory SQL execution.
- Implemented the exact four arms: `baseline`, `structured`, `coverage`, and `coverage_verification`.
- Implemented coverage, attribution, unsupported/incorrect/unknown citation rates, precision/recall, completion, answer rules, temporal checks, latency, tokens, RSS, paired bootstrap intervals, raw traces, and hashed run manifests.
- Zero-denominator rates are `null` in JSON and `N/A` in reports, never fabricated zeroes.
- Evaluation checkpoint: Ruff PASS; `74 passed, 1 deselected`.
- Full fixture run `20261128T160746Z-92beae4c`: 24 units, zero execution failures. It predates the final zero-denominator and fixture claim-ID corrections and is preserved as an earlier harness run, not the final report.

## 2026-11-28 — API and dashboard

### Completed and measured

- Implemented FastAPI health, scenario listing, four-arm investigation, optional query-loop investigation, policy-enforced query, and arm-listing endpoints.
- API and Compose bind to host loopback by default. Hidden gold fields are absent from scenario listings and generation prompts.
- Implemented Streamlit investigation and experiment-results tabs, including claims, dismissals, verification issues, raw generations, metrics, aggregate chart, and generated report.
- API/dashboard checkpoint: Ruff PASS; `76 passed, 1 deselected`, with one third-party Starlette/httpx deprecation warning.
- Live uvicorn startup and Streamlit startup succeeded on `127.0.0.1:8000` and `127.0.0.1:8501`.
- Browser interaction verified coverage-plus-verification output, repairs, token/estimated-token disclosure, verification failures, and the experiment-results tab.
- Screenshot capture was NOT VERIFIED: the in-app browser viewport reported `hidden`. Structural browser inspection succeeded.

## 2026-11-28 — real local inference

### Completed and measured

- Restored the isolated environment with `uv sync --extra dev --extra llama --extra models`; 88 packages resolved and `llama-cpp-python==0.3.38` installed.
- Downloaded the pinned Qwen2.5-0.5B-Instruct Q4_K_M GGUF to the project `models/` directory.
- Downloader verification: 491,400,032 bytes; SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`; `verification=PASS`.
- First real smoke attempt failed because llama.cpp expanded Pydantic string-length bounds beyond its grammar recursion limit, followed by a native access violation.
- Fixed the llama.cpp wire schema by inlining local references and omitting recursive string-length expansion. Full Pydantic validation remains mandatory.
- Real smoke retry: `1 passed, 91 deselected` in 11.02 seconds. The saved smoke artifact records 57 prompt tokens and 77 completion tokens with generation latency 8.392 seconds, `estimated_tokens=false`.
- Smoke artifact: `experiments/results/llama_smoke.json`.
- First real four-arm pilot `20261128T163318Z-8bf0a98f`: eight units, zero execution failures. Raw-output review found that citation-only baseline text was incorrectly parsed as a factual claim, inflating baseline coverage/attribution. That run is preserved but is not a valid final measurement.
- Corrected baseline parsing so a segment must contain substantive text beyond evidence references. Added a regression test and reran the identical pilot configuration; the final rerun outcome is recorded below.
- Second pilot `20261128T164209Z-1d687153`: eight units, zero execution failures. A leakage audit then found that verification repair messages included exact missing answer terms. That run is preserved but is not a valid final measurement.
- Made answer-term feedback generic, added a no-leak regression test, and added explicit retrieval precision/recall metrics. The final leakage-safe pilot uses the same two scenarios and decoding/repair settings.

## Final checkpoint

- Ruff formatting: PASS (`58 files already formatted`). Ruff lint: PASS (`All checks passed!`).
- Complete pytest run including the real GGUF test: PASS (`96 passed, 1 warning in 19.91s`), with zero failures/skips. The warning is the documented third-party Starlette/httpx deprecation. JUnit evidence: `experiments/artifacts/final_pytest.xml`.
- Final fixture run `20261128T165654Z-87238452`: 24 units, zero execution failures. Structured, coverage, and coverage-plus-verification each reached coverage 1.000 and attribution 0.667; the verification arm used two repairs per scenario. This validates the harness only.
- Final leakage-safe real-model pilot `20261128T164940Z-a85a8903`: eight units, zero execution failures, 371.995 seconds elapsed. All arms scored coverage 0.000, task completion 0.000, and answer correctness 0.000. Attribution/unsupported rates are `N/A` because there were no predicted factual claims.
- In that pilot, retrieval precision was 0.667 and retrieval recall 1.000 for every arm, confirming identical controlled evidence. Mean total tokens were 440.5 (baseline), 457.5 (structured), 2017.5 (coverage), and 2143.5 (coverage plus verification). Mean latency was 6.002, 19.512, 72.376, and 87.406 seconds respectively. Both repair arms used two repairs per scenario.
- Interpretation: on these two synthetic scenarios, this 0.5B model did not produce scoreable factual claims through the structured contract, and bounded repair did not improve coverage while adding substantial token/latency cost. The sample is too small and narrow to support a general claim about SLMs or coverage enforcement.
- Compose YAML parse: PASS; two services and loopback host-port bindings verified. Docker/Compose runtime remains NOT VERIFIED because Docker/WSL are unavailable.
- Root `.env` presence check: false. Focused secret-pattern scans of source, scripts, tests, and synthetic data found no matches.
- Final project-owned Ruff formatting: PASS (`58 files already formatted`). Ruff lint: PASS (`All checks passed!`). Complete pytest rerun after the dashboard telemetry fix: PASS (`96 passed, 1 warning in 26.60s`), with zero failures/skips; JUnit evidence was regenerated at `experiments/artifacts/final_pytest.xml`.
- Frozen dependency lock: PASS (`uv lock --check`; 88 packages resolved). `pip-audit` scanned the final environment and reported no known vulnerabilities. *(Note 2026-12-03: from Phase 11 onward `pip-audit` reports `diskcache 5.6.3` / PYSEC-2026-2447 with no fixed release — see `experiments/revisions/phase11/analysis/dependency_audit_addendum.md`. EVIDENT is NOT SECURITY-CLEARED.)*
- Final package rebuild: PASS. `dist/evident-0.1.0.tar.gz` and `dist/evident-0.1.0-py3-none-any.whl` were rebuilt. Wheel inspection found 40 Python modules, all four expected console entry points, and no GGUF, DuckDB, Parquet, or JSONL payloads. The sdist contains README and LICENSE and no large data/model artifacts.
- Installed console checks: `evident-doctor` returned a valid 18-record/6-scenario synthetic dataset, supported Python 3.12.13, both optional local-model packages, and the verified 491,400,032-byte GGUF. `evident-experiment --help` exited successfully and exposed the four-arm runner options.
- Installed-entry-point live checks: `evident-api` served `127.0.0.1:8000`; `evident-dashboard` served `127.0.0.1:8501`. `/health` and `/scenarios` returned 200; `/investigate` returned schema-valid coverage 1.0; `/investigate_query` returned `arm="query_loop"`; `/query` returned three controlled rows; a write query was rejected with 400; an unknown scenario returned 404; `/arms` still returned exactly the four experimental arms. This query-loop check used the fixture backend, not the real model.
- Both background verification servers were stopped after the checks. A Windows TCP connection query found no remaining listeners or connections on ports 8000 or 8501.
- Browser checks: the investigation tab rendered a baseline trace with coverage 0.000, `N/A` attribution, token disclosure, and verification issues. The results tab selected final fixture run `20261128T165654Z-87238452`, rendered aggregates, and expanded the generated report. Accessibility snapshots were saved for both tabs. `experiments/artifacts/dashboard_investigation.png` was captured successfully; the results-tab screenshot remained intermittently blocked by `NATIVE_BROWSER_VIEWPORT_UNAVAILABLE` (`visibilityState=hidden`).
- Browser console after the fix: no errors, warnings, or issues. A fresh post-fix network session contained 125 successful loopback requests and no third-party requests. An earlier pre-fix session made Streamlit telemetry webhook requests whose bodies were not captured; the dashboard launcher now forces `STREAMLIT_BROWSER_GATHER_USAGE_STATS=false`, with a regression test.
- Final source/artifact inventory: PASS at `experiments/artifacts/final_inventory.json`. It records byte sizes and SHA-256 values for EVIDENT-owned files and independently verifies the synthetic dataset, GGUF, all five experiment manifests, wheel/sdist contents, and final JUnit counts. Virtual environments, build/third-party caches, runtime database state, generated egg-info, and the inventory file itself are excluded.
- Docker/Compose runtime, hosted CI, GPU/VRAM, official benchmark execution, native Windows llama.cpp compilation, and real-model query-loop execution remain NOT VERIFIED for the reasons in `KNOWN_ISSUES.md`.

## 2026-11-29 — Phase 12 typed-fact experiment

### Completed and measured

- Resumed the existing Phase 12 revision (`experiments/revisions/phase12/`) from its checkpoint; no component was rebuilt and no historical artifact was overwritten.
- Diagnosed the two corrected-pilot schema failures (`phase12-pilot-20261128T204514Z-6e515d62`, `sec-lateral-admin` structured/coverage) as a JSON-extraction defect, not a model schema violation: llama.cpp's grammar permits literal control characters in strings, strict `json.loads` rejected them, and `extract_json_text` recovered the first claim sub-object instead of the wrapper. Fixed with `strict=False` in `src/evident/inference/structured.py` (extraction and parse), added two regression tests, and recorded `analysis/control_char_correction_addendum.md`. Schema validation is unchanged.
- Corrected-pilot rerun `phase12-pilot-20261129T130048Z-6e515d62`: 24 units, zero runner failures, zero schema failures. Pilot gate passed.
- Full experiment `phase12-full-20261129T131939Z-6e515d62`: 16 scenarios × 6 arms × 2 repeats = 192 units, zero runner failures, three retained schema failures (all `sec-staging-transfer` repeat 2 typed arms, caused by a 512-token extraction truncation; cap not raised). 266 raw generations preserved. Auditor verified result/harness/source/dataset/model hashes all match.
- Primary result (per-arm means, 32 units each): conclusion correctness baseline 0.125, structured 0.219, coverage 0.188, typed_extraction 0.031, typed_validation 0.031, typed_constrained 0.000. Unsupported-conclusion rate typed 0.969–1.000 vs structured 0.781. Typed arms cost ~1168–1301 tokens / ~40–41 s vs 387 tokens / 9.3 s baseline. Predeclared typed_validation − structured conclusion-correctness contrast -0.188 (95% CI [-0.375, -0.031]); task completion -0.406 (CI [-0.719, -0.062]). Hypothesis NOT supported.
- Controls at ceiling: deterministic correct 1.000; oracle correct 1.000, atomic recall 1.000 (one known `p12-sec-duplicate-task` annotation rejection).
- Deliverables written: `analysis/phase12_final_report.md`, `baseline_vs_enhanced.md`, `failure_taxonomy.md`, `research_conclusion.md`, `dependency_security.md`, and the full-run audit `audit_phase12-full-20261129T131939Z-6e515d62.md/.json`.
- Regression validation: Ruff format PASS (56 files), Ruff lint PASS; full pytest PASS (`99 passed, 1 warning`, the documented Starlette/httpx deprecation); `uv lock --check` PASS (88 packages); historical Phase 10/11 and Phase 12 pilot artifacts present and unmodified.
- Dependency security recheck: `pip-audit` still reports PYSEC-2026-2447 for `diskcache 5.6.3` with no fixed release; NOT SECURITY-CLEARED.

### Interpretation

Typed atomic-fact extraction, deterministic validation, and constrained generation did not improve conclusion correctness for this 1.5B model and added substantial cost; structured citation enforcement remained the best-performing tested configuration. The contribution is a reproducible negative result plus a reusable typed-fact harness and evaluator. Docker/Compose runtime, hosted CI, GPU/VRAM, official benchmarks, real-corpus retrieval, autonomous SQL, real-model query-loop, and a clean dependency audit remain NOT VERIFIED.

## 2026-11-29 to 2026-12-02 — product engineering stages, Git, CI and security guard

Detailed evidence is in the stage reports under `docs/product/`; this entry records the outcomes.

### Completed and measured

- Phase 13 closed as **NO-GO** (`experiments/revisions/phase13/analysis/phase13_final_report.md`): no arm met the pre-registered task-completion floor (best 0.375 < 0.60). No larger experiment was launched.
- Stages 0–3.1 (CI definition, API hardening, tool runtime, trace store) and Stages 4.1–4.3 (step runtime, inference reliability, trace-aware dashboard) were completed with their own reports. Recorded suite sizes: 218 (4.1), 243 (4.2.1), 260 (4.3) passed.
- Stage 4.4/4.4.1: `/v1` router and Python SDK, with two defects fixed (`/v1/investigate_query` 422; missing 502/503/504 mapping). An independent audit gave verdict A. Owner-approved contract changes: v1 cancel is `DELETE /v1/runs/{id}`; SDK `get_scenarios()` returns a list. 318 passed.
- Git for Windows (PortableGit) installed. Stage 4.4/4.4.1 committed as `a0fee10` and pushed to `origin/main` with the earlier stage commits.
- First hosted CI runs failed: `scripts/download_model.py` imported `huggingface_hub` at module level, which CI does not install. Fixed with a lazy import in `77e0bcf`; CI green on Python 3.12 and 3.13 since then.
- diskcache reachability review: no `diskcache.Cache` is created anywhere and no API path enables a prompt cache. Added a fail-closed prompt-cache guard in `LlamaCppBackend` and `tests/security/test_no_disk_cache.py` (6 tests; a mutation check confirmed the backend tests fail without the guard). Committed as `1b6f1b9`.
- CI run #4 (`1b6f1b9`): 323 passed, 1 skipped (real-GGUF smoke test; no model in CI), 1 warning, on both Python versions. Lock check, ruff format and ruff lint passed.
- Local real-model check (2026-12-02): `tests/integration/test_llama_smoke.py` passed (1 passed in 11.24 s) with the 0.5B GGUF; a direct check confirmed the guard runs on a real `llama_cpp.Llama` 0.3.38 object and leaves `cache` as `None`.
- Stale status documents were annotated with dated notes (debt register D3/D45, risk register R1–R4, `KNOWN_ISSUES.md`, readiness and architecture assessments, Stage 4.4.1 report). Historical text was kept.

### Still open

- `diskcache 5.6.3` / PYSEC-2026-2447 has no fixed release; pip-audit still reports it. **NOT SECURITY-CLEARED.** R1 (auth off by default) and R4 have no written acceptance. *(Correction 2026-12-03: R1 and R4 are now accepted in writing for local educational/portfolio demonstration only — `docs/product/risk_acceptance_v0.1.0.md`. Both remain open; EVIDENT is NOT PRODUCTION-APPROVED and NOT SECURITY-CLEARED.)*
- README predates Stages 3–4.4; there is no API reference. *(Resolved 2026-12-03: README rewritten in `5f3f8a0`; `docs/api_reference.md` added in the same commit and `docs/demo.md` in `35a21f8`.)*
- Docker/Compose runtime, real-model query-loop, GPU/VRAM and official benchmarks remain NOT VERIFIED.

## 2026-12-03 — demo walkthrough, trace fix, release documentation

### Completed and measured

- Dashboard defect fixed (`35a21f8`, debt item D49): the execution-trace view read the `{"run_id", "trace"}` response wrapper as the trace record, so every stored trace rendered empty. `_fetch_trace` now unwraps it; unit fakes match the real API body, and `tests/integration/test_dashboard_api_trace.py` drives the real app. The previous code fails 5 of the new tests.
- Demo walkthrough with four screenshots (`docs/demo.md`, fixture backend; numbers are deterministic fixture output, not a model measurement).
- CI run #7 (`35a21f8`): 328 passed, 1 skipped (real-GGUF smoke test; no model in CI) on both Python 3.12 and 3.13 — 329 tests in total. Lock check, ruff format and ruff lint passed; `pip-audit` reported the diskcache advisory, as designed. Locally, with the GGUF installed, all 329 tests pass.
- Release documentation (`2c2336e`): `docs/release_notes_v0.1.0.md` and `docs/product/risk_acceptance_v0.1.0.md`. R1 and R4 accepted for local educational/portfolio demonstration only. R6 reviewed against code and tests and marked **PARTIAL** (timeout, retry and concurrency limits exist; no time-window tool rate limit, no hard kill, no sandbox).
- Configuration fixes (`f60b580`, `45d3f96`): `EVIDENT_API_KEYS` now accepts the documented plain and comma-separated forms, which previously crashed startup, and rejected setting values are hidden from startup errors so a malformed key list cannot print keys. Both fixes add regression tests: 18 in total, bringing the suite to 347. Locally, with the GGUF installed, all 347 pass.
- CI run #8 (`47cdaa4`, after pushing the six commits from `2c2336e` to `47cdaa4`): workflow status success on Python 3.12 and 3.13. Frozen install, lock check, ruff format and ruff lint passed; pytest reported 346 passed, 1 skipped (real-GGUF smoke test; no model in CI), 1 known deprecation warning. `pip-audit` still reports the diskcache advisory and exits 1 in its non-blocking step (not a pass). Node.js 20 deprecation warnings for `actions/checkout@v4` and `astral-sh/setup-uv@v5` are a maintenance item.
- The 38 untracked tool-output logs were moved out of the repository root to a sibling archive folder with a SHA-256 manifest; all 38 hashes matched the recorded baseline before and after the move. No log was altered or deleted.

### Still open

- `diskcache 5.6.3` / PYSEC-2026-2447 has no fixed release. **NOT SECURITY-CLEARED**; not production-approved.
- R6 tool rate limiting (PARTIAL); Docker/Compose runtime, real-model query-loop, GPU/VRAM and official benchmarks remain NOT VERIFIED.
- Third-party material: licensing and attribution for `experiments/revisions/phase11/reference/diagchain/source.zip` are unresolved for any public redistribution (see `THIRD_PARTY_NOTICES.md`).
- Research status unchanged: Phases 11 and 12 did not support their hypotheses; Phase 13 is **NO-GO**.
