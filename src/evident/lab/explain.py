"""Turn a run record into an explanation of why it passed or failed.

Everything here is derived from fields the API returned. Nothing is inferred beyond them: a
missing field is reported as "not recorded" rather than guessed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

PASS, FAIL, NOT_RECORDED = "pass", "fail", "not recorded"


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def run_parts(run: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Return (execution, trace, metrics) from a run record or an investigate response."""
    result = _dict(run.get("result")) if "result" in run else run
    return _dict(result.get("execution")), _dict(result.get("trace")), _dict(result.get("metrics"))


def strip_private(record: dict[str, Any]) -> dict[str, Any]:
    """Drop the key-derived owner from a run or stored trace before display."""
    return {key: value for key, value in record.items() if key != "owner"}


def _flag(value: Any) -> str:
    if value is True:
        return PASS
    if value is False:
        return FAIL
    return NOT_RECORDED


def outcome_checks(trace: dict[str, Any], metrics: dict[str, Any]) -> list[Check]:
    checks: list[Check] = []
    repairs = trace.get("repair_attempts")
    schema = trace.get("schema_valid", metrics.get("schema_valid"))
    checks.append(
        Check(
            "Schema",
            _flag(schema),
            "Output parsed against the investigation schema"
            + (
                f" after {repairs} repair attempt(s)."
                if isinstance(repairs, int) and repairs
                else "."
            ),
        )
    )
    coverage = _dict(trace.get("coverage"))
    missing = [str(item) for item in _list(coverage.get("missing_evidence_ids"))]
    rate = metrics.get("coverage_rate")
    coverage_detail = (
        f"Coverage rate {rate:.2f}."
        if isinstance(rate, int | float)
        else "Coverage rate not recorded."
    )
    if missing:
        coverage_detail += f" Required evidence not accounted for: {', '.join(missing)}."
    checks.append(Check("Evidence coverage", _flag(coverage.get("passed")), coverage_detail))
    verification = _dict(trace.get("verification"))
    issues = [_dict(item) for item in _list(verification.get("issues"))]
    errors = sum(1 for item in issues if item.get("severity") == "error")
    warnings = sum(1 for item in issues if item.get("severity") == "warning")
    checks.append(
        Check(
            "Deterministic verification",
            _flag(verification.get("passed")),
            f"{errors} error(s) and {warnings} warning(s) from the rule-based verifier.",
        )
    )
    checks.append(
        Check(
            "Task completed",
            _flag(metrics.get("task_completed")),
            "Schema-valid output that accounts for the required evidence and claims.",
        )
    )
    checks.append(
        Check(
            "Answer rule-correct",
            _flag(metrics.get("answer_correct")),
            "Scenario answer rules (required terms, forbidden terms). Rule-based, not human "
            "judgment.",
        )
    )
    return checks


def headline(status: str, checks: list[Check]) -> str:
    if status in {"failed", "cancelled"}:
        return f"The run {status} before producing a scored result."
    if status not in {"completed", ""}:
        return f"The run is {status}."
    failed = [check.name.lower() for check in checks if check.status == FAIL]
    if not failed:
        return "Every recorded check passed."
    return "Completed, but these checks did not pass: " + ", ".join(failed) + "."


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, default=str) if value not in (None, {}, []) else ""


def tool_rows(execution: dict[str, Any]) -> list[dict[str, Any]]:
    """Tool and inference calls as recorded. Inputs and outputs appear only as size metadata."""
    rows: list[dict[str, Any]] = []
    for index, event in enumerate(_list(execution.get("events")), start=1):
        event = _dict(event)
        if not event.get("tool"):
            continue
        output = _dict(event.get("output_meta"))
        rows.append(
            {
                "#": index,
                "call": event.get("tool"),
                "outcome": str(event.get("outcome") or ""),
                "attempt": event.get("attempt"),
                "retry": event.get("retry_decision") or "",
                "error": str(event.get("error_category") or ""),
                "duration_ms": event.get("duration_ms"),
                "isolation": output.get("isolation", ""),
                "terminated": output.get("terminated", ""),
                "input": _json(event.get("input_meta")),
                "output": _json(
                    {k: v for k, v in output.items() if k not in {"isolation", "terminated"}}
                ),
                "evidence": ", ".join(str(ref) for ref in _list(event.get("evidence_refs"))),
            }
        )
    return rows


def generation_rows(trace: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for index, item in enumerate(_list(trace.get("generations")), start=1):
        item = _dict(item)
        rows.append(
            {
                "generation": index,
                "role": "initial" if index == 1 else f"repair {index - 1}",
                "backend": item.get("backend", ""),
                "model": item.get("model", ""),
                "prompt_tokens": item.get("prompt_tokens"),
                "completion_tokens": item.get("completion_tokens"),
                "estimated_tokens": item.get("estimated_tokens"),
                "latency_s": item.get("latency_seconds"),
            }
        )
    return rows


def backend_label(trace: dict[str, Any]) -> str:
    """The backend that actually produced the output, as the trace reports it."""
    generations = [_dict(item) for item in _list(trace.get("generations"))]
    names = sorted({str(item.get("backend")) for item in generations if item.get("backend")})
    return ", ".join(names) if names else "not recorded"
