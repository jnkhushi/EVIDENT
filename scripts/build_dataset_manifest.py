from __future__ import annotations

import argparse
import json
from pathlib import Path

from evident.domain import EvidenceRecord, Scenario
from evident.ingestion.manifest import DatasetManifest
from evident.utils import sha256_file, write_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate and manifest EVIDENT synthetic fixtures")
    parser.add_argument("--data-dir", type=Path, default=Path("data/synthetic"))
    args = parser.parse_args()
    files: list[dict[str, object]] = []
    records: list[EvidenceRecord] = []
    for name in ("security.jsonl", "sql.jsonl"):
        path = args.data_dir / name
        rows = [
            EvidenceRecord.model_validate_json(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        records.extend(rows)
        files.append(
            {
                "path": name,
                "role": "evidence",
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "records": len(rows),
            }
        )
    scenario_path = args.data_dir / "scenarios.json"
    scenarios = [
        Scenario.model_validate(item)
        for item in json.loads(scenario_path.read_text(encoding="utf-8"))
    ]
    files.append(
        {
            "path": "scenarios.json",
            "role": "scenarios_with_hidden_gold",
            "bytes": scenario_path.stat().st_size,
            "sha256": sha256_file(scenario_path),
            "scenarios": len(scenarios),
        }
    )
    scenario_ids = {scenario.scenario_id for scenario in scenarios}
    if len(scenario_ids) != len(scenarios):
        raise SystemExit("duplicate scenario ID")
    for record in records:
        if record.scenario_id not in scenario_ids:
            raise SystemExit(f"unknown scenario in evidence: {record.scenario_id}")
    manifest = DatasetManifest(
        dataset_id="evident-synthetic-v1",
        source="EVIDENT-authored controlled fixtures",
        source_url=None,
        license="MIT",
        synthetic=True,
        description=(
            "Six synthetic security/SQL investigation scenarios with two required claims, "
            "one distractor, and explicit hidden support maps. Not an official benchmark."
        ),
        files=files,
        preprocessing=[
            "Authored locally for mechanism testing; no official benchmark rows were copied.",
            "Stable evidence IDs and UTC timestamps were assigned.",
            "Gold claim text, support maps, and expected answers are evaluator-only.",
        ],
    )
    write_json(args.data_dir / "manifest.json", manifest.model_dump(mode="json"))
    print(f"records={len(records)} scenarios={len(scenarios)} verification=PASS")


if __name__ == "__main__":
    main()
