# Phase 12 dependency security report

**Status: NOT SECURITY-CLEARED**
**Date:** 2026-11-29
**Consolidates:** `dependency_security_phase12.md` (full advisory detail) and `pip_audit_phase12_rerun.json` (live recheck).

## Decision

The installed `llama-cpp-python 0.3.38` requires `diskcache>=5.6.1`, and the installed `diskcache 5.6.3` is affected by **PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v**. OSV, GitHub Advisory Database, and PyPI list **no fixed release** as of this recheck. The lockfile was not changed without a validated compatible fix.

A live reachability probe (documented in `dependency_security_phase12.md`) shows EVIDENT's direct `LlamaCppBackend` path does not instantiate `diskcache.Cache`, reducing exposure for this execution path. It does not remove the vulnerable package, cover optional llama.cpp server caching, or make `pip-audit` pass.

## Live recheck (2026-11-29)

Command:

```bash
.venv/Scripts/python.exe -m pip_audit --format json --output experiments/revisions/phase12/analysis/pip_audit_phase12_rerun.json
```

Result: exit code 1, two identical advisory rows for one package, one unique advisory **PYSEC-2026-2447** with empty `fix_versions`. The package remains installed. Raw evidence: `pip_audit_phase12_rerun.json`. The earlier `pip_audit_phase12.json` is preserved unchanged.

## Advisory facts

| Field | Observed value |
|---|---|
| Package | `diskcache` (PyPI) |
| Affected | All listed versions through `5.6.3` |
| Patched versions | None |
| Severity | Moderate |
| CVSS v4 | `AV:L/AC:L/AT:N/PR:L/UI:A/VC:H/VI:H/VA:H/SC:N/SI:N/SA:N/E:P` |
| GitHub score | 5.2 |
| Weaknesses | CWE-94, CWE-502 |
| EPSS | 1.116% (66th percentile) |

DiskCache uses Python pickle by default. Exploitation requires write access to the cache directory and a subsequent victim read. Not network-only, but not safe to ignore where cache contents can be modified by another principal.

## Alternatives and compatibility

| Option | Decision | Reason |
|---|---|---|
| Upgrade diskcache | Unavailable | No fixed release exists. |
| Downgrade diskcache | Rejected | All listed releases through 5.6.3 are affected. |
| Upgrade llama-cpp-python | No validated fix | Latest 0.3.38 still requires diskcache; direct usage already avoids it. |
| Remove llama-cpp-python | Not adopted | Would remove verified local CPU inference and require a separately validated backend migration. |
| Vendor/patch dependency | Not adopted | No upstream patch or compatibility-tested distribution exists. |

## Required mitigations

- Do not enable `LlamaDiskCache`, llama-cpp-python server disk caching, or `cache_type`/`cache_size` disk-cache options.
- Keep API and inference services loopback-only by default.
- If disk caching is introduced later, use a non-shared, permission-restricted directory and treat cache contents as untrusted local state.
- Re-run `pip-audit` and the reachability probe after dependency or backend changes.
- Revisit the lockfile only after an upstream fixed release or a separately validated patch is available.

## Verification status

- Installed versions and metadata: **VERIFIED**.
- OSV/GitHub/PyPI findings: **VERIFIED**.
- Live `pip-audit` (initial and rerun): **VERIFIED FAILURE — advisory remains**.
- Direct path avoids cache construction: **VERIFIED for current `LlamaCppBackend`**.
- Vulnerable package removed: **NOT VERIFIED — package remains installed**.
- Security cleared: **NO**.

## Sources

- OSV PYSEC-2026-2447: https://api.osv.dev/v1/vulns/PYSEC-2026-2447
- GitHub Advisory GHSA-w8v5-vhqr-4h9v: https://github.com/advisories/GHSA-w8v5-vhqr-4h9v
- PyPI diskcache: https://pypi.org/pypi/diskcache/json
- PyPI llama-cpp-python: https://pypi.org/pypi/llama-cpp-python/json
- python-diskcache upstream: https://github.com/grantjenks/python-diskcache
- llama-cpp-python upstream: https://github.com/abetlen/llama-cpp-python