# EVIDENT — Phase 0 baseline report

Date: 2026-12-04 · Baseline: `2724568843925459939136fd084df9605620e9cf` (tag `v0.1.0`)
Mode: read-only. No repository file, branch, tag, config or remote was changed.
This is a self-assessment by the implementing agent, **not** an independent audit.

## 1. Git and repository protection

| Check | Result |
|---|---|
| Repository root | the EVIDENT project folder (local absolute path omitted) |
| Branch / HEAD | `main` / `2724568843925459939136fd084df9605620e9cf` |
| Remote | `origin` → private GitHub repository (fetch + push, HTTPS) |
| Live remote refs (`ls-remote`) | `HEAD` and `refs/heads/main` = `2724568…`; `refs/tags/v0.1.0` = `a5f61fa…`, peeled `^{}` = `2724568…` |
| Local vs `origin/main` | 0 ahead, 0 behind |
| Tags | only `v0.1.0`; annotated (type `tag`), object `a5f61fa9a1cb04c72049e29881a1bd6964c028c8` → `2724568…` ✔ |
| Other refs | `refs/heads/main`, `refs/remotes/origin/{HEAD,main}`, `refs/tags/v0.1.0` — nothing else |
| Working tree | clean (`git status --porcelain` empty); no stash |
| History | 20 commits reachable from all refs; `git fsck` exit 0 |

## 2. Inventory (tracked files at HEAD: 368)

| Area | Files | Notes |
|---|---|---|
| `src/` | 57 | `evident` package: agents, api, config, evaluation, evidence, inference, ingestion, reliability, storage, verification, sdk, dashboard |
| `tests/` | 38 | unit, integration, security |
| `docs/` | 41 | product, development, research docs; 4 demo PNGs |
| `experiments/` | 215 | **protected**; results, revisions/phase11–13, 2 zip archives |
| `data/` | 4 | **protected**; synthetic `manifest.json`, `scenarios.json`, `security.jsonl`, `sql.jsonl` |
| `scripts/` | 2 | `build_dataset_manifest.py`, `download_model.py` |
| `.github/workflows/ci.yml` | 1 | protected |
| Root | `pyproject.toml`, `uv.lock`, `Dockerfile`, `compose.yaml`, `.dockerignore`, `.env.example`, `.gitignore`, `README.md`, `LICENSE` (MIT, "EVIDENT contributors"), `THIRD_PARTY_NOTICES.md` (draft) | |

**Dependencies.** Python `>=3.12,<3.14`; 14 runtime deps; extras `dev`, `llama` (`llama-cpp-python>=0.3,<0.4` from an explicit CPU wheel index), `models` (`huggingface-hub`). `uv.lock` resolves 88 packages. Local venv: Python 3.12.13, fastapi 0.165.0, starlette 1.10.0, uvicorn 0.55.0, pydantic 2.14.4, pydantic-settings 2.16.3, duckdb 1.5.6, streamlit 1.67.0, httpx 0.29.0, llama_cpp_python 0.3.38, diskcache 5.6.3.

**Third-party archives.**
- `experiments/revisions/phase11/reference/diagchain/source.zip` — 11,376,423 bytes, sha256 `527944aa2ed40c5f529009095011c7baec10dc66396b7b8838d0935760927d3f`. Present in history; licensing/attribution unresolved.
- `experiments/revisions/phase12/artifacts/pre_integration_source.zip` — sha256 `0efd8225a33dfb3a4800d383b973a6830ee576eaef267aaa903f454cccab1a1d`. Content not yet characterised (Phase 8).

**CI (`ci.yml`).** `permissions: contents: read` (least privilege ✔). Actions pinned by tag, not commit SHA (`actions/checkout@v4`, `astral-sh/setup-uv@v5`) — supply-chain gap; both emit Node.js 20 deprecation warnings. pip-audit step is `continue-on-error`.

**Docker assets (static inspection only — Docker is not installed on this host).**
- D1 **The shipped image cannot start the API as configured.** The Dockerfile and compose set `EVIDENT_API_HOST=0.0.0.0` with no `EVIDENT_API_KEYS`. Evaluating that exact environment against `validate_security_config` (no server started, no port bound) gives: `ConfigurationError: refusing to bind to a non-loopback interface '0.0.0.0' without API authentication configured`. The compose healthcheck would therefore never pass and the dashboard (which `depends_on` a healthy API) would not start. Verified at the guard level, not by running a container.
- D2 Runs as root (no `USER`).
- D3 `pip install .` resolves dependencies at build time and ignores `uv.lock` — builds are not pinned or reproducible.
- D4 Base image `python:3.12-slim` is tag-pinned, not digest-pinned.
- D5 No image `HEALTHCHECK`, no resource limits, no read-only filesystem.
- D6 The dashboard service points `EVIDENT_RESULTS_DIR` at `/app/experiments/results`, which the image does not copy.

## 3. Protected artifacts and hashes

SHA-256 manifest of every tracked file under `experiments/`, `data/`, `.github/`, `scripts/`, plus `pyproject.toml` and `uv.lock`: **224 files**, aggregate sha256 `d854b62ea10efafb1eb3a707843155208a81db05f6e9c2ab574eee85434b032e` (the full per-file list was kept in local scratch storage and is not committed; it can be regenerated from the files at `2724568`).

