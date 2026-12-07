# Engineering provenance — Stage 2 source-hash drift

Date: 2026-11-29
Scope: records why historical Phase 12 manifests no longer match the working tree. No historical manifest, result file, report, threshold, or conclusion was modified.

## Background

Phase 12 run manifests pin `source_hashes` for every `src/evident/**` file at run time. Stage 2 and Stage 2.1 intentionally changed three source files, so the pinned hashes now differ from the working tree. This is expected source evolution, **not** an artifact mutation.

## Affected files

| File | Phase 12 manifest SHA-256 | Current (Stage 2.1) SHA-256 |
|---|---|---|
| `src/evident/agents/runner.py` | `91c8b4ea39cbadf7cd3235b274505b1174cca3a87a7aba79b26bc85631e3d37c` | `ce2aefc552f7bfad2b306cddb3e9ce34bf352bc21db8135a86afd64bd5b24d3d` |
| `src/evident/api/main.py` | `927cbd7cf4831fef0ad953623a3f741b0c72cd10b62f219868ff242e999f670c` | `f804977e0e643aba6c5280b80cfa06f92f17ee1385049f46fb61cc9932731e60` |
| `src/evident/config/settings.py` | `066d37eecf4dcdb892407614a5d2c9db46c8f84eb1a356918c36ec478f058a95` | `968511ce95fb6572b4300f5320f255b4f07f903669641754c263a44444915fe2` |

## What is preserved

- All Phase 12/13 result files and `manifest.json` files are byte-identical to their recorded hashes (verified read-only with SHA-256 during Stage 2.1 validation).
- `data/synthetic/manifest.json` and its three files verify OK.
- No benchmark threshold, protocol hash, capability gate, report, or conclusion was regenerated or edited.
- `git status --porcelain -- experiments data` is empty.

## Reproducibility caveat

Re-running the Phase 12 harness on the current tree will produce different `source_hashes` for the three files above. Comparisons that depend on source-hash identity must use the historical manifest, not the working tree. This record exists so the drift is explicit rather than disguised as unchanged provenance.