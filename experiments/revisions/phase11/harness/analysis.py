from __future__ import annotations

import random
from collections import Counter
from statistics import mean
from typing import Any

from evident.evaluation.statistics import PairedDifference
from harness.experiment_models import Phase11ExperimentResults

MEAN_METRICS = (
    "retrieval_precision",
    "retrieval_recall",
    "coverage_rate",
    "claim_accounting_rate",
    "citation_precision",
    "citation_recall",
    "attribution_precision",
    "attribution_recall",
    "unsupported_claim_rate",
    "incorrect_citation_rate",
    "unknown_citation_rate",
    "claim_fact_mismatch_rate",
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "generation_latency_seconds",
    "retrieval_latency_ms",
    "end_to_end_latency_seconds",
    "output_tokens_per_second",
    "repair_attempts",
)
RATE_METRICS = (
    "schema_valid",
    "verification_passed",
    "task_completed",
    "answer_correct",
    "false_refusal",
    "missed_refusal",
    "repair_no_change",
    "repair_token_amplification",
)


def _mean(values: list[float | int | None]) -> float | None:
    present = [float(value) for value in values if value is not None]
    return mean(present) if present else None


def _rate(values: list[bool]) -> float | None:
    return mean([float(value) for value in values]) if values else None


def aggregate_phase11(results: Phase11ExperimentResults, arm: str) -> dict[str, Any]:
    units = [result for result in results.results if result.arm == arm]
    scored = [result for result in units if result.metrics is not None]
    metrics = [result.metrics for result in scored if result.metrics is not None]
    answerable = [metric for metric in metrics if metric.answer_mode == "answerable"]
    insufficient = [metric for metric in metrics if metric.answer_mode == "insufficient"]
    aggregate: dict[str, Any] = {
        "arm": arm,
        "units": len(units),
        "successful_traces": len(scored),
        "failures": len(units) - len(scored),
    }
    for name in MEAN_METRICS:
        aggregate[f"{name}_mean"] = _mean([getattr(metric, name) for metric in metrics])
    for name in RATE_METRICS:
        aggregate[f"{name}_rate"] = _rate([bool(getattr(metric, name)) for metric in metrics])
    aggregate.update(
        {
            "answerable_units": len(answerable),
            "answerable_answer_correct_rate": _rate(
                [metric.answer_correct for metric in answerable]
            ),
            "insufficient_units": len(insufficient),
            "insufficient_answer_correct_rate": _rate(
                [metric.answer_correct for metric in insufficient]
            ),
            "predicted_claim_count_mean": _mean(
                [metric.predicted_claim_count for metric in metrics]
            ),
            "citation_count_mean": _mean([metric.citation_count for metric in metrics]),
            "generation_count_mean": _mean([metric.generation_count for metric in metrics]),
            "rss_peak_mib_mean": _mean([result.resources.rss_peak_mib for result in units]),
            "estimated_tokens": all(metric.estimated_tokens for metric in metrics)
            if metrics
            else None,
            "failure_code_counts": dict(
                sorted(Counter(code for metric in metrics for code in metric.failure_codes).items())
            ),
        }
    )
    return aggregate


