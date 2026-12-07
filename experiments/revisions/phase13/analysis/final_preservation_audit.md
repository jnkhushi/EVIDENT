# EVIDENT final preservation and academic-readiness audit

Date: 2026-11-29
Scope: read-only audit of Phases 10–13 preservation, documentation accuracy, secrets/artifacts, and readiness. No results, thresholds, or history were modified.

## 1. Preservation of Phases 10–13

| Item | Evidence | Class |
|---|---|---|
| Phase 10 baseline | `experiments/artifacts/final_inventory.json` SHA-256 `3a2dbc7b…` matches | PASS (no `phase10/` dir; Phase 10 = the artifacts baseline) |
| Phase 11 | `phase11/analysis/phase11_final_report.md` + `phase11/artifacts/final_inventory.json` SHA-256 `d5fa743f…` matches | PASS |
| Phase 12 | `phase12/analysis/phase12_final_report.md`, full-run audit, `phase12-full-20261129T131939Z` results.json SHA-256 matches manifest, configs/manifests present | PASS |
| Phase 13 | `phase13/analysis/phase13_final_report.md`, `evaluator_v2_validation.md`, `joint_performance_floor.md`, results.json SHA-256 matches manifest, `revision.json` | PASS |
| Model artifact | `models/qwen2.5-1.5b-instruct-q4_k_m.gguf` SHA-256 `6a1a2eb6…` matches | PASS |

## 2. Phase 12 historical integrity

- Full-run `results.json` SHA-256 equals the manifest value (re-verified). Phase 11/Phase 10 anchor hashes match. No Phase 12 raw result, manifest, or config was modified during Phase 13. **PASS.**

## 3. Phase 13 report and supporting docs

- `phase13_final_report.md` (NO-GO, four-arm table, independent stats, failure analysis), `evaluator_v2_validation.md` (82/82 battery), `joint_performance_floor.md` (frozen thresholds) all present. **PASS.**

## 4. README and documentation accuracy

- `README.md` accurately states the project is **not production-ready nor security-cleared** and lists implemented components. **PASS** on security/status honesty.
- **FAIL (minor):** `README.md` does not mention the Phase 11/12/13 experiments, the negative results, the evaluator v2, or the `structured.py` control-character fix. `docs/development/PROGRESS.md` and `KNOWN_ISSUES.md` DO record Phase 11–13. The README is stale relative to the research record.
- `docs/research/research_gap.md` and `literature_review.md` frame the gap and negative-result validity honestly. **PASS.**

## 5. Claims vs verified functionality

- README claims (pipeline, llama.cpp inference, API, dashboard, tests, reporting implemented) are backed by the full suite: **99 passed, 1 known Starlette/httpx deprecation warning**; Phase 13 adds **11 passed**. **PASS.**
- No overclaim of production/security readiness found in README or reports. **PASS.**

## 6. Secrets, temp files, generated artifacts, misleading content

- **No `.env` or `.env.local`** files exist. Secret-pattern matches are benign: empty placeholders in `.dc/pkg/.env.example` (vendored template), env-var *references* in vendored `.cache/upstream/DiagChain` code, and test fixtures (`secret_table`, `ev-secret-support`). **PASS (no real secrets).**
- Generated/vendored artifacts present (reported, **not deleted**): `.cache/` 60.6 MB (vendored DiagChain upstream), `.dc/` 73.6 MB (vendored package incl. `.env.example` template), `.venv/` 506.6 MB, `dist/` 0.1 MB, plus `.pytest_cache/.ruff_cache/.hypothesis` caches. **PASS with note** (large vendored/build dirs; no VCS to ignore them).
- Potential mild confusion: `.dc/pkg/.env.example` lists many provider API keys; this is a vendored template, not EVIDENT config. **NOTE.**

## 7. Git working tree / branch

- No `.git` directory and `git` is not installed on PATH. **NOT VERIFIED** (not a git repository; no commit/push/history action taken or possible).

## 8. Readiness checklists

### Academic-readiness
- [x] Reproducible harness + manifests + raw generations (Phases 11–13).
- [x] Pre-registered protocol and frozen thresholds (Phase 13).
- [x] Independent evaluator validation (82-case battery).
- [x] Honest negative results with CIs and failure taxonomy.
- [x] Preservation of all prior phases (hashes verified).
- [ ] README references the experiments/findings (currently stale).
- [ ] Independent human adjudication of scenarios (not done).
- [ ] External validity / official benchmark (not feasible on host).
- [ ] Version control history (no git).

### Portfolio-readiness
- [x] Clean typed Python, Ruff clean, 110 tests passing (99 + 11).
- [x] Reproducible experiments with recorded seeds/hashes.
- [x] Clear negative-result narrative (mature research posture).
- [x] Security honesty (NOT CLEARED retained).
- [ ] README/landing doc summarizing findings.
- [ ] Screenshots/demo of dashboard (not captured).
- [ ] Git history / remote (none).

## 9. Minimum remaining work to present to a professor

1. **Update `README.md`** to link the Phase 11–13 reports, state the negative result and the evaluator-v2 contribution, and restate NOT SECURITY-CLEARED (small doc edit).
2. **Optionally initialize git** and make one baseline commit (no history rewrite) so the work is version-controlled; add a `.gitignore` for `.venv/`, `.cache/`, `.dc/`, caches, `dist/`.
3. **Prepare a 1-page summary**: research question, frozen protocol, four-arm table, NO-GO decision, and the "fix completion floor first" recommendation.
4. Do **not** run more experiments or change thresholds for the presentation.

## 10. Final classification summary

| Area | Class |
|---|---|
| Phase 10–13 preservation & hashes | PASS |
| Phase 12 untouched | PASS |
| Phase 13 report + supporting docs | PASS |
| README security/status honesty | PASS |
| README currency re: experiments | FAIL (minor, doc-only) |
| Claims vs tests | PASS |
| Secrets | PASS (none real) |
| Generated/vendored artifacts | PASS (reported, not deleted) |
| Git | NOT VERIFIED (no repo/git) |
| Overall academic readiness | PARTIAL (fix README + optional git) |

EVIDENT is a reproducible, honest **negative-result** research framework with a validated evaluator. It is **not** a positive reliability contribution and **not** security-cleared. It is presentable to a professor as a rigorous negative-result study after the README update (and optionally git init).