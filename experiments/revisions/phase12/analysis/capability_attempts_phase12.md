# Phase 12 capability attempts

Development-only probes are excluded from benchmark results. Every raw generation and validator decision remains in its preserved attempt artifact.

| Attempt | Revision | Valid | Exact accepted | Gate | SHA-256 |
|---|---|---:|---:|---|---|
| 1 | Initial compact-JSON prompt | 4 | 0 | False | `57fd48c655b0b5e0dfab9ea37fa033bea0437fdebf0965ab1e404ed4d4908a99` |
| 2 | Exact-quote and type guidance; event lookup defect present | 4 | 0 | False | `0d2c549085837eec0fb989ef86d5c8dadcc4825b3988298b36c8d4c4a366a391` |
| 3 | Observed event/type/timestamp hints; required timestamp field | 3 | 0 | False | `0d35709ebc76f674bca3ade233fc6b61e262aa7f40290f69ad9e1cec521855d4` |
| 4 | Bare-value quote examples | 4 | 0 | False | `68075d2a7566a4d2db8f013f04a793c9972643096ed72e7dc85660bc183c0db2` |
| 5 | Conflict-free type guidance and single-value provenance | 4 | 1 | True | `a2f5d2ac35f8534d64947afced45a43c620166fc589c953dc84cb16ed4626d2e` |
| 6 | Wrapper, three-fact cap, and observed scalar examples | 4 | 0 | False | `077275d2b573731c765dd9b87f8a8a5ef32d93b8126d3a6fb5650f26552939a3` |
| 7 | Observed-value enum requested; generator override defect present | 4 | 0 | False | `1cdb676c185756decbe91b2af4db185c0d10083a141974f61c3e7c3ea753354d` |
| 8 | Observed-value enum enforced; timestamp serialization mismatch | 4 | 0 | False | `dd6e15381bee4dc4ff5ac1cc1b53e3f79d4792a6c3c59e0606e9ab2b36d4c1dc` |
| 9 | Observed-value enum with serialized evidence timestamps; visible JSON mismatch | 4 | 2 | True | `51eb5d9094609aa08b6c32c065b6828c34f9a54f4f126af482790c16c581a0f0` |
| 10 | Canonical observed timestamp serialization across prompt, schema, and validator | 4 | 2 | True | `6156dcb8191810d7bad4eea39d31b26ad1cab57a528279c8f62e54bdc29899f6` |

The second attempt exposed a validator defect: event-name normalization replaced underscores with spaces before compatibility lookup. The corrected lookup is covered by regression tests. Attempt six added observed-value examples. Attempt seven requested an observed-value provenance enum, but StructuredGenerator overrode the request schema with the default model schema; raw quotes outside the enum were therefore misreported as valid. Attempt eight enforced the enum but exposed a timestamp serialization mismatch: the enum used `+00:00` while observed evidence used `Z`. Attempt nine derives both prompt examples and enum values from the serialized evidence timestamp, without relaxing the validator or gate thresholds. Attempt nine passed with four valid probes and two exact accepted facts, but the visible-evidence JSON still used `+00:00`. Attempt ten aligns that final visible serialization with the schema and validator. The latest attempt reports gate=True, valid=4, and exact=2. Any pass is narrow feasibility evidence only; failed probes and attempts remain visible.
