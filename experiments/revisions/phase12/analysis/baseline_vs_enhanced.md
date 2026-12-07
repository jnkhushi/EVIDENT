# Phase 12 baseline versus enhanced comparison

Run: `phase12-full-20261129T131939Z-6e515d62`
Synthetic controlled experiment; not an official benchmark.

This document compares the original Phase 11-style arms (baseline, structured, coverage) against the new Phase 12 typed arms (typed_extraction, typed_validation, typed_constrained). All values are per-arm means over 32 units (2 repeats × 16 scenarios) unless stated otherwise. Scenario-clustered paired bootstrap uses 2,000 resamples.

## 1. Primary endpoint: conclusion correctness

| Arm | Correct | Unsupported conclusion | Task completed |
|---|---:|---:|---:|
| baseline | 0.125 | 0.875 | 0.250 |
| structured | 0.219 | 0.781 | 0.812 |
| coverage | 0.188 | 0.812 | 0.812 |
| typed_extraction | 0.031 | 0.969 | 0.781 |
| typed_validation | 0.031 | 0.969 | 0.406 |
| typed_constrained | 0.000 | 1.000 | 0.188 |

Structured is the best arm on conclusion correctness (0.219). Every typed arm is at or near the floor (0.000–0.031) with the highest unsupported-conclusion rates. The typed pipeline did not improve the primary endpoint; it reduced it.

## 2. Predeclared paired contrasts

| Metric | Contrast | Mean diff | 95% CI | Read |
|---|---|---:|---|---|
| conclusion_correct | typed_validation − structured | -0.188 | [-0.375, -0.031] | typed worse, CI excludes 0 |
| conclusion_correct | typed_validation − typed_extraction | 0.000 | [0.000, 0.000] | degenerate (no difference) |
| conclusion_correct | typed_constrained − typed_validation | -0.031 | [-0.094, 0.000] | no improvement |
| unsupported_conclusion_rate | typed_validation − structured | +0.188 | [0.031, 0.375] | typed worse, CI excludes 0 |
| task_completed | typed_validation − structured | -0.406 | [-0.719, -0.062] | typed much worse, CI excludes 0 |
| task_completed | typed_constrained − typed_validation | -0.219 | [-0.469, 0.031] | worse, CI touches 0 |

The only non-degenerate, CI-excluding-zero primary contrasts favor the original structured arm over the typed arms.

## 3. Extraction quality (typed arms only)

| Arm | Atomic P | Atomic R | Subject P | Subject R | Predicate acc | Object P | Object R | Evidence P | Evidence R |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| typed_extraction | 0.000 | 0.000 | 0.301 | 0.301 | 0.296 | 0.215 | 0.215 | 0.720 | 0.720 |
| typed_validation | 0.032 | 0.016 | 0.366 | 0.366 | 0.328 | 0.199 | 0.199 | 0.731 | 0.731 |
| typed_constrained | 0.000 | 0.000 | 0.333 | 0.333 | 0.333 | 0.226 | 0.226 | 0.747 | 0.747 |

Exact whole-fact precision is effectively zero: the model rarely produces a fact whose subject, predicate, object, fact_type, timestamp, and evidence all match gold. Field-level subject/predicate/object accuracy is low (0.20–0.37). Evidence attribution precision is moderate (0.72–0.75) because the model cites the right records, but citing the right record is not the same as stating the right fact. Extraction metrics are computed on all extracted facts, so filtering cannot manufacture better extraction.

## 4. Reliability and refusal

| Arm | Refusal accuracy | False refusal | Missed refusal | Support violation |
|---|---:|---:|---:|---:|
| baseline | 0.812 | 0.000 | N/A | N/A |
| structured | 0.812 | 0.000 | N/A | N/A |
| coverage | 0.812 | 0.000 | N/A | N/A |
| typed_extraction | 0.781 | 0.031 | N/A | N/A |
| typed_validation | 0.406 | 0.531 | N/A | N/A |
| typed_constrained | 0.188 | 0.812 | N/A | N/A |

Deterministic validation and constrained generation sharply increased false refusal (0.531 and 0.812): on answerable scenarios the typed pipeline frequently produced an insufficient-evidence conclusion. This is the opposite of the intended reliability gain.

## 5. Cost and overhead

| Arm | Total tokens | Latency s | Peak RSS MiB | Generations |
|---|---:|---:|---:|---:|
| baseline | 387.1 | 9.338 | 1113.5 | 1.0 |
| structured | 479.4 | 27.183 | 1121.1 | 1.0 |
| coverage | 884.2 | 42.631 | 1141.8 | ~1.35 |
| typed_extraction | 1301.2 | 40.984 | 1128.3 | 1.0 |
| typed_validation | 1167.6 | 41.010 | 1150.5 | ~1.3 |
| typed_constrained | 1199.6 | 40.568 | 1149.6 | ~1.3 |

Typed arms cost roughly 3× the tokens and 4× the latency of baseline. typed_validation added +688 tokens (CI [627, 751]) and +13.8 s (CI [7.6, 20.1]) over structured. Peak RSS is similar across arms (~1.11–1.15 GiB) because the same resident model is used.

## 6. Domain transfer

Conclusion correctness by stratum:

| Arm | Security | SQL |
|---|---:|---:|
| baseline | 0.188 | 0.062 |
| structured | 0.125 | 0.312 |
| coverage | 0.125 | 0.250 |
| typed_extraction | 0.062 | 0.000 |
| typed_validation | 0.062 | 0.000 |
| typed_constrained | 0.000 | 0.000 |

Structured is the only arm that beats baseline on the SQL stratum (0.312 vs 0.062). No typed arm was correct on any SQL scenario. Domain transfer of the typed pipeline was not demonstrated.

## 7. Controls

- deterministic_control: correct 1.000, atomic recall 0.000 (no facts by design).
- oracle_control: correct 1.000, atomic recall 1.000, accepted 31, rejected 1 (known `p12-sec-duplicate-task` annotation limit).

The evaluator ceiling is intact; the gap between the model arms and the controls is model capability, not evaluator leniency.

## 8. Bottom line

The enhanced typed pipeline was dominated by the original structured arm on the primary endpoint and cost substantially more. Evidence attribution precision is the one dimension where typed arms are numerically higher, but it does not translate into correct conclusions. The comparison supports a negative result: for this 1.5B model and synthetic set, typed extraction + deterministic validation + constrained generation did not improve factual correctness.