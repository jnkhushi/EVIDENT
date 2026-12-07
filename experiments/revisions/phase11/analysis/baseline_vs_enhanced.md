# Phase 11 baseline versus enhanced comparison

Source run: `20261128T174733Z-affdd55f`  
Dataset: `evident-phase11-controlled-v1` — synthetic controlled fixtures, not an official benchmark  
Design: four arms, ten scenarios, two repeats, 80 units, one 1.5B model, CPU-only inference

## Arm aggregates

| Arm | Units | Failures | Coverage | Attribution P | Attribution R | Unsupported claims | Incorrect citations | Completion | Answer correct | False refusal | Missed refusal | Prompt tokens | Completion tokens | Total tokens | Latency s | Repairs | Mean peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 20 | 0 | 0.000 | N/A | 0.000 | N/A | N/A | 0.000 | 0.300 | 0.000 | 0.200 | 329.000 | 55.200 | 384.200 | 9.853 | 0.000 | 1088.235 |
| structured | 20 | 0 | 0.750 | 0.200 | 0.125 | 0.000 | 0.117 | 0.800 | 0.000 | 0.000 | 0.200 | 344.000 | 128.400 | 472.400 | 27.878 | 0.000 | 1101.339 |
| coverage | 20 | 0 | 0.800 | 0.113 | 0.075 | 0.000 | 0.104 | 0.800 | 0.000 | 0.000 | 0.200 | 541.000 | 194.450 | 735.450 | 39.780 | 0.350 | 1101.110 |
| coverage_verification | 20 | 0 | 0.850 | 0.078 | 0.125 | 0.080 | 0.075 | 0.800 | 0.000 | 0.000 | 0.200 | 941.200 | 307.500 | 1248.700 | 65.025 | 1.000 | 1104.217 |

Coverage means citation-or-valid-reasoned-dismissal accounting. Attribution requires a typed statement match and an observed citation that overlaps the hidden gold support set. Answer correctness is rule-based, not a human judgment.

## Completion is not correct completion

| Outcome | Units |
|---|---:|
| Not completed, answer incorrect | 26 |
| Not completed, answer correct | 6 |
| Completed, answer incorrect | 48 |
| Completed, answer correct | 0 |

All six answer-correct units came from the plain-text baseline. All 20 baseline outputs had zero parsed claims, so none met the task-completion definition. Conversely, every structured arm completed all eight answerable scenarios in both repeats but completed none of the two insufficiency scenarios because the model did not use an accepted refusal marker.

Answer-correct units by scenario, out of two repeats:

| Scenario | baseline | structured | coverage | coverage_verification |
|---|---:|---:|---:|---:|
| sec-credential-task | 0 | 0 | 0 | 0 |
| sec-lateral-admin | 0 | 0 | 0 | 0 |
| sec-staging-transfer | 0 | 0 | 0 | 0 |
| sql-scan-stats | 0 | 0 | 0 | 0 |
| sql-policy-fallback | 0 | 0 | 0 | 0 |
| sql-join-duplicates | 2 | 0 | 0 | 0 |
| sec-conflicting-auth | 2 | 0 | 0 | 0 |
| sec-insufficient-user | 0 | 0 | 0 | 0 |
| sql-null-exclusion | 2 | 0 | 0 | 0 |
| sql-insufficient-index | 0 | 0 | 0 | 0 |

This pattern matters: the structured contract made task completion measurable, but it did not make conclusions correct. The baseline-to-structured contrast also combines prompt and output-contract changes, so this run cannot isolate which component caused the correctness reduction.

## Predeclared paired contrasts

Each contrast has 20 scenario/repeat pairs. Confidence intervals use 1,000 paired bootstrap resamples with seed 5511.

