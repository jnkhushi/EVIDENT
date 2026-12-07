# DiagChain reference archive (not distributed here)

Phase 11 used a pinned copy of the third-party DiagChain repository as reference material. This
public repository does **not** include that archive. The right to redistribute its third-party
data has not been established, and the archive may contain third-party personal data. See
[`THIRD_PARTY_NOTICES.md`](../../THIRD_PARTY_NOTICES.md) §1.

## Identity of the archive

| Field | Value |
|---|---|
| Upstream repository | <https://github.com/abrahaamm/DiagChain> |
| Commit | `60e04064f9b3cf59505ee159379cf851956b8394` |
| Source recorded in Phase 11 | The GitHub code archive (ZIP) for that commit |
| Size | 11,376,423 bytes |
| SHA-256 | `527944aa2ed40c5f529009095011c7baec10dc66396b7b8838d0935760927d3f` |
| Path expected by the Phase 11 scripts | `experiments/revisions/phase11/reference/diagchain/source.zip` |

These values are recorded in
[`experiments/revisions/phase11/analysis/benchmark_reproducibility.json`](../../experiments/revisions/phase11/analysis/benchmark_reproducibility.json).

## Reproducing Phase 11 with the archive

1. Download the GitHub code archive for the commit above. Check the upstream repository's licence
   and its `NOTICE.md` first: their terms, not EVIDENT's, govern the archive.
2. Verify the file before using it. For example, in PowerShell:
   `Get-FileHash source.zip -Algorithm SHA256`; on Linux or macOS: `sha256sum source.zip`.
   It must match the SHA-256 above exactly.
3. Place it at the path given above. Do not commit it: the integrity test
   (`tests/integrity/test_protected_artifacts.py`) fails if files are added under protected paths.

**Caveat:** GitHub generates code archives on request. Their bytes are not guaranteed to stay the
same over time. If the hash differs, the downloaded file is not the archive Phase 11 used. Record
the difference rather than substituting the file silently.

## What remains in this repository

The Phase 11 outputs derived from DiagChain are still here, byte-for-byte as recorded:

- the smoke-check results in `experiments/revisions/phase11/results/diagchain_smoke/`;
- `experiments/revisions/phase11/analysis/diagchain_execution_inventory.json`.

Their redistribution terms are an open question listed in `THIRD_PARTY_NOTICES.md` §2.
