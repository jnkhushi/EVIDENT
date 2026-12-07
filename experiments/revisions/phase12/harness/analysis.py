# ruff: noqa: E501
from __future__ import annotations

import random
from statistics import mean
from typing import Any

from harness.agent import ARMS
from harness.contracts import Phase12ExperimentResults

METRICS = (
    "atomic_fact_precision",
    "atomic_fact_recall",
    "subject_precision",
    "subject_recall",
    "predicate_accuracy",
    "object_precision",
    "object_recall",
    "evidence_precision",
    "evidence_recall",
    "accepted_fact_precision",
    "validation_precision",
    "conclusion_correct",
    "unsupported_conclusion_rate",
    "support_violation_rate",
    "task_completed",
    "refusal_accuracy",
    "false_refusal",
    "missed_refusal",
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "generation_count",
    "generation_latency_seconds",
    "retrieval_latency_ms",
    "end_to_end_latency_seconds",
    "peak_rss_bytes",
    "rejected_fact_count",
    "uncertain_fact_count",
    "schema_valid",
)


def _mean(values: list[float]) -> float | None:
    return mean(values) if values else None


def aggregate(
    results: Phase12ExperimentResults, arm: str, scenario_ids: set[str] | None = None
) -> dict[str, Any]:
    units = [
        item
        for item in results.results
        if item.arm == arm and (scenario_ids is None or item.scenario_id in scenario_ids)
    ]
    scored = [item.metrics for item in units if item.metrics is not None]
    output: dict[str, Any] = {
        "arm": arm,
        "units": len(units),
        "successful_traces": len(scored),
        "failures": len(units) - len(scored),
    }
    for name in METRICS:
        values = [getattr(item, name) for item in scored if getattr(item, name) is not None]
        if values and all(isinstance(value, bool) for value in values):
            output[name] = sum(bool(value) for value in values) / len(values)
        else:
            output[name] = _mean([float(value) for value in values])
    return output


def bootstrap(
    results: Phase12ExperimentResults, metric: str, left: str, right: str, seed: int, resamples: int
) -> dict[str, Any]:
    def scenario_values(arm: str) -> dict[str, list[float]]:
        output: dict[str, list[float]] = {}
        for item in results.results:
            if item.arm != arm or item.metrics is None:
                continue
            value = getattr(item.metrics, metric)
            if isinstance(value, (int, float)):
                output.setdefault(item.scenario_id, []).append(float(value))
        return output

    left_values = scenario_values(left)
    right_values = scenario_values(right)
    differences = []
    repeat_pairs = 0
    for scenario_id in sorted(set(left_values) & set(right_values)):
        differences.append(mean(left_values[scenario_id]) - mean(right_values[scenario_id]))
        repeat_pairs += min(len(left_values[scenario_id]), len(right_values[scenario_id]))
    base = {
        "metric": metric,
        "left_arm": left,
        "right_arm": right,
        "pairs": len(differences),
        "repeat_pairs": repeat_pairs,
        "cluster_unit": "scenario",
        "resamples": resamples,
    }
    if len(differences) < 2:
        return {
            **base,
            "mean_difference": _mean(differences),
            "ci_low": None,
            "ci_high": None,
            "degenerate": True,
        }
    generator = random.Random(seed)  # noqa: S311 - reproducible bootstrap
    samples = sorted(
        mean(generator.choice(differences) for _ in differences) for _ in range(resamples)
    )
    return {
        **base,
        "mean_difference": mean(differences),
        "ci_low": samples[int(0.025 * (resamples - 1))],
        "ci_high": samples[int(0.975 * (resamples - 1))],
        "degenerate": samples[0] == samples[-1],
    }


def render_report(results: Phase12ExperimentResults) -> str:
    lines = [
        "# Phase 12 controlled experiment",
        "",
        f"Run: `{results.run_id}`",
        "",
        "Synthetic controlled experiment; not an official benchmark.",
        "",
        "| Arm | Units | Correct | Unsupported conclusion | Atomic P | Atomic R | Evidence P | Evidence R | Completed | Refusal accuracy | Tokens | Latency s | Peak RSS bytes |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        item = aggregate(results, arm)

        def fmt(name: str, row: dict[str, Any] = item) -> str:
            value = row.get(name)
            return "N/A" if value is None else f"{value:.3f}"

        lines.append(
            f"| {arm} | {item['units']} | {fmt('conclusion_correct')} | {fmt('unsupported_conclusion_rate')} | {fmt('atomic_fact_precision')} | {fmt('atomic_fact_recall')} | {fmt('evidence_precision')} | {fmt('evidence_recall')} | {fmt('task_completed')} | {fmt('refusal_accuracy')} | {fmt('total_tokens')} | {fmt('end_to_end_latency_seconds')} | {fmt('peak_rss_bytes')} |"
        )
    lines.extend(
        [
            "",
            "Null extraction metrics for legacy arms mean not applicable, not perfect performance.",
            "",
        ]
    )
    return "\n".join(lines)
