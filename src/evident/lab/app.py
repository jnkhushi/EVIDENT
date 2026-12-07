"""EVIDENT Tool-Agent Reliability Lab: the interactive Streamlit application.

Every control on these pages calls the real ``/v1`` API or reads a preserved artifact. Nothing
is simulated: when something is not supported, the control is disabled and says why.
"""

from __future__ import annotations

import html
import secrets
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from evident.lab import catalog, explain, gate, limits, policy
from evident.lab.client import TERMINAL_STATES, LabAPIError, LabClient

MAX_SQL_CHARS = 4_000
_LIMITERS = {
    "public": limits.ActionLimiter(limits.PUBLIC_BUDGETS),
    "local": limits.ActionLimiter(limits.LOCAL_BUDGETS),
}
FIXTURE_NOTICE = (
    "**Deterministic demonstration execution.** Live runs on this site use EVIDENT's fixture "
    "backend: canned, reproducible output that exercises the real API, run manager, SQL tools, "
    "verifier and trace store. No language model is called. Recorded model results are read "
    "from the preserved experiment files and labelled as historical."
)

# --- visual system -----------------------------------------------------------------------
# Dark-first palette (validated reference dark steps). Colour follows the entity: an arm
# keeps its colour on every chart and under every filter.
SURFACE = "#191919"
PLANE = "#0b0b0b"
INK = "#efefef"
INK_2 = "#9c9c9c"
GRID = "#2a2a2a"
ACCENT = "#338ced"
STATUS = {"good": "#0aac23", "warning": "#fbb315", "critical": "#dc3c3d"}
ARM_COLORS = {
    "structured": "#338ced",
    "baseline": "#e76624",
    "coverage": "#00a888",
    "coverage_verification": "#d28e05",
    "typed_extraction": "#e24d8b",
    "always_on": "#e24d8b",
    "typed_validation": "#0aac23",
    "adaptive": "#0aac23",
    "typed_constrained": "#9887ef",
    "adaptive_fallback": "#9887ef",
    "query_loop": "#9887ef",
}
ARM_LABELS = {
    "baseline": "Baseline (free text)",
    "structured": "Structured output",
    "coverage": "Evidence-coverage enforcement",
    "coverage_verification": "Coverage + deterministic verification",
    "query_loop": "Query-loop agent (writes its own SQL)",
}
STATUS_BADGE = {
    "completed": ("green", ":material/check_circle:"),
    "failed": ("red", ":material/error:"),
    "cancelled": ("gray", ":material/block:"),
    "cancelling": ("orange", ":material/hourglass_top:"),
    "running": ("blue", ":material/progress_activity:"),
    "pending": ("orange", ":material/schedule:"),
}

CSS = f"""
<style>
:root {{ --ev-surface: {SURFACE}; --ev-ink-2: {INK_2}; --ev-accent: {ACCENT}; }}
.block-container {{ padding-top: 2.2rem; max-width: 1240px; }}
h1, h2, h3 {{ letter-spacing: -0.01em; }}
.ev-hero h1 {{ font-size: 2.3rem; margin-bottom: .2rem; }}
.ev-kicker {{ color: var(--ev-accent); font-size: .78rem; font-weight: 600;
  letter-spacing: .12em; text-transform: uppercase; }}
.ev-muted {{ color: var(--ev-ink-2); }}
.ev-card {{ background: var(--ev-surface); border: 1px solid #2a2a2a; border-radius: 10px;
  padding: 1rem 1.1rem; height: 100%; }}
.ev-card h4 {{ margin: 0 0 .35rem 0; font-size: 1rem; }}
.ev-card p {{ margin: 0; color: var(--ev-ink-2); font-size: .9rem; }}
.ev-num {{ font-size: 1.9rem; font-weight: 650; line-height: 1.1; }}
.ev-prov {{ color: var(--ev-ink-2); font-size: .76rem; margin-top: .35rem;
  word-break: break-word; }}
.ev-tag {{ display: inline-block; border: 1px solid #3a3a3a; border-radius: 999px;
  padding: .05rem .55rem; font-size: .72rem; color: var(--ev-ink-2); margin-right: .3rem; }}
.ev-nogo {{ border-color: {STATUS["critical"]}; color: #ff8a8a; }}
[data-testid="stMetricValue"] {{ font-size: 1.6rem; }}
</style>
"""


def _style(fig: go.Figure, height: int = 360) -> go.Figure:
    fig.update_layout(
        template="plotly_dark",
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=SURFACE,
        font={"color": INK, "size": 13},
        margin={"l": 10, "r": 10, "t": 40, "b": 10},
        hoverlabel={"bgcolor": PLANE, "font": {"color": INK}},
        legend={"orientation": "h", "y": -0.18},
    )
    fig.update_xaxes(gridcolor=GRID, zerolinecolor="#555555", linecolor=GRID)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor="#555555", linecolor=GRID)
    return fig


# The card helpers render raw HTML, so they escape every argument themselves: callers pass
# plain text, and no value (API messages, artifact metadata) can ever be rendered as markup.
def _card(title: str, body: str) -> None:
    st.markdown(
        f'<div class="ev-card"><h4>{html.escape(title)}</h4><p>{html.escape(body)}</p></div>',
        unsafe_allow_html=True,
    )


def _number_card(value: str, label: str, provenance: str, *, alarm: bool = False) -> None:
    shown = html.escape(value)
    if alarm:  # a fixed style, never caller-supplied markup
        shown = f'<span style="color:#ff8a8a">{shown}</span>'
    st.markdown(
        f'<div class="ev-card"><div class="ev-num">{shown}</div>'
        f"<p>{html.escape(label)}</p>"
        f'<div class="ev-prov">{html.escape(provenance)}</div></div>',
        unsafe_allow_html=True,
    )


def _fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int | float):
        return f"{value:.{digits}f}"
    return str(value)


def _status_badge(status: str) -> None:
    color, icon = STATUS_BADGE.get(status, ("gray", ":material/help:"))
    st.badge(status or "unknown", icon=icon, color=color)


# --- shared state -----------------------------------------------------------------------
def _client() -> LabClient:
    if policy.is_public():
        # Public mode always uses the embedded loopback API with its in-memory key; inherited
        # EVIDENT_API_URL / EVIDENT_API_KEY values are ignored. Not cached per session, because
        # a restarted API has a new port and key.
        from evident.lab.hosted import HostedAPIUnavailable, shared_api

        try:
            client = shared_api().client()
        except HostedAPIUnavailable as exc:
            st.session_state["lab_hosted_error"] = str(exc)
            return LabClient(base_url="http://127.0.0.1:9", api_key="")
        st.session_state.pop("lab_hosted_error", None)
        # Every request this session makes is charged to its "api" budget, server-side.
        client.meter = _api_meter(_session_id())
        return client
    if "lab_client" not in st.session_state:
        st.session_state["lab_client"] = LabClient.from_env()
    return st.session_state["lab_client"]


def _session_id() -> str:
    """Random per-browser-session key for usage budgets (kept server-side in session state)."""
    return st.session_state.setdefault("lab_limit_session", secrets.token_hex(16))


def _limiter() -> limits.ActionLimiter:
    return _LIMITERS["public" if policy.is_public() else "local"]


def _api_meter(session: str) -> Callable[[], float]:
    limiter = _limiter()
    return lambda: limiter.acquire(session, "api")


def _permit_quiet(action: str, cost: int = 1) -> float:
    """Charge ``cost`` for ``action`` without a message; returns the wait (0 when charged)."""
    return _limiter().acquire(_session_id(), action, cost)


