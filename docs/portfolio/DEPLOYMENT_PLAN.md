# EVIDENT — deployment plan for a portfolio demo

Date: 2026-12-05 · Assessed state: branch `hardening/v0.2.0` at `75bce6c`; **updated
2026-12-05** for `f906e2a` after prerequisite P1 (Linux verification) was run locally (§6).
Inputs: the code at that commit (read, not run), [`final_hardening_assessment.md`](../production/final_hardening_assessment.md),
and official hosting pages read on 2026-12-05 (sources at the end). Hosting facts were not
re-checked for this update.

**Decision: NO-GO to deploy today. A restricted public demo is feasible after the prerequisites in
§6. Production deployment: NO-GO (not approved).**

Nothing has been deployed, no account was created, and no key was requested or stored.

> **Update (interactive lab):** the public deployment path for the interactive Reliability Lab
> (Streamlit Community Cloud, access-code gate, embedded loopback API) is described and tested in
> [`PUBLIC_DEPLOYMENT.md`](PUBLIC_DEPLOYMENT.md). It supersedes the container approach below for
> the lab; this plan is otherwise kept as written.

---

## 0. What the application actually is (checked in code)

| Question | Finding | Where |
|---|---|---|
| Entry points | `evident-api` → `evident.api.main:main` (Uvicorn); `evident-dashboard` → `evident.dashboard:run` (Streamlit); also `evident-experiment` and `evident-doctor` | `pyproject.toml` `[project.scripts]` |
| Frontend | Streamlit (server-side Python) with three tabs: Investigation, Experiment results, Execution traces. **No static or JavaScript frontend.** | `src/evident/dashboard.py` |
| How the dashboard reaches the API | Server-side `httpx` calls to `EVIDENT_API_URL` (default `http://127.0.0.1:8000`), sending `EVIDENT_API_KEY` from the server's environment. **The key never reaches the browser.** | `dashboard.py:25–50` |
| What visitors can enter | Scenario (a dropdown of fixed synthetic scenarios), arm (a dropdown), seed (a number), and a run ID for trace lookup. **No free text, no SQL, no uploads.** | `dashboard.py:59–71, 379` |
| Uploads | **None.** No upload endpoint (`UploadFile` absent) and no Streamlit `file_uploader`. | grep of `src/` |
| API surface | `/v1/health`, `/arms`, `/scenarios`, `/investigate`, `/investigate_query`, `/query` (**arbitrary policy-checked SQL**), `/runs` (create, poll, cancel), `/runs/{id}/trace`, plus legacy routes | `src/evident/api/v1.py` |
| Models | `fixture` (default; deterministic canned responses, no model), `llama` (local GGUF via llama.cpp, CPU; `models/` is not in the repository and needs a download), `ollama` (HTTP to an Ollama server). **No hosted-LLM-API backend exists.** | `config/settings.py`, `inference/backends.py` |
| Embeddings | **None.** There is no embedding dependency or code. | `pyproject.toml`, grep |
| GPU | **Not needed.** Everything is CPU; the fixture backend needs no model at all. | settings, README |
| Storage | DuckDB file (`EVIDENT_DB_PATH`, default `var/evident.duckdb`), built from `data/synthetic` at start-up. Traces as local JSON (`var/traces`, retention 7 days / 1,000 files by default). Experiment results read from `experiments/results`. | `settings.py`, `api/main.py:319–320` |
| Persistence of visitor activity | Runs are in memory (TTL 3,600 s). Traces are written to local disk until retention removes them. Visitor input is limited to scenario, arm, seed and run ID. | `settings.py`, `observability/traces.py` |
| Authentication | API key auth is optional (off by default on loopback). The production profile requires digests. **The dashboard has no authentication of its own**; every visitor acts with the dashboard's single key, so all visitors share one principal. | `api/security.py`, threat model |
| Rate limiting | In the API only, in memory, per identity (key or client address); off by default. **None in the dashboard.** A single API process. | `settings.py`, `security.py` |
| Can UI and API be deployed separately? | Technically yes (`EVIDENT_API_URL`). **Not recommended:** it would expose the API, including `/v1/query`, on the internet. | — |
| Production profile and demo | The production profile **refuses the `fixture` backend** and `llama`, which leaves only the unverified `ollama`. A fixture-based demo therefore runs in the **development** profile. | `security.py` (Stage 3C) |
| Existing container | `Dockerfile` runs only `evident-api` on `0.0.0.0` with no keys, so **it refuses to start** (Phase 0 finding D1). It also runs as root, ignores `uv.lock`, and does not copy `experiments/results`. Never built. | `Dockerfile`, Phase 0 report |

