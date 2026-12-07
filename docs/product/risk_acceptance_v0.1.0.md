# Risk acceptance — EVIDENT v0.1.0 (local demonstration scope)

Date: 2026-12-03
Accepted by: project owner
Applies to: EVIDENT version 0.1.0 and later commits, until this acceptance is revoked or superseded
Status: **NOT PRODUCTION-APPROVED** · **NOT SECURITY-CLEARED**

## Scope of this acceptance

This document accepts residual risks **R1** and **R4** from the
[risk register](risk_register.md) **only for local educational and portfolio
demonstrations**. That means running EVIDENT on a single machine, with the API
bound to loopback (`127.0.0.1`), using the synthetic data shipped in the repository.

This acceptance:

- is **not** a production approval;
- is **not** a security clearance. EVIDENT remains **NOT SECURITY-CLEARED**;
- does **not** permit exposing the API to any shared, hosted, public or untrusted network;
- does **not** permit processing real, personal or sensitive data.

Any use outside this scope requires the risks to be resolved, not accepted.

## R1 — Opt-in authentication (accepted for local demonstration only)

**Residual risk.** API-key authentication is disabled by default. There is no RBAC
and no TLS. Rate limiting is in-memory and single-process.

**Basis for acceptance.**

- The default bind host is loopback.
- The service refuses to start on a non-loopback host unless `EVIDENT_API_KEYS` is set.
- When keys are configured:
  - they are compared in constant time;
  - keys that are too short, or a single repeated character, are rejected at startup;
  - runs are owner-scoped, and inaccessible runs return 404;
  - per-identity rate limiting and request-size limits are available.
- These controls are covered by `tests/security/`, which passes in CI on Python 3.12
  and 3.13 (CI run #7, commit `35a21f8`).
  *(Note 2026-12-03: later commits `f60b580` and `45d3f96` add API-key parsing and
  error-redaction tests. They pass locally and in CI run #8 (commit `47cdaa4`, Python 3.12
  and 3.13). The basis for this acceptance is unchanged.)*

**Conditions.**

1. Run the API on loopback only.
2. Set `EVIDENT_API_KEYS` for any configuration that is not loopback.
3. Process no real, personal or sensitive data.

**Revisit when** any non-loopback, shared, hosted or multi-user deployment is
planned. Before such a deployment, R1 must be resolved, not accepted.

## R4 — `diskcache 5.6.3` advisory (accepted for local demonstration only)

Advisory: **PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v**.

**Residual risk.** `diskcache 5.6.3` is installed as a transitive dependency of
`llama-cpp-python 0.3.38` and is affected by this advisory. No fixed release exists;
`pip-audit` reports no fix version.

**Basis for acceptance.**

- EVIDENT never creates a diskcache store or attaches a llama.cpp prompt cache.
- `LlamaCppBackend` clears any prompt cache after loading the model and refuses to
  run (fail-closed) if one remains.
- `tests/security/test_no_disk_cache.py` enforces this in source, in the backend
  and at runtime through the API.
- The guard was confirmed against a real `llama_cpp.Llama` 0.3.38 object: the local
  GGUF smoke test passed with `cache is None`.

This makes the advisory unreachable through EVIDENT's code paths today. It does
**not** resolve the advisory.

**Conditions.**

1. `pip-audit` stays in CI and keeps reporting the advisory. It must not be
   suppressed or ignored.
2. No code may enable a llama prompt cache or any diskcache-backed cache.
3. The project stays labelled NOT SECURITY-CLEARED.

**Revisit when** a fixed `diskcache` release is published, `llama-cpp-python` is
upgraded, or any caching feature is proposed.

## Production approval: NOT GRANTED

Production use would need at least:

- authentication enforced by default, plus RBAC;
- TLS termination;
- R4 resolved upstream, or the dependency removed;
- load and soak testing (R11);
- an independent security review.

## Related open items (not accepted here)

- R5 and R7–R15 are non-blocking risks and remain open as recorded in the register.
- R6 is partially mitigated. See the 2026-12-03 review note in the risk register.
- Third-party material: `experiments/revisions/phase11/reference/diagchain/source.zip`
  contains an MIT `LICENSE` for DiagChain's code. According to DiagChain's own notice
  (not independently confirmed), its derived data keeps upstream terms: CC BY 4.0,
  CDLA-Permissive-2.0, MIT and the MITRE ATT&CK terms of use. Attribution is incomplete,
  and licensing for any public redistribution of this repository has **not** been
  resolved. See the draft [`THIRD_PARTY_NOTICES.md`](../../THIRD_PARTY_NOTICES.md).
