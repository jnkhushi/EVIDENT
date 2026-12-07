"""Read-only catalog of the recorded EVIDENT experiments.

Every number the lab shows about past experiments comes from here, and everything here is
read from the preserved ``results.json`` files at display time. Nothing is written, nothing is
merged across runs, and machine-specific fields (absolute model paths, hostnames) are dropped
before anything reaches the UI.
"""

from __future__ import annotations

import json
import os
import random
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean
from typing import Any

# Headline metrics shared by every recorded experiment. Each experiment stores them under
# slightly different names; ``Experiment.metric_keys`` maps the shared name to the stored one.
HEADLINE_METRICS: dict[str, str] = {
    "correct": "Conclusion / answer correct",
    "completed": "Task completed",
    "schema_valid": "Schema valid",
}

# Kinds decide how an experiment may be described. Fixture runs are never measurements.
KIND_LABELS: dict[str, str] = {
    "harness_check": "Harness check (fixture backend, not a model measurement)",
    "pilot": "Local-model pilot",
    "controlled": "Controlled experiment",
    "go_nogo": "GO/NO-GO pilot",
}


@dataclass(frozen=True)
class CitedInterval:
    """A paired difference quoted from a report because it is not stored in results.json."""

    metric: str
    left_arm: str
    right_arm: str
    mean_difference: float
    ci_low: float | None
    ci_high: float | None
    source: str
    note: str = ""


@dataclass(frozen=True)
class Experiment:
    key: str
    title: str
    kind: str
    results_path: str
    report_path: str | None
    metric_keys: dict[str, str]
    arm_field: str = "arm"
    summary: str = ""
    verdict: str | None = None
    cited_intervals: tuple[CitedInterval, ...] = ()
    caveats: tuple[str, ...] = field(default_factory=tuple)


_LEGACY_KEYS = {
    "correct": "answer_correct",
    "completed": "task_completed",
    "schema_valid": "schema_valid",
}
_PHASE12_KEYS = {
    "correct": "conclusion_correct",
    "completed": "task_completed",
    "schema_valid": "schema_valid",
}

EXPERIMENTS: tuple[Experiment, ...] = (
    Experiment(
        key="phase13",
        title="Phase 13: adaptive verification pilot (1.5B)",
        kind="go_nogo",
        results_path="experiments/revisions/phase13/results/runs/phase13-pilot-20261129T170953Z/results.json",
        report_path="experiments/revisions/phase13/analysis/phase13_final_report.md",
        metric_keys=_PHASE12_KEYS,
        arm_field="policy",
        summary=(
            "Pre-registered GO/NO-GO pilot of adaptive verification policies. It fails the joint "
            "performance floor: task completion is 0.375 or lower in every policy, against a 0.60 "
            "floor."
        ),
        verdict="NO-GO",
        cited_intervals=(
            CitedInterval(
                metric="conclusion_correct",
                left_arm="adaptive_fallback",
                right_arm="structured",
                mean_difference=0.1875,
                ci_low=0.0,
                ci_high=0.375,
                source="phase13_final_report.md §6",
                note="CI touches 0; not conclusive at n=16. adaptive_fallback is not a success.",
            ),
            CitedInterval(
                metric="task_completed",
                left_arm="adaptive_fallback",
                right_arm="structured",
                mean_difference=0.1875,
                ci_low=0.0,
                ci_high=0.375,
                source="phase13_final_report.md §6",
                note="Completion stays far below the 0.60 floor in every policy.",
            ),
        ),
        caveats=(
            "16 synthetic scenarios, one repeat per policy: 16 units per policy.",
            "adaptive_fallback's deterministic template fires only on schema-invalid units.",
        ),
    ),
    Experiment(
        key="phase12",
        title="Phase 12: typed atomic-fact pipeline (1.5B)",
        kind="controlled",
        results_path=(
            "experiments/revisions/phase12/results/runs/"
            "phase12-full-20261129T131939Z-6e515d62/results.json"
        ),
        report_path="experiments/revisions/phase12/analysis/phase12_final_report.md",
        metric_keys=_PHASE12_KEYS,
        summary=(
            "Six arms x 16 scenarios x 2 repeats. The hypothesis is not supported: typed "
            "extraction "
            "and constrained generation did not improve conclusion correctness and cost more."
        ),
        verdict="Hypothesis not supported",
        caveats=("Synthetic controlled dataset; not an official benchmark.",),
    ),
    Experiment(
        key="phase11",
        title="Phase 11: coverage and verification (1.5B)",
        kind="controlled",
        results_path=(
            "experiments/revisions/phase11/results/runs/20261128T174733Z-affdd55f/results.json"
        ),
        report_path="experiments/revisions/phase11/analysis/phase11_final_report.md",
        metric_keys=_LEGACY_KEYS,
        summary=(
            "Four arms x 10 scenarios x 2 repeats. Coverage and verification did not improve "
            "conclusion correctness for this model, prompt, verifier and dataset."
        ),
        verdict="Narrow negative result",
        caveats=("Synthetic controlled dataset; not an official benchmark.",),
    ),
    *(
        Experiment(
            key=f"pilot-{run_id}",
            title=f"Original 0.5B pilot, run {run_id}",
            kind="pilot",
            results_path=f"experiments/results/{run_id}/results.json",
            report_path=f"experiments/results/{run_id}/report.md",
            metric_keys=_LEGACY_KEYS,
            summary=(
                "One of three runs of the original 0.5B pilot. The model produced zero claims, so "
                "it established a capability floor rather than testing coverage."
            ),
            caveats=("Two units per arm in this run. Runs are shown separately, never pooled.",),
        )
        for run_id in (
            "20261128T163318Z-8bf0a98f",
            "20261128T164209Z-1d687153",
            "20261128T164940Z-a85a8903",
        )
    ),
    *(
        Experiment(
            key=f"fixture-{run_id}",
            title=f"Fixture harness check, run {run_id}",
            kind="harness_check",
            results_path=f"experiments/results/{run_id}/results.json",
            report_path=f"experiments/results/{run_id}/report.md",
            metric_keys=_LEGACY_KEYS,
            summary=(
                "Deterministic fixture backend. Validates the harness only; these are not "
                "language-model measurements."
            ),
            caveats=("Fixture output is canned; correctness numbers say nothing about a model.",),
        )
        for run_id in ("20261128T160746Z-92beae4c", "20261128T165654Z-87238452")
    ),
)