| Metric | Left | Right | Mean difference | 95% CI low | 95% CI high |
|---|---|---|---:|---:|---:|
| answer_correct | coverage | structured | 0.000 | 0.000 | 0.000 |
| answer_correct | coverage_verification | coverage | 0.000 | 0.000 | 0.000 |
| task_completed | coverage | structured | 0.000 | 0.000 | 0.000 |
| task_completed | coverage_verification | coverage | 0.000 | 0.000 | 0.000 |
| coverage_rate | coverage | structured | 0.050 | -0.125 | 0.250 |
| coverage_rate | coverage_verification | coverage | 0.050 | -0.100 | 0.200 |
| attribution_precision | coverage | structured | -0.087 | -0.200 | 0.000 |
| attribution_precision | coverage_verification | coverage | -0.035 | -0.193 | 0.107 |
| attribution_recall | coverage | structured | -0.050 | -0.125 | 0.000 |
| attribution_recall | coverage_verification | coverage | 0.050 | -0.050 | 0.175 |
| unsupported_claim_rate | coverage | structured | 0.000 | 0.000 | 0.000 |
| unsupported_claim_rate | coverage_verification | coverage | 0.080 | 0.000 | 0.198 |
| incorrect_citation_rate | coverage | structured | -0.013 | -0.200 | 0.150 |
| incorrect_citation_rate | coverage_verification | coverage | -0.029 | -0.146 | 0.075 |
| false_refusal | coverage | structured | 0.000 | 0.000 | 0.000 |
| false_refusal | coverage_verification | coverage | 0.000 | 0.000 | 0.000 |
| missed_refusal | coverage | structured | 0.000 | 0.000 | 0.000 |
| missed_refusal | coverage_verification | coverage | 0.000 | 0.000 | 0.000 |
| prompt_tokens | coverage | structured | 197.000 | 76.400 | 308.050 |
| prompt_tokens | coverage_verification | coverage | 400.200 | 293.250 | 517.500 |
| completion_tokens | coverage | structured | 66.050 | 33.450 | 99.950 |
| completion_tokens | coverage_verification | coverage | 113.050 | 64.600 | 167.450 |
| total_tokens | coverage | structured | 263.050 | 123.350 | 396.450 |
| total_tokens | coverage_verification | coverage | 513.250 | 373.900 | 660.650 |
| end_to_end_latency_seconds | coverage | structured | 11.903 | 4.576 | 19.605 |
| end_to_end_latency_seconds | coverage_verification | coverage | 25.244 | 17.755 | 33.502 |
| repair_attempts | coverage | structured | 0.350 | 0.150 | 0.550 |
| repair_attempts | coverage_verification | coverage | 0.650 | 0.450 | 0.850 |

The zero-width primary intervals are a floor-effect artifact: every observed paired difference for those metrics was zero. They are **not** proof of equivalence or proof that a real effect is impossible. The coverage intervals include zero. The unsupported-claim increase under verification is a harm signal, but it is based on sparse events and should not be treated as a stable population estimate.

## Controls

| Control | Answer correct | Completion | Coverage | Attribution P/R | False refusal |
|---|---:|---:|---:|---:|---:|
| Deterministic extractive | 1.000 | 1.000 | 1.000 | 1.000 / 1.000 | 0.000 |
| Oracle ceiling | 1.000 | 1.000 | 1.000 | 1.000 / 1.000 | 0.000 |
| Refusal only | 0.000 | 0.200 | 0.000 | 0.000 / 0.000 | 0.800 |

The deterministic control is a transparent scenario-specific extractive baseline, not an autonomous agent. The oracle uses hidden gold and is only an evaluator ceiling. The refusal control confirms that always refusing would not inflate reliability on this answerable-heavy set.

## SQL, repair, and raw-generation evidence

- SQL retrieval succeeded in 80/80 units; every query returned three rows.
- Retrieval recall was 1.000 in every arm; retrieval precision was 0.667 because each set contained one distractor.
- Mean SQL latency was 110.879 ms.
- The run preserved 107 raw generations representing 69 unique output strings.
- Coverage ran 7 repairs; 4 were exact no-change outputs and all 7 increased token use.
- Coverage plus verification ran 20 repairs; 8 were exact no-change outputs and all 20 increased token use.
- Raw review found citation edits, malformed evidence IDs, repetitive claims, and persistent factual errors rather than reliable correction.

## Interpretation

1. The 1.5B model can follow the minimal structured contract and cite observed evidence.
2. Coverage slightly increases evidence accounting, but the confidence intervals include zero and attribution quality does not improve.
3. Coverage plus verification raises measured coverage to 0.850 while adding unsupported claims, repair cost, and latency.
4. No enhanced arm improved answer correctness: all three structured arms scored 0.000.
5. The experiment supports a narrow negative result for this model, prompt, verifier, and synthetic dataset. It does not establish that evidence coverage can never help a more capable model or a better semantic verifier.
6. The next development priority is correct evidence-to-fact extraction and conclusion generation, not another coverage feature.
