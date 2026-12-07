# Phase 11 failure taxonomy `20261128T174733Z-affdd55f`

- Source: `checkpoint.json`
- Status: **partial**
- Dataset: `evident-phase11-controlled-v1` (synthetic)
- Units: 57/80 observed; 57 scored

## Arm aggregates

| Arm | Coverage | Attribution P | Attribution R | Unsupported | Incorrect citations | Completion | Answer correct | False refusal | Total tokens | Latency s | Repairs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 0.000 | N/A | 0.000 | N/A | N/A | 0.000 | 0.267 | 0.000 | 389.600 | 10.594 | 0.000 |
| structured | 0.733 | 0.200 | 0.133 | 0.000 | 0.156 | 0.800 | 0.000 | 0.000 | 482.667 | 30.429 | 0.000 |
| coverage | 0.800 | 0.017 | 0.033 | 0.000 | 0.139 | 0.867 | 0.000 | 0.000 | 760.933 | 44.974 | 0.333 |
| coverage_verification | 0.833 | 0.074 | 0.125 | 0.134 | 0.028 | 0.667 | 0.000 | 0.000 | 1229.750 | 68.804 | 1.000 |

## Completion versus answer correctness

- `completed=False_answer=False`: 20
- `completed=False_answer=True`: 4
- `completed=True_answer=False`: 33

## Failure taxonomy

| Code | Observed layer | Units | Arm counts |
|---|---|---:|---|
| `empty_claims` | model_output | 15 | baseline=15 |
| `forbidden_answer_fact` | task_content_or_evaluator | 15 | structured=5, baseline=5, coverage=4, coverage_verification=1 |
| `incorrect_answer_fact` | task_content_or_evaluator | 52 | coverage_verification=12, structured=14, baseline=11, coverage=15 |
| `missed_refusal` | model_output | 12 | coverage=2, structured=3, coverage_verification=4, baseline=3 |
| `missing_required_claim` | task_content_or_evaluator | 57 | structured=15, coverage_verification=12, baseline=15, coverage=15 |
| `repair_no_change` | workflow_repair | 7 | coverage_verification=5, coverage=2 |
| `repair_token_amplification` | workflow_repair | 17 | coverage_verification=12, coverage=5 |
| `unknown_evidence` | model_grounding | 2 | coverage_verification=2 |
| `unsupported_claim` | model_grounding | 8 | coverage_verification=1, coverage=4, structured=3 |

## SQL and repair workflow

- SQL steps: 57; failed: 0.
- Mean SQL latency: 125.57516140268969 ms.
- Raw generations: 74; unique outputs: 54.

| Arm | Repaired units | No-change repairs | Token-amplified repairs | Mean total tokens |
|---|---:|---:|---:|---:|
| baseline | 0 | 0 | 0 | 389.6 |
| structured | 0 | 0 | 0 | 482.7 |
| coverage | 5 | 2 | 5 | 760.9 |
| coverage_verification | 12 | 5 | 12 | 1229.8 |

## Evaluator review candidates

- Completed but answer-incorrect units: 33.
- Supported-but-unmatched claim candidates: 55.
- Potential evaluator false-negative/bundling candidates: 0.
- Review flags: {'duplicate_gold_credit_blocked': 1, 'supported_but_incomplete_or_mismatched': 54}.

These flags separate missing task content from possible attribution/evaluator strictness. They require raw-output review and are not automatic passes or defects.

## Interpretation limits

- Failure codes identify observed layers; they do not by themselves prove root cause.
- Supported-but-unmatched claims are review candidates; duplicate-credit blocks and bundled statements are not automatic evaluator defects.
- Synthetic controlled scenarios do not establish external benchmark validity.
- Partial-run summaries must not be treated as final outcomes.
- This is a partial-run audit; no final hypothesis conclusion is permitted.

Detailed unit records, raw outputs, and machine-readable counts are preserved in the accompanying JSON files.