def _permit(action: str, cost: int = 1) -> bool:
    """Charge ``cost`` against this session's budget for ``action``; warn and refuse when spent."""
    wait = _permit_quiet(action, cost)
    if wait > 0:
        st.warning(
            f"Usage limit reached for this action. Try again in about {int(wait) + 1} s.",
            icon=":material/hourglass_top:",
        )
        return False
    return True


def _runs() -> list[dict[str, Any]]:
    return st.session_state.setdefault("lab_runs", [])


def _remember_run(entry: dict[str, Any]) -> None:
    runs = _runs()
    runs.insert(0, entry)
    del runs[25:]


@st.cache_data(ttl=30, show_spinner=False)
def _scenarios_cached(base_url: str, has_key: bool) -> list[dict[str, Any]]:
    return _client().scenarios()


def _scenarios() -> tuple[list[dict[str, Any]], str | None]:
    client = _client()
    try:
        return _scenarios_cached(client.base_url, client.has_key), None
    except LabAPIError as exc:
        return [], exc.message


@st.cache_data(show_spinner=False)
def _load_experiment(key: str) -> catalog.LoadedExperiment:
    return catalog.load_experiment(catalog.get_experiment(key))


@st.cache_data(show_spinner=False)
def _report(key: str) -> str | None:
    return catalog.read_report(catalog.get_experiment(key))


def _api_status() -> tuple[bool, str]:
    """API health for the sidebar, reused for ``HEALTH_CACHE_SECONDS`` within a session so a
    rerun (every widget interaction) does not send a request each time."""
    client = _client()
    hosted_error = st.session_state.get("lab_hosted_error")
    if hosted_error:
        return False, str(hosted_error)
    if not client.has_key:
        return False, "No API key configured for the lab process."
    cached = st.session_state.get("lab_health")
    now = time.monotonic()
    if cached and now - cached[0] < limits.HEALTH_CACHE_SECONDS:
        return cached[1], cached[2]
    try:
        client.health()
    except LabAPIError as exc:
        result = (False, exc.message)
    else:
        result = (True, "Connected")
    st.session_state["lab_health"] = (now, *result)
    return result


def _sidebar() -> None:
    with st.sidebar:
        st.markdown(
            '<div class="ev-kicker">Tool-Agent Reliability Lab</div>', unsafe_allow_html=True
        )
        st.markdown("### EVIDENT")
        ok, message = _api_status()
        if ok:
            st.badge("API connected", icon=":material/link:", color="green")
        else:
            st.badge("API unavailable", icon=":material/link_off:", color="red")
            st.caption(message)
        st.caption("API key: held server-side, never sent to the browser.")
        mode = policy.lab_mode()
        if policy.is_public():
            st.caption(
                "Mode: **public demo**: access code required, curated SQL only, per-session "
                "usage limits. The API runs on the host's loopback interface and is not exposed."
            )
            st.caption("Backend: **deterministic fixture** (no language model).")
        else:
            st.caption(
                "Mode: **local**: free-form policy-checked SQL can be sent to the API."
                if mode == "local"
                else "Mode: **restricted**: only curated example queries can be sent."
            )
            st.caption(
                "Live runs use the backend the API was started with; the lab launcher uses the "
                "deterministic fixture backend."
            )


def _recorded_cards() -> None:
    """Headline numbers computed from the preserved Phase 11-13 results files."""
    p13 = _load_experiment("phase13")
    p12 = _load_experiment("phase12")
    p11 = _load_experiment("phase11")
    s13 = {row["arm"]: row for row in catalog.arm_summary(p13.units, p13.arms)}
    s12 = {row["arm"]: row for row in catalog.arm_summary(p12.units, p12.arms)}
    s11 = {row["arm"]: row for row in catalog.arm_summary(p11.units, p11.arms)}
    best13 = max(row["completed"] for row in s13.values())
    cols = st.columns(4)
    with cols[0]:
        _number_card(
            "NO-GO",
            f"Phase 13 adaptive verification. Best task completion {best13:.3f} against a "
            "pre-registered 0.60 floor.",
            f"{p13.experiment.results_path.rsplit('/', 1)[0]} · {len(p13.units)} units",
            alarm=True,
        )
    with cols[1]:
        fb = catalog.paired_bootstrap(p13.units, "correct", "adaptive_fallback", "structured")
        _number_card(
            f"{fb.mean_difference:+.4f}",
            f"adaptive_fallback − structured correctness, 95% CI [{fb.ci_low:.3f}, "
            f"{fb.ci_high:.3f}]. "
            "The CI touches 0, so this is not a success.",
            f"Recomputed from {fb.pairs} paired units; matches phase13_final_report.md §6",
        )
    with cols[2]:
        _number_card(
            f"{s12['structured']['correct']:.3f}",
            "Phase 12 best conclusion correctness (structured, "
            f"n={s12['structured']['correct_n']}). "
            f"Typed constrained generation: {s12['typed_constrained']['correct']:.3f}.",
            f"{p12.experiment.results_path.rsplit('/', 1)[0]} · {len(p12.units)} units",
        )
    with cols[3]:
        _number_card(
            f"{s11['coverage_verification']['correct']:.3f}",
            "Phase 11 answer correctness with coverage + verification "
            f"(n={s11['coverage_verification']['correct_n']}). "
            "Coverage did not improve correctness.",
            f"{p11.experiment.results_path.rsplit('/', 1)[0]} · {len(p11.units)} units",
        )


# --- page: home ---------------------------------------------------------------------------
def page_home() -> None:
    st.markdown(
        '<div class="ev-hero"><div class="ev-kicker">Tool-Agent Reliability Lab</div>'
        "<h1>EVIDENT</h1></div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        "#### Don't just generate answers. Prove what supports them.\n"
        "EVIDENT runs evidence-grounded investigations over policy-checked SQL. It records every "
        "tool call, validates each answer against its evidence, and measures honestly whether the "
        "reliability controls help."
    )
    st.markdown("##### The problem")
    cols = st.columns(3)
    with cols[0]:
        _card(
            "Agents call tools unsafely",
            "A model that writes SQL or calls tools can run away, read files or hang. EVIDENT "
            "checks every query against a read-only policy and runs it in a separate worker "
            "process "
            "that is killed on timeout.",
        )
    with cols[1]:
        _card(
            "Answers drift from evidence",
            "Fluent conclusions can cite nothing, or cite the wrong record. EVIDENT accounts for "
            "required evidence, validates the output schema, and verifies citations "
            "deterministically.",
        )
    with cols[2]:
        _card(
            "Improvements are often claimed, not measured",
            "Each reliability idea was tested in paired, scenario-clustered experiments with CIs. "
            "Most did not help the small local models tested, and the lab says so.",
        )

    st.markdown("##### Recorded research results")
    st.caption(
        "Historical. Computed now from the preserved results files; nothing on this row is live. "
        "All datasets are synthetic and controlled, not official benchmarks."
    )
    present = {experiment.key for experiment in catalog.available_experiments()}
    if {"phase11", "phase12", "phase13"} <= present:
        _recorded_cards()
    else:
        st.info("The recorded results files are not present in this installation.")

    st.markdown("##### Live system")
    st.caption("Live. Read from the running API now.")
    ok, message = _api_status()
    scenarios, error = _scenarios() if ok else ([], message)
    cols = st.columns(3)
    # Text from the API (error messages, scenario domains) is escaped by _number_card.
    with cols[0]:
        _number_card(
            "online" if ok else "offline",
            "API health (authenticated /v1/health).",
            message
            if not ok
            else (
                "Embedded API on the host's loopback interface; not exposed."
                if policy.is_public()
                else "Loopback API started by the lab launcher, or EVIDENT_API_URL."
            ),
        )
    with cols[1]:
        domains = sorted({str(item.get("domain")) for item in scenarios})
        _number_card(
            str(len(scenarios)) if scenarios else "n/a",
            f"Runnable scenarios ({', '.join(domains) or 'none'}).",
            error or "GET /v1/scenarios",
        )
    with cols[2]:
        _number_card(
            str(len(_runs())),
            "Runs you started in this browser session.",
            "The API exposes no run list; the lab tracks your own runs.",
        )

    st.markdown("##### Explore")
    pages = st.session_state.get("lab_pages", {})
    cols = st.columns(5)
    for column, (key, text) in zip(
        cols,
        [
            ("playground", "Start a real run"),
            ("explorer", "Inspect steps and tool calls"),
            ("comparison", "Compare recorded arms"),
            ("reliability", "Probe policy and failure handling"),
            ("transparency", "Read methods and limits"),
        ],
        strict=True,
    ):
        if key in pages:
            column.page_link(pages[key], label=text, icon=":material/arrow_forward:")


