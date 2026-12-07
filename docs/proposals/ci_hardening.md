# Proposal: CI supply-chain hardening (not applied)

Status: **proposed, needs the owner's approval.** `.github/` is a protected path, and its blob is
pinned in `tests/integrity/protected_blobs.json`. Applying this proposal changes that blob, so the
manifest entry must be updated in the same commit, with the approval recorded.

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

## Proposed workflow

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

## Applying it

1. Replace `.github/workflows/ci.yml` with the workflow above.
2. Update the `.github/workflows/ci.yml` entry in `tests/integrity/protected_blobs.json` to the new
   blob ID (`git hash-object .github/workflows/ci.yml`). Commit both together, and record the
   approval in the commit message.
3. Push and read the first run. Both jobs must pass. The second audit step must still show the
   `diskcache` advisory.
