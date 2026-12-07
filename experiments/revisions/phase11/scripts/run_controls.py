from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from evident.domain import InvestigationOutput
from evident.evaluation.dataset import load_dataset
from evident.storage.repository import EvidenceRepository
from evident.storage.sql_tool import ScenarioSQLTool
from evident.utils import sha256_file, utc_now, write_json

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments/revisions/phase11"
sys.path.insert(0, str(REVISION))

from harness.controls import (  # noqa: E402
    assert_no_gold_leakage,
    control_trace,
    deterministic_output,
    oracle_output,
)
from harness.evaluator import compute_phase11_metrics  # noqa: E402


def mean(values: list[float | int | None]) -> float | None:
    present = [float(value) for value in values if value is not None]
    return sum(present) / len(present) if present else None


def main() -> int:
    parser = argparse.ArgumentParser(description="Run deterministic, oracle, and refusal controls")
    parser.add_argument("--dataset", type=Path, default=REVISION / "scenarios/controlled_v1")
    parser.add_argument("--output", type=Path, default=REVISION / "results/controls.json")
    args = parser.parse_args()
    dataset = load_dataset(args.dataset)
    repository = EvidenceRepository(":memory:")
    repository.upsert(dataset.records)
    sql_tool = ScenarioSQLTool(repository)
    rows: list[dict[str, Any]] = []
    try:
        for scenario in dataset.scenarios:
            retrieval = sql_tool.run(scenario.retrieval_sql, scenario_id=scenario.scenario_id)
            records = [repository.get(item) for item in retrieval.evidence_ids]
            records = [record for record in records if record is not None]
            assert len(records) == 3, (scenario.scenario_id, len(records))
            assert_no_gold_leakage(scenario, records)
            observed = [record.evidence_id for record in records]
            outputs = {
                "deterministic_extractive": deterministic_output(scenario, records),
                "oracle_ceiling": oracle_output(scenario),
                "refusal_only": InvestigationOutput(
                    conclusion="Insufficient evidence to determine the answer.",
                    claims=[
                        {
                            "claim_id": "R1",
                            "statement": (
                                "The observed evidence is insufficient to determine "
                                "the requested fact."
                            ),
                            "evidence_ids": [observed[0]],
                        }
                    ],
                    confidence=0.0,
                ),
            }
            for control_arm, output in outputs.items():
                started = time.perf_counter()
                trace = control_trace(scenario, output, observed, control_arm)
                metrics = compute_phase11_metrics(
                    scenario, trace, end_to_end_latency_seconds=time.perf_counter() - started
                )
                rows.append(
                    {
                        "scenario_id": scenario.scenario_id,
                        "arm": control_arm,
                        "trace": trace.model_dump(mode="json"),
                        "metrics": metrics.model_dump(mode="json"),
                    }
                )
    finally:
        repository.close()
    arms = ("deterministic_extractive", "oracle_ceiling", "refusal_only")
    summary = {}
    for arm in arms:
        selected = [row["metrics"] for row in rows if row["arm"] == arm]
        summary[arm] = {
            "units": len(selected),
            "answer_correct_rate": mean([item["answer_correct"] for item in selected]),
            "task_completion_rate": mean([item["task_completed"] for item in selected]),
            "coverage_rate": mean([item["coverage_rate"] for item in selected]),
            "attribution_precision": mean([item["attribution_precision"] for item in selected]),
            "attribution_recall": mean([item["attribution_recall"] for item in selected]),
            "false_refusal_rate": mean([item["false_refusal"] for item in selected]),
            "tokens": None,
            "token_reason": "Controls do not invoke a language model.",
        }
    payload = {
        "created_at": utc_now().isoformat(),
        "dataset_id": dataset.manifest.dataset_id,
        "dataset_manifest_sha256": sha256_file(args.dataset / "manifest.json"),
        "synthetic": True,
        "official_benchmark_reproduction": False,
        "summary": summary,
        "results": rows,
    }
    write_json(args.output, payload)
    print(json.dumps(summary, indent=2))
    print(f"output={args.output}")
    return 0 if summary["deterministic_extractive"]["answer_correct_rate"] == 1.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