# --- page: playground ---------------------------------------------------------------------
def _start_runs(client: LabClient, scenario_id: str, arms: list[str], seed: int) -> None:
    if not _permit("run", len(arms)):
        return
    for arm in arms:
        try:
            created = client.create_run(scenario_id, arm, seed)
        except LabAPIError as exc:
            st.error(f"Could not start the {arm} run: {exc.message}")
            continue
        _remember_run(
            {
                "run_id": created["run_id"],
                "kind": "async",
                "scenario_id": scenario_id,
                "arm": arm,
                "seed": seed,
                "status": created.get("status", "pending"),
                "submitted": datetime.now(UTC).strftime("%H:%M:%S"),
                "submitted_at": time.monotonic(),
            }
        )


def _poll_interval() -> float:
    return (
        limits.PUBLIC_POLL_INTERVAL_SECONDS
        if policy.is_public()
        else limits.LOCAL_POLL_INTERVAL_SECONDS
    )


def _pollable(entry: dict[str, Any]) -> bool:
    """An async run that is still active and young enough to be polled automatically."""
    if entry["kind"] != "async" or entry["status"] in TERMINAL_STATES:
        return False
    submitted = entry.get("submitted_at")
    return not isinstance(submitted, float) or (
        time.monotonic() - submitted <= limits.MAX_POLL_SECONDS
    )


def _refresh_active(client: LabClient) -> None:
    """Poll the session's active runs, at most once per poll interval (enforced here, not by
    the browser's timer) and within the session's "poll" budget."""
    active = [entry for entry in _runs() if _pollable(entry)]
    for entry in _runs():
        expired = entry["kind"] == "async" and entry["status"] not in TERMINAL_STATES
        if expired and entry not in active and not entry.get("note"):
            entry["note"] = "Automatic refresh stopped; open the run in the explorer."
    if not active:
        return
    now = time.monotonic()
    last = st.session_state.get("lab_last_poll")
    if isinstance(last, float) and now - last < _poll_interval() * 0.9:
        return
    if _permit_quiet("poll", len(active)) > 0:
        st.session_state["lab_poll_paused"] = True
        return
    st.session_state["lab_poll_paused"] = False
    st.session_state["lab_last_poll"] = now
    for entry in active:
        try:
            run = client.get_run(entry["run_id"])
        except LabAPIError as exc:
            entry["status"] = "unknown"
            entry["note"] = exc.message
            continue
        entry["status"] = str(run.get("status", "unknown"))
        if run.get("error"):
            entry["note"] = str(run["error"])


def _open_in_explorer(run_id: str) -> None:
    st.session_state["explorer_run_id"] = run_id
    pages = st.session_state.get("lab_pages", {})
    if "explorer" in pages:
        st.switch_page(pages["explorer"])


def _run_monitor() -> None:
    client = _client()
    active = any(_pollable(e) for e in _runs()) and not st.session_state.get("lab_poll_paused")

    @st.fragment(run_every=_poll_interval() if active else None)
    def monitor() -> None:
        _refresh_active(client)
        runs = _runs()
        still_active = any(_pollable(e) for e in runs) and not st.session_state.get(
            "lab_poll_paused"
        )
        if active and not still_active:
            # The last active run just finished: rerun the page so polling stops and the
            # live side-by-side, which only the full page renders, appears.
            st.rerun(scope="app")
        if not runs:
            st.info("No runs yet in this session. Start one above.")
            return
        frame = pd.DataFrame(
            [
                {
                    "run": entry["run_id"][:12],
                    "status": entry["status"],
                    "scenario": entry["scenario_id"],
                    "strategy": entry["arm"],
                    "seed": entry["seed"],
                    "submitted (UTC)": entry["submitted"],
                    "note": entry.get("note", ""),
                }
                for entry in runs
            ]
        )
        st.dataframe(frame, hide_index=True, width="stretch")
        pending = [e for e in runs if e["kind"] == "async" and e["status"] not in TERMINAL_STATES]
        cols = st.columns([3, 1, 1])
        choices = {f"{e['run_id'][:12]} · {e['arm']} · {e['status']}": e["run_id"] for e in runs}
        picked = cols[0].selectbox(
            "Run", list(choices), key="monitor_pick", label_visibility="collapsed"
        )
        if cols[1].button("Open in explorer", key="monitor_open", width="stretch"):
            _open_in_explorer(choices[picked])
        can_cancel = bool(picked) and any(e["run_id"] == choices[picked] for e in pending)
        clicked = cols[2].button(
            "Cancel run",
            key="monitor_cancel",
            disabled=not can_cancel,
            help="Sends DELETE /v1/runs/{id}. Only pending or running runs can be cancelled.",
            width="stretch",
        )
        # Re-checked here: a disabled button only stops the browser from asking.
        if clicked and can_cancel and _permit("cancel"):
            try:
                result = client.cancel_run(choices[picked])
                st.toast(f"Cancellation: the API reported '{result.get('status')}'.")
            except LabAPIError as exc:
                st.error(exc.message)
        if st.session_state.get("lab_poll_paused"):
            st.caption(
                "Automatic refresh is paused: this session's polling budget is spent. Any "
                "interaction refreshes the table once the budget allows."
            )
        elif still_active:
            st.caption(f"Refreshing every {_poll_interval():g} s while runs are active.")

    monitor()


