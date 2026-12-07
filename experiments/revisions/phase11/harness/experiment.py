from __future__ import annotations

import json
import os
import platform
import random
import sys
import time
from importlib import metadata
from pathlib import Path
from typing import Any
from uuid import uuid4

import psutil

from evident.evaluation.dataset import LoadedDataset
from evident.evaluation.resources import ResourceSampler
from evident.storage.repository import EvidenceRepository
from evident.storage.sql_tool import ScenarioSQLTool
from evident.utils import sha256_file, utc_now, write_json
from harness.analysis import aggregate_phase11, bootstrap_phase11, render_phase11_report
from harness.controls import assert_no_gold_leakage
from harness.evaluator import compute_phase11_metrics
from harness.experiment_models import Phase11ExperimentResults, Phase11RunResult
from harness.prompts import ARMS, Phase11Agent

PACKAGES = ("evident", "duckdb", "pydantic", "llama-cpp-python", "psutil")
PRIMARY_METRICS = ("answer_correct", "task_completed")
SECONDARY_METRICS = (
    "coverage_rate",
    "attribution_precision",
    "attribution_recall",
    "unsupported_claim_rate",
    "incorrect_citation_rate",
    "false_refusal",
    "missed_refusal",
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "end_to_end_latency_seconds",
    "repair_attempts",
)


