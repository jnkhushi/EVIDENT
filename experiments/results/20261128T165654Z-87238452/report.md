# EVIDENT experiment `20261128T165654Z-87238452`

- Dataset: `evident-synthetic-v1` (synthetic)
- Backend: `fixture`
- Started: 2026-11-28T16:56:54.803038+00:00
- Completed: 2026-11-28T16:56:56.641677+00:00

> Fixture-backend runs validate the harness only. They are not language-model measurements.

## Arm aggregates

| Arm | Units | Failures | Coverage | Claim acct | Retrieval P | Retrieval R | Citation precision | Attribution | Unsupported | Schema | Verification | Task | Answer | Prompt tok | Completion tok | Latency s | Repairs | Peak RSS MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 6 | 0 | 0.000 | 0.000 | 0.667 | 1.000 | N/A | N/A | N/A | 1.000 | 0.000 | 0.000 | 0.000 | 370.0 | 1.0 | 0.043 | 0.00 | 131.9 |
| structured | 6 | 0 | 1.000 | 1.000 | 0.667 | 1.000 | 1.000 | 0.667 | 0.000 | 1.000 | 0.000 | 1.000 | 0.000 | 390.0 | 134.7 | 0.056 | 0.00 | 131.5 |
| coverage | 6 | 0 | 1.000 | 1.000 | 0.667 | 1.000 | 1.000 | 0.667 | 0.000 | 1.000 | 0.000 | 1.000 | 0.000 | 390.0 | 134.7 | 0.047 | 0.00 | 131.0 |
| coverage_verification | 6 | 0 | 1.000 | 1.000 | 0.667 | 1.000 | 1.000 | 0.667 | 0.000 | 1.000 | 0.000 | 1.000 | 0.000 | 1826.0 | 404.0 | 0.056 | 2.00 | 131.8 |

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
| end_to_end_latency_seconds | coverage | structured | 6 | -0.010 | -0.031 | 0.005 |
| end_to_end_latency_seconds | coverage_verification | coverage | 6 | 0.009 | -0.000 | 0.026 |
| total_tokens | coverage | structured | 6 | 0.000 | 0.000 | 0.000 |
| total_tokens | coverage_verification | coverage | 6 | 1705.333 | 1685.333 | 1723.500 |

## Failures

None.

## Interpretation limits

- This run uses EVIDENT-authored synthetic scenarios; it does not reproduce an official benchmark.
- Confidence intervals quantify resampling uncertainty, not design bias or external validity.
- VRAM is `null` because no GPU measurement was made.
