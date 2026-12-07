from __future__ import annotations

import random
from statistics import mean
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from evident.evaluation.runner_models import ExperimentResults


class ArmAggregate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    arm: str
    units: int
    successful_traces: int
    failures: int
    coverage_rate_mean: float | None = None
    claim_accounting_rate_mean: float | None = None
    retrieval_precision_mean: float | None = None
    retrieval_recall_mean: float | None = None
    citation_precision_mean: float | None = None
    citation_recall_mean: float | None = None
    attribution_accuracy_mean: float | None = None
    unsupported_claim_rate_mean: float | None = None
    incorrect_citation_rate_mean: float | None = None
    unknown_citation_rate_mean: float | None = None
    schema_valid_rate: float | None = None
    verification_pass_rate: float | None = None
    task_completion_rate: float | None = None
    answer_accuracy: float | None = None
    prompt_tokens_mean: float | None = None
    completion_tokens_mean: float | None = None
    generation_latency_seconds_mean: float | None = None
    end_to_end_latency_seconds_mean: float | None = None
    repair_attempts_mean: float | None = None
    rss_peak_mib_mean: float | None = None
    estimated_tokens: bool = True


class PairedDifference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric: str
    left_arm: str
    right_arm: str
    pairs: int
    mean_difference: float | None = None
    ci_low: float | None = None
    ci_high: float | None = None
    resamples: int = 0


def _mean(values: list[float]) -> float | None:
    return mean(values) if values else None


def _rate(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def aggregate_arm(results: ExperimentResults, arm: str) -> ArmAggregate:
    units = [result for result in results.results if result.arm == arm]
    scored = [result for result in units if result.metrics is not None]
    metrics = [result.metrics for result in scored if result.metrics is not None]
    answers = [metric.answer_correct for metric in metrics if metric.answer_correct is not None]
    return ArmAggregate(
        arm=arm,
        units=len(units),
        successful_traces=len(scored),
        failures=len(units) - len(scored),
        coverage_rate_mean=_mean(
            [metric.coverage_rate for metric in metrics if metric.coverage_rate is not None]
        ),
        claim_accounting_rate_mean=_mean(
            [
                metric.claim_accounting_rate
                for metric in metrics
                if metric.claim_accounting_rate is not None
            ]
        ),
        retrieval_precision_mean=_mean(
            [
                metric.retrieval_precision
                for metric in metrics
                if metric.retrieval_precision is not None
            ]
        ),
        retrieval_recall_mean=_mean(
            [metric.retrieval_recall for metric in metrics if metric.retrieval_recall is not None]
        ),
        citation_precision_mean=_mean(
            [
                metric.citation_precision
                for metric in metrics
                if metric.citation_precision is not None
            ]
        ),
        citation_recall_mean=_mean(
            [metric.citation_recall for metric in metrics if metric.citation_recall is not None]
        ),
        attribution_accuracy_mean=_mean(
            [
                metric.attribution_accuracy
                for metric in metrics
                if metric.attribution_accuracy is not None
            ]
        ),
        unsupported_claim_rate_mean=_mean(
            [
                metric.unsupported_claim_rate
                for metric in metrics
                if metric.unsupported_claim_rate is not None
            ]
        ),
        incorrect_citation_rate_mean=_mean(
            [
                metric.incorrect_citation_rate
                for metric in metrics
                if metric.incorrect_citation_rate is not None
            ]
        ),
        unknown_citation_rate_mean=_mean(
            [
                metric.unknown_citation_rate
                for metric in metrics
                if metric.unknown_citation_rate is not None
            ]
        ),
        schema_valid_rate=_rate(sum(metric.schema_valid for metric in metrics), len(units)),
        verification_pass_rate=_rate(
            sum(metric.verification_passed for metric in metrics), len(units)
        ),
        task_completion_rate=_rate(sum(metric.task_completed for metric in metrics), len(units)),
        answer_accuracy=_rate(sum(answers), len(answers)),
        prompt_tokens_mean=_mean([float(metric.prompt_tokens) for metric in metrics]),
        completion_tokens_mean=_mean([float(metric.completion_tokens) for metric in metrics]),
        generation_latency_seconds_mean=_mean(
            [metric.generation_latency_seconds for metric in metrics]
        ),
        end_to_end_latency_seconds_mean=_mean(
            [result.end_to_end_latency_seconds for result in scored]
        ),
        repair_attempts_mean=_mean([float(metric.repair_attempts) for metric in metrics]),
        rss_peak_mib_mean=_mean([result.resources.rss_peak_mib for result in units]),
        estimated_tokens=all(metric.estimated_tokens for metric in metrics),
    )


def bootstrap_paired_difference(
    results: ExperimentResults,
    metric_name: str,
    *,
    left_arm: str,
    right_arm: str,
    seed: int,
    resamples: int = 1000,
) -> PairedDifference:
    if resamples < 1:
        raise ValueError("bootstrap resamples must be positive")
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
        if isinstance(left_value, (int, float)) and isinstance(right_value, (int, float)):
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
    bootstrapped: list[float] = []
    for _ in range(resamples):
        sample = [generator.choice(differences) for _ in differences]
        bootstrapped.append(mean(sample))
    bootstrapped.sort()
    return PairedDifference(
        metric=metric_name,
        left_arm=left_arm,
        right_arm=right_arm,
        pairs=len(differences),
        mean_difference=mean(differences),
        ci_low=bootstrapped[int(0.025 * (resamples - 1))],
        ci_high=bootstrapped[int(0.975 * (resamples - 1))],
        resamples=resamples,
    )
