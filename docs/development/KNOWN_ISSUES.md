# Known issues and limitations

Updated 2026-11-29. Corrections dated 2026-12-02 and 2026-12-03 are marked inline; the original
wording is kept where it records what was true at the time.

## Status corrections (2026-12-03)

- **Latest CI result.** Run #8 for commit `47cdaa4` succeeded on Python 3.12 and 3.13: frozen
  install, lockfile check, ruff format and ruff lint passed; pytest reported 346 passed, 1 skipped
  (the real-GGUF smoke test, skipped as expected because CI has no model), 1 known deprecation
  warning. `pip-audit` still reports the diskcache advisory and exits 1 in its non-blocking step, so
  the audit did not pass. Node.js 20 deprecation warnings for `actions/checkout@v4` and
  `astral-sh/setup-uv@v5` are a CI maintenance item. Locally, at `47cdaa4` with a GGUF model
  installed, all 347 tests pass.
- **Earlier CI result.** Run #7 for commit `35a21f8` passed: 328 passed, 1 skipped (the real-GGUF
  smoke test, because CI has no model) on both Python 3.12 and 3.13 — 329 tests in total. The
  run #4 figures below (323 passed) are historical.
- **Risk acceptance.** R1 (opt-in authentication) and R4 (diskcache advisory) are accepted in writing
  **for local educational/portfolio demonstration only** — see
  `docs/product/risk_acceptance_v0.1.0.md`. Both risks remain open. EVIDENT is **NOT
  PRODUCTION-APPROVED** and **NOT SECURITY-CLEARED**.
- **R6 (tool layer)** is **PARTIAL**: per-attempt timeout, bounded retry and bounded concurrency are
  implemented and tested; time-window tool rate limiting, hard kill and sandboxing are not.
- **Third-party material.** Licensing and attribution for
  `experiments/revisions/phase11/reference/diagchain/source.zip` are unresolved for public
  redistribution; see `THIRD_PARTY_NOTICES.md`.

## Status corrections (2026-12-02)

- **Hosted CI now runs.** The repository is pushed to `origin/main` and `.github/workflows/ci.yml`
  runs on every push and pull request (Python 3.12 and 3.13). Run #4 for commit `1b6f1b9` passed:
  323 passed, 1 skipped (the real-GGUF smoke test, because CI has no model) per Python version.
  The `pip-audit` step is non-blocking by design and still reports the diskcache advisory.
- **The API has opt-in authentication.** API-key auth, owner-scoped jobs, rate limiting and a
  refusal to start on a non-loopback host without keys exist since Stage 1/1.1. Auth is **off by
  default**; the API is still intended for loopback use. See the README "API security" section.
- **Security status unchanged: NOT SECURITY-CLEARED.** `diskcache 5.6.3` / PYSEC-2026-2447 has no
  fixed release. A fail-closed prompt-cache guard in `LlamaCppBackend` and
  `tests/security/test_no_disk_cache.py` keep it unreachable; the guard was confirmed against a real
  `llama_cpp.Llama` object locally on 2026-12-02.
- Still NOT VERIFIED: Docker/Compose runtime, real-model query-loop, GPU/VRAM, official benchmarks.

## Environment limitations

- No CUDA GPU or dedicated VRAM measurement is available. GPU inference and VRAM comparisons are NOT VERIFIED.
- Docker and WSL are unavailable, so the official ExCyTIn-Bench and SecRespond containerized environments cannot run here.
- Native Windows source compilation for llama-cpp-python has not been tested. The prebuilt CPU wheel installed successfully and the real GGUF smoke test passed.
- Network downloads can be slow. The DuckDB and GGUF downloads initially timed out or failed; retries succeeded and the GGUF size/SHA-256 were verified.
- The shell could not locate `node`, `docker`, `ollama`, `nvidia-smi`, or `gh` during the initial audit. No system installation was attempted.

## Research limitations

