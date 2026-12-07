# Phase 11 failure taxonomy `20261128T174733Z-affdd55f`

- Source: `checkpoint.json`
- Status: **partial**
- Dataset: `evident-phase11-controlled-v1` (synthetic)
- Units: 46/80 observed; 46 scored

## Arm aggregates

| Arm | Coverage | Attribution P | Attribution R | Unsupported | Incorrect citations | Completion | Answer correct | False refusal | Total tokens | Latency s | Repairs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 0.000 | N/A | 0.000 | N/A | N/A | 0.000 | 0.273 | 0.000 | 385.091 | 10.709 | 0.000 |
| structured | 0.708 | 0.250 | 0.167 | 0.000 | 0.167 | 0.750 | 0.000 | 0.000 | 475.083 | 29.585 | 0.000 |
| coverage | 0.792 | 0.021 | 0.042 | 0.000 | 0.174 | 0.833 | 0.000 | 0.000 | 745.667 | 45.036 | 0.333 |
| coverage_verification | 0.818 | 0.081 | 0.136 | 0.146 | 0.030 | 0.727 | 0.000 | 0.000 | 1260.091 | 72.558 | 1.000 |

## Completion versus answer correctness

- `completed=False_answer=False`: 16
- `completed=False_answer=True`: 3
- `completed=True_answer=False`: 27

## Failure taxonomy

| Code | Observed layer | Units | Arm counts |
|---|---|---:|---|
| `empty_claims` | model_output | 11 | baseline=11 |
| `forbidden_answer_fact` | task_content_or_evaluator | 11 | structured=3, baseline=4, coverage=3, coverage_verification=1 |
| `incorrect_answer_fact` | task_content_or_evaluator | 42 | coverage_verification=11, structured=11, baseline=8, coverage=12 |
| `missed_refusal` | model_output | 10 | coverage=2, structured=3, coverage_verification=3, baseline=2 |
| `missing_required_claim` | task_content_or_evaluator | 46 | structured=12, coverage_verification=11, baseline=11, coverage=12 |
| `repair_no_change` | workflow_repair | 6 | coverage_verification=4, coverage=2 |
| `repair_token_amplification` | workflow_repair | 15 | coverage_verification=11, coverage=4 |
| `unknown_evidence` | model_grounding | 2 | coverage_verification=2 |
| `unsupported_claim` | model_grounding | 7 | coverage_verification=1, coverage=4, structured=2 |

## SQL and repair workflow

- SQL steps: 46; failed: 0.
- Mean SQL latency: 138.8786391294359 ms.
- Raw generations: 61; unique outputs: 43.

| Arm | Repaired units | No-change repairs | Token-amplified repairs | Mean total tokens |
|---|---:|---:|---:|---:|
| baseline | 0 | 0 | 0 | 385.1 |
| structured | 0 | 0 | 0 | 475.1 |
| coverage | 4 | 2 | 4 | 745.7 |
| coverage_verification | 11 | 4 | 11 | 1260.1 |

## Evaluator review candidates

- Completed but answer-incorrect units: 27.
- Supported-but-unmatched claim candidates: 44.

These flags separate missing task content from possible attribution/evaluator strictness. They require raw-output review and are not automatic passes or defects.

## Interpretation limits

- Failure codes identify observed layers; they do not by themselves prove root cause.
- Supported-but-unmatched claims are review candidates, not automatic evaluator defects.
- Synthetic controlled scenarios do not establish external benchmark validity.
- Partial-run summaries must not be treated as final outcomes.
- This is a partial-run audit; no final hypothesis conclusion is permitted.

Detailed unit records, raw outputs, and machine-readable counts are preserved in the accompanying JSON files.
