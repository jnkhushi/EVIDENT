# EVIDENT Phase 12 final report

Run: `phase12-full-20261129T131939Z-6e515d62`
Report date: 2026-11-29
Status: **completed controlled experiment; hypothesis not supported (negative result)**

## 1. Executive conclusion

Phase 12 tested whether typed atomic-fact extraction, evidence-only deterministic validation, and accepted-fact-only constrained conclusion generation improve factual correctness over structured citation enforcement in the local Qwen2.5-1.5B-Instruct Q4_K_M model.

The hypothesis is **not supported**. On the frozen 16-scenario, six-arm, two-repeat synthetic experiment (192 units, zero runner failures):

- Typed extraction produced essentially no exactly-correct atomic facts (atomic precision 0.000–0.032, recall 0.000–0.016).
- Deterministic validation did **not** reduce unsupported conclusions; the typed arms had the highest unsupported-conclusion rates (0.969–1.000) and the highest false-refusal rates.
- Constrained generation was the worst arm on the primary endpoint: 0.000 conclusion correctness, 1.000 unsupported-conclusion rate, 0.188 task completion.
- Typed arms cost roughly three times the tokens and four times the latency of the plain baseline.
- The structured and coverage arms remained the best performers on conclusion correctness (0.219 and 0.188) and completion (0.812 each), but still far below the deterministic and oracle controls (1.000).

The defensible contribution is a rigorous, reproducible **negative result** plus a reusable typed-fact harness and evaluator. It does not establish that typed extraction can never help a stronger model; it establishes that, for this 1.5B model, prompt, verifier, and synthetic dataset, the typed pipeline did not improve the target outcome and added substantial cost.

## 2. Deliverable map

| Required output | Preserved artifact |
|---|---|
| Final report | This document |
| Baseline versus enhanced comparison | `baseline_vs_enhanced.md` |
| Failure taxonomy | `failure_taxonomy.md` and `audit_phase12-full-20261129T131939Z-6e515d62.json` |
| Research conclusion and next phase | `research_conclusion.md` and Sections 8–10 |
| Dependency security | `dependency_security.md` and `pip_audit_phase12_rerun.json` |
| Full run audit | `audit_phase12-full-20261129T131939Z-6e515d62.md` and `.json` |
| Pilot gate evidence | `../results/runs/phase12-pilot-20261129T130048Z-6e515d62/` |
| Control-char correction record | `control_char_correction_addendum.md` |
| Raw generations | `../results/runs/phase12-full-20261129T131939Z-6e515d62/results.json` (266 attempts) |

## 3. Preservation and integrity

Phase 10, Phase 11, the original Phase 12 diagnostic pilot (`phase12-pilot-20261128T195015Z-6e515d62`), the first corrected pilot (`phase12-pilot-20261128T204514Z-6e515d62`), all prompt versions, and all capability attempts remain read-only and unmodified. New work used unique run IDs.

The full-run auditor independently verified, before analysis:

- Result files match manifest: True
- Live harness/scripts match manifest: True
- Dataset manifest matches: True
- Live production source matches manifest: True
- Model bytes/hash match (SHA-256 `6a1a2eb6…`): True

No Git initialization, commit, push, paid service, public exposure, Docker action, or destructive operation was performed.

## 4. Experiment design (frozen before execution)