def page_playground() -> None:
    st.title("Live playground")
    st.caption(
        "Start real investigations through the authenticated API. Runs are asynchronous: the API "
        "queues them, you can watch their status and cancel them, and each one leaves a stored "
        "trace."
    )
    client = _client()
    scenarios, error = _scenarios()
    if error:
        st.error(f"The API is not reachable, so live runs are unavailable: {error}")
        st.caption(
            "Start the lab with `python -m evident.lab`, which launches a loopback API for you."
        )
        return
    by_id = {item["scenario_id"]: item for item in scenarios}

    left, right = st.columns([3, 2], gap="large")
    with left:
        scenario_id = st.selectbox(
            "Scenario",
            list(by_id),
            format_func=lambda value: f"{value} · {by_id[value].get('domain')}",
        )
        st.markdown(f"**Question.** {by_id[scenario_id].get('question', '')}")
        st.caption(
            f"{by_id[scenario_id].get('evidence_count', 'n/a')} evidence records for this scenario."
        )
        strategy = st.radio(
            "Strategy",
            ["baseline", "structured", "coverage", "coverage_verification", "query_loop"],
            format_func=lambda value: ARM_LABELS[value],
            index=3,
        )
        seed = st.number_input("Seed", min_value=0, max_value=2_147_483_647, value=1337, step=1)
        b1, b2 = st.columns(2)
        if strategy == "query_loop":
            st.caption(
                "The query-loop agent runs synchronously through POST /v1/investigate_query; it "
                "has "
                "no queued run to cancel."
            )
            if b1.button("Run query-loop agent", type="primary", width="stretch") and _permit(
                "run"
            ):
                with st.spinner("Running the query-loop agent…"):
                    started = time.monotonic()
                    try:
                        response = client.investigate_query(scenario_id, int(seed))
                    except LabAPIError as exc:
                        st.error(exc.message)
                    else:
                        execution = response.get("execution", {})
                        run_id = str(execution.get("execution_id", f"sync-{len(_runs())}"))
                        st.session_state.setdefault("lab_sync_results", {})[run_id] = response
                        _remember_run(
                            {
                                "run_id": run_id,
                                "kind": "sync",
                                "scenario_id": scenario_id,
                                "arm": "query_loop",
                                "seed": int(seed),
                                "status": "completed",
                                "submitted": datetime.now(UTC).strftime("%H:%M:%S"),
                                "note": f"{time.monotonic() - started:.2f}s round trip",
                            }
                        )
        else:
            if b1.button("Start run", type="primary", width="stretch"):
                _start_runs(client, scenario_id, [strategy], int(seed))
            if b2.button(
                "Run all four strategies",
                width="stretch",
                help="Queues one run per strategy with the same scenario and seed, "
                "for a live side-by-side.",
            ):
                _start_runs(
                    client,
                    scenario_id,
                    ["baseline", "structured", "coverage", "coverage_verification"],
                    int(seed),
                )
    with right:
        st.markdown("##### Not available in this build")
        st.text_area(
            "Free-text question",
            placeholder="Ask your own question…",
            disabled=True,
            help="Not supported: answers are graded against each scenario's evidence and "
            "answer rules, "
            "so only the bundled synthetic scenarios can be run and scored.",
        )
        st.selectbox(
            "Model backend",
            ["Set by the API process"],
            disabled=True,
            help="The backend is fixed when the API starts. The lab launcher uses the "
            "deterministic "
            "fixture backend: canned output that exercises the pipeline but is not a language "
            "model. "
            "Point EVIDENT_API_URL at an API started with a model backend to run a real model.",
        )
        st.toggle(
            "Phase 12 typed-fact arms and Phase 13 adaptive policies",
            value=False,
            disabled=True,
            help="These exist only in the research harness under experiments/revisions and are not "
            "served by the runtime API. Their recorded results are in the comparison studio.",
        )

    st.divider()
    st.markdown("##### Session runs")
    _run_monitor()
    latest = _runs()[0] if _runs() else None
    if latest and latest["status"] == "completed":
        _render_live_comparison()


def _render_live_comparison() -> None:
    """Compare the session's completed runs that share a scenario and seed. Live, not historical."""
    client = _client()
    runs = [e for e in _runs() if e["status"] == "completed"]
    if not runs:
        return
    key = (runs[0]["scenario_id"], runs[0]["seed"])
    group = [e for e in runs if (e["scenario_id"], e["seed"]) == key]
    if len(group) < 2:
        return
    rows = []
    for entry in group:
        record = _fetch_session_run(client, entry)
        if record is None:
            continue
        _, trace, metrics = explain.run_parts(record)
        rows.append(
            {
                "strategy": entry["arm"],
                "task completed": metrics.get("task_completed"),
                "answer rule-correct": metrics.get("answer_correct"),
                "schema valid": trace.get("schema_valid"),
                "coverage rate": metrics.get("coverage_rate"),
                "verification passed": metrics.get("verification_passed"),
                "repairs": trace.get("repair_attempts"),
                "tokens": metrics.get("total_tokens"),
                "backend": explain.backend_label(trace),
            }
        )
    if len(rows) >= 2:
        st.markdown(f"##### Live side-by-side: `{key[0]}`, seed {key[1]}")
        st.caption(
            "One live run per strategy, n=1 each. A demonstration of behaviour, not a measurement."
        )
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def _fetch_session_run(client: LabClient, entry: dict[str, Any]) -> dict[str, Any] | None:
    if entry["kind"] == "sync":
        return st.session_state.get("lab_sync_results", {}).get(entry["run_id"])
    cache = st.session_state.setdefault("lab_run_cache", {})
    if entry["run_id"] in cache:
        return cache[entry["run_id"]]
    if not _permit("lookup"):
        return None
    try:
        record = client.get_run(entry["run_id"])
    except LabAPIError:
        return None
    if record.get("status") in TERMINAL_STATES:
        cache[entry["run_id"]] = record
        for key in list(cache)[:-25]:  # keep the 25 most recent
            cache.pop(key, None)
    return record


def _stored_trace(client: LabClient, run_id: str, status: str) -> dict[str, Any] | None:
    """The stored trace, cached per session once the run is terminal; each fetch is a
    "lookup". Raises ``LabAPIError`` (including when the lookup budget is spent)."""
    cache = st.session_state.setdefault("lab_trace_cache", {})
    if run_id in cache:
        return cache[run_id]
    wait = _permit_quiet("lookup")
    if wait > 0:
        raise LabAPIError(
            f"Usage limit reached for this session. Try again in about {int(wait) + 1} s.", 429
        )
    record = client.trace(run_id)
    if status in TERMINAL_STATES:
        cache[run_id] = record
        for key in list(cache)[:-25]:  # keep the 25 most recent
            cache.pop(key, None)
    return record


# --- page: explorer -----------------------------------------------------------------------
def page_explorer() -> None:
    st.title("Execution explorer")
    st.caption(
        "Why a run passed or failed: its checks, steps, tool calls, repairs and evidence, as "
        "recorded by the API."
    )
    client = _client()
    runs = _runs()
    options = {
        f"{e['run_id'][:12]} · {e['arm']} · {e['scenario_id']} · {e['status']}": e for e in runs
    }
    preselected = st.session_state.pop("explorer_run_id", None)
    labels = list(options)
    index = next(
        (i for i, label in enumerate(labels) if options[label]["run_id"] == preselected), 0
    )
    cols = st.columns([3, 2])
    picked = cols[0].selectbox(
        "Session run", labels, index=index if labels else None, placeholder="No runs yet"
    )
    manual = cols[1].text_input("…or a run ID", placeholder="run ID returned by the API").strip()
    entry: dict[str, Any] | None = None
    if manual and policy.is_public() and manual not in {e["run_id"] for e in runs}:
        # Every visitor of a hosted lab shares one API key, so the API cannot tell their runs
        # apart: only runs started in this browser session may be opened here.
        st.error("In the public demo you can open only the runs started in this browser session.")
        return
    if manual:
        entry = next(
            (e for e in runs if e["run_id"] == manual),
            {"run_id": manual, "kind": "async", "arm": "", "scenario_id": "", "status": ""},
        )
    elif picked:
        entry = options[picked]
    if entry is None:
        st.info("Start a run in the playground, then open it here.")
        return
    record = _fetch_session_run(client, entry)
    if record is None:
        st.error(
            "That run is not available. Run IDs are private to the API key that created them and "
            "expire."
        )
        return
    _render_run(record, entry)


