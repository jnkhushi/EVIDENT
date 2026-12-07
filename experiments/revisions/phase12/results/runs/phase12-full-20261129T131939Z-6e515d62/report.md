# Phase 12 controlled experiment

Run: `phase12-full-20261129T131939Z-6e515d62`

Synthetic controlled experiment; not an official benchmark.

| Arm | Units | Correct | Unsupported conclusion | Atomic P | Atomic R | Evidence P | Evidence R | Completed | Refusal accuracy | Tokens | Latency s | Peak RSS bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 32 | 0.125 | 0.875 | N/A | 0.000 | N/A | 0.000 | 0.250 | 0.812 | 387.062 | 9.338 | 1167565184.000 |
| structured | 32 | 0.219 | 0.781 | N/A | 0.000 | N/A | 0.000 | 0.812 | 0.812 | 479.375 | 27.183 | 1175508864.000 |
| coverage | 32 | 0.188 | 0.812 | N/A | 0.000 | N/A | 0.000 | 0.812 | 0.812 | 884.156 | 42.631 | 1197297664.000 |
| typed_extraction | 32 | 0.031 | 0.969 | 0.000 | 0.000 | 0.720 | 0.469 | 0.781 | 0.781 | 1301.156 | 40.984 | 1183095936.000 |
| typed_validation | 32 | 0.031 | 0.969 | 0.032 | 0.016 | 0.731 | 0.453 | 0.406 | 0.406 | 1167.625 | 41.010 | 1206362496.000 |
| typed_constrained | 32 | 0.000 | 1.000 | 0.000 | 0.000 | 0.747 | 0.484 | 0.188 | 0.188 | 1199.594 | 40.568 | 1205418112.000 |

Null extraction metrics for legacy arms mean not applicable, not perfect performance.
