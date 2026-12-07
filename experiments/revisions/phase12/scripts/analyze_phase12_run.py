# ruff: noqa: E501
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

from evident.evaluation.dataset import load_dataset
from evident.utils import sha256_file

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments/revisions/phase12"
DATASET = REVISION / "scenarios/controlled_v1"

MEAN_METRICS = (
    "conclusion_correct",
    "unsupported_conclusion_rate",
    "support_violation_rate",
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
)


def _mean(values: list[float | int | bool]) -> float | None:
    return mean(float(value) for value in values) if values else None


def _sha_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _verify_files(run_dir: Path, revision_root: Path, *, verify_model: bool) -> dict[str, Any]:
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    result_checks = []
    for name, expected in manifest["result_files"].items():
        path = run_dir / name
        actual_bytes = path.stat().st_size if path.is_file() else None
        actual_sha = sha256_file(path) if path.is_file() else None
        result_checks.append(
            {
                "file": name,
                "expected_bytes": expected["bytes"],
                "actual_bytes": actual_bytes,
                "expected_sha256": expected["sha256"],
                "actual_sha256": actual_sha,
                "matches": actual_bytes == expected["bytes"] and actual_sha == expected["sha256"],
            }
        )
    harness_checks = []
    for name, expected in manifest["harness_hashes"].items():
        path = revision_root / name
        actual_bytes = path.stat().st_size if path.is_file() else None
        actual_sha = sha256_file(path) if path.is_file() else None
        harness_checks.append(
            {
                "file": name,
                "expected_bytes": expected["bytes"],
                "actual_bytes": actual_bytes,
                "expected_sha256": expected["sha256"],
                "actual_sha256": actual_sha,
                "matches": actual_bytes == expected["bytes"] and actual_sha == expected["sha256"],
            }
        )
    source_hashes = manifest.get("source_hashes", {})
    source_checks = []
    for name, expected in source_hashes.items():
        path = ROOT / name
        actual_bytes = path.stat().st_size if path.is_file() else None
        actual_sha = sha256_file(path) if path.is_file() else None
        source_checks.append(
            {
                "file": name,
                "expected_bytes": expected["bytes"],
                "actual_bytes": actual_bytes,
                "expected_sha256": expected["sha256"],
                "actual_sha256": actual_sha,
                "matches": actual_bytes == expected["bytes"] and actual_sha == expected["sha256"],
            }
        )
    dataset_path = DATASET / "manifest.json"
    dataset_sha = sha256_file(dataset_path)
    model_path = Path(manifest["backend"]["model_path"])
    model_check = None
    if verify_model and model_path.is_file():
        model_check = {
            "path": str(model_path),
            "expected_sha256": manifest["backend"]["model_sha256"],
            "actual_sha256": sha256_file(model_path),
            "matches": sha256_file(model_path) == manifest["backend"]["model_sha256"],
        }
    return {
        "result_files": result_checks,
        "result_files_all_match": all(item["matches"] for item in result_checks),
        "harness_files": harness_checks,
        "harness_files_all_match": all(item["matches"] for item in harness_checks),
        "source_hashes_present": bool(source_hashes),
        "source_files": source_checks,
        "source_files_all_match": (
            all(item["matches"] for item in source_checks) if source_hashes else None
        ),
        "dataset_manifest": {
            "path": str(dataset_path),
            "expected_sha256": manifest["dataset_manifest_sha256"],
            "actual_sha256": dataset_sha,
            "matches": dataset_sha == manifest["dataset_manifest_sha256"],
        },
        "model": model_check,
    }


