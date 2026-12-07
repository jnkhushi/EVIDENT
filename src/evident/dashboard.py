from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import quote

import httpx
import pandas as pd
import plotly.express as px
import streamlit as st

from evident.agents.runner import ARMS
from evident.config import Settings

ARM_LABELS = {
    "baseline": "Original baseline",
    "structured": "Structured-output baseline",
    "coverage": "Evidence-coverage enforcement",
    "coverage_verification": "Coverage + deterministic verification",
}


def _api_url() -> str:
    return os.environ.get("EVIDENT_API_URL", "http://127.0.0.1:8000").rstrip("/")


def _api_headers() -> dict[str, str]:
    key = os.environ.get("EVIDENT_API_KEY", "").strip()
    return {"X-API-Key": key} if key else {}


def _get(path: str, timeout: float = 30.0) -> Any:
    response = httpx.get(
        f"{_api_url()}{path}",
        headers=_api_headers(),
        timeout=timeout,
        trust_env=False,
    )
    response.raise_for_status()
    return response.json()


def _post(path: str, payload: dict[str, Any]) -> Any:
    response = httpx.post(
        f"{_api_url()}{path}",
        json=payload,
        headers=_api_headers(),
        timeout=600.0,
        trust_env=False,
    )
    response.raise_for_status()
    return response.json()


