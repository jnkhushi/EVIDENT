# Phase 12 dependency security report

**Status: NOT SECURITY-CLEARED**  
**Report date:** 2026-11-29

## Decision

The installed `llama-cpp-python 0.3.38` requires `diskcache>=5.6.1`, and the installed `diskcache 5.6.3` is affected by **PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v**. OSV, GitHub Advisory Database, and PyPI list **no fixed release**. The project lockfile was therefore not changed without a validated compatible fix.

A live probe shows that EVIDENT's current direct `LlamaCppBackend` path does not instantiate `diskcache.Cache`. That reduces exposure for this execution path, but it does not remove the vulnerable package, cover optional llama.cpp server caching, or make `pip-audit` pass.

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
| GHSA published / updated | 2026-02-11 / 2026-02-12 |
| OSV published / modified | 2026-07-13 / 2026-07-13 |

DiskCache uses Python pickle for serialization by default. Exploitation requires write access to the cache directory and a subsequent victim read from that cache. This is not a network-only vulnerability, but it is not safe to ignore in environments where cache contents can be modified by another principal.

## Installed chain and upstream state

- EVIDENT optional dependency: `llama-cpp-python>=0.3,<0.4`.
- Installed and latest observed llama-cpp-python: `0.3.38` (published 2026-11-23).
- Its metadata still requires `diskcache>=5.6.1`.
- Installed and latest observed diskcache: `5.6.3` (published 2023-08-31).
- Latest upstream diskcache tag observed: `v5.6.3`.
- No post-5.6.3 security release or llama-cpp-python dependency removal was found.

Live installed metadata and `RECORD` hashes are stored in [dependency_reachability_phase12.json](file:///D:/docsss/AI-ML/projects/EVIDENT/experiments/revisions/phase12/analysis/dependency_reachability_phase12.json).

## Live audit result

Command:

```bash
.venv/Scripts/python.exe -m pip_audit --format json --output experiments/revisions/phase12/analysis/pip_audit_phase12.json
```

Result: exit code 1, with two identical advisory rows for one package and one unique advisory. The duplication is preserved in the raw artifact rather than hidden.

Raw evidence: [pip_audit_phase12.json](file:///D:/docsss/AI-ML/projects/EVIDENT/experiments/revisions/phase12/analysis/pip_audit_phase12.json) (`05c21656dd25e3b17af692d9c4391ac87705655774350f8ddd6bc100e11055ad`).

## Reachability probe

The reproducible probe is [probe_dependency_reachability.py](file:///D:/docsss/AI-ML/projects/EVIDENT/experiments/revisions/phase12/scripts/probe_dependency_reachability.py). It:

1. Replaces `diskcache.Cache` with a constructor that raises.
2. Imports EVIDENT's inference backend.
3. Loads the preserved 1.5B Q4_K_M model (SHA-256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`).
4. Generates one token through `LlamaCppBackend`.
5. Inventories `.cache/llama_cache` before and after.

Observed result: generation completed with `OK`, 34 prompt tokens, one completion token, zero cache-constructor calls, and no cache files. The current EVIDENT source neither constructs `LlamaDiskCache` nor passes disk-cache parameters. The installed llama-cpp-python source imports the disk-cache class, its disk cache constructs `diskcache.Cache`, and its server can construct that cache.

Raw evidence: [dependency_reachability_phase12.json](file:///D:/docsss/AI-ML/projects/EVIDENT/experiments/revisions/phase12/analysis/dependency_reachability_phase12.json) (`1619c30ad8d837129fad894333ab491fca8572615e19d827bf7a1868c7ae0af4`).

## Alternatives and compatibility assessment

| Option | Decision | Reason |
|---|---|---|
| Upgrade diskcache | Unavailable | No fixed release exists. |
| Downgrade diskcache | Rejected | All listed releases through 5.6.3 are affected. |
| Upgrade llama-cpp-python | No validated fix | Latest 0.3.38 still requires diskcache; direct usage already avoids it. |
| Remove llama-cpp-python | Not adopted | Would remove verified local CPU inference and require a separately validated backend migration. |
| Vendor/patch dependency | Not adopted | No upstream patch or compatibility-tested distribution exists; an unvalidated fork adds supply-chain risk. |

## Required mitigations

- Do not enable `LlamaDiskCache`, llama-cpp-python server disk caching, or `cache_type`/`cache_size` disk-cache options in EVIDENT.
- Keep API and inference services loopback-only by default.
- If disk caching is introduced later, use a non-shared, permission-restricted directory and treat cache contents as untrusted local state.
- Re-run `pip-audit` and the reachability probe after dependency or backend changes.
- Revisit the lockfile only after an upstream fixed release or a separately validated patch is available.

The preserved `uv.lock` SHA-256 before and after this investigation is `31496354b04ca30594bec4a26ec43a69170b69c2088269457ff4ce69fa006f9f`.

## Verification status

- Installed versions and metadata: **VERIFIED**.
- OSV/GitHub/PyPI findings: **VERIFIED**.
- Live `pip-audit`: **VERIFIED FAILURE — advisory remains**.
- Direct path avoids cache construction: **VERIFIED for current `LlamaCppBackend`**.
- Vulnerable package removed: **NOT VERIFIED — package remains installed**.
- Security cleared: **NO**.

## Sources

- [OSV PYSEC-2026-2447](https://api.osv.dev/v1/vulns/PYSEC-2026-2447)
- [GitHub Advisory GHSA-w8v5-vhqr-4h9v](https://github.com/advisories/GHSA-w8v5-vhqr-4h9v)
- [PyPI diskcache metadata](https://pypi.org/pypi/diskcache/json)
- [PyPI llama-cpp-python metadata](https://pypi.org/pypi/llama-cpp-python/json)
- [python-diskcache upstream](https://github.com/grantjenks/python-diskcache)
- [llama-cpp-python upstream](https://github.com/abetlen/llama-cpp-python)