def _versions() -> dict[str, str | None]:
    values = {}
    for package in PACKAGES:
        try:
            values[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            values[package] = None
    return values


def _host() -> dict[str, Any]:
    memory = psutil.virtual_memory()
    return {
        "platform": platform.platform(),
        "python": sys.version,
        "cpu_count_logical": os.cpu_count(),
        "memory_total_gib": round(memory.total / 1024**3, 3),
        "vram_gib": None,
        "vram_reason": "CPU-only host; no CUDA or VRAM telemetry measured",
    }


def _harness_hashes(root: Path) -> dict[str, Any]:
    files = {}
    for directory in (root / "harness", root / "scripts"):
        for path in sorted(directory.glob("*.py")):
            files[str(path.relative_to(root))] = {
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
    return files


def run_phase11_experiment(
    dataset: LoadedDataset,
    backend,
    *,
    output_dir: Path,
    capability_path: Path,
    revision_root: Path,
    seed: int = 5511,
    repeats: int = 2,
    max_repairs: int = 1,
    max_tokens: int = 384,
    temperature: float = 0.2,
    bootstrap_resamples: int = 1000,
    scenario_limit: int | None = None,
) -> Phase11ExperimentResults:
    capability = json.loads(capability_path.read_text(encoding="utf-8"))
    if not capability.get("gate_passed"):
        raise RuntimeError("capability gate did not pass; refusing a floor-effect experiment")
    if repeats < 1 or bootstrap_resamples < 1 or max_tokens < 1:
        raise ValueError("experiment limits must be positive")
    if max_repairs != 1:
        raise ValueError("Phase 11 protocol permits exactly one repair")
    started = utc_now()
    run_id = f"{started.strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"
    run_dir = output_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    scenarios = dataset.scenarios[:scenario_limit] if scenario_limit else dataset.scenarios
    scenario_by_id = {scenario.scenario_id: scenario for scenario in dataset.scenarios}
    repository = EvidenceRepository(run_dir / "evidence.duckdb")
    repository.upsert(dataset.records)
    sql_tool = ScenarioSQLTool(repository)
    retrieval_audit: list[dict[str, Any]] = []
    for scenario in scenarios:
        retrieval = sql_tool.run(scenario.retrieval_sql, scenario_id=scenario.scenario_id)
        records = [repository.get(item) for item in retrieval.evidence_ids]
        records = [record for record in records if record is not None]
        if len(records) != 3:
            raise RuntimeError(
                f"expected three observed records for {scenario.scenario_id}, got {len(records)}"
            )
        assert_no_gold_leakage(scenario, records)
        retrieval_audit.append(
            {
                "scenario_id": scenario.scenario_id,
                "row_count": retrieval.row_count,
                "evidence_ids": retrieval.evidence_ids,
                "latency_ms": retrieval.latency_ms,
                "gold_leakage_check": "passed",
            }
        )
    write_json(run_dir / "retrieval_audit.json", retrieval_audit)
    agent = Phase11Agent(
        backend,
        sql_tool,
        max_tokens=max_tokens,
        max_repairs=max_repairs,
        temperature=temperature,
    )
    planned: list[tuple[int, str, str]] = []
    run_order: list[dict[str, Any]] = []
    for repeat in range(1, repeats + 1):
        units = [(scenario.scenario_id, arm) for scenario in scenarios for arm in ARMS]
        random.Random(seed + repeat).shuffle(units)  # noqa: S311 - reproducible run order
        for scenario_id, arm in units:
            planned.append((repeat, scenario_id, arm))
            run_order.append({"repeat": repeat, "scenario_id": scenario_id, "arm": arm})
    write_json(run_dir / "run_plan.json", run_order)
    run_results: list[Phase11RunResult] = []
    config = {
        "seed": seed,
        "repeats": repeats,
        "max_repairs": max_repairs,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "n_ctx": 2048,
        "threads": 2,
        "arms": list(ARMS),
        "scenario_ids": [scenario.scenario_id for scenario in scenarios],
        "bootstrap_resamples": bootstrap_resamples,
        "primary_metrics": list(PRIMARY_METRICS),
        "primary_contrasts": [
            {"left": "coverage", "right": "structured"},
            {"left": "coverage_verification", "right": "coverage"},
        ],
        "evidence_coverage_definition": "citation_or_valid_reasoned_dismissal",
        "capability_gate": {
            "path": str(capability_path),
            "sha256": sha256_file(capability_path),
            "valid_applicable_count": capability["valid_applicable_count"],
            "correct_cited_count": capability["correct_cited_count"],
        },
    }
    provisional = Phase11ExperimentResults(
        run_id=run_id,
        dataset_id=dataset.manifest.dataset_id,
        synthetic=dataset.manifest.synthetic,
        started_at=started.isoformat(),
        completed_at="",
        backend=backend.describe(),
        config=config,
        run_order=run_order,
        results=[],
    )
    try:
        for index, (repeat, scenario_id, arm) in enumerate(planned, start=1):
            unit_started = time.perf_counter()
            unit_seed = seed + repeat * 1009
            sampler = ResourceSampler(interval=0.1)
            trace = None
            metrics = None
            error = None
            with sampler.measure() as resources:
                try:
                    trace = agent.run(scenario_by_id[scenario_id], arm, seed=unit_seed)
                    metrics = compute_phase11_metrics(
                        scenario_by_id[scenario_id], trace, end_to_end_latency_seconds=0.0
                    )
                except Exception as exc:
                    error = f"{type(exc).__name__}: {exc}"
            latency = time.perf_counter() - unit_started
            if metrics is not None:
                metrics.end_to_end_latency_seconds = latency
            run_results.append(
                Phase11RunResult(
                    scenario_id=scenario_id,
                    arm=arm,
                    repeat=repeat,
                    seed=unit_seed,
                    trace=trace,
                    metrics=metrics,
                    resources=resources,
                    end_to_end_latency_seconds=latency,
                    error=error,
                )
            )
            provisional.results = run_results
            provisional.completed_at = utc_now().isoformat()
            write_json(run_dir / "checkpoint.json", provisional.model_dump(mode="json"))
            print(
                f"[{index}/{len(planned)}] repeat={repeat} scenario={scenario_id} "
                f"arm={arm} error={error}",
                flush=True,
            )
    finally:
        repository.close()
    provisional.completed_at = utc_now().isoformat()
    provisional.aggregates = [aggregate_phase11(provisional, arm) for arm in ARMS]
    provisional.paired_differences = [
        bootstrap_phase11(
            provisional,
            metric,
            left_arm=left,
            right_arm=right,
            seed=seed,
            resamples=bootstrap_resamples,
        )
        for metric in (*PRIMARY_METRICS, *SECONDARY_METRICS)
        for left, right in (
            ("coverage", "structured"),
            ("coverage_verification", "coverage"),
        )
    ]
    write_json(run_dir / "results.json", provisional.model_dump(mode="json"))
    report = render_phase11_report(provisional)
    (run_dir / "report.md").write_text(report, encoding="utf-8")
    manifest = {
        "run_id": run_id,
        "created_at": utc_now().isoformat(),
        "host": _host(),
        "package_versions": _versions(),
        "dataset": dataset.manifest.model_dump(mode="json"),
        "dataset_manifest_sha256": sha256_file(dataset.root / "manifest.json"),
        "backend": provisional.backend,
        "config": config,
        "harness_hashes": _harness_hashes(revision_root),
        "result_files": {
            name: {"bytes": (run_dir / name).stat().st_size, "sha256": sha256_file(run_dir / name)}
            for name in (
                "results.json",
                "report.md",
                "checkpoint.json",
                "retrieval_audit.json",
                "run_plan.json",
                "evidence.duckdb",
            )
        },
    }
    write_json(run_dir / "manifest.json", manifest)
    return provisional
