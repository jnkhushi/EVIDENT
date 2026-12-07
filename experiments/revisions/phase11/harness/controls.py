from __future__ import annotations

import json
from typing import Any

from evident.domain import EvidenceRecord, InvestigationOutput
from harness.contracts import Phase11Trace
from harness.prompts import visible_records


def render_template(template: str, records: dict[str, EvidenceRecord]) -> str:
    values: dict[str, Any] = {}
    for evidence_id, record in records.items():
        payload = record.model_dump(mode="json")
        values[f"{evidence_id}.timestamp"] = payload["timestamp"]
        values[f"{evidence_id}.source"] = payload["source"]
        values[f"{evidence_id}.entity"] = payload["entity"]
        for key, value in payload["content"].items():
            values[f"{evidence_id}.content.{key}"] = value

    def replace(match) -> str:
        key = match.group(1)
        if key not in values:
            raise KeyError(f"unknown deterministic template field: {key}")
        value = values[key]
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (dict, list)):
            return json.dumps(value, separators=(",", ":"))
        return str(value)

    import re

    return re.sub(r"\{([^}]+)\}", replace, template)


def deterministic_output(scenario, records: list[EvidenceRecord]) -> InvestigationOutput:
    by_id = {record.evidence_id: record for record in records}
    rules = scenario.metadata["deterministic_baseline"]
    claims = []
    for index, rule in enumerate(rules["claims"], start=1):
        claims.append(
            {
                "claim_id": f"D{index}",
                "statement": render_template(rule["template"], by_id),
                "evidence_ids": rule["evidence_ids"],
            }
        )
    return InvestigationOutput.model_validate(
        {
            "conclusion": render_template(rules["conclusion"], by_id),
            "claims": claims,
            "dismissals": [],
            "timeline": [],
            "confidence": 1.0,
        }
    )


def oracle_output(scenario) -> InvestigationOutput:
    return InvestigationOutput(
        conclusion=scenario.expected_answer,
        claims=[
            {
                "claim_id": claim.claim_id,
                "statement": claim.text,
                "evidence_ids": claim.supporting_evidence_ids,
            }
            for claim in scenario.claims
            if claim.claim_id in scenario.required_claim_ids
        ],
        dismissals=[],
        timeline=[],
        confidence=1.0,
    )


def control_trace(
    scenario, output: InvestigationOutput, observed_ids: list[str], arm: str
) -> Phase11Trace:
    from evident.evidence.coverage import compute_coverage
    from harness.evaluator import evaluate_answer, verify_phase11

    coverage = compute_coverage(scenario, output, observed_ids)
    answer = evaluate_answer(scenario, output.conclusion)
    verification = verify_phase11(scenario, output, observed_ids, coverage, answer)
    return Phase11Trace(
        scenario_id=scenario.scenario_id,
        arm=arm,
        output=output,
        attempts=[],
        observed_evidence_ids=observed_ids,
        steps=[],
        coverage=coverage,
        verification=verification,
        repair_attempts=0,
        schema_valid=True,
    )


def assert_no_gold_leakage(scenario, records: list[EvidenceRecord]) -> None:
    rendered = visible_records(records) + scenario.question
    forbidden = [scenario.expected_answer]
    forbidden.extend(claim.text for claim in scenario.claims)
    forbidden.extend(scenario.required_claim_ids)
    terms = scenario.metadata.get("required_answer_terms", [])
    forbidden.extend(str(term) for term in terms)
    for text in forbidden:
        if text and text in rendered:
            raise AssertionError(f"gold leakage for {scenario.scenario_id}: {text!r}")