def _render_run(record: dict[str, Any], entry: dict[str, Any]) -> None:
    client = _client()
    status = str(record.get("status", "completed" if entry["kind"] == "sync" else "unknown"))
    execution, trace, metrics = explain.run_parts(record)
    checks = explain.outcome_checks(trace, metrics)
    head = st.columns([4, 1])
    head[0].markdown(f"### `{entry['run_id']}`")
    with head[1]:
        _status_badge(status)
    st.markdown(f"**{explain.headline(status, checks)}**")
    st.caption(
        f"scenario {record.get('scenario_id', entry.get('scenario_id', ''))} · strategy "
        f"{record.get('arm', entry.get('arm', ''))} · seed "
        f"{record.get('seed', entry.get('seed', ''))} · "
        f"backend {explain.backend_label(trace)} · duration "
        f"{_fmt(execution.get('duration_ms'), 1)} ms"
    )
    if explain.backend_label(trace) == "fixture":
        st.info(
            "Fixture backend: the output text is canned. The pipeline, tools, checks and traces "
            "are real."
        )
    if record.get("error"):
        st.warning(f"Run error: {record['error']}")
    if not trace:
        st.info("This run has no scored result to explain.")
        return

    cols = st.columns(len(checks))
    for column, check in zip(cols, checks, strict=True):
        with column.container(border=True):
            color = {"pass": "green", "fail": "red"}.get(check.status, "gray")
            icon = {"pass": ":material/check:", "fail": ":material/close:"}.get(
                check.status, ":material/remove:"
            )
            st.badge(check.status, icon=icon, color=color)
            st.markdown(f"**{check.name}**")
            st.caption(check.detail)

    steps, tools, output, verification, evidence, stored = st.tabs(
        ["Timeline", "Tool calls", "Output and claims", "Verification", "Evidence", "Stored trace"]
    )
    with steps:
        _render_timeline(execution, trace)
    with tools:
        rows = explain.tool_rows(execution)
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        else:
            st.info("No tool events were recorded.")
        st.caption(
            "Recorded as metadata only: input and output sizes, isolation mode and whether a "
            "worker "
            "was terminated. Raw tool payloads are not stored in traces."
        )
        for step in trace.get("steps", []) or []:
            with st.expander(f"Retrieval step · {step.get('tool')} · {step.get('row_count')} rows"):
                st.code(str(step.get("input", "")), language="sql")
                st.caption(
                    f"latency {_fmt(step.get('latency_ms'), 1)} ms · error "
                    f"{step.get('error') or 'none'}"
                )
    with output:
        out = trace.get("output", {}) or {}
        st.markdown("**Conclusion**")
        st.write(out.get("conclusion", "") or "(empty)")
        if out.get("claims"):
            st.markdown("**Claims and their citations**")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "claim": c.get("claim_id"),
                            "statement": c.get("statement"),
                            "cites": ", ".join(c.get("evidence_ids", [])),
                        }
                        for c in out["claims"]
                    ]
                ),
                hide_index=True,
                width="stretch",
            )
        if out.get("dismissals"):
            st.markdown("**Reasoned dismissals**")
            st.dataframe(pd.DataFrame(out["dismissals"]), hide_index=True, width="stretch")
        st.markdown("**Generations and repairs**")
        st.dataframe(pd.DataFrame(explain.generation_rows(trace)), hide_index=True, width="stretch")
        for index, raw in enumerate(trace.get("raw_outputs", []) or [], start=1):
            with st.expander(f"Raw output {index}"):
                st.code(str(raw)[:6000], language="json")
    with verification:
        issues = (trace.get("verification") or {}).get("issues", [])
        if issues:
            st.dataframe(pd.DataFrame(issues), hide_index=True, width="stretch")
        else:
            st.success("The verifier reported no issues.")
        st.caption(
            "Rule-based, lexical verification against scenario metadata. It is not semantic proof."
        )
    with evidence:
        coverage = trace.get("coverage", {}) or {}
        cols = st.columns(4)
        groups = [
            ("Required", coverage.get("required_evidence_ids")),
            ("Covered", coverage.get("covered_evidence_ids")),
            ("Missing", coverage.get("missing_evidence_ids")),
            ("Verified by the run", execution.get("verified_evidence_ids")),
        ]
        for column, (label, values) in zip(cols, groups, strict=True):
            column.markdown(f"**{label}**")
            column.write(", ".join(values or []) or "none")
        st.caption(
            "Retrieved: " + (", ".join(trace.get("observed_evidence_ids", []) or []) or "none")
        )
    with stored:
        if entry["kind"] == "sync":
            st.caption("Synchronous runs keep their trace under the execution ID.")
        try:
            stored_trace = _stored_trace(client, entry["run_id"], status)
        except LabAPIError as exc:
            st.info(f"Stored trace unavailable: {exc.message}")
        else:
            stored_trace = explain.strip_private(stored_trace or {})
            rows = [
                {
                    "time": e.get("timestamp", ""),
                    "event": e.get("kind", ""),
                    "data": e.get("data", {}),
                }
                for e in stored_trace.get("lifecycle", [])
            ]
            st.dataframe(pd.DataFrame(rows).astype(str), hide_index=True, width="stretch")
            st.caption(
                f"State {stored_trace.get('state')} · {stored_trace.get('dropped_events', 0)} "
                "dropped events · "
                "the owner field is never shown."
            )


def _render_timeline(execution: dict[str, Any], trace: dict[str, Any]) -> None:
    events = [
        e for e in execution.get("events", []) or [] if isinstance(e, dict) and e.get("timestamp")
    ]
    if not events:
        st.info("No timed events were recorded.")
        return
    rows = []
    for index, event in enumerate(events, start=1):
        try:
            end = datetime.fromisoformat(str(event["timestamp"]))
        except ValueError:
            continue
        duration = float(event.get("duration_ms") or 0.0)
        rows.append(
            {
                "step": f"{index}. {event.get('tool')}"
                + (f" (attempt {event.get('attempt')})" if (event.get("attempt") or 1) > 1 else ""),
                "start": end - pd.Timedelta(milliseconds=duration),
                "end": end,
                "duration_ms": duration,
                "outcome": str(event.get("outcome") or ""),
            }
        )
    if not rows:
        st.info("Event timestamps could not be read.")
        return
    origin = min(row["start"] for row in rows)
    fig = go.Figure()
    for row in rows:
        start_ms = (row["start"] - origin).total_seconds() * 1000
        ok = row["outcome"].upper() == "SUCCESS"
        fig.add_trace(
            go.Bar(
                y=[row["step"]],
                x=[max(row["duration_ms"], 0.5)],
                base=[start_ms],
                orientation="h",
                marker={"color": ACCENT if ok else STATUS["critical"], "cornerradius": 4},
                hovertemplate=(
                    f"{row['step']}<br>{row['outcome']}<br>start %{{base:.1f}} ms"
                    f"<br>duration {row['duration_ms']:.2f} ms<extra></extra>"
                ),
                showlegend=False,
            )
        )
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title="milliseconds since the first recorded call")
    st.plotly_chart(_style(fig, height=110 + 42 * len(rows)), width="stretch")
    repairs = trace.get("repair_attempts")
    st.caption(
        f"{len(rows)} recorded calls · {repairs if repairs is not None else 'n/a'} repair "
        "attempt(s). "
        "Bars show each call's recorded duration ending at its event timestamp."
    )


# --- page: comparison ---------------------------------------------------------------------
METRIC_HELP = {
    "correct": "Rule-based correctness of the conclusion against the scenario's answer rules.",
    "completed": "Schema-valid output that accounted for the required evidence and claims.",
    "schema_valid": "Output parsed against the investigation schema.",
}