def repo_root() -> Path:
    """Find the checkout holding ``experiments/``. Never shown to the user."""
    candidates: list[Path] = []
    configured = os.environ.get("EVIDENT_LAB_ROOT", "").strip()
    if configured:
        candidates.append(Path(configured))
    candidates.append(Path.cwd())
    candidates.append(Path(__file__).resolve().parents[3])
    for candidate in candidates:
        if (candidate / "experiments").is_dir():
            return candidate
    return candidates[-1]


def get_experiment(key: str) -> Experiment:
    for experiment in EXPERIMENTS:
        if experiment.key == key:
            return experiment
    raise KeyError(key)


def available_experiments(root: Path | None = None) -> list[Experiment]:
    base = root or repo_root()
    return [item for item in EXPERIMENTS if (base / item.results_path).is_file()]


def _domain(unit: dict[str, Any]) -> str:
    domain = unit.get("domain")
    if isinstance(domain, str) and domain:
        return domain
    # Recorded units without a domain field encode it in the scenario id ("sec-…", "p12-sql-…").
    parts = str(unit.get("scenario_id", "")).split("-")
    for part in parts[:2]:
        if part == "sec":
            return "security"
        if part == "sql":
            return "sql"
    return "other"


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, int | float):
        return float(value)
    return None


@dataclass(frozen=True)
class Unit:
    arm: str
    scenario_id: str
    domain: str
    repeat: int
    values: dict[str, float | None]
    failed: bool


@dataclass(frozen=True)
class LoadedExperiment:
    experiment: Experiment
    run_id: str
    backend: str
    model: str
    dataset_id: str
    synthetic: bool
    arms: list[str]
    units: list[Unit]
    recorded_differences: list[dict[str, Any]]


def _model_name(data: dict[str, Any]) -> tuple[str, str]:
    backend = data.get("backend")
    if isinstance(backend, dict):
        # Only the backend kind and model name are kept; paths and sizes are dropped.
        kind = str(backend.get("backend", "unknown"))
        if kind == "fixture":
            return kind, "none (deterministic fixture output)"
        return kind, str(backend.get("model", "unknown"))
    model = data.get("model")
    if isinstance(model, dict):
        # Phase 13 records only the model hash; its report identifies it as the Phase 12 model.
        digest = str(model.get("sha256", ""))[:8]
        return "llama", f"Qwen2.5-1.5B-Instruct Q4_K_M (SHA-256 {digest}…)"
    return "unknown", "unknown"


