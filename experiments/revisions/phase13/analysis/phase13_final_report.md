# Phase 13 final report and GO/NO-GO

Revision: `phase13`
Run: `phase13-pilot-20261129T170953Z`
Date: 2026-11-29
Decision: **NO-GO** (pilot fails the pre-registered Gate 2 joint performance floor).

## 1. Experiment integrity

- 64/64 planned units (16 scenarios × 4 policies × 1 repeat). 0 missing, 0 duplicate (scenario, policy) keys.
- 0 runner failures. 12 schema-invalid units (the structured JSON generation failed schema validation and, for `adaptive_fallback`, was rescued by the deterministic template).
- Model SHA-256 `6a1a2eb6…` matches the Phase 12 model; dataset manifest hash recorded; production + Phase 13 source hashes recorded in the manifest.
- Raw generations, per-unit usage, triggers, and verification outcomes preserved in `results.json`; `results.json` SHA-256 matches the manifest.
- Phase 10/11/12 artifacts untouched; all Phase 13 code isolated under `experiments/revisions/phase13`.
- Note: Ruff formatting was applied to Phase 13 source files after the run (whitespace only, no logic change); the manifest source hashes therefore reflect the pre-format code. Tests (11) pass post-format.

## 2. Evaluator v2 validation (Gate 1, PASS)

- `evaluator/evaluator_v2.py` adds numeric/identifier normalization, context-aware (clause-negation) forbidden detection, and specific-refusal requirements.
- Independent 82-case by-construction battery (gold, numeric-reformat, forbidden-injection, negated-forbidden, wrong-actor, refusal, bare-refusal): **82/82 agreement (100%)**. Oracle 16/16 correct; deterministic distractor negatives rejected.
- Documented limits: rule-based/lexical, bounded alias coverage, heuristic negation, no independent human adjudication of the 16 scenarios; the oracle is a ceiling, not proof of full validity. See `analysis/evaluator_v2_validation.md`.

## 3. Frozen joint performance floor (Gate 2)

Pre-registered before the run (`analysis/joint_performance_floor.md`), unchanged:

| Metric | Threshold |
|---|---|
| Conclusion correctness | ≥ 0.20 |
| Task completion | ≥ 0.60 |
| False refusal | ≤ 0.25 |
| Unsupported conclusion rate | ≤ 0.70 |

All four must hold simultaneously.

## 4. Four-arm results (per-arm means, n=16)

| Policy | Correct | Completed | Unsupported | False refusal | Refusal acc | Schema bad | Fallback | Verify activated | Tokens | Latency s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| structured | 0.188 | 0.188 | 0.812 | 0.125 | 0.812 | 3 | 0 | 0 | 601.8 | 35.7 |
| always_on | 0.188 | 0.188 | 0.812 | 0.188 | 0.688 | 3 | 0 | 13 | 600.3 | 28.7 |
| adaptive | 0.188 | 0.188 | 0.812 | 0.188 | 0.688 | 3 | 0 | 3 | 600.3 | 26.0 |
| adaptive_fallback | 0.375 | 0.375 | 0.625 | 0.000 | 0.875 | 3 | 3 | 3 | 600.3 | 26.1 |

Key observations:
- `adaptive` activated verification on only 3/16 units (selective activation works; it is not an unconditional extra call — token/latency ≈ structured).
- `always_on` activated on 13/16 but produced the same 0.188 correctness as structured (verification did not change outcomes; it only added refusals).
- `adaptive_fallback` is the only arm that improved correctness (0.375), unsupported (0.625), and false refusal (0.000). The deterministic fallback rescued 3 schema-invalid units (sql-join-duplicates, sql-null-exclusion, p12-sql-revision) into correct answers.

## 5. Gate 2 floor evaluation

