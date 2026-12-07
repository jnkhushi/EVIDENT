# ruff: noqa: E501
from __future__ import annotations

from pathlib import Path
from typing import Any

from harness.agent import (
    EXTRACTION_SYSTEM,
    extraction_requirements,
    extraction_schema,
    visible_records,
)
from harness.contracts import TypedExtraction
from harness.validator import build_fact_store, normalize

from evident.domain import EvidenceRecord
from evident.inference.base import ChatMessage, GenerationRequest
from evident.inference.structured import StructuredGenerator
from evident.utils import utc_now, write_json

PROBES = [
    {
        "probe_id": "typed-auth",
        "question": "Which user authenticated successfully?",
        "content": {
            "event": "authentication",
            "user": "probe-alice",
            "result": "success",
            "source_ip": "192.0.2.8",
        },
        "subject": "probe-alice",
        "predicate": "authenticated",
        "object": "success",
        "fact_type": "security_event",
    },
    {
        "probe_id": "typed-actor-target",
        "question": "Who added which user to Operators?",
        "content": {
            "event": "group_membership_added",
            "actor": "probe-grace",
            "target_user": "probe-ivan",
            "group_name": "Operators",
        },
        "subject": "probe-grace",
        "predicate": "added_to_group",
        "object": "probe-ivan to Operators",
        "fact_type": "membership_event",
    },
    {
        "probe_id": "typed-revision",
        "question": "What is the current daily report row count?",
        "content": {
            "event": "report_recorded",
            "report": "daily",
            "rows_returned": 420,
            "revision": 2,
        },
        "subject": "daily",
        "predicate": "reported_rows",
        "object": "420",
        "fact_type": "revision_event",
    },
    {
        "probe_id": "typed-missing",
        "question": "Which named user started cleanup.exe?",
        "content": {"event": "process_started", "process": "cleanup.exe", "user": None},
        "subject": "cleanup.exe",
        "predicate": "reports_missing",
        "object": "unknown user",
        "fact_type": "evidence_gap",
    },
]


def run_capability(
    backend, *, output_path: Path, max_tokens: int = 512, seed: int = 4401
) -> dict[str, Any]:
    generator = StructuredGenerator(backend)
    probes = []
    for index, probe in enumerate(PROBES, start=1):
        record = EvidenceRecord(
            evidence_id=f"ev-probe-{index}",
            scenario_id=f"probe-{index}",
            dataset_id="capability",
            source="synthetic-probe.log",
            timestamp="2026-03-01T10:00:00Z",
            entity="probe-host",
            content=probe["content"],
        )
        messages = [
            ChatMessage(role="system", content=EXTRACTION_SYSTEM),
            ChatMessage(
                role="user",
                content=f"Question:\n{probe['question']}\n\nObserved evidence:\n{visible_records([record])}\n\n{extraction_requirements([record])}\n\nExtract the relevant atomic facts.",
            ),
        ]
        generation = generator.generate(
            GenerationRequest(
                messages=messages,
                json_schema=extraction_schema([record]),
                max_tokens=max_tokens,
                temperature=0.2,
                seed=seed + index,
            ),
            TypedExtraction,
        )
        facts = generation.value.facts if generation.value is not None else []
        store = build_fact_store(facts, [record], record.scenario_id, probe["question"], 0.65)
        exact = any(
            fact.predicate == probe["predicate"]
            and fact.fact_type == probe["fact_type"]
            and normalize(probe["subject"]) in normalize(fact.subject)
            and all(token in normalize(fact.object) for token in probe["object"].casefold().split())
            and fact.fact_id in {item.fact_id for item in store.accepted}
            for fact in facts
        )
        probes.append(
            {
                "probe_id": probe["probe_id"],
                "raw_output": generation.raw_output,
                "schema_valid": generation.schema_valid,
                "schema_errors": generation.errors,
                "facts": [item.model_dump(mode="json") for item in facts],
                "accepted_fact_ids": [item.fact_id for item in store.accepted],
                "validation_decisions": [item.model_dump(mode="json") for item in store.decisions],
                "exact_accepted_fact": exact,
                "usage": generation.usage.model_dump(mode="json"),
            }
        )
    valid = sum(item["schema_valid"] and bool(item["facts"]) for item in probes)
    exact = sum(item["exact_accepted_fact"] for item in probes)
    payload = {
        "created_at": utc_now().isoformat(),
        "purpose": "development-only typed capability gate; probes are excluded from benchmark results",
        "backend": backend.describe(),
        "criteria": {"minimum_valid": 3, "minimum_exact_accepted_fact": 1},
        "valid_count": valid,
        "exact_accepted_fact_count": exact,
        "gate_passed": valid >= 3 and exact >= 1,
        "probes": probes,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(output_path, payload)
    return payload