def page_comparison() -> None:
    st.title("Comparison studio")
    st.caption(
        "Recorded experiments, one at a time. Runs are never pooled: they differ in model, prompt, "
        "dataset or protocol. Every dataset is synthetic and controlled; nothing here is a "
        "real-world result."
    )
    experiments = catalog.available_experiments()
    if not experiments:
        st.error("No recorded experiments were found in this checkout.")
        return
    key = st.selectbox(
        "Experiment",
        [e.key for e in experiments],
        format_func=lambda k: (
            f"{catalog.get_experiment(k).title}  ·  "
            f"{catalog.KIND_LABELS[catalog.get_experiment(k).kind]}"
        ),
    )
    loaded = _load_experiment(key)
    exp = loaded.experiment
    tags = [
        catalog.KIND_LABELS[exp.kind],
        "synthetic" if loaded.synthetic else "not synthetic",
        f"backend {loaded.backend}",
        loaded.model,
    ]
    # Tag text comes from artifact metadata; escape it because this is raw HTML.
    tag_html = "".join(f'<span class="ev-tag">{html.escape(str(t))}</span>' for t in tags)
    if exp.verdict:
        cls = "ev-tag ev-nogo" if exp.verdict == "NO-GO" else "ev-tag"
        tag_html = f'<span class="{cls}">Verdict: {html.escape(exp.verdict)}</span>' + tag_html
    st.markdown(tag_html, unsafe_allow_html=True)
    st.markdown(exp.summary)
    if exp.kind == "harness_check":
        st.warning(
            "Fixture backend: these numbers validate the harness and say nothing about a language "
            "model."
        )
    if exp.verdict == "NO-GO":
        st.error(
            "NO-GO. The pilot fails its pre-registered joint performance floor. adaptive_fallback "
            "is not a success."
        )
    for caveat in exp.caveats:
        st.caption(f"• {caveat}")

    domains = sorted({u.domain for u in loaded.units})
    scenarios = sorted({u.scenario_id for u in loaded.units})
    f1, f2 = st.columns([2, 3])
    picked_domains = f1.multiselect("Domain", domains, default=domains)
    picked_scenarios = f2.multiselect(
        "Scenarios", scenarios, default=[], placeholder="All scenarios"
    )
    metric = (
        st.segmented_control(
            "Metric",
            list(catalog.HEADLINE_METRICS),
            default="correct",
            format_func=lambda m: catalog.HEADLINE_METRICS[m],
        )
        or "correct"
    )
    arms = st.multiselect("Arms", loaded.arms, default=loaded.arms)
    units = catalog.filter_units(
        loaded.units, domains=picked_domains, scenarios=picked_scenarios or None
    )
    filtered = len(units) != len(loaded.units)
    summary = catalog.arm_summary(units, arms)
    if not units or not arms:
        st.info("No units match these filters.")
        return

    fig = go.Figure()
    for row in summary:
        value = row[metric]
        fig.add_trace(
            go.Bar(
                x=[row["arm"]],
                y=[value if value is not None else 0],
                name=row["arm"],
                marker={"color": ARM_COLORS.get(row["arm"], ACCENT), "cornerradius": 4},
                text=[f"{_fmt(value)}<br>n={row[f'{metric}_n']}"],
                textposition="outside",
                hovertemplate=(
                    f"{row['arm']}<br>{catalog.HEADLINE_METRICS[metric]}: {_fmt(value)}"
                    f"<br>units: {row[f'{metric}_n']}<extra></extra>"
                ),
            )
        )
    fig.update_yaxes(range=[0, 1.15], title=catalog.HEADLINE_METRICS[metric])
    fig.update_layout(
        title=f"{catalog.HEADLINE_METRICS[metric]} by arm" + (" (filtered)" if filtered else ""),
        bargap=0.35,
    )
    st.plotly_chart(_style(fig), width="stretch")
    st.caption(
        METRIC_HELP[metric] + " Means over units; n is the number of scored units behind each bar."
    )

    table = pd.DataFrame(
        [
            {
                "arm": row["arm"],
                "units": row["units"],
                "failures": row["failures"],
                **{catalog.HEADLINE_METRICS[m]: row[m] for m in catalog.HEADLINE_METRICS},
            }
            for row in summary
        ]
    )
    st.dataframe(table, hide_index=True, width="stretch")

    st.markdown("##### Paired differences")
    if loaded.recorded_differences:
        recorded = pd.DataFrame(loaded.recorded_differences)
        st.caption(
            "Recorded by the harness for the full run (filters do not apply). These are the "
            "authoritative intervals."
        )
        _forest(recorded)
        st.dataframe(recorded, hide_index=True, width="stretch")
    if exp.cited_intervals:
        st.caption(
            "Phase 13 stores no intervals in results.json; these are quoted from its report."
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "metric": c.metric,
                        "left": c.left_arm,
                        "right": c.right_arm,
                        "mean difference": c.mean_difference,
                        "ci_low": c.ci_low,
                        "ci_high": c.ci_high,
                        "source": c.source,
                        "note": c.note,
                    }
                    for c in exp.cited_intervals
                ]
            ),
            hide_index=True,
            width="stretch",
        )

    st.markdown("##### Exploratory paired bootstrap")
    st.caption(
        "Computed now by the lab from the raw units under the current filters: scenario-clustered, "
        "2,000 resamples, seed 6612. Exploratory only; the recorded intervals above take "
        "precedence."
    )
    if len(arms) >= 2:
        c1, c2 = st.columns(2)
        left = c1.selectbox("Left arm", arms, index=len(arms) - 1)
        right = c2.selectbox("Right arm (reference)", arms, index=0)
        if left != right:
            result = catalog.paired_bootstrap(units, metric, left, right)
            if result.pairs == 0:
                st.info("No paired units for this choice.")
            else:
                verdict = (
                    "The interval includes 0: no reliable difference."
                    if result.ci_low is not None and result.ci_low <= 0 <= (result.ci_high or 0)
                    else "The interval excludes 0."
                )
                st.metric(
                    f"{left} − {right}: {catalog.HEADLINE_METRICS[metric]}",
                    f"{result.mean_difference:+.4f}",
                    help=(
                        f"95% CI [{result.ci_low:.3f}, {result.ci_high:.3f}] from "
                        f"{result.pairs} pairs in {result.clusters} scenario clusters."
                    ),
                    border=True,
                )
                st.caption(
                    f"95% CI [{result.ci_low:.3f}, {result.ci_high:.3f}] · {result.pairs} pairs · "
                    f"{result.clusters} scenarios · {verdict}"
                    + (" All differences are identical (degenerate)." if result.degenerate else "")
                )
    report = _report(key)
    if report:
        with st.expander(f"Read the report ({exp.report_path})"):
            st.markdown(report)


def _forest(recorded: pd.DataFrame) -> None:
    usable = (
        recorded.dropna(subset=["mean_difference", "ci_low", "ci_high"])
        if {"ci_low", "ci_high"} <= set(recorded)
        else pd.DataFrame()
    )
    if usable.empty:
        return
    metrics = sorted(usable["metric"].unique())
    chosen = st.selectbox("Interval metric", metrics, key="forest_metric")
    rows = usable[usable["metric"] == chosen]
    labels = [f"{r.left_arm} − {r.right_arm}" for r in rows.itertuples()]
    fig = go.Figure(
        go.Scatter(
            x=rows["mean_difference"],
            y=labels,
            mode="markers",
            marker={"size": 10, "color": ACCENT, "line": {"color": SURFACE, "width": 2}},
            error_x={
                "type": "data",
                "symmetric": False,
                "array": rows["ci_high"] - rows["mean_difference"],
                "arrayminus": rows["mean_difference"] - rows["ci_low"],
                "color": INK_2,
                "thickness": 2,
            },
            customdata=rows[["ci_low", "ci_high", "pairs"]].to_numpy(),
            hovertemplate=(
                "%{y}<br>difference %{x:.3f}<br>95% CI "
                "[%{customdata[0]:.3f}, %{customdata[1]:.3f}]"
                "<br>pairs %{customdata[2]}<extra></extra>"
            ),
        )
    )
    fig.add_vline(x=0, line_color="#777777", line_dash="dot")
    fig.update_layout(title=f"Recorded paired differences: {chosen} (95% CI)")
    st.plotly_chart(_style(fig, height=120 + 34 * len(rows)), width="stretch")


