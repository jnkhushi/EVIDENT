# EVIDENT demo walkthrough

This walkthrough runs EVIDENT end to end on one machine with the default `fixture` backend: the API, the Python SDK, and the Streamlit dashboard. It needs no model download and no network access after installation.

> **What the fixture backend is.** The `fixture` backend returns deterministic, scripted generations. Every number on this page (coverage, attribution, token counts, durations) comes from that fixture, **not from a language model**. The demo shows how the platform executes, verifies, traces and reports a run. It is not evidence of model reliability. For the research results, which are negative (Phase 13 was NO-GO), see the [README](../README.md#experimental-findings-summary).

The screenshots were captured on 2026-12-02 from a local run on Windows (headless Edge, 1440 px wide). Run IDs, execution IDs and timestamps differ on every run.

## 1. Install

Python 3.12 or 3.13 and [uv](https://docs.astral.sh/uv/).

```bash
git clone <URL of this repository> EVIDENT
cd EVIDENT
uv sync --extra dev --extra llama   # same install as CI; llama pulls in diskcache (see SECURITY.md)
uv run evident-doctor               # checks Python, dataset, optional model
```

## 2. Start the API and the dashboard

In two terminals:

```bash
uv run evident-api          # http://127.0.0.1:8000  (OpenAPI docs at /docs)
uv run evident-dashboard    # http://127.0.0.1:8501
```

Both bind to loopback. Authentication is off by default. To turn it on, set `EVIDENT_API_KEYS` for the API and `EVIDENT_API_KEY` for the dashboard (see [`api_reference.md`](api_reference.md#configuration)).

## 3. Drive the API with the SDK

With `evident-api` running, save this as `demo_flow.py` and run `uv run python demo_flow.py`:

```python
import time

from evident.sdk import EvidentAPIError, EvidentClient

with EvidentClient("http://127.0.0.1:8000") as client:
    print("health:", client.get_health())
    for s in client.get_scenarios():
        print(f"  {s['scenario_id']:<22} {s['domain']:<9} evidence={s['evidence_count']}")

    # 1. Synchronous investigation
    result = client.investigate("sec-credential-task", arm="coverage_verification")
    m = result["metrics"]
    print("state:", result["execution"]["state"])
    print("coverage_rate:", m["coverage_rate"], "attribution_accuracy:", m["attribution_accuracy"])
    print("claims:", len(result["trace"]["output"]["claims"]))

    # 2. Async run: create, poll, fetch the stored trace
    run = client.create_run("sql-join-duplicates", arm="structured")
    while (status := client.get_run(run["run_id"])["status"]) in {"pending", "running"}:
        time.sleep(0.5)
    print("final status:", status)
    trace = client.get_run_trace(run["run_id"])["trace"]
    print("trace state:", trace["state"])

    # 3. Policy-checked SQL, and a write that the policy rejects
    rows = client.query(
        "SELECT evidence_id, timestamp FROM evidence ORDER BY timestamp", "sec-credential-task"
    )
    print("query rows:", rows["row_count"], rows["columns"])
    try:
        client.query("DELETE FROM evidence WHERE 1=1", "sec-credential-task")
    except EvidentAPIError as exc:
        print("rejected write:", exc.status_code, exc.detail)

    print("run id for the dashboard:", run["run_id"])
```

On the recorded run this printed:

- the synchronous investigation finished with state `completed`, `coverage_rate` 1.0, `attribution_accuracy` 0.667 and 3 claims (stored traces write the state in upper case, `COMPLETED`);
- the async run reached `completed` and its stored trace was readable;
- the `SELECT` returned 3 rows;
- the `DELETE` was rejected with HTTP 400 (`policy_rejected`).

Keep the printed run ID for step 5.

## 4. Investigation tab

Open http://127.0.0.1:8501, pick a scenario and an experiment arm, and click **Investigate**. The screenshot uses `sec-credential-task` with the *Coverage + deterministic verification* arm.

![Investigation tab: question, metrics, claims and verification issues](assets/demo/dashboard-investigation.png)

What it shows:

- the green banner states that the output is deterministic fixture output, not a language-model measurement;
- the execution ID and whether the trace was persisted;
- coverage, attribution, repairs and tokens (`estimated_tokens=True`: the fixture estimates tokens, it does not count them);
- each claim with the evidence IDs it cites;
- the verification issues the deterministic verifier raised. Here it flags an unsupported claim and missing answer terms, so `verification_passed=False`. The verifier reports these problems; it does not hide them.

## 5. Execution traces tab

Paste the run ID from step 3 and click **Load trace**.

![Execution traces tab: run status, stored trace, lifecycle and tool activity](assets/demo/dashboard-trace.png)

What it shows:

- **Execution**: the run's status, lifecycle state, duration, and runtime counters (tool calls, retries, inference attempts);
- **Stored trace**: the record persisted by the trace store, with state, duration, dropped events and agent;
- **Lifecycle timeline**: `ACCEPTED` → `STARTED` → `COMPLETED`;
- **Tool activity**: each tool call with outcome, duration, attempt and retry decision. Only sizes and metadata are stored, never raw tool inputs or outputs;
- **Evidence and provenance**: evidence the run retrieved, evidence it verified, and evidence referenced by tool events. The page notes that a trace reference is not proof of verification.

The API does not offer a run listing, so the dashboard needs a run ID.

## 6. Experiment results tab

This tab reads the preserved local experiment runs in `experiments/results/`. The screenshot shows a `fixture` run over the synthetic dataset.

![Experiment results tab: per-arm table and evidence/attribution chart](assets/demo/dashboard-results.png)

The table compares the four arms (baseline, structured, coverage, coverage_verification) on units, failures, coverage, claim accounting and retrieval metrics. These are fixture results that check the pipeline. The model-backed research results are in `experiments/revisions/`.

## 7. API documentation

FastAPI serves interactive OpenAPI docs at http://127.0.0.1:8000/docs. The versioned `/v1` routes sit beside the legacy unversioned routes.

![OpenAPI docs listing legacy and /v1 routes](assets/demo/api-docs.png)

The full contract, including status codes, request and response shapes, and SDK exceptions, is in [`api_reference.md`](api_reference.md).

## Using a real model

To run the same flow against a local GGUF model, install the `models` extra and download the pinned model as described in the [README quick start](../README.md#quick-start), then start the API with `EVIDENT_BACKEND=llama`. Expect much slower runs and different numbers. Small local models scored poorly in the recorded experiments.

## Security note

EVIDENT is **not security-cleared**. The transitive dependency `diskcache` is affected by PYSEC-2026-2447 / CVE-2025-69872, which has no fixed release. EVIDENT never creates a diskcache store or a llama.cpp prompt cache, and a test enforces this, but the advisory remains open. Run the demo on loopback only. See the [README security section](../README.md#security).
