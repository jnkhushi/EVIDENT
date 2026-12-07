# Phase 12 controlled experiment

Run: `phase12-pilot-20261129T130048Z-6e515d62`

Synthetic controlled experiment; not an official benchmark.

| Arm | Units | Correct | Unsupported conclusion | Atomic P | Atomic R | Evidence P | Evidence R | Completed | Refusal accuracy | Tokens | Latency s | Peak RSS bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 4 | 0.000 | 1.000 | N/A | 0.000 | N/A | 0.000 | 0.500 | 0.750 | 360.750 | 8.803 | 1118386176.000 |
| structured | 4 | 0.250 | 0.750 | N/A | 0.000 | N/A | 0.000 | 0.750 | 0.750 | 457.750 | 33.653 | 1147698176.000 |
| coverage | 4 | 0.500 | 0.500 | N/A | 0.000 | N/A | 0.000 | 0.750 | 0.750 | 928.750 | 53.360 | 1146000384.000 |
| typed_extraction | 4 | 0.000 | 1.000 | 0.000 | 0.000 | 1.000 | 0.500 | 0.750 | 0.750 | 1195.750 | 53.045 | 1159694336.000 |
| typed_validation | 4 | 0.000 | 1.000 | 0.000 | 0.000 | 1.000 | 0.500 | 0.750 | 0.750 | 1096.000 | 36.910 | 1167770624.000 |
| typed_constrained | 4 | 0.000 | 1.000 | 0.000 | 0.000 | 1.000 | 0.500 | 0.250 | 0.250 | 1132.750 | 45.380 | 1166435328.000 |

Null extraction metrics for legacy arms mean not applicable, not perfect performance.