| Item | Hash |
|---|---|
| Git tree `experiments/` at HEAD and at `v0.1.0` | `e454e39a2bc86632423847f1eeca3f1769537319` (identical) |
| Git tree `data/` at HEAD | `24f436513147438a93c38f2f879b521c3ecbf825` |
| `uv.lock` | `31496354b04ca30594bec4a26ec43a69170b69c2088269457ff4ce69fa006f9f` |
| `pyproject.toml` | `ed8b8d2b4b591f865a7e57cc31aa31ab9dfbf6f24ef4036547f56f9a43d0600d` |

17 run/scenario/analysis manifests exist under `data/` and `experiments/` (phase 11, 12, 13 and the five early `experiments/results/` runs). These are the reference for detecting any later change.

## 4. Sensitive-data scan — working tree **and full history**

Method: every blob reachable from any ref (455 blobs, 20 commits), plus every member of every zip blob (1,699 members), scanned with regular expressions for e-mail addresses, Windows/POSIX absolute and user-home paths, IPv4 strings (classified by range), and token formats (AWS, GitHub, OpenAI-style `sk-`, Hugging Face, Slack, PEM private keys, JWTs, quoted secret assignments). Commit, committer and tagger metadata scanned separately. Values below are masked.

**Limits:** a regex scan, not a dedicated secret scanner (gitleaks/trufflehog are not installed); binary-encoded or obfuscated secrets would not be found; IPv4 matches include version-like strings that happen to be valid addresses.

| Category | Finding | Where |
|---|---|---|
| Owner's personal e-mail in **metadata** | **All 20 commits (author and committer) and the `v0.1.0` tagger** | Git metadata — removable only by rewriting history, which is forbidden |
| Owner's personal e-mail in file content | 0 files, 0 commit messages | — |
| Other e-mail-like strings | 82 distinct, all on `*.alpineskihouse.co` subdomains | only inside DiagChain `source.zip` (107 members); none elsewhere. The domain appears to be a fictitious sample-company domain; not verified |
| Token/key formats (AWS, GitHub, `sk-`, HF, Slack, PEM, JWT) | **none found** anywhere in history or archives | — |
| Quoted secret assignments | 2, both dummy test keys | `tests/integration/test_api_v1_contract.py`, `tests/unit/test_sdk.py` |
| Local absolute paths (this machine) | 36 protected files at HEAD | 35 under `experiments/revisions/`, 1 under `experiments/artifacts/` |
| Local Windows account name | 1 protected file | `experiments/revisions/phase11/artifacts/final_checks.json` |
| Local paths, history only | 4 docs (clean at HEAD, present in older blobs) | `PROGRESS.md`, `stage3_1_remediation_report.md`, `stage4_1_completion_report.md`, `stage4_architecture_and_implementation_plan.md` |
| Third-party user paths (`c:\users\…`) | 39 distinct | inside DiagChain archive (93 members) + 1 non-archive hit |
| IPv4 public-range | 79 distinct | DiagChain archive (152 members); `1.1.1.1`/`2.2.2.2` as test fixtures in `tests/security/test_api_hardening.py` |
| IPv4 private / reserved / loopback / unspecified | 37 / 5 / 2 / 1 distinct | mostly the archive; loopback/`0.0.0.0` in code, docs, compose |

## 5. Test and security baseline (local, this machine)

| Command | Result |
|---|---|
| `pytest -q` | **347 passed**, 1 warning (Starlette/httpx deprecation), 64.1 s |
| `ruff format --check src tests` | 94 files already formatted, exit 0 |
| `ruff check src tests` | All checks passed, exit 0 |
| `uv lock --check` | Resolved 88 packages, exit 0 |
| `pip-audit` | **exit 1** — diskcache 5.6.3, PYSEC-2026-2447 (listed twice), no fix version. **Did not pass.** |
| Docker / Compose | not available on host; not run |
| CI (from 2026-12-03/04 records) | run #9 on `2724568`: success; 346 passed + 1 skipped per Python version; pip-audit non-blocking, exit 1 |

**Security posture at baseline (from code and records):** authentication off by default (guard refuses non-loopback without keys); no TLS, no RBAC; API keys only from environment, no rotation/revocation workflow; in-memory, single-process rate limiting and job state; cooperative timeouts (a blocking model/tool call cannot be killed); no process isolation or sandbox; diskcache advisory open (unreachable through EVIDENT code paths per the fail-closed guard, not resolved). No `subprocess`, `os.system`, `eval`/`exec`, `pickle`, `yaml.load` or `extractall` in `src/` (grep).

## 6. Structural blockers identified now

1. **Public release of this repository's history cannot be cleared under the program's own rules.** The owner's personal e-mail is in all 20 commits and the `v0.1.0` tagger, and the DiagChain archive (unresolved licence, third-party paths and e-mail-like strings) is in history. Rules 8 and 14 forbid rewriting history or replacing `v0.1.0`. The only compatible route is publishing a **separate** repository with fresh history from a cleaned tree, which needs explicit owner approval and a decision on whether to keep, replace or remove the archive.
2. **Production readiness needs things this machine cannot provide:** a container runtime (Docker absent), a production-like host for load/soak testing, an independent security reviewer and a qualified legal reviewer. These must be named external dependencies, not simulated.
3. **diskcache:** pip-audit reports no fixed version; resolution must be checked against authoritative sources in Phase 1 (removal of `llama-cpp-python`'s dependency path, an alternative, or documented residual risk).

## 7. Status

- **Production readiness: NOT READY.**
- **Public release: NOT CLEARED.**
- NOT SECURITY-CLEARED · NOT PRODUCTION-APPROVED · Phase 13 remains NO-GO.
