# Phase 12 controlled experiment

Run: `phase12-pilot-20261128T195015Z-6e515d62`

Synthetic controlled experiment; not an official benchmark.

| Arm | Units | Correct | Unsupported conclusion | Atomic P | Atomic R | Evidence P | Evidence R | Completed | Refusal accuracy | Tokens | Latency s | Peak RSS bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 4 | 0.250 | 0.750 | N/A | 0.000 | N/A | 0.000 | 0.250 | 0.750 | 357.750 | 7.936 | 1119383552.000 |
| structured | 4 | 0.000 | 1.000 | N/A | 0.000 | N/A | 0.000 | 0.750 | 0.750 | 487.250 | 29.083 | 1153340416.000 |
| coverage | 4 | 0.250 | 0.750 | N/A | 0.000 | N/A | 0.000 | 0.750 | 0.750 | 1090.500 | 50.886 | 1151608832.000 |
| typed_extraction | 4 | 0.000 | 1.000 | 0.000 | 0.000 | 1.000 | 0.500 | 0.500 | 0.500 | 1133.000 | 46.691 | 1172339712.000 |
| typed_validation | 4 | 0.000 | 1.000 | 0.000 | 0.000 | 0.806 | 0.750 | 0.250 | 0.250 | 999.750 | 41.343 | 1167826944.000 |
| typed_constrained | 4 | 0.000 | 1.000 | 0.000 | 0.000 | 0.806 | 0.750 | 0.250 | 0.250 | 994.000 | 49.244 | 1130390528.000 |

Null extraction metrics for legacy arms mean not applicable, not perfect performance.
