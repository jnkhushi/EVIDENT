# EVIDENT experiment `20261128T164209Z-1d687153`

- Dataset: `evident-synthetic-v1` (synthetic)
- Backend: `llama`
- Started: 2026-11-28T16:42:09.998267+00:00
- Completed: 2026-11-28T16:49:16.230399+00:00

> This is a local-model run on synthetic scenarios, not an official-benchmark result.

## Arm aggregates

| Arm | Units | Failures | Coverage | Claim acct | Citation precision | Attribution | Unsupported | Schema | Verification | Task | Answer | Prompt tok | Completion tok | Latency s | Repairs | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 2 | 0 | 0.000 | 0.000 | N/A | N/A | N/A | 1.000 | 0.000 | 0.000 | 0.000 | 440.5 | 23.0 | 10.907 | 0.00 | 489.8 |
| structured | 2 | 0 | 0.000 | 0.000 | N/A | N/A | N/A | 1.000 | 0.000 | 0.000 | 0.000 | 457.5 | 132.5 | 50.192 | 0.00 | 491.1 |
| coverage | 2 | 0 | 0.000 | 0.000 | N/A | N/A | N/A | 1.000 | 0.000 | 0.000 | 0.000 | 2017.5 | 395.5 | 85.381 | 2.00 | 502.2 |
| coverage_verification | 2 | 0 | 0.000 | 0.000 | N/A | N/A | N/A | 1.000 | 0.000 | 0.000 | 0.000 | 2145.0 | 395.5 | 64.776 | 2.00 | 488.6 |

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
| end_to_end_latency_seconds | coverage | structured | 2 | 35.189 | 16.050 | 54.327 |
| end_to_end_latency_seconds | coverage_verification | coverage | 2 | -20.605 | -34.150 | -7.059 |
| total_tokens | coverage | structured | 2 | 1823.000 | 1618.000 | 2028.000 |
| total_tokens | coverage_verification | coverage | 2 | 127.500 | 111.000 | 144.000 |

## Failures

None.

## Interpretation limits

- This run uses EVIDENT-authored synthetic scenarios; it does not reproduce an official benchmark.
- Confidence intervals quantify resampling uncertainty, not design bias or external validity.
- VRAM is `null` because no GPU measurement was made.