def _summarize_units(units: list[dict[str, Any]], arm: str) -> dict[str, Any]:
    scored = [item["metrics"] for item in units if item.get("metrics") is not None]
    output: dict[str, Any] = {
        "arm": arm,
        "units": len(units),
        "successful_traces": len(scored),
        "runner_failures": sum(item.get("error") is not None for item in units),
        "schema_failures": sum(
            item.get("trace") is not None and not item["trace"]["schema_valid"] for item in units
        ),
        "accepted_facts": sum(
            len(item["trace"]["fact_store"]["accepted"])
            for item in units
            if item.get("trace") is not None
        ),
        "rejected_facts": sum(
            len(item["trace"]["fact_store"]["rejected"])
            for item in units
            if item.get("trace") is not None
        ),
        "uncertain_facts": sum(
            len(item["trace"]["fact_store"]["uncertain"])
            for item in units
            if item.get("trace") is not None
        ),
    }
    for metric in MEAN_METRICS:
        values = [item[metric] for item in scored if item.get(metric) is not None]
        output[metric] = _mean(values)
    output["peak_rss_mib"] = (
        output["peak_rss_bytes"] / 1024**2 if output["peak_rss_bytes"] is not None else None
    )
    return output


def _raw_inventory(results: dict[str, Any]) -> list[dict[str, Any]]:
    inventory = []
    for item in results["results"]:
        trace = item.get("trace")
        if trace is None:
            continue
        for index, attempt in enumerate(trace["attempts"], start=1):
            raw = attempt["raw_output"]
            inventory.append(
                {
                    "scenario_id": item["scenario_id"],
                    "arm": item["arm"],
                    "repeat": item["repeat"],
                    "attempt": index,
                    "stage": attempt["stage"],
                    "schema_valid": attempt["schema_valid"],
                    "errors": attempt["errors"],
                    "characters": len(raw),
                    "sha256": _sha_text(raw),
                    "usage": attempt["usage"],
                }
            )
    return inventory


def _failure_taxonomy(results: dict[str, Any]) -> dict[str, Any]:
    metric_codes: Counter[str] = Counter()
    validation_codes: dict[str, Counter[str]] = defaultdict(Counter)
    support_issues: Counter[str] = Counter()
    schema_failures = []
    runner_failures = []
    for item in results["results"]:
        if item.get("error") is not None:
            runner_failures.append(
                {
                    "scenario_id": item["scenario_id"],
                    "arm": item["arm"],
                    "repeat": item["repeat"],
                    "error": item["error"],
                }
            )
        metrics = item.get("metrics")
        if metrics is not None:
            metric_codes.update(metrics.get("failure_codes", []))
        trace = item.get("trace")
        if trace is None:
            continue
        if not trace["schema_valid"]:
            schema_failures.append(
                {
                    "scenario_id": item["scenario_id"],
                    "arm": item["arm"],
                    "repeat": item["repeat"],
                    "attempts": [
                        {"stage": attempt["stage"], "errors": attempt["errors"]}
                        for attempt in trace["attempts"]
                    ],
                }
            )
        for decision in trace["fact_store"]["decisions"]:
            validation_codes[item["arm"]].update(issue["code"] for issue in decision["issues"])
        support = trace.get("support")
        if support is not None and not support["supported"]:
            support_issues["unsupported_conclusions"] += 1
            support_issues["unknown_fact_ids"] += len(support["unknown_fact_ids"])
            support_issues["nonaccepted_fact_ids"] += len(support["nonaccepted_fact_ids"])
            support_issues["ungrounded_value_issues"] += len(support["ungrounded_value_issues"])
    return {
        "metric_failure_codes": dict(sorted(metric_codes.items())),
        "validation_issue_codes": {
            arm: dict(sorted(codes.items())) for arm, codes in sorted(validation_codes.items())
        },
        "support_issues": dict(sorted(support_issues.items())),
        "schema_failures": schema_failures,
        "runner_failures": runner_failures,
    }