def _investigation_tab(settings: Settings) -> None:
    st.subheader("Run an investigation")
    try:
        scenario_list = _get("/scenarios")
    except httpx.HTTPError as exc:
        st.error(f"API unavailable at {_api_url()}: {exc}")
        return
    options = {item["scenario_id"]: item for item in scenario_list}
    scenario_id = st.selectbox("Scenario", list(options), format_func=lambda value: value)
    arm = st.selectbox(
        "Experiment arm",
        list(ARMS),
        format_func=lambda value: ARM_LABELS[value],
    )
    seed = st.number_input("Seed", min_value=0, max_value=2_147_483_647, value=1337)
    if not st.button("Investigate", type="primary"):
        return
    with st.spinner("Retrieving evidence and generating a trace..."):
        try:
            response = _post(
                "/investigate",
                {"scenario_id": scenario_id, "arm": arm, "seed": seed},
            )
        except httpx.HTTPError as exc:
            st.error(f"Investigation failed: {exc}")
            return
    trace = response["trace"]
    metrics = response["metrics"]
    execution = response["execution"]
    st.markdown(f"### {options[scenario_id]['question']}")
    st.success(trace["output"]["conclusion"])
    st.caption(
        f"execution_id={execution['execution_id']} · "
        f"trace_persisted={execution['trace_persisted']} · "
        f"trace_error={execution.get('trace_error') or 'none'}"
    )
    columns = st.columns(4)
    columns[0].metric("Coverage", _format_optional(metrics["coverage_rate"]))
    columns[1].metric("Attribution", _format_optional(metrics["attribution_accuracy"]))
    columns[2].metric("Repairs", trace["repair_attempts"])
    columns[3].metric("Tokens", metrics["total_tokens"])
    st.caption(
        f"schema_valid={trace['schema_valid']} · "
        f"verification_passed={metrics['verification_passed']} · "
        f"answer_rule_correct={metrics['answer_correct']} · "
        f"estimated_tokens={metrics['estimated_tokens']}"
    )
    if trace["output"]["claims"]:
        st.markdown("#### Claims")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "claim_id": claim["claim_id"],
                        "statement": claim["statement"],
                        "evidence_ids": ", ".join(claim["evidence_ids"]),
                    }
                    for claim in trace["output"]["claims"]
                ]
            ),
            width="stretch",
            hide_index=True,
        )
    if trace["output"]["dismissals"]:
        st.markdown("#### Dismissals")
        st.dataframe(
            pd.DataFrame(trace["output"]["dismissals"]),
            width="stretch",
            hide_index=True,
        )
    st.markdown("#### Verification issues")
    if trace["verification"]["issues"]:
        st.dataframe(
            pd.DataFrame(trace["verification"]["issues"]),
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("No verification issues.")
    with st.expander("Raw generations and usage"):
        for index, raw in enumerate(trace["raw_outputs"], start=1):
            st.text_area(f"Generation {index}", raw, height=180)
        st.dataframe(
            pd.DataFrame(trace["generations"]),
            width="stretch",
            hide_index=True,
        )


def _safe_api_error(exc: Exception) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return "API request timed out."
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status == 401:
            return "Unauthorized or missing API key."
        if status == 404:
            return "Not found or unavailable."
        if status == 429:
            return "Rate limit exceeded."
        return "API request failed."
    if isinstance(exc, ValueError):
        return "Trace unavailable (corrupt or malformed response)."
    if isinstance(exc, httpx.HTTPError):
        return "API unavailable."
    return "Unexpected dashboard error."


def _execution_payload(run: Any) -> dict[str, Any]:
    if not isinstance(run, dict):
        return {}
    result = run.get("result")
    if not isinstance(result, dict):
        return {}
    execution = result.get("execution")
    return execution if isinstance(execution, dict) else {}


def _trace_persistence(run: Any) -> tuple[bool | None, str | None]:
    execution = _execution_payload(run)
    persisted = execution.get("trace_persisted")
    error = execution.get("trace_error")
    return (
        persisted if isinstance(persisted, bool) else None,
        error if isinstance(error, str) else None,
    )


def _fetch_trace(run_id: str) -> dict[str, Any]:
    encoded = quote(run_id, safe="")
    run: Any = None
    record: Any = None
    error: str | None = None
    try:
        run = _get(f"/runs/{encoded}", timeout=10.0)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code != 404:
            return {"run": None, "trace": None, "error": _safe_api_error(exc)}
    except (httpx.HTTPError, ValueError) as exc:
        return {"run": None, "trace": None, "error": _safe_api_error(exc)}

    try:
        # The API wraps the stored record: {"run_id": ..., "trace": {...}}.
        response = _get(f"/runs/{encoded}/trace", timeout=10.0)
        record = response.get("trace") if isinstance(response, dict) else None
        if not isinstance(record, dict):
            record = None
            error = "Trace unavailable (malformed response)."
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            persisted, trace_error = _trace_persistence(run)
            if persisted is False and trace_error:
                error = f"Trace was not persisted ({trace_error})."
            else:
                error = "Trace unavailable (missing, expired, corrupt, oversized, or inaccessible)."
        else:
            error = _safe_api_error(exc)
    except (httpx.HTTPError, ValueError) as exc:
        error = _safe_api_error(exc)
    return {"run": run, "trace": record, "error": error}


def _sorted_lifecycle(record: dict[str, Any]) -> list[dict[str, Any]]:
    events = [event for event in record.get("lifecycle", []) if isinstance(event, dict)]
    indexed = list(enumerate(events))
    indexed.sort(key=lambda item: (str(item[1].get("timestamp", "")), item[0]))
    return [event for _index, event in indexed]


def _tool_events(record: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        event for event in record.get("events", []) if isinstance(event, dict) and event.get("tool")
    ]


def _evidence_refs(record: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    for event in _tool_events(record):
        for ref in event.get("evidence_refs", []) or []:
            value = str(ref)
            if value and value not in refs:
                refs.append(value)
    return refs


def _render_metrics(metrics: Any) -> None:
    if not isinstance(metrics, dict) or not metrics:
        st.info("No execution metrics are available in the stored trace.")
        return
    st.dataframe(pd.DataFrame([metrics]), width="stretch", hide_index=True)


def _render_run_summary(run: dict[str, Any]) -> None:
    execution = _execution_payload(run)
    status = str(run.get("status", "unknown"))
    state = execution.get("state") or "unknown"
    st.markdown(f"### Execution `{run.get('run_id', '')}`")
    columns = st.columns(4)
    columns[0].metric("Run status", status)
    columns[1].metric("Lifecycle state", str(state))
    columns[2].metric("Duration (ms)", _format_optional(execution.get("duration_ms")))
    columns[3].metric("Trace persisted", str(execution.get("trace_persisted", "unknown")))
    details = {
        "scenario_id": run.get("scenario_id", ""),
        "arm": run.get("arm", ""),
        "seed": run.get("seed", ""),
        "started_at": execution.get("started_at", ""),
        "finished_at": execution.get("finished_at", ""),
        "error": run.get("error") or execution.get("error") or "",
    }
    st.caption(
        f"scenario={details['scenario_id']} · arm={details['arm']} · seed={details['seed']} · "
        f"started={details['started_at'] or 'N/A'} · finished={details['finished_at'] or 'N/A'}"
    )
    if details["error"]:
        st.warning(f"Safe error summary: {details['error']}")
    trace_error = execution.get("trace_error")
    if trace_error:
        st.warning(f"Trace persistence issue: {trace_error}")
    _render_metrics(execution.get("metrics"))


def _render_lifecycle(record: dict[str, Any]) -> None:
    st.markdown("#### Lifecycle timeline")
    events = _sorted_lifecycle(record)
    if not events:
        st.info("The stored trace contains no lifecycle events.")
        return
    rows = [
        {
            "timestamp": event.get("timestamp", ""),
            "kind": event.get("kind", ""),
            "data": json.dumps(event.get("data", {}), sort_keys=True, default=str),
        }
        for event in events
    ]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.info("Step-level history is not persisted in the stored trace.")


def _render_tools(record: dict[str, Any]) -> None:
    st.markdown("#### Tool activity")
    events = _tool_events(record)
    if not events:
        st.info("The stored trace contains no tool events.")
        return
    rows = [
        {
            "tool": event.get("tool", ""),
            "outcome": _enum_value(event.get("outcome")),
            "duration_ms": event.get("duration_ms", ""),
            "attempt": event.get("attempt", ""),
            "retry_decision": event.get("retry_decision", ""),
            "error_category": _enum_value(event.get("error_category")),
            "input_meta": json.dumps(event.get("input_meta", {}), sort_keys=True, default=str),
            "output_meta": json.dumps(event.get("output_meta", {}), sort_keys=True, default=str),
            "evidence_refs": ", ".join(str(ref) for ref in event.get("evidence_refs", []) or []),
        }
        for event in events
    ]
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.caption("Raw tool inputs and outputs are not present in the stored trace.")


def _enum_value(value: Any) -> str:
    return str(getattr(value, "value", value) or "")


def _render_evidence(record: dict[str, Any]) -> None:
    st.markdown("#### Evidence and provenance")
    retrieved = [str(item) for item in record.get("partial_evidence_ids", []) or []]
    verified = [str(item) for item in record.get("verified_evidence_ids", []) or []]
    referenced = _evidence_refs(record)
    columns = st.columns(3)
    columns[0].markdown("**Retrieved (not necessarily verified)**")
    columns[0].write(", ".join(retrieved) if retrieved else "None recorded")
    columns[1].markdown("**Verified**")
    columns[1].write(", ".join(verified) if verified else "None recorded")
    columns[2].markdown("**Referenced by tool events**")
    columns[2].write(", ".join(referenced) if referenced else "None recorded")
    st.caption("A trace reference is not proof of verification.")


def _render_trace_record(record: dict[str, Any]) -> None:
    st.markdown(f"### Stored trace `{record.get('execution_id', '')}`")
    columns = st.columns(4)
    columns[0].metric("State", str(record.get("state", "unknown")))
    columns[1].metric("Duration (ms)", _format_optional(record.get("duration_ms")))
    columns[2].metric("Dropped events", record.get("dropped_events", 0))
    columns[3].metric("Agent", str(record.get("agent", "unknown")))
    st.caption(
        f"request_id={record.get('request_id', '')} · "
        f"scenario={record.get('scenario_id', '')} · arm={record.get('arm', '')} · "
        f"seed={record.get('seed', '')}"
    )
    if record.get("error"):
        st.warning(f"Safe error summary: {record['error']}")
    _render_lifecycle(record)
    _render_tools(record)
    _render_evidence(record)
    _render_metrics(record.get("metrics"))


def _render_trace_view(view: dict[str, Any]) -> None:
    run = view.get("run")
    record = view.get("trace")
    error = view.get("error")
    if isinstance(run, dict):
        _render_run_summary(run)
    if error:
        st.error(error)
    if isinstance(record, dict):
        _render_trace_record(record)
    elif not isinstance(run, dict) and not error:
        st.info("No execution selected.")


def _traces_tab(settings: Settings) -> None:
    st.subheader("Execution traces")
    st.caption(
        "The API does not expose a private run list. Enter a run ID or execution ID "
        "returned by the API or shown after an investigation."
    )
    run_id = st.text_input("Run ID or execution ID", key="trace_run_id")
    loaded_id = st.session_state.get("trace_loaded_id")
    entered_id = run_id.strip()
    if entered_id and loaded_id and entered_id != loaded_id:
        st.session_state.pop("trace_view", None)
        st.session_state.pop("trace_loaded_id", None)
    if st.button("Load trace", key="load_trace", type="primary"):
        value = run_id.strip()
        if not value:
            st.session_state.pop("trace_view", None)
            st.session_state.pop("trace_loaded_id", None)
            st.info("Enter a run ID to load a trace.")
        else:
            with st.spinner("Loading execution trace..."):
                view = _fetch_trace(value)
            st.session_state["trace_view"] = view
            st.session_state["trace_loaded_id"] = value
    view = st.session_state.get("trace_view")
    if view is not None:
        st.caption(f"Loaded execution: `{st.session_state.get('trace_loaded_id', '')}`")
        _render_trace_view(view)
    elif not run_id:
        st.info("No execution selected. Enter a run ID to inspect its stored trace.")


def _format_optional(value: float | None) -> str:
    return "N/A" if value is None else f"{value:.3f}"


def _results_tab(settings: Settings) -> None:
    st.subheader("Experiment results")
    root = settings.results_dir
    run_ids = sorted(
        [path.name for path in root.glob("*") if (path / "results.json").is_file()],
        reverse=True,
    )
    if not run_ids:
        st.info("No experiment runs found. Run `evident-experiment --backend fixture` first.")
        return
    run_id = st.selectbox("Run", run_ids)
    run_dir = root / run_id
    results = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))
    st.caption(
        f"dataset={results['dataset_id']} · synthetic={results['synthetic']} · "
        f"backend={results['backend'].get('backend')}"
    )
    aggregates = pd.DataFrame(results["aggregates"])
    if not aggregates.empty:
        st.dataframe(aggregates, width="stretch", hide_index=True)
        chart_data = aggregates.melt(
            id_vars="arm",
            value_vars=["coverage_rate_mean", "attribution_accuracy_mean"],
            var_name="metric",
            value_name="value",
        )
        fig = px.bar(
            chart_data,
            x="arm",
            y="value",
            color="metric",
            barmode="group",
            title="Evidence and attribution metrics",
            range_y=[0, 1],
        )
        st.plotly_chart(fig, width="stretch")
    report = run_dir / "report.md"
    if report.is_file():
        with st.expander("Generated Markdown report"):
            st.markdown(report.read_text(encoding="utf-8"))