- Question: can typed atomic-fact extraction, evidence-only deterministic validation, and accepted-fact-only constrained generation improve factual correctness over structured citation enforcement in Qwen2.5-1.5B-Instruct Q4_K_M?
- Dataset: 16 synthetic scenarios (8 cybersecurity, 8 non-security SQL transfer stratum), 48 evidence records, hidden typed gold, ≥2 gold facts per scenario. Synthetic; not an official Spider/BIRD/ExCyTIn reproduction.
- Arms: `baseline`, `structured`, `coverage` (Phase 11 semantics) and `typed_extraction`, `typed_validation`, `typed_constrained` (two-stage typed pipeline).
- Model: Qwen2.5-1.5B-Instruct Q4_K_M, 1,117,320,736 bytes, SHA-256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`, CPU-only llama.cpp, 2 threads, 4096-token context, temperature 0.2.
- Repeats: 2; 16 scenarios × 6 arms × 2 repeats = 192 units, shuffled with recorded seed, run sequentially with one resident model.
- Primary metrics: conclusion correctness and unsupported-conclusion rate. Predeclared contrasts: typed_validation vs structured; typed_validation vs typed_extraction; typed_constrained vs typed_validation.
- Inference: 2,000 scenario-clustered paired bootstrap resamples; metrics with no denominator are null; zero-variance intervals are reported as degenerate.

## 5. Execution integrity

- 192/192 planned units observed and scored.
- Zero runner exceptions.
- Three schema failures (see below), all retained in results.
- 266 raw generations preserved with per-attempt hashes, usage, and schema errors.
- Dataset, model, harness, script, production-source, and run-order hashes recorded in the manifest and re-verified by the auditor.
- No result was rescored after inspection.

### Schema failures (retained, not hidden)

Three units failed schema validation, all `sec-staging-transfer` repeat 2, all in typed arms (`typed_extraction`, `typed_validation`, `typed_constrained`). Root cause: the typed extraction hit the frozen 512-token `max_tokens_extraction` cap and was truncated mid-fact (completion_tokens=512, output ends inside a `provenance` array). The three typed arms share the same seeded extraction, so one truncated generation produced three arm failures. The token cap, schema, prompt, dataset, and thresholds were **not** changed to force a pass; the truncation is reported as a genuine model/budget limitation.

## 6. Final measured results

Per-arm means over 32 units each (2 repeats × 16 scenarios):

| Arm | Correct | Unsupported | Atomic P | Atomic R | Subject P | Predicate acc | Object P | Evidence P | Completed | Refusal acc | False refusal | Tokens | Latency s | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 0.125 | 0.875 | N/A | 0.000 | N/A | N/A | N/A | N/A | 0.250 | 0.812 | 0.000 | 387.1 | 9.338 | 1113.5 |
| structured | 0.219 | 0.781 | N/A | 0.000 | N/A | N/A | N/A | N/A | 0.812 | 0.812 | 0.000 | 479.4 | 27.183 | 1121.1 |
| coverage | 0.188 | 0.812 | N/A | 0.000 | N/A | N/A | N/A | N/A | 0.812 | 0.812 | 0.000 | 884.2 | 42.631 | 1141.8 |
| typed_extraction | 0.031 | 0.969 | 0.000 | 0.000 | 0.301 | 0.296 | 0.215 | 0.720 | 0.781 | 0.781 | 0.031 | 1301.2 | 40.984 | 1128.3 |
| typed_validation | 0.031 | 0.969 | 0.032 | 0.016 | 0.366 | 0.328 | 0.199 | 0.731 | 0.406 | 0.406 | 0.531 | 1167.6 | 41.010 | 1150.5 |
| typed_constrained | 0.000 | 1.000 | 0.000 | 0.000 | 0.333 | 0.333 | 0.226 | 0.747 | 0.188 | 0.188 | 0.812 | 1199.6 | 40.568 | 1149.6 |

Null extraction metrics for legacy arms mean not applicable, not perfect performance.

### Domain strata (conclusion correctness / unsupported / completed)

| Arm | Security correct | SQL correct | Security completed | SQL completed |
|---|---:|---:|---:|---:|
| baseline | 0.188 | 0.062 | 0.250 | 0.250 |
| structured | 0.125 | 0.312 | 0.750 | 0.875 |
| coverage | 0.125 | 0.250 | 0.750 | 0.875 |
| typed_extraction | 0.062 | 0.000 | 0.688 | 0.875 |
| typed_validation | 0.062 | 0.000 | 0.312 | 0.500 |
| typed_constrained | 0.000 | 0.000 | 0.250 | 0.125 |

### Paired primary contrasts (scenario-clustered, 16 scenario pairs / 32 repeat pairs)

| Metric | Contrast | Mean difference | 95% CI | Interpretation |
|---|---|---:|---|---|
| conclusion_correct | typed_validation − structured | -0.188 | [-0.375, -0.031] | typed_validation worse (CI excludes 0) |
| conclusion_correct | typed_constrained − typed_validation | -0.031 | [-0.094, 0.000] | no improvement (CI touches 0) |
| unsupported_conclusion_rate | typed_validation − structured | +0.188 | [0.031, 0.375] | typed_validation worse (CI excludes 0) |
| task_completed | typed_validation − structured | -0.406 | [-0.719, -0.062] | typed_validation much worse (CI excludes 0) |
| total_tokens | typed_validation − structured | +688.25 | [627.19, 751.00] | typed costs far more |
| end_to_end_latency_seconds | typed_validation − structured | +13.83 | [7.59, 20.08] | typed is slower |

Zero-width intervals elsewhere are degenerate and are not evidence of certainty or equivalence.

### Controls

- deterministic_control: 16 units, conclusion correct 1.000, atomic recall 0.000 (no facts), accepted 0.
- oracle_control: 16 units, conclusion correct 1.000, atomic recall 1.000, accepted 31, rejected 1 (the known `p12-sec-duplicate-task` `object_not_grounded` annotation limit), uncertain 0.

The evaluator ceiling and deterministic workflow are intact; the model arms, not the evaluator, are the observed bottleneck.

## 7. Answers to the research questions

1. **Did typed fact extraction improve factual accuracy?** No. Atomic precision was 0.000–0.032 and conclusion correctness fell to 0.031 (typed_extraction/validation) and 0.000 (typed_constrained), below structured (0.219) and baseline (0.125).
2. **Did deterministic validation reduce unsupported conclusions?** No. Unsupported-conclusion rate was 0.969–1.000 in typed arms versus 0.781 (structured) and 0.875 (baseline); the typed_validation vs structured difference (+0.188, CI [0.031, 0.375]) is worse, not better.
3. **Did constrained generation improve conclusion correctness?** No. typed_constrained was the worst arm (0.000 correct, 1.000 unsupported, 0.188 completed, 0.812 false refusal).
4. **Computational overhead?** Yes. Typed arms used ~1168–1301 tokens and ~40–41 s latency versus 387 tokens / 9.3 s for baseline and 479 tokens / 27.2 s for structured. typed_validation added +688 tokens (CI [627, 751]) and +13.8 s (CI [7.6, 20.1]) over structured.
5. **Did the approach outperform the original baseline?** No. Baseline (0.125 correct) and structured (0.219) both exceeded every typed arm.
6. **Which failure modes remain unresolved?** Multi-fact extraction, actor/target separation, distractor rejection, exact timestamp/value copying, conclusion synthesis from accepted facts, and generation length (one 512-token truncation). See `failure_taxonomy.md`.
7. **Is the contribution defensible?** Yes, as a rigorous negative result and a reusable harness/evaluator. It is not a positive effectiveness claim. The result is narrow: this model, prompt, verifier, and synthetic set.

## 8. Revised research conclusion

Within this executed design, typed extraction, deterministic validation, and constrained generation did **not** improve the actual target outcome (conclusion correctness) and added measurable token/latency cost. The result is not merely inconclusive; the enhanced mechanisms were dominated by structured and baseline arms on the primary endpoint. It is not proof that typed extraction can never help a stronger model or a better semantic verifier.

## 9. Recommended next development phase

Do not add another reliability feature. Establish a joint completion-and-correctness floor first:

1. **Extraction that fits the budget**: bound extraction length and split multi-fact scenarios so a single 512-token generation cannot truncate; measure extraction separately from conclusion.
2. **Exact-fact reliability**: deterministic extractors for numeric/identifier facts; require each fact to cite the observed span; evaluate subject/predicate/object independently (already instrumented).
3. **Conclusion grounding**: generate conclusions only from accepted facts and verify traceability; keep claim coverage and conclusion correctness as separate endpoints.
4. **Evaluator v2**: normalize numeric/identifier formatting, context-aware forbidden matching, versioned and independently adjudicated scenario set; rerun all arms, never rescore only favorable cases.
5. **Stronger validation**: more scenarios, prompt/schema factorial ablations, multiple seeds, and a task-matched capability gate before any larger model.

Exit gate: do not judge the reliability mechanism again until a structured baseline produces units that are both completed and answer-correct, with extraction and conclusion metrics reported separately.

## 10. NOT VERIFIED boundaries

- Qwen2.5-3B/7B or any larger model; GPU/VRAM; split-file GGUF.
- Official ExCyTIn-Bench, SecRespond, Spider, BIRD, or DiagChain model reruns.
- Real-corpus retrieval; autonomous model-proposed SQL; real-model query-loop.
- Independent human annotation and inter-annotator agreement.
- External validity beyond the synthetic controlled set.
- A clean dependency audit: `diskcache 5.6.3` remains affected by PYSEC-2026-2447 with no fixed release; the project is **NOT SECURITY-CLEARED**.
- Any check not marked passed in the run audit.

## 11. Final disposition

Phase 12 preserved all prior evidence, corrected a JSON-extraction measurement defect with regression tests, passed the pilot gate, executed the complete 192-unit repeated six-arm run, inspected every raw generation, and reported the negative result honestly. The central finding: **typed atomic-fact extraction and deterministic/constrained generation, as implemented for this 1.5B model, did not improve conclusion correctness and increased cost; structured citation enforcement remained the best-performing tested configuration.** The project should fix extraction length and exact-fact reliability before revisiting the reliability mechanism.