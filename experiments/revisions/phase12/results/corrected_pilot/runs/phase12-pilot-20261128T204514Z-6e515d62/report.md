# Phase 12 controlled experiment

Run: `phase12-pilot-20261128T204514Z-6e515d62`

Synthetic controlled experiment; not an official benchmark.

| Arm | Units | Correct | Unsupported conclusion | Atomic P | Atomic R | Evidence P | Evidence R | Completed | Refusal accuracy | Tokens | Latency s | Peak RSS bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| baseline | 4 | 0.000 | 1.000 | N/A | 0.000 | N/A | 0.000 | 0.500 | 0.750 | 360.750 | 11.079 | 1114862592.000 |
| structured | 4 | 0.250 | 0.750 | N/A | 0.000 | N/A | 0.000 | 0.500 | 0.750 | 457.750 | 35.892 | 1133433856.000 |
| coverage | 4 | 0.500 | 0.500 | N/A | 0.000 | N/A | 0.000 | 0.500 | 0.750 | 928.750 | 62.605 | 1119058944.000 |
| typed_extraction | 4 | 0.000 | 1.000 | 0.000 | 0.000 | 1.000 | 0.500 | 0.750 | 0.750 | 1195.750 | 58.253 | 1161593856.000 |
| typed_validation | 4 | 0.000 | 1.000 | 0.000 | 0.000 | 1.000 | 0.500 | 0.750 | 0.750 | 1096.000 | 50.014 | 1155881984.000 |
| typed_constrained | 4 | 0.000 | 1.000 | 0.000 | 0.000 | 1.000 | 0.500 | 0.250 | 0.250 | 1132.750 | 53.189 | 1132092416.000 |

Null extraction metrics for legacy arms mean not applicable, not perfect performance.
