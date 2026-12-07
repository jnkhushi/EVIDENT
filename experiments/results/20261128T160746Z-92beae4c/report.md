# EVIDENT experiment `20261128T160746Z-92beae4c`

- Dataset: `evident-synthetic-v1` (synthetic)
- Backend: `fixture`
- Started: 2026-11-28T16:07:46.460964+00:00
- Completed: 2026-11-28T16:07:49.895684+00:00

> Fixture-backend runs validate the harness only. They are not language-model measurements.

## Arm aggregates

| Arm | Units | Failures | Coverage | Claim acct | Citation precision | Attribution | Unsupported | Schema | Verification | Task | Answer | Prompt tok | Completion tok | Latency s | Repairs | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 6 | 0 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 | 370.0 | 1.0 | 0.085 | 0.00 | 132.1 |
| structured | 6 | 0 | 1.000 | 1.000 | 1.000 | 0.667 | 0.000 | 1.000 | 0.000 | 1.000 | 0.000 | 390.0 | 134.7 | 0.113 | 0.00 | 131.7 |
| coverage | 6 | 0 | 1.000 | 1.000 | 1.000 | 0.667 | 0.000 | 1.000 | 0.000 | 1.000 | 0.000 | 390.0 | 134.7 | 0.086 | 0.00 | 132.1 |
| coverage_verification | 6 | 0 | 1.000 | 1.000 | 1.000 | 0.667 | 0.000 | 1.000 | 0.000 | 1.000 | 0.000 | 1829.0 | 404.0 | 0.100 | 2.00 | 131.4 |

Coverage includes valid citations and reasoned dismissals. Citation recall uses citations only. Answer correctness is scenario-rule-based, not human judgment.

## Paired bootstrap differences

| Metric | Left | Right | Pairs | Mean difference | 95% CI low | 95% CI high |
|---|---|---|---:|---:|---:|---:|
| coverage_rate | coverage | structured | 6 | 0.000 | 0.000 | 0.000 |
| coverage_rate | coverage_verification | coverage | 6 | 0.000 | 0.000 | 0.000 |
| citation_recall | coverage | structured | 6 | 0.000 | 0.000 | 0.000 |
| citation_recall | coverage_verification | coverage | 6 | 0.000 | 0.000 | 0.000 |
| attribution_accuracy | coverage | structured | 6 | 0.000 | 0.000 | 0.000 |
| attribution_accuracy | coverage_verification | coverage | 6 | 0.000 | 0.000 | 0.000 |
| unsupported_claim_rate | coverage | structured | 6 | 0.000 | 0.000 | 0.000 |
| unsupported_claim_rate | coverage_verification | coverage | 6 | 0.000 | 0.000 | 0.000 |
| end_to_end_latency_seconds | coverage | structured | 6 | -0.027 | -0.096 | 0.021 |
| end_to_end_latency_seconds | coverage_verification | coverage | 6 | 0.014 | -0.001 | 0.026 |
| total_tokens | coverage | structured | 6 | 0.000 | 0.000 | 0.000 |
| total_tokens | coverage_verification | coverage | 6 | 1708.333 | 1689.333 | 1725.667 |

## Failures

None.

## Interpretation limits

- This run uses EVIDENT-authored synthetic scenarios; it does not reproduce an official benchmark.
- Confidence intervals quantify resampling uncertainty, not design bias or external validity.
- VRAM is `null` because no GPU measurement was made.
