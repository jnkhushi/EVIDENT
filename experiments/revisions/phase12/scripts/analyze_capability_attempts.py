from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from evident.utils import sha256_file, utc_now, write_json

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments/revisions/phase12"
ATTEMPTS = (
    ("capability_attempt1_prompt_v1.json", "Initial compact-JSON prompt"),
    (
        "capability_attempt2_prompt_v2.json",
        "Exact-quote and type guidance; event lookup defect present",
    ),
    (
        "capability_attempt3_metadata_hints.json",
        "Observed event/type/timestamp hints; required timestamp field",
    ),
    ("capability_attempt4_value_examples.json", "Bare-value quote examples"),
    ("capability_1_5b.json", "Conflict-free type guidance and single-value provenance"),
    (
        "prompt_v3/capability_1_5b.json",
        "Wrapper, three-fact cap, and observed scalar examples",
    ),
    (
        "prompt_v4/capability_1_5b.json",
        "Observed-value enum requested; generator override defect present",
    ),
    (
        "prompt_v4_enforced/capability_1_5b.json",
        "Observed-value enum enforced; timestamp serialization mismatch",
    ),
    (
        "prompt_v5/capability_1_5b.json",
        "Observed-value enum with serialized evidence timestamps; visible JSON mismatch",
    ),
    (
        "prompt_v6/capability_1_5b.json",
        "Canonical observed timestamp serialization across prompt, schema, and validator",
    ),
)


def main() -> None:
    rows = []
    for filename, revision in ATTEMPTS:
        path = REVISION / "results" / filename
        payload = json.loads(path.read_text(encoding="utf-8"))
        issues = Counter(
            issue["code"]
            for probe in payload["probes"]
            for decision in probe.get("validation_decisions", [])
            for issue in decision["issues"]
        )
        rows.append(
            {
                "artifact": path.relative_to(ROOT).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "created_at": payload["created_at"],
                "revision": revision,
                "valid_count": payload["valid_count"],
                "exact_accepted_fact_count": payload["exact_accepted_fact_count"],
                "gate_passed": payload["gate_passed"],
                "recorded_validation_issue_counts": dict(sorted(issues.items())),
                "probe_outcomes": [
                    {
                        "probe_id": probe["probe_id"],
                        "schema_valid": probe["schema_valid"],
                        "exact_accepted_fact": probe["exact_accepted_fact"],
                        "accepted_fact_ids": probe["accepted_fact_ids"],
                    }
                    for probe in payload["probes"]
                ],
            }
        )
    latest = json.loads(
        (REVISION / "results/prompt_v6/capability_1_5b.json").read_text(encoding="utf-8")
    )
    output = {
        "created_at": utc_now().isoformat(),
        "purpose": (
            "complete development-only capability attempt log; excluded from benchmark scores"
        ),
        "criteria": latest["criteria"],
        "original_gate_passed": rows[4]["gate_passed"],
        "final_gate_passed": latest["gate_passed"],
        "attempts": rows,
        "interpretation": (
            f"The latest corrected gate passed={latest['gate_passed']} with "
            f"{latest['valid_count']} schema-valid probes and "
            f"{latest['exact_accepted_fact_count']} exact accepted facts under the unchanged "
            "criteria. Earlier passing or failing attempts remain historical evidence; a gate "
            "pass establishes narrow feasibility only, not factual-correctness improvement."
        ),
    }
    write_json(REVISION / "analysis/capability_attempts_phase12.json", output)
    lines = [
        "# Phase 12 capability attempts",
        "",
        "Development-only probes are excluded from benchmark results. Every raw generation "
        "and validator decision remains in its preserved attempt artifact.",
        "",
        "| Attempt | Revision | Valid | Exact accepted | Gate | SHA-256 |",
        "|---|---|---:|---:|---|---|",
    ]
    for index, row in enumerate(rows, start=1):
        lines.append(
            f"| {index} | {row['revision']} | {row['valid_count']} | "
            f"{row['exact_accepted_fact_count']} | {row['gate_passed']} | `{row['sha256']}` |"
        )
    lines.extend(
        [
            "",
            "The second attempt exposed a validator defect: event-name normalization replaced "
            "underscores with spaces before compatibility lookup. The corrected lookup is covered "
            "by regression tests. Attempt six added observed-value examples. Attempt seven "
            "requested an observed-value provenance enum, but StructuredGenerator overrode the "
            "request schema with the default model schema; raw quotes outside the enum were "
            "therefore misreported as valid. Attempt eight enforced the enum but exposed a "
            "timestamp serialization mismatch: the enum used `+00:00` while observed evidence "
            "used `Z`. Attempt nine derives both prompt examples and enum values from the "
            "serialized evidence timestamp, without relaxing the validator or gate thresholds. "
            "Attempt nine passed with four valid probes and two exact accepted facts, but the "
            "visible-evidence JSON still used `+00:00`. Attempt ten aligns that final visible "
            "serialization with the schema and validator. "
            f"The latest attempt reports gate={latest['gate_passed']}, "
            f"valid={latest['valid_count']}, and exact={latest['exact_accepted_fact_count']}. "
            "Any pass is narrow feasibility evidence only; failed probes and attempts remain "
            "visible.",
            "",
        ]
    )
    (REVISION / "analysis/capability_attempts_phase12.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