## 1. Recommended architecture

**A single container, with only the dashboard exposed.**

```
 Internet ──HTTPS (platform)──► Streamlit dashboard :7860 (public, read-only demo UI)
                                    │  server-side httpx, key from a platform secret
                                    ▼
                                 EVIDENT API on 127.0.0.1:8000 (never exposed)
                                    ├─► SQL tool (fixed scenario queries only; no visitor SQL)
                                    ├─► fixture backend (deterministic, no model, no GPU)
                                    └─► DuckDB + traces in ephemeral container storage
```

Why this shape:
- Visitors can only pick fixed synthetic scenarios. They can never reach `/v1/query` or any API
  route directly.
- No key goes to the browser.
- Ephemeral disk is enough: the database is rebuilt from `data/synthetic` at each start.
- No GPU, no model download, no paid LLM API.

**Primary host: Hugging Face Spaces, Docker SDK, on CPU Basic (2 vCPU, 16 GB RAM).**
- It is familiar to ML recruiters and gives ample memory.
- Secrets are environment variables, and there is a single exposed port (`app_port`, default 7860),
  which matches the dashboard-only design.
- **Cost:** a Docker Space needs a paid plan, PRO at $9/month (official docs and pricing page).
- **Behaviour:** the Space sleeps when unused (first visit after sleep is slow), and the disk is not
  persistent (acceptable here).

**Fallback: Railway, Hobby plan** ($5/month including $5 of usage, always-on according to the
pricing page).
- The usage-based compute rate for this container was **not verified**, so set a usage limit.
- Render is more predictable but dearer for enough memory: its 1 CPU / 2 GB instance is
  $25/month, and its $7/month instance has only 512 MB.

**Real-model output in the public demo: not recommended now.**
- `llama` carries the diskcache advisory and cannot be interrupted. On 2 vCPU it would also be slow:
  Phase 13 measured 26–36 s per unit for a 1.5B model on the development laptop.
- A hosted LLM API would need a new backend (new feature work), per-token costs (not assessed here)
  and a key held only as a server-side secret, never in the dashboard's browser code.
- For a portfolio demo, link the published real-model experiment reports instead of serving a live
  model.

## 2. Hosting comparison

Facts are from the official pages read on 2026-12-05 unless marked; "not verified" means no
official confirmation was obtained.

| | Hugging Face Spaces (Docker) | Render | Railway | Google Cloud Run | Low-cost VPS (Hetzner) | Static frontend + separate API |
|---|---|---|---|---|---|---|
| Runtime | Any Docker image; Python 3.12 OK | Python or Docker (paid "Custom Docker containers"; Docker on the free plan not stated) | Docker / Nixpacks (not re-verified) | Containers | Full control | **Not supported by the architecture**: there is no static frontend; it would be new work |
| CPU / RAM | CPU Basic: 2 vCPU, 16 GB | Free: 0.1 CPU / 512 MB; $7: 512 MB; $25: 1 CPU / 2 GB | Free: up to 1 vCPU / 0.5 GB per service; Hobby: up to 48 vCPU / 48 GB | Configurable (rates not retrieved officially) | Smallest listed: 1 vCPU / 1 GB / 20 GB (CPX02), **shown as unavailable** | — |
| Fits EVIDENT? | Yes (memory ample) | Free and $7: **likely too small** (FastAPI, Streamlit, DuckDB and pandas/pyarrow in 512 MB; not measured) | Free: likely too small; Hobby: yes | Probably; not assessed in depth | Yes, at 2 GB or more | — |
| Persistent storage | No (disk lost on restart; buckets optional) | Free: ephemeral, no disks | Not verified | Ephemeral by default | Yes | — |
| Sleep / cold start | Sleeps when unused (timeout not stated in docs) | Free spins down after 15 min; about 1 min to spin up | Free: sleeps after 5–10 min; Hobby: always-on | Scales to zero (secondary sources) | Always on | — |
| Secrets | Environment variables (runtime), `/run/secrets` (build) | Platform env vars | Platform env vars | Secret Manager / env | You manage them | API key could not live in browser code |
| Cost | **PRO $9/month** needed for a Docker Space | Free (limited) / $7 / $25 per month | Free $0 (credit amount conflicts between sources, see note) / Hobby $5 including $5 usage | Free tier per secondary sources only; official page not retrieved | CPX02 from €5.49/month excluding VAT, **currently unavailable** | — |
| Abuse risk | Public URL; platform HTTPS; no built-in per-visitor limits | Same | Same | Same; can bill beyond the free tier | Highest: you patch and firewall the host yourself | Highest: the API is exposed publicly |
| Maintenance | Low | Low | Low | Medium (billing account, IAM) | **High** (against your stated goal) | Medium–high |