def load_experiment(experiment: Experiment, root: Path | None = None) -> LoadedExperiment:
    base = root or repo_root()
    data = json.loads((base / experiment.results_path).read_text(encoding="utf-8"))
    units: list[Unit] = []
    arms: list[str] = []
    for raw in data.get("results", []):
        if not isinstance(raw, dict):
            continue
        arm = str(raw.get(experiment.arm_field, "unknown"))
        if arm not in arms:
            arms.append(arm)
        metrics = raw.get("metrics") if isinstance(raw.get("metrics"), dict) else {}
        values: dict[str, float | None] = {}
        for shared, stored in experiment.metric_keys.items():
            source = metrics.get(stored)
            if source is None and stored in raw:
                source = raw.get(stored)
            values[shared] = _as_float(source)
        units.append(
            Unit(
                arm=arm,
                scenario_id=str(raw.get("scenario_id", "")),
                domain=_domain(raw),
                repeat=int(raw.get("repeat", 1) or 1),
                values=values,
                failed=bool(raw.get("error")),
            )
        )
    backend, model = _model_name(data)
    differences = [
        {key: value for key, value in item.items() if key != "values"}
        for item in data.get("paired_differences", []) or []
        if isinstance(item, dict)
    ]
    return LoadedExperiment(
        experiment=experiment,
        run_id=str(data.get("run_id", experiment.key)),
        backend=backend,
        model=model,
        dataset_id=str(data.get("dataset_id") or f"{experiment.key} synthetic scenarios"),
        synthetic=bool(data.get("synthetic", True)),
        arms=arms,
        units=units,
        recorded_differences=differences,
    )


def filter_units(
    units: Iterable[Unit],
    *,
    domains: Iterable[str] | None = None,
    scenarios: Iterable[str] | None = None,
) -> list[Unit]:
    domain_set = set(domains) if domains is not None else None
    scenario_set = set(scenarios) if scenarios is not None else None
    return [
        unit
        for unit in units
        if (domain_set is None or unit.domain in domain_set)
        and (scenario_set is None or unit.scenario_id in scenario_set)
    ]


def arm_summary(units: Iterable[Unit], arms: Iterable[str]) -> list[dict[str, Any]]:
    """Per-arm means of the headline metrics, with the sample size behind each one."""
    pool = list(units)
    rows: list[dict[str, Any]] = []
    for arm in arms:
        members = [unit for unit in pool if unit.arm == arm]
        row: dict[str, Any] = {"arm": arm, "units": len(members)}
        row["failures"] = sum(1 for unit in members if unit.failed)
        for metric in HEADLINE_METRICS:
            observed = [
                unit.values[metric] for unit in members if unit.values.get(metric) is not None
            ]
            row[metric] = mean(observed) if observed else None  # type: ignore[arg-type]
            row[f"{metric}_n"] = len(observed)
        rows.append(row)
    return rows


@dataclass(frozen=True)
class BootstrapResult:
    metric: str
    left_arm: str
    right_arm: str
    pairs: int
    clusters: int
    mean_difference: float | None
    ci_low: float | None
    ci_high: float | None
    resamples: int
    degenerate: bool


def paired_bootstrap(
    units: Iterable[Unit],
    metric: str,
    left_arm: str,
    right_arm: str,
    *,
    resamples: int = 2000,
    seed: int = 6612,
) -> BootstrapResult:
    """Scenario-clustered paired bootstrap of ``left - right`` over the given units.

    Units are paired on (scenario, repeat) inside one experiment only. This is an exploratory
    recomputation for filtered views; the recorded intervals in each run remain authoritative.
    """
    by_key: dict[tuple[str, int], dict[str, float]] = {}
    for unit in units:
        value = unit.values.get(metric)
        if value is None or unit.arm not in (left_arm, right_arm):
            continue
        by_key.setdefault((unit.scenario_id, unit.repeat), {})[unit.arm] = value
    clusters: dict[str, list[float]] = {}
    for (scenario, _repeat), pair in sorted(by_key.items()):
        if left_arm in pair and right_arm in pair:
            clusters.setdefault(scenario, []).append(pair[left_arm] - pair[right_arm])
    differences = [value for values in clusters.values() for value in values]
    if not differences:
        return BootstrapResult(metric, left_arm, right_arm, 0, 0, None, None, None, 0, True)
    observed = mean(differences)
    names = sorted(clusters)
    rng = random.Random(seed)  # noqa: S311 - statistical resampling, not security
    estimates: list[float] = []
    for _ in range(resamples):
        sample = [value for _ in names for value in clusters[rng.choice(names)]]
        estimates.append(mean(sample))
    estimates.sort()
    low = estimates[int(0.025 * (len(estimates) - 1))]
    high = estimates[int(0.975 * (len(estimates) - 1))]
    return BootstrapResult(
        metric=metric,
        left_arm=left_arm,
        right_arm=right_arm,
        pairs=len(differences),
        clusters=len(names),
        mean_difference=observed,
        ci_low=low,
        ci_high=high,
        resamples=resamples,
        degenerate=len(set(differences)) == 1,
    )


def read_report(experiment: Experiment, root: Path | None = None) -> str | None:
    if experiment.report_path is None:
        return None
    path = (root or repo_root()) / experiment.report_path
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")
