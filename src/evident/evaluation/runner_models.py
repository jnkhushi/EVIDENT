from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evident.domain import InvestigationTrace
from evident.evaluation.metrics import MetricSet
from evident.evaluation.resources import ResourceSample
from evident.evaluation.statistics import ArmAggregate, PairedDifference


class RunResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    arm: str
    repeat: int
    seed: int
    trace: InvestigationTrace | None = None
    metrics: MetricSet | None = None
    resources: ResourceSample = Field(default_factory=ResourceSample)
    end_to_end_latency_seconds: float = 0.0
    error: str | None = None


class ExperimentResults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    dataset_id: str
    synthetic: bool
    started_at: str
    completed_at: str
    backend: dict[str, Any]
    config: dict[str, Any]
    run_order: list[dict[str, Any]]
    results: list[RunResult]
    aggregates: list[ArmAggregate]
    paired_differences: list[PairedDifference]
