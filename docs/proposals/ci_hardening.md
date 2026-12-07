# CI supply-chain hardening (applied locally on 2026-12-08)

Status: **applied locally, not yet run on GitHub.** The owner approved applying this proposal on
2026-12-08. `.github/workflows/ci.yml` now holds the hardened workflow, and
`tests/integrity/protected_blobs.json` records the change under `authorized_changes`. The baseline
blob entries were not edited. No CI result exists for the new workflow until it is pushed.

### Differences from the proposal below

The applied workflow (`.github/workflows/ci.yml`) is the authoritative version. It differs from the
proposal as follows:

- **Token permissions:** `permissions: {}` at workflow level, and `contents: read` for the job
  only.
- **uv checksum:** setup-uv's `require-checksums: true` is set. The checksum bundled with setup-uv
  v10.4.2 for uv 0.11.28 on `x86_64-unknown-linux-gnu` (`e490a646…0224`) was checked against the
  uv release's own `.sha256` file on 2026-12-08, and they match.
- **Timeout:** the job has `timeout-minutes: 45`.
- **All-extras audit:** it is **blocking**, not `continue-on-error`. pip-audit writes JSON, and
  `.github/scripts/audit_gate.py` reads it:
  - it reports diskcache 5.6.3 / PYSEC-2026-2447 as a warning;
  - it fails on any other vulnerability, on a new diskcache advisory or version, or once a fixed
    diskcache release exists;
  - it fails if the audit did not run, or if pip-audit's exit code contradicts the report.

  The gate is a new protected file, recorded in the manifest. `tests/security/test_ci_workflow.py`
  tests it.
- **SHAs re-verified on 2026-12-08:** with `git ls-remote` against the official repositories,
  both tags still resolve to the commits below, and both are still the latest releases.
  `runs.using` is `node24` in both `action.yml` files at those commits.

## Findings in `.github/workflows/ci.yml` (2026-12-07)

| # | Finding | Evidence | Risk |
|---|---|---|---|
| C1 | Actions are referenced by mutable tags: `actions/checkout@v4`, `astral-sh/setup-uv@v5`. | Workflow text. | A moved or compromised tag runs new code in CI. |
| C2 | Both actions run on the deprecated Node 20 runtime. | `action.yml` `runs.using`: `node20` at `checkout@11d5960` (`v4`) and `setup-uv@d4b2f3b` (`v5`). The CI run annotations show the Node 20 deprecation warning. | Forced runtime upgrade; eventual breakage. |
| C3 | The whole `pip-audit` step is `continue-on-error`. | Workflow text. | A **new** vulnerability in any dependency would not fail CI. The step exists to keep the known `diskcache` advisory visible, but it also hides everything else. |
| C4 | `actions/checkout` keeps the job token in the local git config by default. | `persist-credentials` defaults to `true`. | Later steps (third-party code under `uv run`) can read the token. Exposure is limited: `permissions: contents: read`, and no secrets are used. |
| C5 | The uv version is not pinned. | `setup-uv` installs the latest uv by default. | Non-reproducible CI tooling. |
| C6 | The protected-artifact and dataset checkout gates run only inside `pytest`. | `tests/integrity/`. | A failure is less visible than a named step. |

Already good:

- `permissions: contents: read`;
- no secrets are used;
- `pull_request`, not `pull_request_target`;
- frozen installs, plus `uv lock --check`.

## Verified replacement references

Resolved with `git ls-remote` on 2026-12-07. Each `runs.using` was read from that commit's
`action.yml`.

| Action | Tag | Commit SHA | Runtime | Inputs used here still present |
|---|---|---|---|---|
| `actions/checkout` | `v7.0.1` | `3d3c42e5aac5ba805825da76410c181273ba90b1` | `node24` | `persist-credentials` (standard input) |
| `astral-sh/setup-uv` | `v10.4.2` | `36300bab3f61b84e19f32b6bd26b7897f3c7e951` | `node24` | `version`, `python-version`, `enable-cache` |

Both are major-version upgrades: v4 → v7 and v5 → v10. Read their release notes before applying,
and treat the first CI run as the compatibility test. It has not been run.

## Proposed workflow (superseded by the applied file)

```yaml
name: CI

on:
  push:
    branches: ["**"]
  pull_request:

permissions:
  contents: read

jobs:
  quality:
    name: quality (py${{ matrix.python-version }})
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        python-version: ["3.12", "3.13"]
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false

      - name: Install uv
        uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
        with:
          version: "0.11.28"
          enable-cache: true
          python-version: ${{ matrix.python-version }}

      - name: Install dependencies (frozen lockfile)
        run: uv sync --frozen --extra dev --extra llama

      - name: Verify lockfile is up to date
        run: uv lock --check

      - name: Ruff format check
        run: uv run ruff format --check src tests

      - name: Ruff lint
        run: uv run ruff check src tests

      - name: Protected artifacts and dataset checkout
        run: uv run pytest -q tests/integrity

      - name: Pytest
        run: uv run pytest -q

      # Blocking: every dependency except the optional llama extra must have no known
      # vulnerability.
      - name: Dependency audit (blocking; runtime, dev and models)
        run: |
          uv export --frozen --no-hashes --no-emit-project --extra dev --extra models -o audit-blocking.txt
          uv run pip-audit -r audit-blocking.txt --no-deps --disable-pip

      # Non-blocking and deliberately not suppressed: the llama extra pulls in diskcache 5.6.3
      # (PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v), which has no fixed release.
      - name: Dependency audit (all extras; known diskcache advisory)
        continue-on-error: true
        run: |
          uv export --frozen --no-hashes --no-emit-project --all-extras -o audit-full.txt
          uv run pip-audit -r audit-full.txt --no-deps --disable-pip
```

Notes:

- `0.11.28` is the uv version used locally for this verification. Pin whatever version the owner
  standardises on.
- **Local evidence for the two audit steps** (Windows, 2026-12-07):
  - the blocking set has 85 packages: "No known vulnerabilities found";
  - the full set reports only `diskcache 5.6.3` (PYSEC-2026-2447).
- A secret-scanning step (for example Gitleaks or TruffleHog) is recommended. It is **not**
  included above, because adding another third-party action needs its own SHA verification and
  approval.

## Applying it (done locally on 2026-12-08, except step 3)

1. Replace `.github/workflows/ci.yml` with the hardened workflow, and add
   `.github/scripts/audit_gate.py`.
2. Record both files in `authorized_changes` in `tests/integrity/protected_blobs.json`, in the same
   commit. Each entry needs the baseline blob (null for the new gate), the new blob
   (`git hash-object <path>`), the approval and the reason. The baseline `blobs` stay unchanged.
3. **Still to do:** push, and read the first run. Both matrix jobs must pass, and the all-extras
   audit must show the `diskcache` warning.