def bootstrap_phase11(
    results: Phase11ExperimentResults,
    metric_name: str,
    *,
    left_arm: str,
    right_arm: str,
    seed: int,
    resamples: int,
) -> PairedDifference:
    right = {
        (result.scenario_id, result.repeat): result.metrics
        for result in results.results
        if result.arm == right_arm and result.metrics is not None
    }
    differences: list[float] = []
    for result in results.results:
        if result.arm != left_arm or result.metrics is None:
            continue
        other = right.get((result.scenario_id, result.repeat))
        if other is None:
            continue
        left_value = getattr(result.metrics, metric_name)
        right_value = getattr(other, metric_name)
        if isinstance(left_value, (bool, int, float)) and isinstance(
            right_value, (bool, int, float)
        ):
            differences.append(float(left_value) - float(right_value))
    if len(differences) < 2:
        return PairedDifference(
            metric=metric_name,
            left_arm=left_arm,
            right_arm=right_arm,
            pairs=len(differences),
            resamples=resamples,
        )
    generator = random.Random(seed)  # noqa: S311 - reproducible bootstrap sampling
    samples = [mean(generator.choice(differences) for _ in differences) for _ in range(resamples)]
    samples.sort()
    return PairedDifference(
        metric=metric_name,
        left_arm=left_arm,
        right_arm=right_arm,
        pairs=len(differences),
        mean_difference=mean(differences),
        ci_low=samples[int(0.025 * (resamples - 1))],
        ci_high=samples[int(0.975 * (resamples - 1))],
        resamples=resamples,
    )


def _format(value: float | None) -> str:
    return "N/A" if value is None else f"{value:.3f}"


def render_phase11_report(results: Phase11ExperimentResults) -> str:
    lines = [
        f"# EVIDENT Phase 11 controlled experiment `{results.run_id}`",
        "",
        f"- Dataset: `{results.dataset_id}` (synthetic; not an official benchmark reproduction)",
        f"- Backend: `{results.backend.get('backend', 'unknown')}`",
        f"- Started: {results.started_at}",
        f"- Completed: {results.completed_at}",
        "",
        "## Arm aggregates",
        "",
        "| Arm | Units | Failures | Coverage | Attribution P | Attribution R | Unsupported | "
        "Incorrect citations | Completion | Answer correct | False refusal | Missed refusal | "
        "Prompt tok | Completion tok | Total tok | Latency s | Repairs | RSS MiB |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    keys = (
        "coverage_rate_mean",
        "attribution_precision_mean",
        "attribution_recall_mean",
        "unsupported_claim_rate_mean",
        "incorrect_citation_rate_mean",
        "task_completed_rate",
        "answer_correct_rate",
        "false_refusal_rate",
        "missed_refusal_rate",
        "prompt_tokens_mean",
        "completion_tokens_mean",
        "total_tokens_mean",
        "end_to_end_latency_seconds_mean",
        "repair_attempts_mean",
        "rss_peak_mib_mean",
    )
    for item in results.aggregates:
        values = [item["arm"], str(item["units"]), str(item["failures"])]
        values.extend(_format(item.get(key)) for key in keys)
        lines.append("| " + " | ".join(values) + " |")
    lines.extend(
        [
            "",
            "Coverage is citation-or-reasoned-dismissal accounting. Attribution requires a typed "
            "statement match plus a gold-supporting observed citation. Answer correctness is "
            "rule-based, not human judgment.",
            "",
            "## Paired bootstrap differences",
            "",
            "| Metric | Left | Right | Pairs | Mean difference | 95% CI low | 95% CI high |",
            "|---|---|---|---:|---:|---:|---:|",
        ]
    )
    for item in results.paired_differences:
        lines.append(
            f"| {item.metric} | {item.left_arm} | {item.right_arm} | {item.pairs} | "
            f"{_format(item.mean_difference)} | {_format(item.ci_low)} | {_format(item.ci_high)} |"
        )
    failures = [result for result in results.results if result.error is not None]
    lines.extend(["", "## Execution failures", ""])
    lines.extend(
        f"- `{result.scenario_id}` / `{result.arm}` / repeat {result.repeat}: {result.error}"
        for result in failures
    )
    if not failures:
        lines.append("None.")
    lines.extend(
        [
            "",
            "## Interpretation limits",
            "",
            "- Synthetic fixtures only; no official benchmark is claimed.",
            "- Confidence intervals quantify paired resampling uncertainty, not external validity "
            "or annotation correctness.",
            "- Token usage is backend-reported; VRAM is not measured on this CPU-only host.",
            "",
        ]
    )
    return "\n".join(lines)