Railway note: the official pricing page as read lists Free at "$0/month with $5 of monthly usage
credits". A third-party summary in the search results said $1/month. **This is unresolved**; check
railway.com/pricing before relying on it.

## 3. Estimated operating cost (only where verified)

| Option | Monthly cost | Basis |
|---|---|---|
| **HF Spaces (primary)** | **$9** (PRO) | Official docs: Docker Spaces "require a paid plan to create: PRO". Official pricing: $9/month. CPU Basic hardware: free. |
| Railway Hobby (fallback) | **$5 minimum**, including $5 usage. Overage for an always-on container of about 1–2 GB is **not verified**. | Official pricing page |
| Render 1 CPU / 2 GB | $25 | Official pricing page |
| Cloud Run | **Not verified** (the official page could not be read; secondary sources describe a free tier) | — |
| Hetzner VPS | from €5.49 excluding VAT, **if available** | Official page (marked unavailable) |
| Hosted LLM API | Not applicable (no such backend; not recommended) | — |

The container's memory and CPU use were **never measured**: measuring them is prerequisite P3.

## 4. Environment and configuration for the demo (development profile)

| Variable | Demo value | Reason |
|---|---|---|
| `EVIDENT_ENV` | `development` | Production refuses `fixture`. **The demo is not a production deployment and must not be described as one.** |
| `EVIDENT_API_HOST` / `EVIDENT_API_PORT` | `127.0.0.1` / `8000` | The API is never exposed |
| `EVIDENT_BACKEND` | `fixture` | No model, no GPU, deterministic |
| `EVIDENT_API_KEY_SHA256` (API) + `EVIDENT_API_KEY` (dashboard) | Digest in a platform secret; the matching key in a dashboard secret | Defence in depth on loopback. Both are server-side only. Generate with `python -m evident.api.keys new`, by the owner, locally. |
| `EVIDENT_API_DOCS_ENABLED` | `false` | No API docs |
| `EVIDENT_RATE_LIMIT_PER_MINUTE` | e.g. `60` | All visitors share one identity, so this is a **global** cap (protects the host, not fairness) |
| `EVIDENT_JOB_MAX_CONCURRENT` / `EVIDENT_JOB_QUEUE_LIMIT` | e.g. `2` / `4` | Bound concurrent work |
| `EVIDENT_TOOL_MAX_CONCURRENT` | e.g. `2` | Bounds the number of worker processes |
| `EVIDENT_TOOL_ISOLATION` | `process`, **confirmed in the demo container** during P3 and the smoke tests; otherwise `thread` | P1 passed locally on Linux under WSL 2 at `f906e2a` (§6), but not yet in the container or on the host. Visitors cannot submit SQL, so thread mode remains an acceptable demo fallback. |
| `EVIDENT_DB_PATH`, `EVIDENT_TRACE_STORE_DIR` | under `/tmp` | Writable ephemeral paths for a non-root user |
| `EVIDENT_TRACE_RETENTION_SECONDS` / `EVIDENT_TRACE_RETENTION_FILES` | e.g. `86400` / `200` | Short retention |
| `EVIDENT_RESULTS_DIR` | a copied, reviewed subset of `experiments/results`, or leave the tab empty | Fixes D6; review the content first (P5) |
| `EVIDENT_DASHBOARD_HOST` / `EVIDENT_DASHBOARD_PORT` / `EVIDENT_API_URL` | `0.0.0.0` / `7860` / `http://127.0.0.1:8000` | Only the dashboard is public |

