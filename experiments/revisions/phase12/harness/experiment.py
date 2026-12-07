# ruff: noqa: E501
from __future__ import annotations

import json
import os
import platform
import random
import sys
from importlib import metadata
from pathlib import Path
from typing import Any

from harness.agent import ARMS, Phase12Agent
from harness.analysis import aggregate, bootstrap, render_report
from harness.contracts import Phase12ExperimentResults, Phase12RunResult
from harness.controls import deterministic_trace, oracle_trace
from harness.evaluator import compute_metrics

from evident.domain import EvidenceRecord, ToolStep
from evident.evaluation.dataset import LoadedDataset
from evident.evaluation.resources import ResourceSampler
from evident.storage.repository import EvidenceRepository
from evident.storage.sql_tool import ScenarioSQLTool
from evident.utils import sha256_file, utc_now, write_json

PACKAGES = ("evident", "duckdb", "pydantic", "llama-cpp-python", "psutil", "pip-audit")


def _versions() -> dict[str, str | None]:
    output = {}
    for name in PACKAGES:
        try:
            output[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            output[name] = None
    return output


def _harness_hashes(root: Path) -> dict[str, Any]:
    return {
        str(path.relative_to(root)): {"bytes": path.stat().st_size, "sha256": sha256_file(path)}
        for directory in (root / "harness", root / "scripts")
        for path in sorted(directory.glob("*.py"))
    }


def _source_hashes(root: Path) -> dict[str, Any]:
    project_root = root.parents[2]
    return {
        str(path.relative_to(project_root).as_posix()): {
            "bytes": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in sorted((project_root / "src/evident").rglob("*.py"))
    }


def run_experiment(
    dataset: LoadedDataset,
    backend,
    *,
    output_dir: Path,
    capability_path: Path,
    config_path: Path,
    revision_root: Path,
    mode: str,
    repeats: int | None = None,
) -> Phase12ExperimentResults:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    capability = json.loads(capability_path.read_text(encoding="utf-8"))
    if not capability.get("gate_passed"):
        raise RuntimeError("typed capability gate failed; refusing a floor-effect model benchmark")
    if mode not in {"pilot", "full"}:
        raise ValueError("mode must be pilot or full")
    selected = (
        config["pilot_scenarios"]
        if mode == "pilot"
        else [item.scenario_id for item in dataset.scenarios]
    )
    scenario_by_id = {item.scenario_id: item for item in dataset.scenarios}
    missing = set(selected) - set(scenario_by_id)
    if missing:
        raise ValueError(f"unknown scenarios: {sorted(missing)}")
    active_repeats = 1 if mode == "pilot" else (repeats or config["repeats"])
    if active_repeats < 1:
        raise ValueError("repeats must be positive")
    started = utc_now()
    run_id = f"phase12-{mode}-{started.strftime('%Y%m%dT%H%M%SZ')}-{sha256_file(config_path)[:8]}"
    run_dir = output_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    repository = EvidenceRepository(run_dir / "evidence.duckdb")
    repository.upsert(dataset.records)
    sql_tool = ScenarioSQLTool(repository)
    retrieval_audit = []
    cached: dict[str, tuple[list[EvidenceRecord], ToolStep]] = {}
    controls = []
    try:
        for scenario_id in selected:
            scenario = scenario_by_id[scenario_id]
            result = sql_tool.run(scenario.retrieval_sql, scenario_id=scenario_id)
            records = [
                record
                for evidence_id in result.evidence_ids
                if (record := repository.get(evidence_id)) is not None
                and record.scenario_id == scenario_id
            ]
            if len(records) != 3:
                raise RuntimeError(f"expected three records for {scenario_id}, got {len(records)}")
            step = ToolStep(
                tool="scenario_sql",
                input=scenario.retrieval_sql,
                row_count=result.row_count,
                evidence_ids=result.evidence_ids,
                latency_ms=result.latency_ms,
            )
            cached[scenario_id] = (records, step)
            retrieval_audit.append(
                {
                    "scenario_id": scenario_id,
                    "row_count": result.row_count,
                    "evidence_ids": result.evidence_ids,
                    "latency_ms": result.latency_ms,
                    "records": len(records),
                }
            )
            for name, trace in (
                ("deterministic_control", deterministic_trace(scenario, records)),
                ("oracle_control", oracle_trace(scenario, records)),
            ):
                metrics = compute_metrics(scenario, trace, latency=0.0, peak_rss=0)
                controls.append(
                    {
                        "scenario_id": scenario_id,
                        "control": name,
                        "metrics": metrics.model_dump(mode="json"),
                        "trace": trace.model_dump(mode="json"),
                    }
                )
        write_json(run_dir / "retrieval_audit.json", retrieval_audit)
        write_json(run_dir / "controls.json", controls)
        agent = Phase12Agent(
            backend,
            sql_tool,
            max_tokens_legacy=config["max_tokens_legacy"],
            max_tokens_extraction=config["max_tokens_extraction"],
            max_tokens_conclusion=config["max_tokens_conclusion"],
            temperature=config["temperature"],
            confidence_threshold=config["confidence_threshold"],
        )
        planned = []
        run_order = []
        for repeat in range(1, active_repeats + 1):
            units = [(scenario_id, arm) for scenario_id in selected for arm in ARMS]
            random.Random(config["seed"] + repeat).shuffle(units)  # noqa: S311 - reproducible order
            for scenario_id, arm in units:
                planned.append((repeat, scenario_id, arm))
                run_order.append({"repeat": repeat, "scenario_id": scenario_id, "arm": arm})
        write_json(run_dir / "run_plan.json", run_order)
        run_config = {
            **config,
            "mode": mode,
            "repeats": active_repeats,
            "scenario_ids": selected,
            "protocol_sha256": sha256_file(config_path),
            "capability_sha256": sha256_file(capability_path),
            "capability_gate_passed": True,
        }
        provisional = Phase12ExperimentResults(
            run_id=run_id,
            dataset_id=dataset.manifest.dataset_id,
            synthetic=True,
            started_at=started.isoformat(),
            completed_at="",
            backend=backend.describe(),
            config=run_config,
            run_order=run_order,
            results=[],
        )
        for index, (repeat, scenario_id, arm) in enumerate(planned, start=1):
            scenario = scenario_by_id[scenario_id]
            records, step = cached[scenario_id]
            seed = config["seed"] + repeat * 1009
            sampler = ResourceSampler(interval=0.1)
            trace = None
            metrics = None
            error = None
            with sampler.measure() as resources:
                try:
                    trace = agent.run(scenario, records, arm, seed=seed, retrieval_step=step)
                    metrics = compute_metrics(scenario, trace, latency=0.0, peak_rss=0)
                except Exception as exc:
                    error = f"{type(exc).__name__}: {exc}"
            latency = resources.duration_seconds
            if metrics is not None:
                metrics.end_to_end_latency_seconds = latency
                metrics.peak_rss_bytes = int(resources.rss_peak_mib * 1024**2)
            provisional.results.append(
                Phase12RunResult(
                    scenario_id=scenario_id,
                    arm=arm,
                    repeat=repeat,
                    seed=seed,
                    trace=trace,
                    metrics=metrics,
                    end_to_end_latency_seconds=resources.duration_seconds,
                    peak_rss_bytes=int(resources.rss_peak_mib * 1024**2),
                    error=error,
                )
            )
            provisional.completed_at = utc_now().isoformat()
            write_json(run_dir / "checkpoint.json", provisional.model_dump(mode="json"))
            print(
                f"[{index}/{len(planned)}] repeat={repeat} scenario={scenario_id} arm={arm} error={error}",
                flush=True,
            )
    finally:
        repository.close()
    provisional.completed_at = utc_now().isoformat()
    provisional.aggregates = [aggregate(provisional, arm) for arm in ARMS]
    provisional.paired_differences = [
        bootstrap(
            provisional,
            metric,
            contrast["left"],
            contrast["right"],
            config["seed"],
            config["bootstrap_resamples"],
        )
        for metric in (*config["primary_metrics"], *config["secondary_metrics"])
        for contrast in config["primary_contrasts"]
    ]
    write_json(run_dir / "results.json", provisional.model_dump(mode="json"))
    (run_dir / "report.md").write_text(render_report(provisional), encoding="utf-8")
    manifest = {
        "run_id": run_id,
        "created_at": utc_now().isoformat(),
        "host": {
            "platform": platform.platform(),
            "python": sys.version,
            "cpu_count_logical": os.cpu_count(),
        },
        "package_versions": _versions(),
        "dataset_manifest_sha256": sha256_file(dataset.root / "manifest.json"),
        "backend": provisional.backend,
        "config": run_config,
        "harness_hashes": _harness_hashes(revision_root),
        "source_hashes": _source_hashes(revision_root),
        "result_files": {
            name: {"bytes": (run_dir / name).stat().st_size, "sha256": sha256_file(run_dir / name)}
            for name in (
                "results.json",
                "report.md",
                "checkpoint.json",
                "controls.json",
                "retrieval_audit.json",
                "run_plan.json",
                "evidence.duckdb",
            )
        },
    }
    write_json(run_dir / "manifest.json", manifest)
    return provisional
