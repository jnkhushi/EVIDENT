# Phase 11 dependency-audit addendum

Audit date: 2026-11-28 UTC  
Tool: `pip-audit 2.10.1`  
Result: **FAIL — known advisory remains in the preserved environment**

## Finding

| Property | Observed |
|---|---|
| Package | `diskcache` |
| Installed version | 5.6.3 |
| Advisory | PYSEC-2026-2447 |
| Aliases | CVE-2025-69872; GHSA-w8v5-vhqr-4h9v |
| Summary | Unsafe pickle deserialization |
| Affected range | All published versions through 5.6.3 |
| Fixed version listed by OSV | None |
| Dependency path | `evident[llama]` → `llama-cpp-python 0.3.38` → `diskcache 5.6.3` |

The OSV record states that DiskCache uses Python pickle by default and that an attacker with write access to the cache directory can achieve arbitrary code execution when an application reads from that cache. The record provides a CVSS v4 vector but no numeric score and no fixed release.

Sources:

- OSV API record: <https://api.osv.dev/v1/vulns/PYSEC-2026-2447>
- NVD alias: <https://nvd.nist.gov/vuln/detail/CVE-2025-69872>
- GitHub advisory alias: <https://github.com/advisories/GHSA-w8v5-vhqr-4h9v>

## EVIDENT exposure boundary

Static source inspection found:

- `src/evident/inference/backends.py` constructs `llama_cpp.Llama` directly and does not request a disk cache.
- No EVIDENT source file references `LlamaDiskCache`, `cache_type`, or `cache_size`.
- The installed `llama_cpp.llama_cache` module imports `diskcache` and provides `LlamaDiskCache`, so the vulnerable package remains installed as a transitive dependency.
- The llama.cpp server can select a disk cache, but EVIDENT does not start that server in the Phase 11 workflow.

Therefore the Phase 11 backend did not intentionally instantiate the vulnerable disk-cache path. This is a code-path observation, not an exploit test or proof that every possible runtime path is safe. Runtime exposure beyond the inspected path is **NOT VERIFIED**.

## Why the dependency was not changed

- OSV lists no fixed `diskcache` release.
- Upgrading or replacing the transitive dependency would change the lockfile and the preserved Phase 10/Phase 11 environment.
- Phase 11 is an experimental revision, not authorization to rewrite the preserved project baseline.
- Ignoring the advisory, patching site-packages, or marking the audit passed would hide a real finding.

The full audit remains failed in `../artifacts/final_checks.json`, and the final inventory therefore records `verification_pass: false`.

## Required follow-up

1. Monitor upstream `python-diskcache` and `llama-cpp-python` for a fixed dependency path.
2. Do not enable llama.cpp disk caching in EVIDENT until the advisory is resolved.
3. Restrict write access to any cache directories and treat their contents as untrusted.
4. Re-run `pip-audit` after any future dependency update.
5. Keep this finding open until a clean audit is observed; do not convert it to a pass through an ignore rule.
