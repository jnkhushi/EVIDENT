# Stage 0 completion report — engineering quality gates

Date: 2026-11-29
Scope: Stage 0 only (CI + README + advisory verification). No application source code was modified. Phases 10–13 data/results/manifests/reports/hashes untouched. `.cache`, `.dc`, `.venv` preserved. No git init, no commit/push, no model downloads.

## 1. Changes made
- **Added** `.github/workflows/ci.yml`: matrix Python 3.12/3.13; `uv sync --frozen --extra dev --extra llama`; `uv lock --check`; `ruff format --check src tests`; `ruff check src tests`; `pytest -q`; `pip-audit` (non-blocking, surfaces the known advisory).
- **Updated** `README.md`: actual architecture, capabilities, Phase 10–13 findings (Phase 13 NO-GO), security limitations, and links to `docs/product/`, `docs/research/`, `docs/development/`. No production-readiness or security-clearance claims.
- **Created** this report.

## 2. Validation results

| Check | Command | Result |
|---|---|---|
| Ruff format | `ruff format --check src tests` | **PASS** — 56 files already formatted |
| Ruff lint | `ruff check src tests` | **PASS** — All checks passed |
| Lockfile | `uv lock --check` | **PASS** — 88 packages resolved, up to date |
| Tests | `pytest -q` | **PASS** — 99 passed, 1 warning (known Starlette/httpx deprecation) |
| Dependency audit | `pip-audit --format json` | **FAIL (expected)** — 2 findings in 1 package: `diskcache 5.6.3` / PYSEC-2026-2447, `fix_versions: []` |
| CI YAML structure | `yaml.safe_load` | **PASS** — 1 job `quality`, 8 steps, matrix 3.12/3.13 |

## 3. diskcache advisory (PYSEC-2026-2447) — verified, unresolved
- Installed: `diskcache 5.6.3`, required by `llama-cpp-python 0.3.38` (`pip show` confirms `Required-by: llama_cpp_python`).
- PyPI query (`pip index versions diskcache`): latest is **5.6.3**; **no patched release exists**. All listed versions ≤ 5.6.3 are affected per the advisory.
- Decision: **do not upgrade/change constraints** (no fix available; would not help). Reported as an open **security blocker**. The CI audit step is intentionally `continue-on-error` so the finding is surfaced on every run rather than silently suppressed or hard-failing. EVIDENT remains **NOT SECURITY-CLEARED**.

## 4. Git status
- **NOT INITIALIZED.** No `.git` directory; `git` is not installed on the host PATH. Per constraints, git was not initialized or installed.
- Proposed approach (for user approval, not executed): when ready, `git init`, add a `.gitignore` (`.venv/`, `.cache/`, `.dc/`, caches, `dist/`, `var/`), and make one baseline commit; then push to a remote to activate the CI workflow. CI is written to run on `push`/`pull_request` once a remote exists.

## 5. Unverified / not run
- **CI not executed**: no git remote / no GitHub Actions run on this host. The workflow is structurally valid but has not been exercised end-to-end.
- **Docker/Compose**: not run (Docker unavailable on host) — unchanged from prior status.
- **Llama test**: runs locally (model present, passed within the 99); in CI it `pytest.skip`s when no GGUF is present.
- **pip-audit in CI**: will report (exit 1) but not block, by design.

## 6. Preservation confirmation
- No files under `src/` modified (40 Python files, unchanged).
- No Phase 10–13 result, manifest, report, or hash modified.
- `.cache`, `.dc`, `.venv`, `dist`, caches left in place.
- No commit, push, branch, or history operation performed.

## 7. Stage 0 exit criteria
- [x] CI workflow defined and structurally valid.
- [x] Ruff format + lint pass.
- [x] `uv lock --check` passes.
- [x] Full pytest passes.
- [x] Dependency audit runs and surfaces the advisory.
- [x] README reflects architecture, findings, Phase 13 NO-GO, and security status; links `docs/product/`.
- [x] No unsupported production/security claims.
- [ ] CI executed on a remote (blocked: no git/remote) — **NOT VERIFIED**.

Stage 0 is complete except for end-to-end CI execution, which requires a git remote (not authorized). Stopping here; Stage 1 not started.