| Policy | Correct ≥0.20 | Completed ≥0.60 | FalseRef ≤0.25 | Unsup ≤0.70 | Joint |
|---|---|---|---|---|---|
| structured | 0.188 ✗ | 0.188 ✗ | 0.125 ✓ | 0.812 ✗ | **FAIL** |
| always_on | 0.188 ✗ | 0.188 ✗ | 0.188 ✓ | 0.812 ✗ | **FAIL** |
| adaptive | 0.188 ✗ | 0.188 ✗ | 0.188 ✓ | 0.812 ✗ | **FAIL** |
| adaptive_fallback | 0.375 ✓ | 0.375 ✗ | 0.000 ✓ | 0.625 ✓ | **FAIL (completion)** |

**No arm clears the joint floor.** `adaptive_fallback` fails only on task completion (0.375 < 0.60).

## 6. Independent statistical audit

Scenario-clustered paired bootstrap (2,000 resamples, seed 6612), independently recomputed from raw records (matches the harness):

- conclusion_correct adaptive_fallback − structured: +0.1875, 95% CI [0.0000, 0.3750] (CI touches 0; not conclusive).
- conclusion_correct adaptive − structured: 0.0000 (degenerate); always_on − structured: 0.0000 (degenerate).
- task_completed adaptive_fallback − structured: +0.1875, CI [0.0000, 0.3750].

The fallback's correctness gain is positive but its CI includes 0; it is not statistically conclusive at n=16. Completion remains far below the floor in every arm.

## 7. Failure analysis

- **Model capability remains primary**: 10/16 `adaptive_fallback` units are wrong even with the fallback, because the model's structured output is wrong on answerable scenarios and the deterministic template only fires on schema-invalid units (3/16). The fallback cannot manufacture correct content the model did not produce.
- **Schema fragility**: 12/64 schema-invalid (structured JSON with full-records prompt at 700 tokens). The fallback converts 3 of these into correct answers, but 9 remain wrong (template only exists for some scenarios / insufficient cases).
- **Verification is not the bottleneck**: always_on verification (13/16) changed nothing; selective activation (3/16) is cheap but also changed nothing. The verifier correctly rejects distractors but the model rarely cites them.
- **Completion is the binding constraint**: the pre-registered 0.60 completion floor is not met by any arm; the best is 0.375. Optimizing correctness alone (as the task warned) would have hidden this.

## 8. Resource measurements

- Tokens ~600 per unit across arms (one model call each); adaptive is not more expensive than structured (selective verification is deterministic).
- Latency 26–36 s per unit (CPU-only 1.5B); always_on slightly cheaper here due to run-order variance, not a real saving.
- Peak RSS not separately sampled in this pilot; Phase 12 measured ~1.1 GiB for the same model. No memory blow-up observed.

## 9. Research contribution and limitations

- **Contribution**: a validated evaluator v2 (normalization + context-aware forbidden + specific refusal) and a minimal adaptive-verification harness showing that (a) selective activation is feasible and cheap, (b) a grounded prose fallback improves correctness/unsupported/false-refusal but (c) cannot lift task completion to the pre-registered floor for a 1.5B model on this synthetic set.
- **Limitations**: synthetic 16-scenario set, single 1.5B CPU model, 1 repeat, rule-based evaluator, no human adjudication, schema fragility at 700 tokens. Results do not generalize.

## 10. Final decision: NO-GO

The pilot **fails** the pre-registered joint floor (task completion 0.375 < 0.60 in every arm; `adaptive_fallback` is the only arm passing 3 of 4 thresholds). Per the decision rule, this is a documented negative result. **Do not launch a larger experiment.** Do not retune thresholds or rerun failed units.

Recommended (not authorized) next step: fix the joint completion floor first — bound extraction/structured length, add deterministic extractors for exact facts, and require a structured baseline to produce completed-and-correct units before revisiting adaptive verification. EVIDENT is **not** ready for academic evaluation as a positive reliability contribution; it is a reproducible negative-result framework with a validated evaluator.