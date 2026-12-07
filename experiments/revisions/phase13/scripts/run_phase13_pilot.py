# ruff: noqa: E501
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments/revisions/phase13"
sys.path.insert(0, str(REVISION))

from harness.adaptive import POLICIES, run_arm, score  # noqa: E402

from evident.evaluation.dataset import load_dataset  # noqa: E402
from evident.inference.backends import LlamaCppBackend  # noqa: E402
from evident.inference.structured import StructuredGenerator  # noqa: E402
from evident.utils import sha256_file  # noqa: E402

DATASET = ROOT / "experiments/revisions/phase12/scenarios/controlled_v1"
MODEL = ROOT / "models/qwen2.5-1.5b-instruct-q4_k_m.gguf"


def _source_hashes() -> dict[str, Any]:
    paths = [
        "src/evident/inference/structured.py",
        "src/evident/inference/base.py",
        "experiments/revisions/phase13/harness/adaptive.py",
        "experiments/revisions/phase13/evaluator/evaluator_v2.py",
    ]
    return {p: {"bytes": (ROOT / p).stat().st_size, "sha256": sha256_file(ROOT / p)} for p in paths}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=REVISION / "results")
    args = parser.parse_args()
    dataset = load_dataset(DATASET)
    records_by_scenario: dict[str, list] = {}
    for record in dataset.records:
        records_by_scenario.setdefault(record.scenario_id, []).append(record)
    backend = LlamaCppBackend(
        model_path=MODEL,
        model_name="qwen2.5-1.5b-instruct-q4_k_m",
        n_ctx=4096,
        threads=2,
        seed=6612,
    )
    structured = StructuredGenerator(backend)
    run_id = "phase13-pilot-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_dir = args.output_dir / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    total = len(dataset.scenarios) * len(POLICIES)
    index = 0
    for scenario in dataset.scenarios:
        records = records_by_scenario[scenario.scenario_id]
        for policy in POLICIES:
            index += 1
            result = run_arm(backend, structured, scenario, records, policy)
            metrics = score(result, scenario)
            usage = result["generation"].result.usage
            results.append(
                {
                    "scenario_id": scenario.scenario_id,
                    "domain": scenario.domain,
                    "policy": policy,
                    "conclusion": result["conclusion"],
                    "schema_valid": result["schema_valid"],
                    "used_fallback": result["used_fallback"],
                    "verification_activated": result["verification"] is not None,
                    "verification_passed": result["verification"]["passed"]
                    if result["verification"]
                    else None,
                    "triggers": result["triggers"],
                    "metrics": metrics,
                    "usage": {
                        "prompt_tokens": usage.prompt_tokens,
                        "completion_tokens": usage.completion_tokens,
                        "total_tokens": usage.prompt_tokens + usage.completion_tokens,
                        "latency_seconds": usage.latency_seconds,
                    },
                }
            )
            print(
                f"[{index}/{total}] {scenario.scenario_id} {policy} correct={metrics['conclusion_correct']} fallback={result['used_fallback']}",
                flush=True,
            )
    payload = {
        "run_id": run_id,
        "synthetic": True,
        "model": {"path": str(MODEL), "sha256": sha256_file(MODEL), "bytes": MODEL.stat().st_size},
        "dataset_manifest_sha256": sha256_file(DATASET / "manifest.json"),
        "source_hashes": _source_hashes(),
        "policies": list(POLICIES),
        "results": results,
    }
    (run_dir / "results.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    manifest = {
        "run_id": run_id,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "model": payload["model"],
        "dataset_manifest_sha256": payload["dataset_manifest_sha256"],
        "source_hashes": payload["source_hashes"],
        "result_files": {
            name: {"bytes": (run_dir / name).stat().st_size, "sha256": sha256_file(run_dir / name)}
            for name in ["results.json"]
        },
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"run_id={run_id} units={len(results)} results={run_dir / 'results.json'}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
