from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import mean
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments" / "revisions" / "phase11"
sys.path.insert(0, str(REVISION))

from harness.analysis import aggregate_phase11  # noqa: E402
from harness.contracts import Phase11Trace  # noqa: E402
from harness.evaluator import (  # noqa: E402
    alias_groups,
    evaluate_answer,
    group_present,
    match_claims,
    normalize,
)
from harness.experiment_models import Phase11ExperimentResults  # noqa: E402
from harness.prompts import ARMS  # noqa: E402

from evident.evaluation.dataset import load_dataset  # noqa: E402
from evident.utils import write_json  # noqa: E402

LAYER_BY_CODE = {
    "schema_violation": "model_output",
    "empty_claims": "model_output",
    "unknown_evidence": "model_grounding",
    "uncited_claim": "model_grounding",
    "duplicate_claim_id": "model_output",
    "unsupported_claim": "model_grounding",
    "missing_required_claim": "task_content_or_evaluator",
    "incorrect_answer_fact": "task_content_or_evaluator",
    "forbidden_answer_fact": "task_content_or_evaluator",
    "false_refusal": "model_output",
    "missed_refusal": "model_output",
    "repair_no_change": "workflow_repair",
    "repair_token_amplification": "workflow_repair",
    "execution_error": "execution",
}


def average(values: list[float | int | None]) -> float | None:
    present = [float(value) for value in values if value is not None]
    return mean(present) if present else None