def main() -> None:
    """Streamlit entry point: the interactive reliability lab (``evident.lab.app``)."""
    from evident.lab.app import main as lab_main

    lab_main()


def legacy_main() -> None:
    """The original three-tab review dashboard, kept for its tested helpers."""
    st.set_page_config(page_title="EVIDENT", page_icon="E", layout="wide")
    settings = Settings()
    st.title("EVIDENT")
    st.caption("Don't just generate answers. Prove what supports them.")
    st.sidebar.header("Review workspace")
    st.sidebar.write(f"API: `{_api_url()}`")
    st.sidebar.write(f"Backend setting: `{settings.backend}`")
    investigation, results, traces = st.tabs(
        ["Investigation", "Experiment results", "Execution traces"]
    )
    with investigation:
        _investigation_tab(settings)
    with results:
        _results_tab(settings)
    with traces:
        _traces_tab(settings)


THEME_ARGS = (
    "--theme.base",
    "dark",
    "--theme.primaryColor",
    "#338ced",
    "--theme.backgroundColor",
    "#0b0b0b",
    "--theme.secondaryBackgroundColor",
    "#191919",
    "--theme.textColor",
    "#efefef",
    "--client.toolbarMode",
    "minimal",
)


def streamlit_argv(host: str, port: str) -> list[str]:
    """``streamlit run`` arguments for this script, bound to ``host:port`` with the lab theme."""
    from pathlib import Path

    return [
        "streamlit",
        "run",
        str(Path(__file__).resolve()),
        *THEME_ARGS,
        "--server.address",
        host,
        "--server.port",
        port,
    ]


def run() -> None:
    import sys

    from streamlit.web import cli as streamlit_cli

    host = os.environ.get("EVIDENT_DASHBOARD_HOST", "127.0.0.1")
    port = os.environ.get("EVIDENT_DASHBOARD_PORT", "8501")
    os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
    sys.argv = streamlit_argv(host, port)
    raise SystemExit(streamlit_cli.main())


if __name__ == "__main__":
    main()
