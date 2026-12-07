# EVIDENT experiment `20261128T164940Z-a85a8903`

- Dataset: `evident-synthetic-v1` (synthetic)
- Backend: `llama`
- Started: 2026-11-28T16:49:40.674506+00:00
- Completed: 2026-11-28T16:55:52.669302+00:00

> This is a local-model run on synthetic scenarios, not an official-benchmark result.

## Arm aggregates

| Arm | Units | Failures | Coverage | Claim acct | Retrieval P | Retrieval R | Citation precision | Attribution | Unsupported | Schema | Verification | Task | Answer | Prompt tok | Completion tok | Latency s | Repairs | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 2 | 0 | 0.000 | 0.000 | 0.667 | 1.000 | N/A | N/A | N/A | 1.000 | 0.000 | 0.000 | 0.000 | 440.5 | 23.0 | 6.002 | 0.00 | 564.5 |
| structured | 2 | 0 | 0.000 | 0.000 | 0.667 | 1.000 | N/A | N/A | N/A | 1.000 | 0.000 | 0.000 | 0.000 | 457.5 | 132.5 | 19.512 | 0.00 | 558.9 |
| coverage | 2 | 0 | 0.000 | 0.000 | 0.667 | 1.000 | N/A | N/A | N/A | 1.000 | 0.000 | 0.000 | 0.000 | 2017.5 | 395.5 | 72.376 | 2.00 | 545.7 |
| coverage_verification | 2 | 0 | 0.000 | 0.000 | 0.667 | 1.000 | N/A | N/A | N/A | 1.000 | 0.000 | 0.000 | 0.000 | 2143.5 | 395.5 | 87.406 | 2.00 | 498.5 |

Coverage includes valid citations and reasoned dismissals. Citation recall uses citations only. Answer correctness is scenario-rule-based, not human judgment.

## Paired bootstrap differences

| Metric | Left | Right | Pairs | Mean difference | 95% CI low | 95% CI high |
|---|---|---|---:|---:|---:|---:|
| coverage_rate | coverage | structured | 2 | 0.000 | 0.000 | 0.000 |
| coverage_rate | coverage_verification | coverage | 2 | 0.000 | 0.000 | 0.000 |
| citation_recall | coverage | structured | 2 | 0.000 | 0.000 | 0.000 |
| citation_recall | coverage_verification | coverage | 2 | 0.000 | 0.000 | 0.000 |
| attribution_accuracy | coverage | structured | 0 | N/A | N/A | N/A |
| attribution_accuracy | coverage_verification | coverage | 0 | N/A | N/A | N/A |
| unsupported_claim_rate | coverage | structured | 0 | N/A | N/A | N/A |
| unsupported_claim_rate | coverage_verification | coverage | 0 | N/A | N/A | N/A |
| end_to_end_latency_seconds | coverage | structured | 2 | 52.864 | 31.369 | 74.359 |
| end_to_end_latency_seconds | coverage_verification | coverage | 2 | 15.030 | 1.551 | 28.509 |
| total_tokens | coverage | structured | 2 | 1823.000 | 1618.000 | 2028.000 |
| total_tokens | coverage_verification | coverage | 2 | 126.000 | 108.000 | 144.000 |

## Failures

None.

## Interpretation limits

- This run uses EVIDENT-authored synthetic scenarios; it does not reproduce an official benchmark.
- Confidence intervals quantify resampling uncertainty, not design bias or external validity.
- VRAM is `null` because no GPU measurement was made.