## 5. Security restrictions for a public demo

**Disable or restrict:**
- **No public API.** Do not expose port 8000 or the `/v1/query` SQL endpoint, and keep API docs off.
- **Fixture backend only.** No llama, because of the diskcache advisory and because it cannot be
  interrupted. No live Ollama. No hosted LLM key.
- **Label it honestly.** The Space card, and ideally a dashboard banner, must say that answers come
  from a deterministic fixture backend, not a live model. Otherwise the demo misrepresents what
  visitors see.
- **No uploads, no free-text inputs.** This is already the case; keep it.
- Bound concurrency, queue and rate limit as in §4. Use short trace retention and no persistent
  disk.
- **Trace lookup:** all visitors share one principal, so anyone with a run ID can view that run's
  trace. Run IDs are random, and traces contain only synthetic data. Disclose this; do not add real
  data.

**Published content.** A public Space publishes its files. Include only:
- `src/`;
- `data/synthetic/`;
- the demo container files;
- a **reviewed** subset of `experiments/results`.

Exclude `experiments/revisions/` (the DiagChain archive, derived outputs and local paths), and push
from a fresh export, **not** this repository's history (owner e-mail in commit metadata).

## 6. Deployment sequence

Prerequisites. Each one needs separate owner approval. None was done in the original assessment;
P1 has since been run locally (below).

1. **P1 — Linux verification.** Run the test suite on Linux, through CI after an authorised push or
   in a local Linux container. Record the POSIX results exactly. If process isolation fails, use
   thread mode for the demo and record why.
   **Status: done locally, not in CI.** Run with owner approval on Linux under WSL 2 (Ubuntu 26.04)
   on the development laptop, not in a container:
   - At `75bce6c` the worker paths failed (process mode 26 failed, thread mode 12 failed). Two
     defects were found: the parent-death signal was tied to the short-lived thread that started a
     worker, and `RLIMIT_AS` at the 1 GiB default stopped workers before they were ready.
   - `f906e2a` fixed both: workers are launched from one long-lived thread, and the memory cap is
     `RLIMIT_DATA` at the same configured value. Windows Job Object enforcement is unchanged.
     SQL timestamps are now canonical UTC (`+00:00`) in both isolation modes.
   - At `f906e2a`: Linux 491 passed, 2 skipped, 0 failed in each isolation mode; Windows 487
     passed, 6 skipped, 0 failed. The 5 POSIX secret-file permission tests and the parent-death
     test pass on Linux.
   - `test_shutdown_does_not_close_backend_with_active_inference` remains intermittently
     timing-sensitive in process mode on both platforms: its 2-second wait includes the first
     worker's start-up. No product defect was established, and shutdown behaviour is not fully
     verified.
   - macOS is untested. The demo container has not been built, so process isolation inside it is
     still to be confirmed in P3.
2. **P2 — Demo container.** Write a new demo Dockerfile and a small launcher that starts the API on
   loopback, waits for `/health`, then starts Streamlit on 7860. It should run as non-root, install
   from `uv.lock` (`uv sync --frozen`, no `llama` extra), and use a digest-pinned base image. The
   existing `Dockerfile` stays untouched; it is a separate file, kept in a deployment export.
3. **P3 — Measure resources.** Build and run the container locally (needs Docker), and record peak
   RAM and start-up time under a few concurrent investigations.
4. **P4 — Honest labelling.** Write the Space card text, and optionally a dashboard banner (a small
   code change, approved separately), stating the fixture backend, synthetic data and "not
   production".
5. **P5 — Content review.** Check every file to be published for personal data, local paths and
   third-party material. Get the owner's decision on licensing for anything beyond `src/` and
   `data/synthetic/`.

Deployment, after P1–P5 and explicit owner approval:

6. The owner creates the HF account, buys PRO and creates a **private** Space first (Docker SDK).
7. Add the secrets (digest and key) in the Space settings. They never go in files.
8. Push the fresh export to the Space. Build, then run the smoke tests (§7) while the Space is
   private.