# --- page: reliability --------------------------------------------------------------------
def page_reliability() -> None:
    st.title("Reliability and policy explorer")
    st.warning(
        "**Resource isolation, not a sandbox.** Each query is policy-checked and runs in a "
        "separate "
        "worker process with a timeout, OS termination and memory limits. That worker still runs "
        "as "
        "the same OS user with the same filesystem access. The policy, not the process, is what "
        "keeps "
        "queries read-only.",
        icon=":material/shield:",
    )
    client = _client()
    scenarios, error = _scenarios()
    mode = policy.lab_mode()

    st.markdown("### SQL policy explorer")
    st.caption(
        "Type or pick a query. The verdict below comes from the same validator the API enforces, "
        "evaluated locally with no data access. Sending it runs the real policy check in the API, "
        "then the query in an isolated worker against one scenario's evidence."
    )
    example_key = st.pills(
        "Examples",
        [e.key for e in policy.EXAMPLES],
        format_func=lambda k: policy.get_example(k).label,
        default="select-evidence",
        key="policy_example",
    )
    example = policy.get_example(example_key) if example_key else None
    if example and st.session_state.get("policy_loaded") != example.key:
        st.session_state["policy_sql"] = example.sql
        st.session_state["policy_loaded"] = example.key
    sql = st.text_area("SQL", key="policy_sql", height=110, max_chars=MAX_SQL_CHARS)
    if example:
        st.caption(f"Expected: **{example.expectation}**. {example.explanation}")
    verdict = policy.preview(sql)
    if verdict.allowed:
        st.success(f"Policy preview: allowed. {verdict.reason}", icon=":material/check:")
    else:
        st.error(f"Policy preview: rejected. {verdict.reason}", icon=":material/block:")
    allowed_here = policy.may_execute(sql, mode)
    target = None
    if scenarios:
        target = st.selectbox(
            "Scenario data", [s["scenario_id"] for s in scenarios], key="policy_scenario"
        )
    disabled_reason = None
    if error:
        disabled_reason = f"API unavailable: {error}"
    elif not allowed_here:
        disabled_reason = "Restricted mode: only the curated examples can be sent to the API."
    if st.button(
        "Send to the API",
        type="primary",
        disabled=disabled_reason is not None,
        help=disabled_reason,
    ):
        # _send_query re-checks the mode: a disabled button is only a browser-side control.
        _send_query(client, target or "", sql)
    elif disabled_reason:
        st.caption(disabled_reason)

    st.divider()
    st.markdown("### Failure and recovery demos")
    st.caption(
        "Each demo triggers a real failure through the API and shows the system's actual response."
    )
    d1, d2, d3 = st.tabs(["Timeout, kill and recovery", "Authentication", "Queue and cancellation"])
    with d1:
        timeout = _tool_timeout_label()
        st.markdown(
            "Sends a recursive query that the policy allows but that cannot finish. The tool "
            "timeout "
            f"({timeout}) fires, the worker process running it is terminated, and a second query "
            "then "
            "succeeds on a fresh worker."
        )
        st.code(policy.LONG_QUERY, language="sql")
        if st.button("Run the timeout demo", disabled=bool(error), key="demo_timeout"):
            # The demo holds a SQL worker until the timeout fires, so only one runs at a time.
            if not limits.TIMEOUT_DEMO_LOCK.acquire(blocking=False):
                st.warning("Another visitor is running this demo. Try again in a few seconds.")
            else:
                try:
                    if _permit("demo"):
                        _timeout_demo(
                            client, target or (scenarios[0]["scenario_id"] if scenarios else "")
                        )
                finally:
                    limits.TIMEOUT_DEMO_LOCK.release()
    with d2:
        st.markdown(
            "Sends `GET /v1/health` twice: once without the API key, once with it. Authentication "
            "cannot be switched off from the lab."
        )
        if st.button("Run the authentication demo", key="demo_auth") and _permit("demo"):
            without = client.unauthenticated_health_status()
            try:
                client.health()
                with_key = 200
            except LabAPIError as exc:
                with_key = exc.status
            c1, c2 = st.columns(2)
            c1.metric("Without key", str(without), help="Expected 401 Unauthorized", border=True)
            c2.metric("With the lab's key", str(with_key), help="Expected 200 OK", border=True)
    with d3:
        st.markdown(
            "Queues four runs at once, then immediately asks the API to cancel the last two. A run "
            "that is still queued is cancelled outright; one already running is asked to stop at "
            "its "
            "next step; one that already finished stays completed. The statuses below are exactly "
            "what the API returned."
        )
        if (
            st.button("Run the cancellation demo", disabled=bool(error), key="demo_cancel")
            and _permit("demo")
            and _permit("run", 4)
        ):
            _cancel_demo(client, scenarios[0]["scenario_id"] if scenarios else "")

    st.divider()
    st.markdown("### What the lab will not do")
    st.markdown(
        "- No shell commands, file access or network calls: there is no control for them, "
        "and the API has no endpoint for them.\n"
        "- No unrestricted SQL: every query passes the read-only policy in the API and again "
        "in the worker.\n"
        + (
            "- No direct API exposure: on this public demo the API listens only on the host's "
            "127.0.0.1, with a key held in server memory; visitors reach only this UI, behind "
            "an access code and per-session usage limits.\n"
            if policy.is_public()
            else "- No public exposure by default: the launcher binds the API and the UI to "
            "127.0.0.1.\n"
        )
        + "- No bypass: the lab uses the same authenticated API, rate limits and timeouts as any "
        "client."
    )


def _tool_timeout_label() -> str:
    import os

    if policy.is_public():
        from evident.lab.hosted import hosted_tool_timeout

        return f"{hosted_tool_timeout():g} s, set by the hosted lab"
    value = os.environ.get("EVIDENT_LAB_TOOL_TIMEOUT_SECONDS", "").strip()
    return f"{value} s, set by the lab launcher" if value else "configured on the API"


def _send_query(client: LabClient, scenario_id: str, sql: str) -> None:
    if not policy.may_execute(sql, policy.lab_mode()):
        st.error("Not sent: only the curated examples can be sent in this mode.")
        return
    if not _permit("query"):
        return
    started = time.monotonic()
    try:
        result = client.query(scenario_id, sql)
    except LabAPIError as exc:
        elapsed = time.monotonic() - started
        st.error(f"HTTP {exc.status or 'n/a'} after {elapsed:.2f}s: {exc.message}")
        return
    elapsed = time.monotonic() - started
    rows = result.get("rows", []) or []
    st.success(
        f"HTTP 200 after {elapsed:.2f}s · {len(rows)} row(s)"
        + (" · truncated" if result.get("truncated") else "")
    )
    if rows:
        st.dataframe(pd.DataFrame(rows).astype(str), hide_index=True, width="stretch")


def _timeout_demo(client: LabClient, scenario_id: str) -> None:
    steps: list[dict[str, Any]] = []
    with st.status("Running the timeout demo…", expanded=True) as status:
        st.write("1. Sending the runaway query…")
        started = time.monotonic()
        try:
            client.query(scenario_id, policy.LONG_QUERY, timeout=120.0)
            steps.append(
                {
                    "step": "runaway query",
                    "result": "HTTP 200 (finished; unexpected)",
                    "seconds": time.monotonic() - started,
                }
            )
        except LabAPIError as exc:
            steps.append(
                {
                    "step": "runaway query",
                    "result": f"HTTP {exc.status}: {exc.message}",
                    "seconds": time.monotonic() - started,
                }
            )
        st.write("2. Sending a normal query to confirm recovery…")
        started = time.monotonic()
        try:
            result = client.query(scenario_id, "SELECT count(*) AS records FROM evidence")
            steps.append(
                {
                    "step": "recovery query",
                    "result": f"HTTP 200: {result.get('rows')}",
                    "seconds": time.monotonic() - started,
                }
            )
        except LabAPIError as exc:
            steps.append(
                {
                    "step": "recovery query",
                    "result": f"HTTP {exc.status}: {exc.message}",
                    "seconds": time.monotonic() - started,
                }
            )
        recovered = steps[-1]["result"].startswith("HTTP 200")
        status.update(
            label="Demo finished" + (": recovered" if recovered else ": did not recover"),
            state="complete" if recovered else "error",
        )
    st.dataframe(pd.DataFrame(steps).round({"seconds": 2}), hide_index=True, width="stretch")


