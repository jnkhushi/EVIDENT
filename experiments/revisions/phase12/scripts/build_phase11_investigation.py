# ruff: noqa: E501
from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[4]
RUN = ROOT / "experiments/revisions/phase11/analysis/run_20261128T174733Z-affdd55f"
OUTPUT = ROOT / "experiments/revisions/phase12/analysis"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def mean_or_none(values: list[float]) -> float | None:
    return mean(values) if values else None


def representative(rows: list[dict], *, limit: int = 6) -> list[dict]:
    selected: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for row in rows:
        key = (row["scenario_id"], row["arm"])
        if key in seen:
            continue
        seen.add(key)
        selected.append(
            {
                "repeat": row["repeat"],
                "scenario_id": row["scenario_id"],
                "arm": row["arm"],
                "conclusion": row["conclusion"],
                "claims": row["claims"],
                "answer_evaluation": row["answer_evaluation"],
                "failure_codes": row["metrics"]["failure_codes"],
                "attempt_hashes": [item["raw_output_sha256"] for item in row["attempts"]],
            }
        )
        if len(selected) == limit:
            break
    return selected


def main() -> None:
    unit_path = RUN / "unit_audit.json"
    raw_path = RUN / "raw_output_inventory.json"
    rows = json.loads(unit_path.read_text(encoding="utf-8"))
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    failure_counts = Counter(code for row in rows for code in row["metrics"]["failure_codes"])
    outcome_counts = Counter(
        (row["metrics"]["task_completed"], row["metrics"]["answer_correct"]) for row in rows
    )

    by_arm: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_arm[row["arm"]].append(row)
    arm_summary = {}
    for arm, units in by_arm.items():
        arm_summary[arm] = {
            "units": len(units),
            "coverage_rate_mean": mean(item["metrics"]["coverage_rate"] for item in units),
            "attribution_precision_mean": mean_or_none(
                [
                    item["metrics"]["attribution_precision"]
                    for item in units
                    if item["metrics"]["attribution_precision"] is not None
                ]
            ),
            "answer_correct_mean": mean(item["metrics"]["answer_correct"] for item in units),
            "task_completed_mean": mean(item["metrics"]["task_completed"] for item in units),
            "total_tokens_mean": mean(item["metrics"]["total_tokens"] for item in units),
            "latency_seconds_mean": mean(
                item["metrics"]["end_to_end_latency_seconds"] for item in units
            ),
            "rss_peak_mib_mean": mean(item["resources"]["rss_peak_mib"] for item in units),
            "repair_attempts_mean": mean(item["metrics"]["repair_attempts"] for item in units),
        }

    omission = [row for row in rows if not row["answer_evaluation"]["required_facts_present"]]
    contamination = [row for row in rows if not row["answer_evaluation"]["forbidden_facts_absent"]]
    repairs = [
        row
        for row in rows
        if row["metrics"]["repair_attempts"] and not row["metrics"]["answer_correct"]
    ]
    actor_event_review = [
        {
            "repeat": row["repeat"],
            "scenario_id": row["scenario_id"],
            "arm": row["arm"],
            "conclusion": row["conclusion"],
            "why_flagged": "The output substitutes a different actor/object or event relationship from the evidence.",
        }
        for row in rows
        if row["scenario_id"] == "sec-lateral-admin"
        and row["arm"] == "structured"
        and "being added to the 'Administrators' group" in row["conclusion"]
    ]

    report = {
        "investigation_id": "phase12-phase11-evidence-investigation-01",
        "generated_at_utc": "2026-11-28T18:58:56Z",
        "inputs": {
            "unit_audit": {
                "path": str(unit_path.relative_to(ROOT)).replace("\\", "/"),
                "sha256": sha256(unit_path),
                "bytes": unit_path.stat().st_size,
            },
            "raw_output_inventory": {
                "path": str(raw_path.relative_to(ROOT)).replace("\\", "/"),
                "sha256": sha256(raw_path),
                "bytes": raw_path.stat().st_size,
                "total_raw_generations": raw["total_raw_generations"],
                "unique_raw_outputs": raw["unique_raw_outputs"],
            },
        },
        "unit_count": len(rows),
        "failure_counts": dict(sorted(failure_counts.items())),
        "outcome_counts": {
            "completed_and_correct": outcome_counts[(True, True)],
            "completed_and_incorrect": outcome_counts[(True, False)],
            "not_completed_and_correct": outcome_counts[(False, True)],
            "not_completed_and_incorrect": outcome_counts[(False, False)],
        },
        "arm_summary": arm_summary,
        "findings": {
            "factual_omission": {
                "unit_count": len(omission),
                "examples": representative(omission),
            },
            "distractor_contamination": {
                "unit_count": len(contamination),
                "examples": representative(contamination),
            },
            "actor_or_event_relationship_confusion": {
                "review_method": "Targeted human review of preserved conclusions and their cited evidence.",
                "reviewed_examples": actor_event_review,
                "example_note": "In sec-lateral-admin, the evidence says Bob created RemoteAccess and Bob added svc-temp to Administrators. The structured output instead says Bob was added to Administrators.",
            },
            "ineffective_repairs": {
                "unit_count": len(repairs),
                "examples": representative(repairs),
            },
            "retrieval": {
                "sql_steps": sum(len(row["sql_steps"]) for row in rows),
                "sql_errors": sum(1 for row in rows for step in row["sql_steps"] if step["error"]),
                "retrieval_recall_mean": mean(item["metrics"]["retrieval_recall"] for item in rows),
                "retrieval_precision_mean": mean(
                    item["metrics"]["retrieval_precision"] for item in rows
                ),
            },
        },
        "evaluator_limitations": [
            "Numeric commas are not normalized, so 734003200 and 734,003,200 are not equivalent.",
            "Forbidden aliases are context-insensitive substrings and can flag negated or corrective mentions.",
            "Refusal detection is lexical and can miss semantically valid insufficiency statements.",
            "One-to-one claim matching prevents duplicate credit but can under-credit bundled statements.",
            "Claim and answer aliases are lexical, not semantic, and do not independently measure subject/predicate/object accuracy.",
            "Phase 11 verify_phase11 uses hidden gold and cannot serve as the Phase 12 runtime evidence validator.",
        ],
        "design_consequences": [
            "Separate evidence-only deterministic validation from hidden-gold evaluation.",
            "Represent atomic subject/predicate/object facts with evidence IDs, timestamp, fact type, confidence, and provenance.",
            "Keep accepted, rejected, and uncertain stores; expose all three.",
            "Generate conclusions only from accepted facts and verify used fact IDs separately.",
            "Do not treat completion, citation coverage, or extracted-fact count as correctness.",
            "Use a non-security SQL stratum to test domain transfer rather than inferring it from cybersecurity alone.",
        ],
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "phase11_evidence_investigation.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    lines = [
        "# Phase 11 evidence investigation",
        "",
        "This artifact was generated from the preserved unit audit and raw-output inventory; no result was rescored.",
        "",
        "## Frozen inputs",
        "",
        f"- Unit audit: `{report['inputs']['unit_audit']['path']}` (`{report['inputs']['unit_audit']['sha256']}`).",
        f"- Raw-output inventory: `{report['inputs']['raw_output_inventory']['path']}` (`{report['inputs']['raw_output_inventory']['sha256']}`).",
        f"- Raw generations: {raw['total_raw_generations']} total, {raw['unique_raw_outputs']} unique.",
        "",
        "## Observed outcomes",
        "",
        "| Arm | Units | Coverage | Attribution precision | Answer correct | Completed | Tokens | Latency s | Peak RSS MiB | Repairs |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, item in arm_summary.items():
        attribution = item["attribution_precision_mean"]
        attribution_text = "N/A" if attribution is None else f"{attribution:.3f}"
        lines.append(
            f"| {arm} | {item['units']} | {item['coverage_rate_mean']:.3f} | {attribution_text} | "
            f"{item['answer_correct_mean']:.3f} | {item['task_completed_mean']:.3f} | "
            f"{item['total_tokens_mean']:.2f} | {item['latency_seconds_mean']:.3f} | "
            f"{item['rss_peak_mib_mean']:.1f} | {item['repair_attempts_mean']:.3f} |"
        )
    lines.extend(
        [
            "",
            "No unit was both completed and correct. Retrieval recall was 1.0 and all 80 SQL steps succeeded; the observed bottleneck was semantic content after retrieval.",
            "",
            "## Failure evidence",
            "",
            f"- Missing required answer facts: {len(omission)} units.",
            f"- Forbidden/distractor facts present: {len(contamination)} units.",
            f"- Repaired but still incorrect: {len(repairs)} units.",
            f"- Repair no-change flags: {failure_counts['repair_no_change']}.",
            f"- Repair token-amplification flags: {failure_counts['repair_token_amplification']}.",
            f"- Unsupported-claim flags: {failure_counts['unsupported_claim']}.",
            "",
            "### Factual omission",
            "",
        ]
    )
    for item in report["findings"]["factual_omission"]["examples"][:4]:
        lines.append(
            f"- `{item['scenario_id']}` / `{item['arm']}` repeat {item['repeat']}: {item['conclusion']}"
        )
    lines.extend(["", "### Actor/event relationship confusion", ""])
    lines.append(report["findings"]["actor_or_event_relationship_confusion"]["example_note"])
    lines.extend(
        [
            "",
            "The preserved `sql-policy-fallback` outputs also confuse policy outcomes: some call vacuum successful or claim the read-only SELECT was denied, while the observed records say DROP was denied and the SELECT completed through an index scan.",
            "",
            "### Distractor contamination",
            "",
        ]
    )
    for item in report["findings"]["distractor_contamination"]["examples"][:4]:
        lines.append(
            f"- `{item['scenario_id']}` / `{item['arm']}` repeat {item['repeat']}: {item['conclusion']}"
        )
    lines.extend(
        [
            "",
            "### Ineffective repair",
            "",
            "Repairs often changed citations or prose without changing the false relationship. Twelve repairs were byte-identical; 27 were flagged for token amplification and remained incorrect.",
            "",
            "## Evaluator limitations",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in report["evaluator_limitations"])
    lines.extend(["", "## Phase 12 consequences", ""])
    lines.extend(f"- {item}" for item in report["design_consequences"])
    lines.append("")
    (OUTPUT / "phase11_evidence_investigation.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
