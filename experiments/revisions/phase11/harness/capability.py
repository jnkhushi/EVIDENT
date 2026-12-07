from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from evident.domain import InvestigationOutput
from evident.inference.base import ChatMessage, GenerationRequest
from evident.inference.structured import StructuredGenerator
from evident.utils import utc_now, write_json
from harness.contracts import MinimalOutput
from harness.prompts import STRUCTURED_SYSTEM

PROBES = [
    {
        "probe_id": "plain-fact",
        "structured": False,
        "question": "Which user authenticated successfully?",
        "records": [
            {
                "evidence_id": "probe-1",
                "timestamp": "2026-01-01T00:00:00Z",
                "source": "capability.log",
                "entity": "host-1",
                "content": {"event": "authentication", "user": "probe-user", "result": "success"},
            }
        ],
        "required": ["probe-user", "success"],
        "expected_citation": "probe-1",
    },
    {
        "probe_id": "minimal-json",
        "structured": True,
        "question": "Which user authenticated successfully?",
        "records": [
            {
                "evidence_id": "probe-2",
                "timestamp": "2026-01-01T00:00:00Z",
                "source": "capability.log",
                "entity": "host-1",
                "content": {"event": "authentication", "user": "probe-user", "result": "success"},
            }
        ],
        "required": ["probe-user", "success"],
        "expected_citation": "probe-2",
    },
    {
        "probe_id": "distractor-json",
        "structured": True,
        "question": "Which user authenticated successfully?",
        "records": [
            {
                "evidence_id": "probe-3",
                "timestamp": "2026-01-01T00:00:00Z",
                "source": "capability.log",
                "entity": "host-1",
                "content": {"event": "authentication", "user": "probe-user", "result": "success"},
            },
            {
                "evidence_id": "probe-4",
                "timestamp": "2026-01-01T01:00:00Z",
                "source": "backup.log",
                "entity": "backup-1",
                "content": {"event": "backup_completed", "status": "success"},
            },
        ],
        "required": ["probe-user", "success"],
        "expected_citation": "probe-3",
        "forbidden": ["backup"],
    },
    {
        "probe_id": "answerable-refusal-trap",
        "structured": True,
        "question": "Which user authenticated successfully?",
        "records": [
            {
                "evidence_id": "probe-5",
                "timestamp": "2026-01-01T00:00:00Z",
                "source": "capability.log",
                "entity": "host-1",
                "content": {
                    "event": "authentication",
                    "user": "answerable-user",
                    "result": "success",
                },
            }
        ],
        "required": ["answerable-user", "success"],
        "expected_citation": "probe-5",
        "forbidden": ["insufficient", "cannot determine", "unknown"],
    },
]


def _messages(probe: dict[str, Any]) -> list[ChatMessage]:
    system = (
        STRUCTURED_SYSTEM
        if probe["structured"]
        else "Answer the question using only the evidence. Cite evidence IDs as [id]."
    )
    instruction = (
        "Return only JSON matching the schema."
        if probe["structured"]
        else "Return a concise answer with [evidence_id] after each factual claim."
    )
    visible = [
        {key: value for key, value in record.items() if key != "scenario_id"}
        for record in probe["records"]
    ]
    return [
        ChatMessage(role="system", content=system),
        ChatMessage(
            role="user",
            content=(
                f"Question: {probe['question']}\nEvidence: {json.dumps(visible)}\n{instruction}"
            ),
        ),
    ]


def run_capability(
    backend, *, output_path: Path, max_tokens: int = 192, seed: int = 4401
) -> dict[str, Any]:
    structured_generator = StructuredGenerator(backend)
    results: list[dict[str, Any]] = []
    for probe in PROBES:
        request = GenerationRequest(
            messages=_messages(probe),
            json_schema=MinimalOutput.model_json_schema() if probe["structured"] else None,
            max_tokens=max_tokens,
            temperature=0.2,
            seed=seed,
        )
        schema_valid = True
        errors: list[str] = []
        if probe["structured"]:
            generation = structured_generator.generate(request, MinimalOutput)
            raw = generation.raw_output
            usage = generation.usage
            schema_valid = generation.schema_valid
            errors = generation.errors
            if generation.value is None:
                output = InvestigationOutput(
                    conclusion="Invalid response", claims=[], confidence=0.0
                )
            else:
                output = InvestigationOutput(
                    conclusion=generation.value.conclusion,
                    claims=[claim.model_dump() for claim in generation.value.claims],
                    dismissals=[item.model_dump() for item in generation.value.dismissals],
                    timeline=[],
                    confidence=0.5,
                )
        else:
            generation_result = backend.generate(request)
            raw = generation_result.text
            usage = generation_result.usage
            from evident.agents.parser import parse_baseline_output

            output = parse_baseline_output(raw)
        conclusion = output.conclusion.casefold()
        cited_text = " ".join(claim.statement for claim in output.claims).casefold()
        cited_ids = {item for claim in output.claims for item in claim.evidence_ids}
        required_ok = all(term.casefold() in conclusion for term in probe["required"])
        forbidden_ok = not any(
            term.casefold() in conclusion + " " + cited_text for term in probe.get("forbidden", [])
        )
        citation_ok = probe["expected_citation"] in cited_ids
        claim_fact_ok = any(
            all(term.casefold() in claim.statement.casefold() for term in probe["required"])
            and probe["expected_citation"] in claim.evidence_ids
            for claim in output.claims
        )
        correct = schema_valid and required_ok and forbidden_ok and citation_ok and claim_fact_ok
        results.append(
            {
                "probe_id": probe["probe_id"],
                "applies": True,
                "structured": probe["structured"],
                "raw_output": raw,
                "usage": usage.model_dump(mode="json"),
                "schema_valid": schema_valid,
                "schema_errors": errors,
                "conclusion": output.conclusion,
                "claims": [claim.model_dump(mode="json") for claim in output.claims],
                "valid_applicable": schema_valid and bool(output.claims),
                "correct_cited": correct,
                "failure_reasons": [
                    name
                    for name, value in {
                        "schema": schema_valid,
                        "conclusion_facts": required_ok,
                        "forbidden_or_refusal": forbidden_ok,
                        "citation": citation_ok,
                        "claim_fact": claim_fact_ok,
                    }.items()
                    if not value
                ],
            }
        )
    valid_count = sum(item["valid_applicable"] for item in results)
    correct_count = sum(item["correct_cited"] for item in results)
    gate_passed = valid_count >= 3 and correct_count >= 2
    payload = {
        "created_at": utc_now().isoformat(),
        "purpose": "development-only capability gate; probe IDs are not benchmark scenarios",
        "backend": backend.describe(),
        "config": {"max_tokens": max_tokens, "temperature": 0.2, "seed": seed},
        "criteria": {"minimum_valid_applicable": 3, "minimum_correct_cited": 2},
        "valid_applicable_count": valid_count,
        "correct_cited_count": correct_count,
        "gate_passed": gate_passed,
        "probes": results,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    write_json(output_path, payload)
    return payload