def _cancel_demo(client: LabClient, scenario_id: str) -> None:
    arms = ["baseline", "structured", "coverage", "coverage_verification"]
    created: list[tuple[str, str]] = []
    for arm in arms:
        try:
            created.append((arm, client.create_run(scenario_id, arm, 4242)["run_id"]))
        except LabAPIError as exc:
            st.error(f"Could not queue the {arm} run: {exc.message}")
    responses: dict[str, str] = {}
    for _arm, run_id in created[2:]:
        try:
            responses[run_id] = str(client.cancel_run(run_id).get("status"))
        except LabAPIError as exc:
            responses[run_id] = exc.message
    rows = []
    for arm, run_id in created:
        try:
            final = client.wait_for_run(run_id, deadline_seconds=30.0)
            final_status = str(final.get("status"))
        except LabAPIError as exc:
            final_status = exc.message
        rows.append(
            {
                "strategy": arm,
                "run": run_id[:12],
                "cancel requested": run_id in responses,
                "cancel response": responses.get(run_id, ""),
                "final status": final_status,
            }
        )
        _remember_run(
            {
                "run_id": run_id,
                "kind": "async",
                "scenario_id": scenario_id,
                "arm": arm,
                "seed": 4242,
                "status": final_status,
                "submitted": datetime.now(UTC).strftime("%H:%M:%S"),
                "note": "cancellation demo",
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(
        "The fixture backend is fast, so a run may finish before its cancellation arrives. That "
        "outcome is shown as it happened."
    )


# --- page: transparency -------------------------------------------------------------------
ARCHITECTURE_DOT = """
digraph G {
  rankdir=TB; bgcolor="transparent"; nodesep=0.35; ranksep=0.3;
  node [shape=box, style="rounded,filled", fillcolor="#191919", color="#3a3a3a",
        fontcolor="#efefef", fontname="Helvetica", fontsize=11];
  edge [color="#777777", fontcolor="#9c9c9c", fontname="Helvetica", fontsize=9];
  ui [label="Lab UI (Streamlit)\\nkey held server-side"];
  api [label="FastAPI /v1\\nauth · rate limit · size limits"];
  jobs [label="Run manager\\nqueue · cancel · timeout"];
  engine [label="Execution engine\\nsteps · trace recorder"];
  tools [label="Tool executor\\ntimeout · retry · capacity"];
  policy [label="SQL policy\\nread-only SELECT"];
  pool [label="Worker process pool\\nkill on timeout · memory limit"];
  infer [label="Inference backend\\nfixture · llama.cpp · Ollama"];
  verify [label="Coverage + verifier\\nrepair loop"];
  store [label="Trace store\\nretention · size caps"];
  ui -> api [label="HTTP + X-API-Key"]; api -> jobs; jobs -> engine; engine -> tools;
  tools -> policy; policy -> pool;
  engine -> infer; engine -> verify; engine -> store;
}
"""


def page_transparency() -> None:
    st.title("Transparency")
    arch, method, limits, repro, security = st.tabs(
        ["Architecture", "Methodology", "Limitations", "Reproducibility", "Security posture"]
    )
    with arch:
        diagram, notes = st.columns([3, 2], gap="large")
        diagram.graphviz_chart(ARCHITECTURE_DOT, width="stretch")
        notes.markdown(
            "The lab is a client of the same `/v1` API that any other client uses. It holds the "
            "API "
            "key in its server process, removes the key-derived owner field before display, and "
            "shows "
            "tool payloads only as size metadata."
        )
    with method:
        st.markdown(
            "- **Arms.** Baseline (free text), structured output, evidence-coverage enforcement, "
            "and "
            "coverage plus deterministic verification with a bounded repair loop.\n"
            "- **Scoring.** Rule-based: required and forbidden answer terms, required evidence, "
            "citation "
            "validity. No human adjudication.\n"
            "- **Statistics.** Paired comparisons within one run, scenario-clustered bootstrap "
            "CIs. "
            "Runs with different models, prompts or datasets are never pooled.\n"
            "- **Pre-registration.** Phase 13 fixed its GO/NO-GO floors before running and "
            "reported NO-GO."
        )
    with limits:
        st.markdown(
            "- Small local models (Qwen2.5 0.5B and 1.5B, CPU), synthetic controlled scenarios, "
            "small n.\n"
            "- Verification is lexical and tied to scenario metadata; it is not semantic proof.\n"
            "- The live lab uses a deterministic fixture backend unless you point it at a "
            "model-backed API.\n"
            "- Process isolation limits time and memory; it is not a security sandbox.\n"
            "- No production deployment, no external security audit, no legal review."
        )
    with repro:
        st.markdown("Run from a checkout with the project environment installed:")
        st.code(
            "python -m evident.lab                      # this lab: loopback API + UI\n"
            "python -m pytest                           # the test suite\n"
            "evident-experiment --backend fixture       # a harness check like the fixture runs",
            language="bash",
        )
        st.markdown("Recorded artifacts (read-only, repository-relative):")
        for exp in catalog.available_experiments():
            st.markdown(
                f"- `{exp.results_path}`"
                + (f" · report `{exp.report_path}`" if exp.report_path else "")
            )
    with security:
        st.markdown(
            "- API key authentication (SHA-256 digests), per-identity rate limits, request size "
            "limits.\n"
            "- Read-only SQL policy (sqlglot + DuckDB), re-checked inside the worker, with "
            "external access disabled.\n"
            "- Worker processes are terminated on timeout; Windows Job Objects or POSIX process "
            "groups and memory limits.\n"
            "- **Known advisory, not resolved:** `diskcache` PYSEC-2026-2447 / CVE-2025-69872 / "
            "GHSA-w8v5-vhqr-4h9v is reported by pip-audit. The audit is not a pass.\n"
            "- Not claimed: production readiness, sandboxing, security certification, legal "
            "clearance."
        )


# --- entry point --------------------------------------------------------------------------
PAGES: tuple[tuple[str, Callable[[], None], str, str], ...] = (
    ("home", page_home, "Home", ":material/home:"),
    ("playground", page_playground, "Playground", ":material/play_circle:"),
    ("explorer", page_explorer, "Execution explorer", ":material/account_tree:"),
    ("comparison", page_comparison, "Comparison studio", ":material/bar_chart:"),
    ("reliability", page_reliability, "Reliability and policy", ":material/shield:"),
    ("transparency", page_transparency, "Transparency", ":material/description:"),
)


def main() -> None:
    st.set_page_config(
        page_title="EVIDENT Reliability Lab", page_icon=":material/verified:", layout="wide"
    )
    st.markdown(CSS, unsafe_allow_html=True)
    if not gate.require_access():
        return
    if policy.is_public():
        st.info(FIXTURE_NOTICE, icon=":material/science:")
    pages = {
        key: st.Page(
            func,
            title=title,
            icon=icon,
            url_path=key if key != "home" else None,
            default=key == "home",
        )
        for key, func, title, icon in PAGES
    }
    st.session_state["lab_pages"] = pages
    navigation = st.navigation(list(pages.values()), position="top")
    _sidebar()
    navigation.run()
