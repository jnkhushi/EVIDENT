# Contributing to EVIDENT

EVIDENT measures how tool-using agents behave; its value depends on its evidence being exact. The
rules below exist to keep it that way.

## Ground rules

1. **Evidence before claims.** A change that says something is fixed, faster or safer needs a
   test, a measurement or another check that someone else can rerun. Record negative results as
   they are.
2. **Never edit recorded research artifacts.** Everything under `experiments/` and `data/`, plus
   `scripts/`, `.github/`, `pyproject.toml` and `uv.lock`, is covered by a byte-for-byte hash
   baseline (223 files in this repository, pinned by `tests/integrity/protected_blobs.json`).
   Changes to these need an explicit, separately reviewed decision. An approved change to
   protected configuration (never to `experiments/` or `data/`) is recorded in the manifest's
   `authorized_changes` in the same commit, with its baseline blob, new blob, approval and reason;
   the baseline `blobs` are never edited. `tests/integrity` fails on anything else.
   Phase 13 is a recorded **NO-GO**, and it stays one.
3. **Fixtures are not models.** The default `fixture` backend returns deterministic recorded
   responses. Nothing in code, UI or documentation may imply that it is live inference.
4. **Do not weaken tests or suppress findings.** A flaky test is investigated and fixed at its
   cause, not retried until it passes. `pip-audit` findings stay visible.
5. **No secrets in the repository.** `.env*`, `*.pem`, `*.key` and `.streamlit/secrets.toml` are
   git-ignored. Never commit keys, access codes, access-code hashes or personal data.

## Set up

Python 3.12 or 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --frozen --extra dev                  # development install, fixture backend only
uv sync --frozen --extra dev --extra llama    # same as CI; adds llama-cpp-python (and diskcache)
uv run evident-doctor                         # checks Python, dataset and optional model
```

The `llama` extra installs `diskcache 5.6.3`, which has an unfixed advisory (see
[`SECURITY.md`](SECURITY.md)). Leave it out unless you need local GGUF inference.

## Checks to run before proposing a change

These are the checks CI runs (`.github/workflows/ci.yml`):

```bash
uv lock --check
uv run ruff format --check src tests
uv run ruff check .
uv run pytest -q
```

Run the full suite **alone**: concurrent test processes compete for CPU and can make the
process-isolation tests slow. Some tests are platform-specific and skip elsewhere (POSIX file
modes, Windows Job Objects, the real-GGUF smoke test without a local model, and two tests that
need `openssl` on `PATH`). Report skips with their reasons (`pytest -rs`).

## Writing tests

- Bound every wait by a deadline tied to a real limit in the code (for example
  `tool_worker_startup_timeout_seconds`), not by a fixed short sleep or iteration count. Starting a
  SQL worker process took up to 3.3 s on a slow Windows laptop.
- Streamlit `AppTest.from_function` runs only the function's own source: define values inside the
  function, not in an enclosing scope.
- Security fixes come with a regression test that fails on the code before the fix.

## Commits

Small, logically grouped commits with a descriptive message. Never rewrite published history,
force-push, or move or delete tags.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Every lab run fails with `tool_policy` on Linux. | SQL workers start with `python -I`, which ignores `PYTHONPATH`. Install the package (`uv sync`) rather than running from `src/`. |
| Dataset loading fails with a SHA-256 mismatch in a Windows clone. | The three hash-verified files in `data/synthetic/` must keep their LF line endings; `.gitattributes` marks them `-text`. In a clone made before that file existed, delete those three files and run `git checkout HEAD -- data/synthetic`. Never edit the files. |
| `uv sync` removed `llama-cpp-python` or `huggingface-hub`. | `uv sync` removes extras you leave out. Repeat every extra you need on each sync. |
| Two TLS tests skip on Windows. | They need `openssl` on `PATH` (for example Git for Windows' `usr\bin`). |
| The lab says the API is unavailable. | The embedded API is health-checked for up to 90 s on start; after 3 restarts in 10 minutes it stops trying. Check the terminal output, then restart the launcher. |
| Port already in use. | `uv run python -m evident.lab --api-port 8010 --ui-port 8511`. |
| A run stays `running` for several seconds on Windows. | The first run starts a SQL worker process (1–3 s on slow machines). Later runs reuse it unless the idle timeout has stopped it. |
| Real-model runs are refused. | The `production` profile refuses the `llama` and `fixture` backends by design. |

More: [`docs/development/KNOWN_ISSUES.md`](docs/development/KNOWN_ISSUES.md).
