from __future__ import annotations

import argparse
import os
import platform
import random
import sys
import time
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any
from uuid import uuid4

import psutil

from evident.agents.runner import ARMS, InvestigationAgent
from evident.config import Settings
from evident.evaluation.dataset import LoadedDataset, load_dataset
from evident.evaluation.metrics import compute_metrics
from evident.evaluation.resources import ResourceSampler
from evident.evaluation.runner_models import ExperimentResults, RunResult
from evident.evaluation.statistics import (
    aggregate_arm,
    bootstrap_paired_difference,
)
from evident.inference.backends import create_backend
from evident.storage.repository import EvidenceRepository
from evident.storage.sql_tool import ScenarioSQLTool
from evident.utils import sha256_file, utc_now, write_json

PACKAGES = (
    "evident",
    "duckdb",
    "pydantic",
    "llama-cpp-python",
    "httpx",
    "psutil",
)


def _installed_versions() -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for package in PACKAGES:
        try:
            versions[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            versions[package] = None
    return versions


def _host_metadata() -> dict[str, Any]:
    memory = psutil.virtual_memory()
    return {
        "platform": platform.platform(),
        "python": sys.version,
        "cpu_count_logical": os.cpu_count(),
        "memory_total_gib": round(memory.total / (1024**3), 3),
        "vram_gib": None,
        "vram_reason": "No CUDA device or GPU telemetry is available on this host",
    }


def _source_hashes(dataset: LoadedDataset) -> dict[str, Any]:
    return {
        "dataset_manifest_sha256": sha256_file(dataset.root / "manifest.json"),
        "files": {entry["path"]: entry["sha256"] for entry in dataset.manifest.files},
    }


def _format(value: float | None, digits: int = 3) -> str:
    return "N/A" if value is None else f"{value:.{digits}f}"


def render_report(results: ExperimentResults) -> str:
    dataset_kind = "synthetic" if results.synthetic else "official/subset"
    lines = [
        f"# EVIDENT experiment `{results.run_id}`",
        "",
        f"- Dataset: `{results.dataset_id}` ({dataset_kind})",
        f"- Backend: `{results.backend.get('backend', 'unknown')}`",
        f"- Started: {results.started_at}",
        f"- Completed: {results.completed_at}",
        "",
    ]
    if results.backend.get("backend") == "fixture":
        lines.append(
            "> Fixture-backend runs validate the harness only. "
            "They are not language-model measurements."
        )
    else:
        lines.append(
            "> This is a local-model run on synthetic scenarios, not an official-benchmark result."
        )
    lines.extend(
        [
            "",
            "## Arm aggregates",
            "",
            "| Arm | Units | Failures | Coverage | Claim acct | Retrieval P | Retrieval R | "
            "Citation precision | Attribution | Unsupported | Schema | Verification | "
            "Task | Answer | Prompt tok | Completion tok | Latency s | Repairs | Peak RSS MiB |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for item in results.aggregates:
        values = [
            item.arm,
            str(item.units),
            str(item.failures),
            _format(item.coverage_rate_mean),
            _format(item.claim_accounting_rate_mean),
            _format(item.retrieval_precision_mean),
            _format(item.retrieval_recall_mean),
            _format(item.citation_precision_mean),
            _format(item.attribution_accuracy_mean),
            _format(item.unsupported_claim_rate_mean),
            _format(item.schema_valid_rate),
            _format(item.verification_pass_rate),
            _format(item.task_completion_rate),
            _format(item.answer_accuracy),
            _format(item.prompt_tokens_mean, 1),
            _format(item.completion_tokens_mean, 1),
            _format(item.end_to_end_latency_seconds_mean),
            _format(item.repair_attempts_mean, 2),
            _format(item.rss_peak_mib_mean, 1),
        ]
        lines.append("| " + " | ".join(values) + " |")
    lines.extend(
        [
            "",
            "Coverage includes valid citations and reasoned dismissals. "
            "Citation recall uses citations only. Answer correctness is scenario-rule-based, "
            "not human judgment.",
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
    lines.extend(["", "## Failures", ""])
    if failures:
        lines.extend(
            f"- `{result.scenario_id}` / `{result.arm}` / repeat {result.repeat}: {result.error}"
            for result in failures
        )
    else:
        lines.append("None.")
    lines.extend(
        [
            "",
            "## Interpretation limits",
            "",
            "- This run uses EVIDENT-authored synthetic scenarios; "
            "it does not reproduce an official benchmark.",
            "- Confidence intervals quantify resampling uncertainty, "
            "not design bias or external validity.",
            "- VRAM is `null` because no GPU measurement was made.",
            "",
        ]
    )
    return "\n".join(lines)


def run_experiment(
    dataset: LoadedDataset,
    backend: Any,
    *,
    output_dir: Path,
    seed: int = 1337,
    repeats: int = 1,
    max_repairs: int = 2,
    max_tokens: int = 768,
    bootstrap_resamples: int = 1000,
    scenario_limit: int | None = None,
) -> ExperimentResults:
    if repeats < 1:
        raise ValueError("repeats must be positive")
    if bootstrap_resamples < 1:
        raise ValueError("bootstrap resamples must be positive")
    if scenario_limit is not None and scenario_limit < 1:
        raise ValueError("scenario_limit must be positive")
    started = utc_now()
    run_id = f"{started.strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"
    run_dir = output_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    scenarios = dataset.scenarios[:scenario_limit] if scenario_limit else dataset.scenarios
    repository = EvidenceRepository(run_dir / "evidence.duckdb")
    repository.upsert(dataset.records)
    sql_tool = ScenarioSQLTool(repository)
    agent = InvestigationAgent(
        backend,
        sql_tool,
        max_tokens=max_tokens,
        max_repairs=max_repairs,
    )
    scenario_by_id = {scenario.scenario_id: scenario for scenario in scenarios}
    planned: list[tuple[int, str, str]] = []
    run_order: list[dict[str, Any]] = []
    for repeat in range(1, repeats + 1):
        units = [(scenario.scenario_id, arm) for scenario in scenarios for arm in ARMS]
        random.Random(seed + repeat).shuffle(units)  # noqa: S311 - reproducible experiment order
        for scenario_id, arm in units:
            planned.append((repeat, scenario_id, arm))
            run_order.append({"repeat": repeat, "scenario_id": scenario_id, "arm": arm})
    run_results: list[RunResult] = []
    try:
        for repeat, scenario_id, arm in planned:
            unit_started = time.perf_counter()
            unit_seed = seed + repeat * 1009
            sampler = ResourceSampler()
            error: str | None = None
            trace = None
            metrics = None
            with sampler.measure() as resources:
                try:
                    trace = agent.run(scenario_by_id[scenario_id], arm, seed=unit_seed)
                    metrics = compute_metrics(
                        scenario_by_id[scenario_id],
                        trace,
                        end_to_end_latency_seconds=0.0,
                    )
                except Exception as exc:
                    error = f"{type(exc).__name__}: {exc}"
            latency = time.perf_counter() - unit_started
            if metrics is not None:
                metrics.end_to_end_latency_seconds = latency
            run_results.append(
                RunResult(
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
    finally:
        repository.close()
    completed = utc_now()
    provisional = ExperimentResults(
        run_id=run_id,
        dataset_id=dataset.manifest.dataset_id,
        synthetic=dataset.manifest.synthetic,
        started_at=started.isoformat(),
        completed_at=completed.isoformat(),
        backend=backend.describe(),
        config={
            "seed": seed,
            "repeats": repeats,
            "max_repairs": max_repairs,
            "max_tokens": max_tokens,
            "temperature": 0.0,
            "arms": list(ARMS),
            "scenario_ids": list(scenario_by_id),
            "bootstrap_resamples": bootstrap_resamples,
            "evidence_coverage_definition": "citation_or_valid_reasoned_dismissal",
        },
        run_order=run_order,
        results=run_results,
        aggregates=[],
        paired_differences=[],
    )
    provisional.aggregates = [aggregate_arm(provisional, arm) for arm in ARMS]
    provisional.paired_differences = [
        bootstrap_paired_difference(
            provisional,
            metric_name,
            left_arm=left,
            right_arm=right,
            seed=seed,
            resamples=bootstrap_resamples,
        )
        for metric_name in (
            "coverage_rate",
            "citation_recall",
            "attribution_accuracy",
            "unsupported_claim_rate",
            "end_to_end_latency_seconds",
            "total_tokens",
        )
        for left, right in (
            ("coverage", "structured"),
            ("coverage_verification", "coverage"),
        )
    ]
    write_json(run_dir / "results.json", provisional.model_dump(mode="json"))
    (run_dir / "report.md").write_text(render_report(provisional), encoding="utf-8")
    manifest = {
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "host": _host_metadata(),
        "package_versions": _installed_versions(),
        "dataset": dataset.manifest.model_dump(mode="json"),
        "dataset_hashes": _source_hashes(dataset),
        "config": provisional.config,
        "backend": provisional.backend,
        "entry_point": "python -m evident.evaluation.runner",
        "result_files": {
            name: {"bytes": (run_dir / name).stat().st_size, "sha256": sha256_file(run_dir / name)}
            for name in ("results.json", "report.md", "evidence.duckdb")
        },
    }
    write_json(run_dir / "manifest.json", manifest)
    return provisional


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the controlled EVIDENT four-arm experiment")
    parser.add_argument("--dataset", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--output-dir", type=Path, default=Path("experiments/results"))
    parser.add_argument("--backend", choices=("fixture", "llama", "ollama"), default="fixture")
    parser.add_argument("--seed", type=int, default=1337)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--max-repairs", type=int, default=2)
    parser.add_argument("--max-tokens", type=int, default=768)
    parser.add_argument("--bootstrap-resamples", type=int, default=1000)
    parser.add_argument("--scenario-limit", type=int)
    args = parser.parse_args()
    dataset = load_dataset(args.dataset)
    settings = Settings(
        _env_file=None,
        backend=args.backend,
        max_tokens=args.max_tokens,
    )
    backend = create_backend(settings)
    try:
        results = run_experiment(
            dataset,
            backend,
            output_dir=args.output_dir,
            seed=args.seed,
            repeats=args.repeats,
            max_repairs=args.max_repairs,
            max_tokens=args.max_tokens,
            bootstrap_resamples=args.bootstrap_resamples,
            scenario_limit=args.scenario_limit,
        )
    finally:
        backend.close()
    failures = sum(result.error is not None for result in results.results)
    print(f"run_id={results.run_id}")
    print(f"units={len(results.results)} failures={failures}")
    print(f"results={args.output_dir / results.run_id / 'results.json'}")
    print(f"report={args.output_dir / results.run_id / 'report.md'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
