from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evident.domain import EvidenceRecord, InvestigationTrace, Scenario
from evident.ingestion.manifest import DatasetManifest
from evident.utils import sha256_file


@dataclass(frozen=True)
class LoadedDataset:
    root: Path
    records: list[EvidenceRecord]
    scenarios: list[Scenario]
    manifest: DatasetManifest


def load_dataset(root: Path) -> LoadedDataset:
    manifest_path = root / "manifest.json"
    manifest = DatasetManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    if not manifest.synthetic:
        raise ValueError(
            "the built-in evaluation loader only accepts explicitly synthetic datasets"
        )
    file_by_path = {entry["path"]: entry for entry in manifest.files}
    for relative_path, entry in file_by_path.items():
        path = root / relative_path
        if not path.is_file():
            raise ValueError(f"dataset file is missing: {relative_path}")
        if path.stat().st_size != entry["bytes"]:
            raise ValueError(f"dataset byte-size mismatch: {relative_path}")
        if sha256_file(path) != entry["sha256"]:
            raise ValueError(f"dataset SHA-256 mismatch: {relative_path}")
    records: list[EvidenceRecord] = []
    for relative_path in ("security.jsonl", "sql.jsonl"):
        for line_number, line in enumerate(
            (root / relative_path).read_text(encoding="utf-8").splitlines(), start=1
        ):
            if line.strip():
                try:
                    records.append(EvidenceRecord.model_validate_json(line))
                except ValueError as exc:
                    raise ValueError(f"invalid evidence row {relative_path}:{line_number}") from exc
    scenarios = [
        Scenario.model_validate(item)
        for item in json.loads((root / "scenarios.json").read_text(encoding="utf-8"))
    ]
    scenario_ids = {scenario.scenario_id for scenario in scenarios}
    if len(scenario_ids) != len(scenarios):
        raise ValueError("scenario IDs must be unique")
    records_by_scenario: dict[str, set[str]] = {scenario_id: set() for scenario_id in scenario_ids}
    for record in records:
        if record.scenario_id not in scenario_ids:
            raise ValueError(f"evidence references unknown scenario: {record.scenario_id}")
        records_by_scenario[record.scenario_id].add(record.evidence_id)
    for scenario in scenarios:
        missing = set(scenario.required_evidence_ids) - records_by_scenario[scenario.scenario_id]
        if missing:
            raise ValueError(
                f"scenario {scenario.scenario_id} lacks required evidence: {sorted(missing)}"
            )
    return LoadedDataset(root=root, records=records, scenarios=scenarios, manifest=manifest)


def trace_summary(trace: InvestigationTrace) -> dict[str, Any]:
    return {
        "scenario_id": trace.scenario_id,
        "arm": trace.arm,
        "schema_valid": trace.schema_valid,
        "repair_attempts": trace.repair_attempts,
        "generation_count": len(trace.generations),
        "coverage_passed": trace.coverage.passed if trace.coverage else None,
        "verification_passed": trace.verification.passed if trace.verification else None,
    }