- Coverage enforcement is not claimed as novel in the abstract: DiagChain already reports evidence-linked chains and support/grounding checks. EVIDENT's contribution must be established by its specific controlled comparison and measurements.
- Synthetic scenarios test mechanisms, not ecological validity. They cannot establish performance on official ExCyTIn-Bench, SecRespond, Spider, or BIRD.
- Small-model behavior may be sensitive to prompt, quantization, decoding settings, evidence ordering, and scenario design. These must be recorded in manifests and varied or bounded in evaluation.
- Expected-answer and claim matching on generated fixtures uses explicit deterministic rules; semantic correctness on open-ended official data requires a separately validated evaluator.
- A single local model and host cannot support broad claims about all small language models or serving stacks.

## Implementation and verification limitations

- Docker and Compose files are present. Compose YAML parsing and loopback host-port bindings were checked locally, but container build/runtime validation is NOT VERIFIED because Docker/WSL are unavailable.
- Hosted CI has NOT RUN because no remote or push is authorized. Local Ruff and pytest are the available checks. *(Superseded 2026-12-02: hosted CI runs and is green; see Status corrections.)*
- Official ExCyTIn-Bench and SecRespond execution is infeasible on this host; Spider/BIRD subsets were not downloaded or executed because official database-backed ingestion and execution adapters were not completed. No official-benchmark result is claimed.
- The in-app browser verified both dashboard tabs and saved accessibility snapshots. The investigation screenshot was captured at `experiments/artifacts/dashboard_investigation.png`; results-tab screenshot retries remained blocked by an intermittent hidden-viewport error (`NATIVE_BROWSER_VIEWPORT_UNAVAILABLE`), so that specific visual artifact is NOT VERIFIED.
- An initial browser session before the telemetry fix made Streamlit usage-statistics webhook requests; request bodies were not captured. The installed dashboard launcher now forces `STREAMLIT_BROWSER_GATHER_USAGE_STATS=false`, has a regression test, and a fresh post-fix browser session showed only loopback requests and no console errors.
- A real-model query-loop run has not been executed. The loop is implemented and exercised through fixture/unit/integration/live-API checks only.
- FastAPI's test client emits a third-party `StarletteDeprecationWarning` recommending `httpx2`. Tests pass; the warning is not suppressed.
- The first real llama.cpp smoke run failed on recursive schema grammar expansion and a subsequent native access violation. Flattening the wire schema fixed the issue; the retry passed with full Pydantic validation.
- Synthetic scenarios and deterministic answer rules validate mechanisms only. Broader SLM reliability and external validity remain unproven.
- The API has no authentication and is for loopback use only. *(Superseded 2026-12-02: opt-in API-key auth exists since Stage 1/1.1 but is off by default; loopback use is still the intended deployment.)*

`PROGRESS.md` records the commands and measured outcomes; it is authoritative for current verification status.

## Phase 12 limitations (2026-11-29)

- The Phase 12 hypothesis (typed extraction + deterministic validation + constrained generation improves correctness) was NOT supported in the full run `phase12-full-20261129T131939Z-6e515d62`. Typed arms scored 0.000–0.031 conclusion correctness versus 0.219 (structured) and 0.125 (baseline), with ~3× token and ~4× latency cost. This is a narrow negative result for one 1.5B quantized CPU model on synthetic data, not a general claim about typed extraction.
- Three schema failures remain in the full run (all `sec-staging-transfer` repeat 2 typed arms): the typed extraction hit the frozen 512-token cap and was truncated. The cap was not raised; the failures are retained and reported.
- A JSON-extraction measurement defect was corrected in `src/evident/inference/structured.py` (literal control characters in strings now parsed with `strict=False`). Schema validation is unchanged; two regression tests cover it. See `experiments/revisions/phase12/analysis/control_char_correction_addendum.md`.
- Atomic exact-fact precision was effectively zero (0.000–0.032); field-level subject/predicate/object accuracy was 0.20–0.37. The lexical validator and evaluator remain rule-based, not semantic.
- The typed pipeline increased false refusal (typed_constrained 0.812) on answerable scenarios.
- `diskcache 5.6.3` / PYSEC-2026-2447 remains unresolved with no fixed release; the project is NOT SECURITY-CLEARED. See `experiments/revisions/phase12/analysis/dependency_security.md`.
- Official benchmarks, GPU/VRAM, real-corpus retrieval, autonomous SQL, real-model query-loop, hosted CI, and Docker/Compose runtime remain NOT VERIFIED. *(2026-12-02: hosted CI is now verified; the others remain NOT VERIFIED.)*