9. Make the Space public only after the smoke tests pass, then link it from the portfolio.

## 7. Smoke tests and rollback

**Smoke tests**, run while the Space is private and again after it goes public:
- The dashboard loads; the scenario dropdown lists the synthetic scenarios.
- Each of the 4 arms returns a result for one scenario.
- The Experiment results tab shows the reviewed runs, or a clear empty state.
- Trace lookup works for a fresh run ID and gives a clean error for an unknown one.
- From outside, only the dashboard is reachable: no port 8000, no `/docs`, no `/v1/*` routes.
- After a restart (ephemeral disk), the dashboard works again with no manual steps.
- The logs contain no key and no digest file contents.
- Ten rapid investigations: bounded responses (`503`/`429` as designed), no crash, memory within the
  limit measured in P3.

**Rollback:**
- **Immediate:** set the Space to private, or pause it, in its settings.
- **Revert:** the Space is a git repository, so reset it to the last good commit.
- **Remove:** delete the Space.
- **Keys:** rotate the demo key (new digest secret) after any suspected leak. The demo key protects
  only the loopback API and grants no access to anything else.

## 8. Blockers

**For a restricted public demo** (all must be resolved before going public):

| # | Blocker | Resolution |
|---|---|---|
| D-1 | **No working container**: the shipped Dockerfile refuses to start (D1), runs as root, ignores the lockfile, and lacks results | P2, P3 |
| D-2 | **Linux behaviour verified only locally**: the POSIX paths pass under WSL 2 at `f906e2a` (P1), but not yet in the demo container | Confirm in P3 and the smoke tests (or thread mode, documented) |
| D-3 | **Honest labelling**: fixture output could be mistaken for model output | P4 |
| D-4 | **Published-content review**: licensing of third-party-derived files; owner e-mail in git history; local paths in experiment files | P5; fresh export only |
| D-5 | **Abuse controls**: no per-visitor rate limit in Streamlit, only a global API cap; the dashboard has no authentication | Accept for a fixture-only, synthetic-data demo with §4 limits; disclose |

**For production deployment** (not approved; out of scope for the demo):
- the diskcache advisory, so pip-audit does not pass;
- no live-verified model backend;
- Linux verification in CI and on a production host (only local WSL 2 runs so far); macOS
  untested;
- the intermittent, timing-sensitive shutdown test (shutdown behaviour not fully verified);
- TLS only through `main()`;
- no key expiry, scopes or audit; no RBAC;
- in-memory jobs and rate limiting, and a single process;
- the SQL worker is not a sandbox;
- trace-content review and retention, and backups;
- the Docker hardening gaps (D1–D6), and CI action pinning;
- licensing and history privacy, for any public source release;
- **no independent security review**, and no load or soak test.

Document privacy and retention is a production concern only if uploads or real data are ever
added. They do not exist today, and the demo must keep it that way.

## 9. Go / no-go

| Target | Decision |
|---|---|
| Production deployment | **NO-GO.** Not approved. Blockers in §8. |
| Public portfolio demo, today | **NO-GO.** No working container, Linux verified only locally (not in a container), published content not reviewed. |
| Restricted public demo (HF Space, fixture backend, dashboard-only, API on loopback, synthetic data) | **Conditional GO** after P2–P5 pass (P1 done locally) and the owner approves each step and the publication itself |

The architecture **does** support a safe, restricted demo, because visitors cannot upload, type SQL
or reach the API. The current packaging does not support it yet.

## Sources (read 2026-12-05)

- Hugging Face Spaces overview: https://huggingface.co/docs/hub/spaces-overview
- Hugging Face Docker Spaces: https://huggingface.co/docs/hub/spaces-sdks-docker
- Hugging Face pricing: https://huggingface.co/pricing
- Render free tier: https://render.com/docs/free
- Render pricing: https://render.com/pricing
- Railway pricing: https://railway.com/pricing
- Google Cloud Run pricing: https://cloud.google.com/run/pricing (content could not be retrieved;
  no Cloud Run figure in this plan is officially verified)
- Hetzner Cloud: https://www.hetzner.com/cloud and https://www.hetzner.com/cloud/regular-performance/
