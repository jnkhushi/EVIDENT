# ruff: noqa: E501
from __future__ import annotations

import json
import re
from typing import Any

from evaluator.evaluator_v2 import evaluate_answer_v2, normalize_eval

from evident.domain import EvidenceRecord, InvestigationOutput, Scenario
from evident.inference.base import ChatMessage, GenerationRequest
from evident.inference.structured import StructuredGenerator

POLICIES = ("structured", "always_on", "adaptive", "adaptive_fallback")

DEFAULT_REFUSALS = (
    "insufficient",
    "cannot determine",
    "could not determine",
    "not enough evidence",
    "unable to answer",
    "answer is unknown",
)


def render_messages(scenario: Scenario, records: list[EvidenceRecord]) -> list[ChatMessage]:
    observed = [record.model_dump(mode="json") for record in records]
    system = (
        "You are an evidence-grounded investigator. Answer only from the provided records. "
        "Return JSON with a concise conclusion and claims that cite observed evidence IDs."
    )
    user = json.dumps(
        {"question": scenario.question, "observed_records": observed}, ensure_ascii=False
    )
    return [
        ChatMessage(role="system", content=system),
        ChatMessage(role="user", content=user),
    ]


def structured_schema() -> dict[str, Any]:
    return InvestigationOutput.model_json_schema()


def _cited_ids(output: InvestigationOutput) -> list[str]:
    return list(dict.fromkeys(cited for claim in output.claims for cited in claim.evidence_ids))


def assess_triggers(
    output: InvestigationOutput, scenario: Scenario, records: list[EvidenceRecord]
) -> dict[str, Any]:
    observed = {record.evidence_id for record in records}
    cited = _cited_ids(output)
    distractors = set(scenario.metadata.get("distractor_ids", []))
    required = set(scenario.required_evidence_ids)
    text = normalize_eval(output.conclusion)
    refused = any(normalize_eval(marker) in text for marker in DEFAULT_REFUSALS)
    uncertain = (
        output.confidence < 0.5 or refused or any(not claim.evidence_ids for claim in output.claims)
    )
    conflict = bool(set(cited) & distractors) or len(output.claims) != len(
        {normalize_eval(claim.statement) for claim in output.claims}
    )
    insufficient = not required.issubset(set(cited))
    triggered = uncertain or conflict or insufficient
    return {
        "triggered": triggered,
        "uncertain": uncertain,
        "conflict": conflict,
        "insufficient": insufficient,
        "cited": cited,
        "unknown_cited": sorted(set(cited) - observed),
        "distractor_cited": sorted(set(cited) & distractors),
    }


def verify_output(
    output: InvestigationOutput, scenario: Scenario, records: list[EvidenceRecord]
) -> dict[str, Any]:
    observed = {record.evidence_id for record in records}
    distractors = set(scenario.metadata.get("distractor_ids", []))
    cited = _cited_ids(output)
    unknown = sorted(set(cited) - observed)
    distractor = sorted(set(cited) & distractors)
    passed = not unknown and not distractor
    return {"passed": passed, "unknown_cited": unknown, "distractor_cited": distractor}


def _render(template: str, records: dict[str, EvidenceRecord]) -> str:
    values: dict[str, Any] = {}
    for evidence_id, record in records.items():
        payload = record.model_dump(mode="json")
        values[f"{evidence_id}.timestamp"] = payload["timestamp"]
        values[f"{evidence_id}.source"] = payload["source"]
        values[f"{evidence_id}.entity"] = payload["entity"]
        for key, value in payload["content"].items():
            values[f"{evidence_id}.content.{key}"] = value

    def replace(match: re.Match) -> str:
        value = values[match.group(1)]
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (dict, list)):
            return json.dumps(value, separators=(",", ":"))
        return str(value)

    return re.sub(r"\{([^}]+)\}", replace, template)


def deterministic_conclusion(scenario: Scenario, records: list[EvidenceRecord]) -> str:
    by_id = {record.evidence_id: record for record in records}
    rules = scenario.metadata.get("deterministic_baseline", {})
    return _render(rules.get("conclusion", ""), by_id)


def run_arm(
    backend: Any,
    structured: StructuredGenerator,
    scenario: Scenario,
    records: list[EvidenceRecord],
    policy: str,
) -> dict[str, Any]:
    if policy not in POLICIES:
        raise ValueError(f"unknown policy: {policy}")
    messages = render_messages(scenario, records)
    generation = structured.generate(
        GenerationRequest(
            messages=messages,
            max_tokens=700,
            temperature=0.2,
            seed=6612,
            json_schema=structured_schema(),
        ),
        InvestigationOutput,
    )
    output = generation.value
    schema_valid = generation.schema_valid and output is not None
    triggers = assess_triggers(output, scenario, records) if schema_valid else None
    verification = None
    used_fallback = False
    refused = False

    if policy == "structured":
        conclusion = output.conclusion if schema_valid else "Insufficient evidence."
        completed = schema_valid and bool(conclusion.strip())
    else:
        should_verify = policy == "always_on" or (triggers is not None and triggers["triggered"])
        if should_verify and schema_valid:
            verification = verify_output(output, scenario, records)
        failed = (not schema_valid) or (verification is not None and not verification["passed"])
        if failed:
            if policy == "adaptive_fallback":
                conclusion = deterministic_conclusion(scenario, records)
                used_fallback = True
                completed = bool(conclusion.strip())
            else:
                conclusion = "Insufficient evidence."
                refused = True
                completed = False
        else:
            conclusion = output.conclusion if schema_valid else "Insufficient evidence."
            completed = schema_valid and bool(conclusion.strip())

    return {
        "scenario_id": scenario.scenario_id,
        "policy": policy,
        "conclusion": conclusion,
        "schema_valid": schema_valid,
        "triggers": triggers,
        "verification": verification,
        "used_fallback": used_fallback,
        "refused": refused,
        "completed": completed,
        "generation": generation,
    }


def score(result: dict[str, Any], scenario: Scenario) -> dict[str, Any]:
    evaluation = evaluate_answer_v2(scenario, result["conclusion"])
    return {
        "conclusion_correct": evaluation["correct"],
        "unsupported_conclusion_rate": 0.0 if evaluation["correct"] else 1.0,
        "task_completed": bool(result["completed"] and evaluation["correct"]),
        "refused": evaluation["refused"],
        "false_refusal": evaluation["mode"] == "answerable" and evaluation["refused"],
        "missed_refusal": evaluation["mode"] == "insufficient" and not evaluation["refused"],
        "refusal_accuracy": 1.0
        if (
            (evaluation["mode"] == "insufficient" and evaluation["refused"])
            or (evaluation["mode"] == "answerable" and not evaluation["refused"])
        )
        else 0.0,
    }
