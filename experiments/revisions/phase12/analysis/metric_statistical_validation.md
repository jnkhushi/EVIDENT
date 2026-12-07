# Phase 12 metric and statistical validation

Run: `phase12-full-20261129T131939Z-6e515d62`
Date: 2026-11-29
Method: independent recomputation from `results.json` (fresh script, not `harness.analysis`), plus manual review of the evaluator/validator/controls.

## 1. Metric definitions verified in code

- `conclusion_correct`: `evaluate_answer` requires required-alias presence (or canonical answer), no forbidden alias, correct ordering, and mode-consistent refusal. Verified against `harness/evaluator.py`.
- `unsupported_conclusion_rate`: 0.0 if correct else 1.0 (per unit), so the arm mean is the fraction of units not correct. This is a strict reading; it is not a separate semantic judgment.
- `atomic_fact_precision` = exact matches / extracted; `atomic_fact_recall` = exact matches / gold. Exact requires subject+object+fact_type+timestamp(+evidence overlap via `match_facts`). Computed on **all extracted** facts, so filtering cannot inflate extraction precision. Verified.
- `subject/predicate/object` metrics use independent one-to-one field matching. Verified.
- `evidence_precision/recall` use set overlap of cited vs gold evidence IDs. Verified.
- `task_completed`: schema_valid AND non-empty conclusion AND (claims or facts) AND mode-consistent non-refusal. Verified.
- Cost: summed attempt usage; `end_to_end_latency_seconds` from the resource sampler; `peak_rss_bytes` from `ResourceSampler`. Verified.

## 2. Denominator audit

Every arm has 32 scored units (2 repeats × 16 scenarios). No null denominators on the primary metrics. The 3 schema-failed units are scored (correct=false) and included. No silent exclusion.

## 3. Statistical treatment

- Inference unit is the scenario (16 clusters), with repeats averaged within scenario. This is appropriate for a repeated-measures design and avoids pseudo-replication.
- 2,000 paired bootstrap resamples, seed 6612. Independent reproduction matched all bounds exactly.
- Zero-variance contrasts are reported degenerate and not interpreted as equivalence.
- Limitation: 16 clusters is small; intervals are wide and the design is exploratory, not a preregistered confirmatory trial. The research_gap.md threats-to-validity item 10 already states this.

## 4. Independent recomputation (key values)

| Arm | correct | unsupported | completed | tokens | latency | atomicP | atomicR |
|---|---:|---:|---:|---:|---:|---:|---:|
| baseline | 0.125 | 0.875 | 0.250 | 387.06 | 9.338 | N/A | 0.000 |
| structured | 0.219 | 0.781 | 0.812 | 479.38 | 27.183 | N/A | 0.000 |
| coverage | 0.188 | 0.812 | 0.812 | 884.16 | 42.631 | N/A | 0.000 |
| typed_extraction | 0.031 | 0.969 | 0.781 | 1301.16 | 40.984 | 0.000 | 0.000 |
| typed_validation | 0.031 | 0.969 | 0.406 | 1167.63 | 41.010 | 0.032 | 0.016 |
| typed_constrained | 0.000 | 1.000 | 0.188 | 1199.59 | 40.568 | 0.000 | 0.000 |

Paired contrasts (independent): conclusion typed_validation−structured −0.1875 [−0.3750,−0.0312]; typed_constrained−typed_validation −0.0312 [−0.0938,0.0000]; unsupported +0.1875 [0.0312,0.3750]; completed −0.4062 [−0.7188,−0.0625]; tokens +688.25 [627.19,751.00].

## 5. Repeat consistency

Typed arms at floor in both repeats (0.000/0.000, 0.000/0.062, 0.000/0.000). Legacy arms vary (baseline 0.188/0.062; structured 0.188/0.250) but remain low. The typed-vs-legacy direction is consistent; the exact legacy ordering is not stable.

## 6. Cautions

- `unsupported_conclusion_rate` is the complement of correctness, so it is not independent evidence; it is reported as a reliability framing, not a second endpoint.
- "Structured strongest" is descriptive only; no predeclared structured-vs-baseline contrast exists.
- The evaluator is lexical; numeric/identifier normalization and context-insensitive forbidden matching remain limitations (carried from Phase 11). Controls show a ceiling, not full semantic validity.
- Single host, single model, single seed; latency/RSS are not generalizable.

## 7. Conclusion

All reported Phase 12 statistics are reproducible from the raw data and correctly computed. The negative result is statistically supported for the primary contrast (CI excludes 0) and descriptively consistent across repeats. The analysis is honest about small-n and exploratory status.