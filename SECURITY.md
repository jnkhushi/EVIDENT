# Security policy

EVIDENT is a research and evaluation framework. It is **not production-approved and not
security-cleared**. No version has had an independent security review.

## Supported versions

| Version | Status |
|---|---|
| `hardening/v0.2.0` branch | Under active hardening; security fixes land here. Not released. |
| `v0.1.0` (tag, `main`) | Local demonstration only (see `docs/product/risk_acceptance_v0.1.0.md`). Not patched. |

## Reporting a vulnerability

Please do **not** open a public issue for a vulnerability. Use GitHub's private vulnerability
reporting for this repository ("Security" tab → "Report a vulnerability") if it is enabled. If it
is not, open a public issue that asks the maintainer for a private contact channel, without
including any details of the vulnerability.

Include the affected commit, the steps to reproduce, and the impact you observed. There is no bug
bounty, and no response time is guaranteed: this is a single-maintainer project.

## Known, unresolved issues

These are public and tracked; reporting them again is not necessary.

- **`diskcache 5.6.3` — PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v.** There is no
  fixed release. It is installed only with the optional `llama` extra (through
  `llama-cpp-python`). EVIDENT never creates a diskcache store, refuses to run if a llama.cpp
  prompt cache is attached, and the `production` profile refuses the `llama` backend
  (`tests/security/test_no_disk_cache.py`). The advisory is reported by `pip-audit` in CI and is
  deliberately not suppressed. Install without `--extra llama` if you do not need local GGUF
  inference.
- **Process isolation is resource isolation, not a sandbox.** SQL tool workers run as the same OS
  user with the same filesystem and network access as the API. Model inference is not
  process-isolated.
- **Repository history and third-party material.** See
  [`docs/portfolio/PUBLIC_RELEASE_AUDIT.md`](docs/portfolio/PUBLIC_RELEASE_AUDIT.md) and
  [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Where the security design is documented

- Threat model and per-phase status: [`docs/production/threat_model.md`](docs/production/threat_model.md).
- Hosted lab controls and their tests: [`docs/portfolio/PUBLIC_DEPLOYMENT.md`](docs/portfolio/PUBLIC_DEPLOYMENT.md) §3.
- Latest audit and remaining blockers: [`docs/portfolio/INDUSTRY_READINESS_REPORT.md`](docs/portfolio/INDUSTRY_READINESS_REPORT.md).