def digest(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def unit_key(item: dict[str, Any]) -> tuple[int, str, str]:
    return int(item["repeat"]), str(item["scenario_id"]), str(item["arm"])


def claim_audit(scenario, trace: Phase11Trace) -> dict[str, Any]:
    matched_predictions, matched_gold = match_claims(
        scenario, trace.output, trace.observed_evidence_ids
    )
    observed = set(trace.observed_evidence_ids)
    rules = scenario.metadata.get("claim_match", {})
    unmatched: list[dict[str, Any]] = []
    for claim in trace.output.claims:
        if claim.claim_id in matched_predictions:
            continue
        valid = sorted(set(claim.evidence_ids) & observed)
        candidates: list[dict[str, Any]] = []
        for gold in scenario.claims:
            if gold.claim_id not in scenario.required_claim_ids:
                continue
            if not set(valid) & set(gold.supporting_evidence_ids):
                continue
            rule = rules.get(gold.claim_id, {})
            required = alias_groups(rule.get("required"))
            forbidden = alias_groups(rule.get("forbidden"))
            text = normalize(claim.statement)
            present = [index for index, group in enumerate(required) if group_present(text, group)]
            forbidden_hits = [
                index for index, group in enumerate(forbidden) if group_present(text, group)
            ]
            candidates.append(
                {
                    "gold_claim_id": gold.claim_id,
                    "gold_text": gold.text,
                    "shared_supporting_evidence_ids": sorted(
                        set(valid) & set(gold.supporting_evidence_ids)
                    ),
                    "required_groups_present": present,
                    "required_groups_missing": [
                        index for index in range(len(required)) if index not in present
                    ],
                    "forbidden_groups_matched": forbidden_hits,
                    "canonical_gold_text_present": normalize(gold.text) in text,
                }
            )
        full_match_gold_ids = [
            candidate["gold_claim_id"]
            for candidate in candidates
            if not candidate["forbidden_groups_matched"]
            and (
                candidate["canonical_gold_text_present"] or not candidate["required_groups_missing"]
            )
        ]
        if not candidates:
            review_flag = "no_gold_support_overlap"
        elif full_match_gold_ids:
            if len(full_match_gold_ids) > 1:
                review_flag = "bundled_multi_gold_statement"
            elif full_match_gold_ids[0] in matched_gold:
                review_flag = "duplicate_gold_credit_blocked"
            else:
                review_flag = "potential_uncredited_full_match"
        else:
            review_flag = "supported_but_incomplete_or_mismatched"
        unmatched.append(
            {
                "claim_id": claim.claim_id,
                "statement": claim.statement,
                "evidence_ids": claim.evidence_ids,
                "valid_observed_citations": valid,
                "gold_candidates_with_support_overlap": candidates,
                "review_flag": review_flag,
            }
        )
    return {
        "matched_prediction_claim_ids": matched_predictions,
        "matched_gold_claim_ids": matched_gold,
        "unmatched_predictions": unmatched,
        "unmatched_required_gold_claim_ids": sorted(
            set(scenario.required_claim_ids) - set(matched_gold)
        ),
    }


def build_unit_audit(results: Phase11ExperimentResults, dataset) -> list[dict[str, Any]]:
    scenarios = {scenario.scenario_id: scenario for scenario in dataset.scenarios}
    audits: list[dict[str, Any]] = []
    for result in results.results:
        scenario = scenarios[result.scenario_id]
        audit: dict[str, Any] = {
            "repeat": result.repeat,
            "scenario_id": result.scenario_id,
            "arm": result.arm,
            "seed": result.seed,
            "error": result.error,
            "end_to_end_latency_seconds": result.end_to_end_latency_seconds,
            "resources": result.resources.model_dump(mode="json"),
        }
        if result.trace is None or result.metrics is None:
            audit["status"] = "execution_failure" if result.error else "unscored"
            audits.append(audit)
            continue
        trace = result.trace
        metrics = result.metrics
        answer = evaluate_answer(scenario, trace.output.conclusion)
        audit.update(
            {
                "status": "scored",
                "metrics": metrics.model_dump(mode="json"),
                "answer_evaluation": answer.model_dump(mode="json"),
                "claim_audit": claim_audit(scenario, trace),
                "conclusion": trace.output.conclusion,
                "claims": [claim.model_dump(mode="json") for claim in trace.output.claims],
                "dismissals": [
                    dismissal.model_dump(mode="json") for dismissal in trace.output.dismissals
                ],
                "coverage": trace.coverage.model_dump(mode="json"),
                "verification": trace.verification.model_dump(mode="json"),
                "sql_steps": [step.model_dump(mode="json") for step in trace.steps],
                "attempts": [
                    {
                        "index": index,
                        "raw_output_sha256": digest(attempt.raw_output),
                        "raw_output_bytes": len(attempt.raw_output.encode("utf-8")),
                        "schema_valid": attempt.schema_valid,
                        "errors": attempt.errors,
                        "usage": attempt.usage.model_dump(mode="json"),
                        "repair_feedback": attempt.repair_feedback,
                    }
                    for index, attempt in enumerate(trace.attempts, start=1)
                ],
            }
        )
        audits.append(audit)
    return audits


def build_raw_inventory(results: Phase11ExperimentResults) -> dict[str, Any]:
    unique: dict[str, dict[str, Any]] = {}
    total = 0
    for result in results.results:
        if result.trace is None:
            continue
        for index, attempt in enumerate(result.trace.attempts, start=1):
            total += 1
            key = digest(attempt.raw_output)
            item = unique.setdefault(
                key,
                {
                    "raw_output_sha256": key,
                    "raw_output_bytes": len(attempt.raw_output.encode("utf-8")),
                    "raw_output": attempt.raw_output,
                    "occurrence_count": 0,
                    "occurrences": [],
                },
            )
            item["occurrence_count"] += 1
            item["occurrences"].append(
                {
                    "repeat": result.repeat,
                    "scenario_id": result.scenario_id,
                    "arm": result.arm,
                    "attempt_index": index,
                    "schema_valid": attempt.schema_valid,
                }
            )
    return {
        "total_raw_generations": total,
        "unique_raw_outputs": len(unique),
        "outputs": sorted(unique.values(), key=lambda item: item["raw_output_sha256"]),
    }


def build_failure_taxonomy(
    results: Phase11ExperimentResults,
    units: list[dict[str, Any]],
    dataset,
) -> dict[str, Any]:
    scored = [unit for unit in units if unit["status"] == "scored"]
    code_units: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for unit in scored:
        for code in unit["metrics"]["failure_codes"]:
            code_units[code].append(unit)
    failure_counts = []
    for code, affected in sorted(code_units.items()):
        failure_counts.append(
            {
                "code": code,
                "observed_layer": LAYER_BY_CODE.get(code, "unclassified"),
                "affected_units": len(affected),
                "affected_unit_keys": [
                    [unit["repeat"], unit["scenario_id"], unit["arm"]] for unit in affected
                ],
                "arm_counts": dict(Counter(unit["arm"] for unit in affected)),
                "scenario_counts": dict(Counter(unit["scenario_id"] for unit in affected)),
            }
        )
    crosstab: dict[str, int] = defaultdict(int)
    answer_reasons: dict[str, int] = defaultdict(int)
    completed_incorrect: list[dict[str, Any]] = []
    supported_unmatched: list[dict[str, Any]] = []
    potential_evaluator_candidates: list[dict[str, Any]] = []
    claim_review_flag_counts: Counter[str] = Counter()
    for unit in scored:
        metrics = unit["metrics"]
        crosstab[f"completed={metrics['task_completed']}_answer={metrics['answer_correct']}"] += 1
        answer = unit["answer_evaluation"]
        if answer["missing_fact_indexes"]:
            answer_reasons["missing_required_fact"] += 1
        if answer["matched_forbidden_indexes"]:
            answer_reasons["forbidden_fact_present"] += 1
        if not answer["order_correct"]:
            answer_reasons["ordering_constraint_failed"] += 1
        if answer["mode"] == "answerable" and answer["refused"]:
            answer_reasons["false_refusal"] += 1
        if answer["mode"] == "insufficient" and not answer["refused"]:
            answer_reasons["missed_refusal"] += 1
        if metrics["task_completed"] and not metrics["answer_correct"]:
            completed_incorrect.append(
                {
                    "repeat": unit["repeat"],
                    "scenario_id": unit["scenario_id"],
                    "arm": unit["arm"],
                    "answer_evaluation": answer,
                    "conclusion": unit["conclusion"],
                    "failure_codes": metrics["failure_codes"],
                }
            )
        for claim in unit["claim_audit"]["unmatched_predictions"]:
            if not claim["gold_candidates_with_support_overlap"]:
                continue
            entry = {
                "repeat": unit["repeat"],
                "scenario_id": unit["scenario_id"],
                "arm": unit["arm"],
                "claim": claim,
            }
            supported_unmatched.append(entry)
            claim_review_flag_counts[claim["review_flag"]] += 1
            if claim["review_flag"] in {
                "potential_uncredited_full_match",
                "bundled_multi_gold_statement",
            }:
                potential_evaluator_candidates.append(entry)
    sql_steps = [
        step for unit in scored for step in unit["sql_steps"] if step["tool"] == "scenario_sql"
    ]
    aggregates = [aggregate_phase11(results, arm) for arm in ARMS]
    by_arm = {item["arm"]: item for item in aggregates}
    repair: dict[str, Any] = {}
    for arm in ARMS:
        arm_units = [unit for unit in scored if unit["arm"] == arm]
        repaired = [unit for unit in arm_units if unit["metrics"]["repair_attempts"] > 0]
        repair[arm] = {
            "units": len(arm_units),
            "repaired_units": len(repaired),
            "repair_no_change_units": sum(unit["metrics"]["repair_no_change"] for unit in repaired),
            "repair_token_amplification_units": sum(
                unit["metrics"]["repair_token_amplification"] for unit in repaired
            ),
            "mean_total_tokens": average([unit["metrics"]["total_tokens"] for unit in arm_units]),
            "mean_generation_count": average(
                [unit["metrics"]["generation_count"] for unit in arm_units]
            ),
        }
    planned = [unit_key(item) for item in results.run_order]
    actual = [(result.repeat, result.scenario_id, result.arm) for result in results.results]
    missing = sorted(set(planned) - set(actual))
    duplicates = sorted(item for item, count in Counter(actual).items() if count > 1)
    errors = [result for result in results.results if result.error is not None]
    complete = not missing and not duplicates and len(actual) == len(planned)
    return {
        "run_id": results.run_id,
        "dataset_id": results.dataset_id,
        "synthetic": results.synthetic,
        "run_status": (
            "complete"
            if complete and not errors
            else "complete_with_errors"
            if complete
            else "partial"
        ),
        "planned_units": len(planned),
        "observed_units": len(actual),
        "scored_units": len(scored),
        "missing_units": [list(item) for item in missing],
        "duplicate_units": [list(item) for item in duplicates],
        "execution_errors": [
            {
                "repeat": result.repeat,
                "scenario_id": result.scenario_id,
                "arm": result.arm,
                "error": result.error,
            }
            for result in errors
        ],
        "arm_aggregates": aggregates,
        "paired_differences": [item.model_dump(mode="json") for item in results.paired_differences],
        "failure_counts": failure_counts,
        "completion_answer_crosstab": dict(sorted(crosstab.items())),
        "answer_failure_reason_counts": dict(sorted(answer_reasons.items())),
        "completed_but_answer_incorrect": completed_incorrect,
        "supported_but_unmatched_claim_candidates": supported_unmatched,
        "potential_evaluator_false_negative_candidates": potential_evaluator_candidates,
        "claim_match_review_flag_counts": dict(sorted(claim_review_flag_counts.items())),
        "sql_workflow": {
            "steps": len(sql_steps),
            "successful_steps": sum(step["error"] is None for step in sql_steps),
            "failed_steps": sum(step["error"] is not None for step in sql_steps),
            "row_count_counts": dict(
                sorted(Counter(step["row_count"] for step in sql_steps).items())
            ),
            "mean_latency_ms": average([step["latency_ms"] for step in sql_steps]),
            "retrieval_precision_mean_by_arm": {
                arm: by_arm[arm]["retrieval_precision_mean"] for arm in ARMS
            },
            "retrieval_recall_mean_by_arm": {
                arm: by_arm[arm]["retrieval_recall_mean"] for arm in ARMS
            },
        },
        "repair_summary": repair,
        "raw_generation_summary": {
            "total": sum(unit["metrics"]["generation_count"] for unit in scored),
            "mean_by_arm": {arm: by_arm[arm]["generation_count_mean"] for arm in ARMS},
        },
        "interpretation_limits": [
            "Failure codes identify observed layers; they do not by themselves prove root cause.",
            "Supported-but-unmatched claims are review candidates; duplicate-credit blocks and "
            "bundled statements are not automatic evaluator defects.",
            "Synthetic controlled scenarios do not establish external benchmark validity.",
            "Partial-run summaries must not be treated as final outcomes.",
        ],
    }


def render_report(
    taxonomy: dict[str, Any],
    raw_inventory: dict[str, Any],
    *,
    source_name: str,
) -> str:
    lines = [
        f"# Phase 11 failure taxonomy `{taxonomy['run_id']}`",
        "",
        f"- Source: `{source_name}`",
        f"- Status: **{taxonomy['run_status']}**",
        f"- Dataset: `{taxonomy['dataset_id']}` (synthetic)",
        f"- Units: {taxonomy['observed_units']}/{taxonomy['planned_units']} observed; "
        f"{taxonomy['scored_units']} scored",
        "",
        "## Arm aggregates",
        "",
        "| Arm | Coverage | Attribution P | Attribution R | Unsupported | Incorrect citations | "
        "Completion | Answer correct | False refusal | Total tokens | Latency s | Repairs |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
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
        "total_tokens_mean",
        "end_to_end_latency_seconds_mean",
        "repair_attempts_mean",
    )
    for item in taxonomy["arm_aggregates"]:
        values = [item["arm"]]
        for key in keys:
            value = item.get(key)
            values.append("N/A" if value is None else f"{value:.3f}")
        lines.append("| " + " | ".join(values) + " |")
    lines.extend(["", "## Completion versus answer correctness", ""])
    for key, value in taxonomy["completion_answer_crosstab"].items():
        lines.append(f"- `{key}`: {value}")
    lines.extend(["", "## Failure taxonomy", ""])
    if taxonomy["failure_counts"]:
        lines.extend(
            [
                "| Code | Observed layer | Units | Arm counts |",
                "|---|---|---:|---|",
            ]
        )
        for item in taxonomy["failure_counts"]:
            arms = ", ".join(f"{arm}={count}" for arm, count in item["arm_counts"].items())
            lines.append(
                f"| `{item['code']}` | {item['observed_layer']} | "
                f"{item['affected_units']} | {arms} |"
            )
    else:
        lines.append("No scored failure codes.")
    lines.extend(
        [
            "",
            "## SQL and repair workflow",
            "",
            f"- SQL steps: {taxonomy['sql_workflow']['steps']}; "
            f"failed: {taxonomy['sql_workflow']['failed_steps']}.",
            f"- Mean SQL latency: {taxonomy['sql_workflow']['mean_latency_ms']} ms.",
            f"- Raw generations: {taxonomy['raw_generation_summary']['total']}; "
            f"unique outputs: {raw_inventory['unique_raw_outputs']}.",
            "",
            "| Arm | Repaired units | No-change repairs | Token-amplified repairs | "
            "Mean total tokens |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for arm, item in taxonomy["repair_summary"].items():
        tokens = item["mean_total_tokens"]
        lines.append(
            f"| {arm} | {item['repaired_units']} | {item['repair_no_change_units']} | "
            f"{item['repair_token_amplification_units']} | "
            f"{'N/A' if tokens is None else f'{tokens:.1f}'} |"
        )
    lines.extend(
        [
            "",
            "## Evaluator review candidates",
            "",
            f"- Completed but answer-incorrect units: "
            f"{len(taxonomy['completed_but_answer_incorrect'])}.",
            f"- Supported-but-unmatched claim candidates: "
            f"{len(taxonomy['supported_but_unmatched_claim_candidates'])}.",
            f"- Potential evaluator false-negative/bundling candidates: "
            f"{len(taxonomy['potential_evaluator_false_negative_candidates'])}.",
            f"- Review flags: {taxonomy['claim_match_review_flag_counts']}.",
            "",
            "These flags separate missing task content from possible attribution/evaluator "
            "strictness. They require raw-output review and are not automatic passes or defects.",
            "",
            "## Interpretation limits",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in taxonomy["interpretation_limits"])
    if taxonomy["run_status"] == "partial":
        lines.append("- This is a partial-run audit; no final hypothesis conclusion is permitted.")
    lines.extend(
        [
            "",
            "Detailed unit records, raw outputs, and machine-readable counts are preserved in "
            "the accompanying JSON files.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--allow-partial", action="store_true")
    args = parser.parse_args()
    run_dir = args.run_dir.resolve()
    source = run_dir / "results.json"
    if not source.is_file():
        source = run_dir / "checkpoint.json"
    if not source.is_file():
        raise FileNotFoundError(source)
    results = Phase11ExperimentResults.model_validate_json(source.read_text(encoding="utf-8"))
    dataset = load_dataset(REVISION / "scenarios" / "controlled_v1")
    units = build_unit_audit(results, dataset)
    raw_inventory = build_raw_inventory(results)
    taxonomy = build_failure_taxonomy(results, units, dataset)
    if taxonomy["run_status"] == "partial" and not args.allow_partial:
        raise RuntimeError("run is partial; pass --allow-partial for an interim audit")
    output_dir = args.output_dir or REVISION / "analysis" / f"run_{results.run_id}"
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / "unit_audit.json", units)
    write_json(output_dir / "raw_output_inventory.json", raw_inventory)
    write_json(output_dir / "failure_taxonomy.json", taxonomy)
    report = render_report(taxonomy, raw_inventory, source_name=source.name)
    (output_dir / "failure_taxonomy.md").write_text(report, encoding="utf-8")
    manifest = {
        "run_id": results.run_id,
        "source": source.name,
        "source_sha256": sha256(source.read_bytes()).hexdigest(),
        "outputs": {
            path.name: {
                "bytes": path.stat().st_size,
                "sha256": sha256(path.read_bytes()).hexdigest(),
            }
            for path in sorted(output_dir.glob("*"))
            if path.is_file() and path.name != "analysis_manifest.json"
        },
    }
    write_json(output_dir / "analysis_manifest.json", manifest)
    print(json.dumps({"run_status": taxonomy["run_status"], "output_dir": str(output_dir)}))


if __name__ == "__main__":
    main()
