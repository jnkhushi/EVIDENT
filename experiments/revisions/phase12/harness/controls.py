from __future__ import annotations

import json
from typing import Any

from harness.contracts import AtomicFact, Phase12Trace
from harness.validator import build_fact_store

from evident.domain import EvidenceRecord, InvestigationOutput


def _render(template: str, records: dict[str, EvidenceRecord]) -> str:
    values: dict[str, Any] = {}
    for evidence_id, record in records.items():
        payload = record.model_dump(mode="json")
        values[f"{evidence_id}.timestamp"] = payload["timestamp"]
        values[f"{evidence_id}.source"] = payload["source"]
        values[f"{evidence_id}.entity"] = payload["entity"]
        for key, value in payload["content"].items():
            values[f"{evidence_id}.content.{key}"] = value

    def replace(match) -> str:
        value = values[match.group(1)]
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (dict, list)):
            return json.dumps(value, separators=(",", ":"))
        return str(value)

    import re

    return re.sub(r"\{([^}]+)\}", replace, template)


def deterministic_trace(scenario, records: list[EvidenceRecord]) -> Phase12Trace:
    by_id = {record.evidence_id: record for record in records}
    rules = scenario.metadata["deterministic_baseline"]
    claims = [
        {
            "claim_id": f"D{index}",
            "statement": _render(rule["template"], by_id),
            "evidence_ids": rule["evidence_ids"],
        }
        for index, rule in enumerate(rules["claims"], start=1)
    ]
    output = InvestigationOutput(conclusion=_render(rules["conclusion"], by_id), claims=claims)
    return Phase12Trace(
        scenario_id=scenario.scenario_id,
        arm="deterministic_control",
        conclusion=output.conclusion,
        claims=[item.model_dump(mode="json") for item in output.claims],
        observed_evidence_ids=list(by_id),
        schema_valid=True,
    )


def oracle_trace(scenario, records: list[EvidenceRecord]) -> Phase12Trace:
    by_id = {record.evidence_id: record for record in records}
    facts = []
    for index, item in enumerate(scenario.metadata["typed_gold"], start=1):
        facts.append(
            AtomicFact(
                fact_id=f"F{index}",
                subject=item["subject"],
                predicate=item["predicate"],
                object=item["object"],
                timestamp=item.get("timestamp"),
                evidence_ids=item["evidence_ids"],
                confidence=1.0,
                fact_type=item["fact_type"],
                provenance=[
                    {
                        "evidence_id": cited_id,
                        "quote": str(by_id[cited_id].content["event"]),
                    }
                    for cited_id in item["evidence_ids"]
                ],
                uncertainty=None,
            )
        )
    store = build_fact_store(facts, records, scenario.scenario_id, scenario.question, 0.65)
    return Phase12Trace(
        scenario_id=scenario.scenario_id,
        arm="oracle_control",
        conclusion=scenario.expected_answer,
        observed_evidence_ids=list(by_id),
        fact_store=store,
        schema_valid=True,
    )


def assert_no_gold_leakage(scenario, records: list[EvidenceRecord], messages) -> None:
    rendered = "\n".join(message.content for message in messages)
    forbidden = [scenario.expected_answer]
    forbidden.extend(claim.text for claim in scenario.claims)
    for text in forbidden:
        if text and text in rendered:
            raise AssertionError(f"gold leakage for {scenario.scenario_id}: {text!r}")