def _controls_summary(controls: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in controls:
        grouped[item["control"]].append(item)
    output = {}
    for name, items in grouped.items():
        output[name] = {
            "units": len(items),
            "conclusion_correct": _mean([item["metrics"]["conclusion_correct"] for item in items]),
            "atomic_fact_recall": _mean(
                [
                    item["metrics"]["atomic_fact_recall"]
                    for item in items
                    if item["metrics"]["atomic_fact_recall"] is not None
                ]
            ),
            "accepted_facts": sum(len(item["trace"]["fact_store"]["accepted"]) for item in items),
            "rejected_facts": sum(len(item["trace"]["fact_store"]["rejected"]) for item in items),
            "uncertain_facts": sum(len(item["trace"]["fact_store"]["uncertain"]) for item in items),
            "scenarios": [
                {
                    "scenario_id": item["scenario_id"],
                    "conclusion_correct": item["metrics"]["conclusion_correct"],
                    "atomic_fact_recall": item["metrics"]["atomic_fact_recall"],
                    "accepted": len(item["trace"]["fact_store"]["accepted"]),
                    "rejected": len(item["trace"]["fact_store"]["rejected"]),
                    "rejected_issues": [
                        issue["code"]
                        for decision in item["trace"]["fact_store"]["decisions"]
                        for issue in decision["issues"]
                    ],
                }
                for item in items
            ],
        }
    return output


def _fmt(value: Any, digits: int = 3) -> str:
    if value is None:
        return "N/A"
    if isinstance(value, bool):
        return str(value)
    return f"{float(value):.{digits}f}"


def _render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Phase 12 run audit",
        "",
        f"Run: `{payload['run_id']}`",
        "",
        "Synthetic controlled experiment; not an official benchmark.",
        "",
        "## Verification",
        "",
        f"- Result files match manifest: {payload['verification']['result_files_all_match']}",
        f"- Live harness/scripts match manifest: {payload['verification']['harness_files_all_match']}",
        f"- Dataset manifest matches: {payload['verification']['dataset_manifest']['matches']}",
    ]
    if payload["verification"]["source_hashes_present"]:
        lines.append(
            f"- Live production source matches manifest: {payload['verification']['source_files_all_match']}"
        )
    else:
        lines.append("- Live production source match: NOT VERIFIED (absent from old manifest)")
    model = payload["verification"]["model"]
    if model is not None:
        lines.append(f"- Model bytes/hash match: {model['matches']}")
    else:
        lines.append("- Model hash recheck: NOT VERIFIED")
    lines.extend(
        [
            "",
            "## Arm summary",
            "",
            "| Arm | Units | Schema bad | Correct | Unsupported | Atomic P | Atomic R | Subject P | Predicate acc | Object P | Evidence P | Completed | Refusal acc | False refusal | Accepted | Rejected | Uncertain | Tokens | Latency s | Peak RSS MiB |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for item in payload["arm_summary"]:
        lines.append(
            f"| {item['arm']} | {item['units']} | {item['schema_failures']} | {_fmt(item['conclusion_correct'])} | {_fmt(item['unsupported_conclusion_rate'])} | {_fmt(item['atomic_fact_precision'])} | {_fmt(item['atomic_fact_recall'])} | {_fmt(item['subject_precision'])} | {_fmt(item['predicate_accuracy'])} | {_fmt(item['object_precision'])} | {_fmt(item['evidence_precision'])} | {_fmt(item['task_completed'])} | {_fmt(item['refusal_accuracy'])} | {_fmt(item['false_refusal'])} | {item['accepted_facts']} | {item['rejected_facts']} | {item['uncertain_facts']} | {_fmt(item['total_tokens'], 1)} | {_fmt(item['end_to_end_latency_seconds'])} | {_fmt(item['peak_rss_mib'], 1)} |"
        )
    lines.extend(["", "## Domain strata", ""])
    for domain, rows in payload["domain_summary"].items():
        lines.append(f"### {domain}")
        lines.append("")
        lines.append(
            "| Arm | Units | Correct | Unsupported | Atomic P | Atomic R | Completed | Tokens | Latency s |"
        )
        lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
        for item in rows:
            lines.append(
                f"| {item['arm']} | {item['units']} | {_fmt(item['conclusion_correct'])} | {_fmt(item['unsupported_conclusion_rate'])} | {_fmt(item['atomic_fact_precision'])} | {_fmt(item['atomic_fact_recall'])} | {_fmt(item['task_completed'])} | {_fmt(item['total_tokens'], 1)} | {_fmt(item['end_to_end_latency_seconds'])} |"
            )
        lines.append("")
    lines.extend(
        [
            "## Scenario-clustered paired differences",
            "",
            "| Metric | Left | Right | Scenario pairs | Repeat pairs | Mean difference | CI low | CI high | Degenerate |",
            "|---|---|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    for item in payload["paired_differences"]:
        lines.append(
            f"| {item['metric']} | {item['left_arm']} | {item['right_arm']} | {item.get('pairs', 0)} | {item.get('repeat_pairs', 'N/A')} | {_fmt(item['mean_difference'])} | {_fmt(item['ci_low'])} | {_fmt(item['ci_high'])} | {item['degenerate']} |"
        )
    lines.extend(
        [
            "",
            "Zero-width intervals are degenerate and are not evidence of certainty.",
            "",
            "## Controls",
            "",
        ]
    )
    for name, item in payload["controls"].items():
        lines.append(
            f"- {name}: units={item['units']}, correct={_fmt(item['conclusion_correct'])}, atomic recall={_fmt(item['atomic_fact_recall'])}, accepted={item['accepted_facts']}, rejected={item['rejected_facts']}, uncertain={item['uncertain_facts']}"
        )
    lines.extend(
        [
            "",
            "## Failure taxonomy",
            "",
            "```json",
            json.dumps(payload["failures"], indent=2),
            "```",
            "",
        ]
    )
    lines.extend(
        [
            "## Raw generations",
            "",
            f"Attempts inventoried: {len(payload['raw_generation_inventory'])}. Per-attempt character counts, SHA-256 hashes, schema errors, and usage are in the companion JSON audit.",
            "",
        ]
    )
    return "\n".join(lines)


def analyze_run(run_dir: Path, *, output_dir: Path, verify_model: bool) -> dict[str, Any]:
    results = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))
    controls = json.loads((run_dir / "controls.json").read_text(encoding="utf-8"))
    dataset = load_dataset(DATASET)
    domains = {scenario.scenario_id: scenario.domain for scenario in dataset.scenarios}
    arms = list(dict.fromkeys(item["arm"] for item in results["results"]))
    arm_summary = [
        _summarize_units([item for item in results["results"] if item["arm"] == arm], arm)
        for arm in arms
    ]
    domain_summary = {}
    for domain in sorted(set(domains.values())):
        domain_summary[domain] = [
            _summarize_units(
                [
                    item
                    for item in results["results"]
                    if item["arm"] == arm and domains.get(item["scenario_id"]) == domain
                ],
                arm,
            )
            for arm in arms
        ]
    payload = {
        "run_id": results["run_id"],
        "run_dir": str(run_dir),
        "synthetic": results["synthetic"],
        "verification": _verify_files(run_dir, REVISION, verify_model=verify_model),
        "arm_summary": arm_summary,
        "domain_summary": domain_summary,
        "paired_differences": results["paired_differences"],
        "controls": _controls_summary(controls),
        "failures": _failure_taxonomy(results),
        "raw_generation_inventory": _raw_inventory(results),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"audit_{results['run_id']}.json"
    md_path = output_dir / f"audit_{results['run_id']}.md"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(_render_markdown(payload), encoding="utf-8")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Audit a Phase 12 run and render its evidence summary"
    )
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=REVISION / "analysis")
    parser.add_argument("--verify-model", action="store_true")
    args = parser.parse_args()
    payload = analyze_run(args.run_dir, output_dir=args.output_dir, verify_model=args.verify_model)
    print(
        f"run_id={payload['run_id']} result_files_match={payload['verification']['result_files_all_match']} "
        f"harness_match={payload['verification']['harness_files_all_match']} "
        f"source_match={payload['verification']['source_files_all_match']}"
    )
    return 0 if payload["verification"]["result_files_all_match"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
