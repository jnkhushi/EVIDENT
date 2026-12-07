# Phase 11 failure taxonomy `20261128T174733Z-affdd55f`

- Source: `results.json`
- Status: **complete**
- Dataset: `evident-phase11-controlled-v1` (synthetic)
- Units: 80/80 observed; 80 scored

## Arm aggregates

| Arm | Coverage | Attribution P | Attribution R | Unsupported | Incorrect citations | Completion | Answer correct | False refusal | Total tokens | Latency s | Repairs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 0.000 | N/A | 0.000 | N/A | N/A | 0.000 | 0.300 | 0.000 | 384.200 | 9.853 | 0.000 |
| structured | 0.750 | 0.200 | 0.125 | 0.000 | 0.117 | 0.800 | 0.000 | 0.000 | 472.400 | 27.878 | 0.000 |
| coverage | 0.800 | 0.113 | 0.075 | 0.000 | 0.104 | 0.800 | 0.000 | 0.000 | 735.450 | 39.780 | 0.350 |
| coverage_verification | 0.850 | 0.078 | 0.125 | 0.080 | 0.075 | 0.800 | 0.000 | 0.000 | 1248.700 | 65.025 | 1.000 |

## Completion versus answer correctness

- `completed=False_answer=False`: 26
- `completed=False_answer=True`: 6
- `completed=True_answer=False`: 48

## Failure taxonomy

| Code | Observed layer | Units | Arm counts |
|---|---|---:|---|
| `empty_claims` | model_output | 20 | baseline=20 |
| `forbidden_answer_fact` | task_content_or_evaluator | 19 | structured=6, baseline=6, coverage=4, coverage_verification=3 |
| `incorrect_answer_fact` | task_content_or_evaluator | 72 | coverage_verification=19, structured=19, baseline=14, coverage=20 |
| `missed_refusal` | model_output | 16 | coverage=4, structured=4, coverage_verification=4, baseline=4 |
| `missing_required_claim` | task_content_or_evaluator | 79 | structured=20, coverage_verification=19, baseline=20, coverage=20 |
| `repair_no_change` | workflow_repair | 12 | coverage_verification=8, coverage=4 |
| `repair_token_amplification` | workflow_repair | 27 | coverage_verification=20, coverage=7 |
| `unknown_evidence` | model_grounding | 2 | coverage_verification=2 |
| `unsupported_claim` | model_grounding | 11 | coverage_verification=4, coverage=4, structured=3 |

## SQL and repair workflow

- SQL steps: 80; failed: 0.
- Mean SQL latency: 110.87910249934794 ms.
- Raw generations: 107; unique outputs: 69.

| Arm | Repaired units | No-change repairs | Token-amplified repairs | Mean total tokens |
|---|---:|---:|---:|---:|
| baseline | 0 | 0 | 0 | 384.2 |
| structured | 0 | 0 | 0 | 472.4 |
| coverage | 7 | 4 | 7 | 735.5 |
| coverage_verification | 20 | 8 | 20 | 1248.7 |

## Evaluator review candidates

- Completed but answer-incorrect units: 48.
- Supported-but-unmatched claim candidates: 71.
- Potential evaluator false-negative/bundling candidates: 0.
- Review flags: {'duplicate_gold_credit_blocked': 1, 'supported_but_incomplete_or_mismatched': 70}.

These flags separate missing task content from possible attribution/evaluator strictness. They require raw-output review and are not automatic passes or defects.

## Interpretation limits

- Failure codes identify observed layers; they do not by themselves prove root cause.
- Supported-but-unmatched claims are review candidates; duplicate-credit blocks and bundled statements are not automatic evaluator defects.
- Synthetic controlled scenarios do not establish external benchmark validity.
- Partial-run summaries must not be treated as final outcomes.

Detailed unit records, raw outputs, and machine-readable counts are preserved in the accompanying JSON files.
