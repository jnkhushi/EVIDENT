from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from evident.evaluation.resources import ResourceSample
from evident.evaluation.statistics import PairedDifference
from harness.contracts import Phase11Metrics, Phase11Trace


class Phase11RunResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    arm: str
    repeat: int
    seed: int
    trace: Phase11Trace | None = None
    metrics: Phase11Metrics | None = None
    resources: ResourceSample = Field(default_factory=ResourceSample)
    end_to_end_latency_seconds: float = 0.0
    error: str | None = None


class Phase11ExperimentResults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    dataset_id: str
    synthetic: bool
    started_at: str
    completed_at: str
    backend: dict[str, Any]
    config: dict[str, Any]
    run_order: list[dict[str, Any]]
    results: list[Phase11RunResult]
    aggregates: list[dict[str, Any]] = Field(default_factory=list)
    paired_differences: list[PairedDifference] = Field(default_factory=list)
