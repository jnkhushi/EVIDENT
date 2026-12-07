# EVIDENT Phase 11 controlled experiment `20261128T174733Z-affdd55f`

- Dataset: `evident-phase11-controlled-v1` (synthetic; not an official benchmark reproduction)
- Backend: `llama`
- Started: 2026-11-28T17:47:33.638740+00:00
- Completed: 2026-11-28T18:35:10.741009+00:00

## Arm aggregates

| Arm | Units | Failures | Coverage | Attribution P | Attribution R | Unsupported | Incorrect citations | Completion | Answer correct | False refusal | Missed refusal | Prompt tok | Completion tok | Total tok | Latency s | Repairs | RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 20 | 0 | 0.000 | N/A | 0.000 | N/A | N/A | 0.000 | 0.300 | 0.000 | 0.200 | 329.000 | 55.200 | 384.200 | 9.853 | 0.000 | 1088.235 |
| structured | 20 | 0 | 0.750 | 0.200 | 0.125 | 0.000 | 0.117 | 0.800 | 0.000 | 0.000 | 0.200 | 344.000 | 128.400 | 472.400 | 27.878 | 0.000 | 1101.339 |
| coverage | 20 | 0 | 0.800 | 0.113 | 0.075 | 0.000 | 0.104 | 0.800 | 0.000 | 0.000 | 0.200 | 541.000 | 194.450 | 735.450 | 39.780 | 0.350 | 1101.110 |
| coverage_verification | 20 | 0 | 0.850 | 0.078 | 0.125 | 0.080 | 0.075 | 0.800 | 0.000 | 0.000 | 0.200 | 941.200 | 307.500 | 1248.700 | 65.025 | 1.000 | 1104.217 |

Coverage is citation-or-reasoned-dismissal accounting. Attribution requires a typed statement match plus a gold-supporting observed citation. Answer correctness is rule-based, not human judgment.

## Paired bootstrap differences

| Metric | Left | Right | Pairs | Mean difference | 95% CI low | 95% CI high |
|---|---|---|---:|---:|---:|---:|
| answer_correct | coverage | structured | 20 | 0.000 | 0.000 | 0.000 |
| answer_correct | coverage_verification | coverage | 20 | 0.000 | 0.000 | 0.000 |
| task_completed | coverage | structured | 20 | 0.000 | 0.000 | 0.000 |
| task_completed | coverage_verification | coverage | 20 | 0.000 | 0.000 | 0.000 |
| coverage_rate | coverage | structured | 20 | 0.050 | -0.125 | 0.250 |
| coverage_rate | coverage_verification | coverage | 20 | 0.050 | -0.100 | 0.200 |
| attribution_precision | coverage | structured | 20 | -0.087 | -0.200 | 0.000 |
| attribution_precision | coverage_verification | coverage | 20 | -0.035 | -0.193 | 0.107 |
| attribution_recall | coverage | structured | 20 | -0.050 | -0.125 | 0.000 |
| attribution_recall | coverage_verification | coverage | 20 | 0.050 | -0.050 | 0.175 |
| unsupported_claim_rate | coverage | structured | 20 | 0.000 | 0.000 | 0.000 |
| unsupported_claim_rate | coverage_verification | coverage | 20 | 0.080 | 0.000 | 0.198 |
| incorrect_citation_rate | coverage | structured | 20 | -0.013 | -0.200 | 0.150 |
| incorrect_citation_rate | coverage_verification | coverage | 20 | -0.029 | -0.146 | 0.075 |
| false_refusal | coverage | structured | 20 | 0.000 | 0.000 | 0.000 |
| false_refusal | coverage_verification | coverage | 20 | 0.000 | 0.000 | 0.000 |
| missed_refusal | coverage | structured | 20 | 0.000 | 0.000 | 0.000 |
| missed_refusal | coverage_verification | coverage | 20 | 0.000 | 0.000 | 0.000 |
| prompt_tokens | coverage | structured | 20 | 197.000 | 76.400 | 308.050 |
| prompt_tokens | coverage_verification | coverage | 20 | 400.200 | 293.250 | 517.500 |
| completion_tokens | coverage | structured | 20 | 66.050 | 33.450 | 99.950 |
| completion_tokens | coverage_verification | coverage | 20 | 113.050 | 64.600 | 167.450 |
| total_tokens | coverage | structured | 20 | 263.050 | 123.350 | 396.450 |
| total_tokens | coverage_verification | coverage | 20 | 513.250 | 373.900 | 660.650 |
| end_to_end_latency_seconds | coverage | structured | 20 | 11.903 | 4.576 | 19.605 |
| end_to_end_latency_seconds | coverage_verification | coverage | 20 | 25.244 | 17.755 | 33.502 |
| repair_attempts | coverage | structured | 20 | 0.350 | 0.150 | 0.550 |
| repair_attempts | coverage_verification | coverage | 20 | 0.650 | 0.450 | 0.850 |

## Execution failures

None.

## Interpretation limits

- Synthetic fixtures only; no official benchmark is claimed.
- Confidence intervals quantify paired resampling uncertainty, not external validity or annotation correctness.
- Token usage is backend-reported; VRAM is not measured on this CPU-only host.
