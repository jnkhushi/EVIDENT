# EVIDENT reliability lab: demo guide

A ten-minute walkthrough of the interactive lab for a reviewer or interviewer. Everything shown
runs locally; nothing is hosted.

## What you are looking at

EVIDENT is a tool-agent reliability lab. An agent investigates a question over evidence records
by calling a policy-checked SQL tool, writes a cited conclusion, and is scored deterministically.
The lab lets you run that pipeline live, see why a run passed or failed, compare the recorded
experiments honestly, and probe the safety controls.

Two things to say up front, because the lab says them too:

- **Live runs use a deterministic fixture backend.** The output text is canned so the demo needs
  no model. The pipeline, tool calls, isolation, verification, cancellation and traces are real.
- **The research results are mostly negative.** The reliability ideas tested (coverage
  enforcement, verification, typed facts, adaptive verification) did not reliably improve
  correctness for the small local models used. Phase 13 ended **NO-GO**. The lab shows this
  rather than hiding it.

## Start it (one command)

From a checkout with the environment installed (`uv sync --extra dev`):

```bash
uv run python -m evident.lab --open-browser
```

This starts the API and the UI on `127.0.0.1` only, with a fresh random API key held in memory.
Open <http://127.0.0.1:8501> if the browser does not open. Stop both with Ctrl+C.

## Walkthrough

1. **Home (1 min).** The problem in three cards, then two clearly separated rows:
   *Recorded research results* (historical, computed now from the preserved files, with their
   paths) and *Live system* (read from the running API). Point out the NO-GO card and the
   adaptive_fallback interval that touches zero.
2. **Playground (2 min).** Pick `sec-credential-task` and click **Run all four strategies**.
   Four real async runs are queued; their status updates live. When they finish, the
   *Live side-by-side* table appears: baseline produces no claims and no coverage; the
   structured arms account for the required evidence; coverage + verification makes two repair
   attempts. Note the caption: n=1 each, a demonstration, not a measurement. Show the disabled
   controls on the right and their tooltips: free-text questions, model choice and research-only
   arms are not available, and the page says why.
3. **Execution explorer (2 min).** Click **Open in explorer** for the coverage + verification
   run. The headline says which checks failed. Walk the five check cards, then the tabs:
   *Timeline* (one SQL tool call, then the initial generation and two repairs), *Tool calls*
   (metadata only: sizes, process isolation, whether a worker was terminated), *Output and
   claims*, *Verification* (the rule-based issues), *Evidence* and *Stored trace*.
4. **Comparison studio (2 min).** Phase 13 opens first with its NO-GO verdict. Switch the metric
   to *Task completed*: every policy is at or below 0.375 against a 0.60 floor. Scroll to the
   exploratory bootstrap: adaptive_fallback − structured = +0.1875, 95% CI [0.000, 0.375]. Then
   select Phase 12 and filter the domain to `sql` to show filters and per-arm sample sizes. Each
   experiment is shown alone; runs are never pooled.
5. **Reliability and policy (2 min).** Click the *Drop the table* and *Read a local file*
   examples: the local preview rejects them, and **Send to the API** returns HTTP 400. Then run
   the three demos:
   - *Timeout, kill and recovery*: a runaway recursive query returns HTTP 504 after about the
     tool timeout (5 s by default); the worker running it is terminated, and the next query
     succeeds.
   - *Authentication*: 401 without the key, 200 with it.
   - *Queue and cancellation*: four runs queued, the last two cancelled; the table shows exactly
     what the API returned (for example `cancelling`, then `cancelled`).
   Read the banner aloud: process isolation is resource isolation, **not a sandbox**.
6. **Transparency (1 min).** Architecture diagram, methodology, limitations, reproduction
   commands, and the security posture, including the open `diskcache` advisory.

## Questions you may be asked

- *Is this production-ready?* No. It is a local research harness and early platform. No
  production deployment, no external security audit, no legal review.
- *Is the SQL tool sandboxed?* No. Queries are policy-checked (read-only SELECT on one table,
  re-checked in the worker with external access disabled) and run in a separate process with a
  timeout and memory limits. The worker runs as the same OS user with the same filesystem access.
- *Why a fixture backend?* So the demo is deterministic and needs no model download. The recorded
  experiments used Qwen2.5 0.5B and 1.5B models on CPU; their results are in the comparison studio.
- *What did the research find?* For those models, prompts and synthetic datasets, coverage
  enforcement and verification did not improve conclusion correctness; typed extraction made it
  worse and cost more; adaptive verification failed its pre-registered floor (NO-GO).

## If something goes wrong

- *"API unavailable"* in the sidebar: the API process exited or the port was taken. Restart with
  other ports: `--api-port 8010 --ui-port 8511`.
- *A port is already in use*: the launcher refuses to start and names the port.
- A first page load can take a few seconds while Streamlit starts.
