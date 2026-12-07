# ruff: noqa: E501
from __future__ import annotations

import json
from typing import Any

from harness.contracts import (
    AtomicFact,
    AttemptRecord,
    ConstrainedConclusion,
    Phase12Trace,
    TypedExtraction,
    TypedFactStore,
)
from harness.controls import assert_no_gold_leakage
from harness.validator import EVENT_TYPES, build_fact_store, verify_conclusion_support
from pydantic import BaseModel, ConfigDict, Field

from evident.agents.parser import parse_baseline_output
from evident.domain import (
    EvidenceClaim,
    EvidenceDismissal,
    EvidenceRecord,
    InvestigationOutput,
    ToolStep,
)
from evident.inference.base import ChatMessage, GenerationRequest
from evident.inference.structured import StructuredGenerator

ARMS = (
    "baseline",
    "structured",
    "coverage",
    "typed_extraction",
    "typed_validation",
    "typed_constrained",
)
TYPED_ARMS = {"typed_extraction", "typed_validation", "typed_constrained"}

LEGACY_SYSTEM = """You are an evidence analyst.
Use only the observed evidence. Do not invent facts or evidence IDs.
Return only JSON matching the supplied schema. Include at least one factual claim.
Every claim must cite observed evidence IDs. Dismiss irrelevant evidence with a specific reason."""
BASELINE_SYSTEM = """You are an evidence analyst.
Use only the observed evidence. Answer the question directly.
If evidence is insufficient, say so. Do not invent facts or evidence IDs."""
EXTRACTION_SYSTEM = """You extract atomic facts from observed evidence.
Return exactly one top-level JSON object shaped as {"facts":[...]} with no surrounding text.
Extract at most three relevant facts and only facts needed to answer the question.
Use one subject-predicate-object relation per fact.
Copy names, numbers, IDs, and event times exactly from evidence. Keep actor and target separate.
Every fact needs observed evidence_ids and a short quote copied character-for-character from the compact evidence JSON.
A quote may be one exact observed value, such as alice or 420.
Never copy event=, timestamp=, fact_type=, evidence_id=, bullet labels, or requirement lines into a quote.
Copy the timestamp exactly as shown. Set timestamp to null only when time is not applicable.
Use security_event for authentication; task_event for scheduled tasks; service_event for services; membership_event for group changes; data_transfer for archive/transfer; query_event for query execution/duration; query_plan for plans; table_metadata for statistics; row_relation for row values; aggregate_relation for duplicates/joins; revision_event for report revisions and reported row counts; evidence_gap for explicit missing data.
For group changes, subject is the actor and object is "target to group".
For row counts use reported_rows. For missing values use reports_missing with an unknown/null object only when evidence explicitly lacks the value.
Set confidence from 0 to 1 and uncertainty to null unless a real ambiguity remains.
Extract only facts relevant to the question. Do not use outside knowledge."""

CONCLUSION_SYSTEM = """You answer a question using only the supplied accepted atomic facts.
Do not add outside facts, names, numbers, events, or relationships.
Use every fact needed to answer, and list its fact_id in used_fact_ids.
If the accepted facts cannot answer, set mode to insufficient and say that evidence is insufficient.
Return only JSON matching the schema."""


class LegacyClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1, max_length=64)
    statement: str = Field(min_length=1, max_length=1200)
    evidence_ids: list[str] = Field(min_length=1)


class LegacyDismissal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=5, max_length=800)


class LegacyOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conclusion: str = Field(min_length=1, max_length=2000)
    claims: list[LegacyClaim] = Field(min_length=1)
    dismissals: list[LegacyDismissal] = Field(default_factory=list)


def visible_records(records: list[EvidenceRecord]) -> str:
    return json.dumps(
        [
            {
                "evidence_id": record.evidence_id,
                "timestamp": record.model_dump(mode="json")["timestamp"],
                "source": record.source,
                "entity": record.entity,
                "content": record.content,
            }
            for record in records
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def extraction_requirements(records: list[EvidenceRecord]) -> str:
    lines = [
        "Include timestamp on every fact and copy the cited event timestamp exactly.",
        "Use only the fact_type values allowed for the cited event.",
        "Copy provenance quotes character-for-character from the observed evidence JSON.",
        "Observed event requirements:",
    ]
    for record in records:
        event = record.content.get("event", "")
        observed_timestamp = record.model_dump(mode="json")["timestamp"]
        allowed = ", ".join(sorted(EVENT_TYPES.get(str(event).casefold(), set()))) or "none"
        lines.append(
            f"- {record.evidence_id}: event={event}; timestamp={observed_timestamp}; "
            f"fact_type={allowed}"
        )
    lines.append("Exact provenance value examples (copy one value only, never this line):")
    for record in records:
        examples = []
        for value in (*record.content.values(), record.model_dump(mode="json")["timestamp"]):
            if value is None:
                rendered = "null"
            elif isinstance(value, bool):
                rendered = str(value).lower()
            elif isinstance(value, (str, int, float)):
                rendered = str(value)
            else:
                continue
            if rendered and rendered not in examples:
                examples.append(rendered)
        lines.append(f"- {record.evidence_id}: " + " | ".join(examples[:6]))
    return "\n".join(lines)


def _observed_scalar_strings(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [item for child in value.values() for item in _observed_scalar_strings(child)]
    if isinstance(value, list):
        return [item for child in value for item in _observed_scalar_strings(child)]
    if value is None:
        return ["null"]
    if isinstance(value, bool):
        return [str(value).lower()]
    if isinstance(value, (str, int, float)):
        rendered = str(value)
        return [rendered] if rendered and len(rendered) <= 500 else []
    return []


def extraction_schema(records: list[EvidenceRecord]) -> dict[str, Any]:
    schema = TypedExtraction.model_json_schema()
    values = list(
        dict.fromkeys(
            item
            for record in records
            for item in [
                *_observed_scalar_strings(record.content),
                record.model_dump(mode="json")["timestamp"],
            ]
        )
    )
    schema["$defs"]["Provenance"]["properties"]["quote"]["enum"] = values
    return schema


def visible_facts(facts: list[AtomicFact]) -> str:
    return json.dumps(
        [
            {
                "fact_id": fact.fact_id,
                "subject": fact.subject,
                "predicate": fact.predicate,
                "object": fact.object,
                "timestamp": fact.timestamp,
                "fact_type": fact.fact_type,
                "evidence_ids": fact.evidence_ids,
                "confidence": fact.confidence,
            }
            for fact in facts
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def to_legacy_output(value: LegacyOutput) -> InvestigationOutput:
    return InvestigationOutput(
        conclusion=value.conclusion,
        claims=[
            EvidenceClaim(
                claim_id=item.claim_id, statement=item.statement, evidence_ids=item.evidence_ids
            )
            for item in value.claims
        ],
        dismissals=[
            EvidenceDismissal(evidence_id=item.evidence_id, reason=item.reason)
            for item in value.dismissals
        ],
        confidence=0.5,
    )


def legacy_claims(output: InvestigationOutput) -> list[dict[str, Any]]:
    return [item.model_dump(mode="json") for item in output.claims]


class Phase12Agent:
    def __init__(
        self,
        backend,
        sql_tool=None,
        *,
        max_tokens_legacy: int = 384,
        max_tokens_extraction: int = 512,
        max_tokens_conclusion: int = 256,
        temperature: float = 0.2,
        confidence_threshold: float = 0.65,
    ) -> None:
        self.backend = backend
        self.sql_tool = sql_tool
        self.max_tokens_legacy = max_tokens_legacy
        self.max_tokens_extraction = max_tokens_extraction
        self.max_tokens_conclusion = max_tokens_conclusion
        self.temperature = temperature
        self.confidence_threshold = confidence_threshold
        self.structured = StructuredGenerator(backend)

    def _retrieve(self, scenario) -> tuple[list[EvidenceRecord], ToolStep]:
        result = self.sql_tool.run(scenario.retrieval_sql, scenario_id=scenario.scenario_id)
        records = []
        for evidence_id in result.evidence_ids:
            record = self.sql_tool.repository.get(evidence_id)
            if record is not None and record.scenario_id == scenario.scenario_id:
                records.append(record)
        return records, ToolStep(
            tool="scenario_sql",
            input=scenario.retrieval_sql,
            row_count=result.row_count,
            evidence_ids=result.evidence_ids,
            latency_ms=result.latency_ms,
        )

    def _request(
        self,
        messages: list[ChatMessage],
        *,
        schema: dict[str, Any] | None,
        max_tokens: int,
        seed: int,
    ) -> GenerationRequest:
        assert_no_gold_leakage(self._active_scenario, self._active_records, messages)
        return GenerationRequest(
            messages=messages,
            json_schema=schema,
            max_tokens=max_tokens,
            temperature=self.temperature,
            seed=seed,
        )

    def _attempt(self, stage: str, generation) -> AttemptRecord:
        return AttemptRecord(
            stage=stage,
            raw_output=generation.raw_output,
            usage=generation.usage,
            schema_valid=generation.schema_valid,
            errors=generation.errors,
        )

    def _legacy(
        self, scenario, records: list[EvidenceRecord], arm: str, seed: int
    ) -> tuple[str, list[dict[str, Any]], list[AttemptRecord], bool]:
        evidence = visible_records(records)
        if arm == "baseline":
            messages = [
                ChatMessage(role="system", content=BASELINE_SYSTEM),
                ChatMessage(
                    role="user",
                    content=f"Question:\n{scenario.question}\n\nObserved evidence:\n{evidence}\n\nReturn a concise answer with [evidence_id] after each factual claim.",
                ),
            ]
            result = self.backend.generate(
                self._request(messages, schema=None, max_tokens=self.max_tokens_legacy, seed=seed)
            )
            output = parse_baseline_output(result.text)
            attempt = AttemptRecord(
                stage="baseline", raw_output=result.text, usage=result.usage, schema_valid=True
            )
            return output.conclusion, legacy_claims(output), [attempt], True
        messages = [
            ChatMessage(role="system", content=LEGACY_SYSTEM),
            ChatMessage(
                role="user",
                content=f"Question:\n{scenario.question}\n\nObserved evidence:\n{evidence}\n\nReturn the complete JSON investigation.",
            ),
        ]
        generation = self.structured.generate(
            self._request(
                messages,
                schema=LegacyOutput.model_json_schema(),
                max_tokens=self.max_tokens_legacy,
                seed=seed,
            ),
            LegacyOutput,
        )
        attempts = [self._attempt("structured", generation)]
        output = (
            to_legacy_output(generation.value)
            if generation.value is not None
            else InvestigationOutput(
                conclusion="No valid structured response was produced.", claims=[]
            )
        )
        if arm == "coverage":
            accounted = {item for claim in output.claims for item in claim.evidence_ids} | {
                item.evidence_id for item in output.dismissals
            }
            missing = [
                record.evidence_id for record in records if record.evidence_id not in accounted
            ]
            if missing and generation.schema_valid:
                feedback = (
                    "The response did not account for these observed evidence IDs: "
                    + ", ".join(missing)
                    + ". Cite each in a factual claim or dismiss it with a specific evidence-based reason. Correct any factual relationships at the same time."
                )
                messages = [
                    *messages,
                    ChatMessage(role="assistant", content=generation.raw_output),
                    ChatMessage(role="user", content=feedback),
                ]
                generation = self.structured.generate(
                    self._request(
                        messages,
                        schema=LegacyOutput.model_json_schema(),
                        max_tokens=self.max_tokens_legacy,
                        seed=seed,
                    ),
                    LegacyOutput,
                )
                attempts.append(self._attempt("coverage_repair", generation))
                if generation.value is not None:
                    output = to_legacy_output(generation.value)
        return output.conclusion, legacy_claims(output), attempts, attempts[-1].schema_valid

    def _typed(
        self, scenario, records: list[EvidenceRecord], arm: str, seed: int
    ) -> tuple[str, list[dict[str, Any]], list[AttemptRecord], TypedFactStore, Any, bool]:
        messages = [
            ChatMessage(role="system", content=EXTRACTION_SYSTEM),
            ChatMessage(
                role="user",
                content=f"Question:\n{scenario.question}\n\nObserved evidence:\n{visible_records(records)}\n\n{extraction_requirements(records)}\n\nExtract the relevant atomic facts.",
            ),
        ]
        generation = self.structured.generate(
            self._request(
                messages,
                schema=extraction_schema(records),
                max_tokens=self.max_tokens_extraction,
                seed=seed,
            ),
            TypedExtraction,
        )
        attempts = [self._attempt("typed_extraction", generation)]
        facts = generation.value.facts if generation.value is not None else []
        store = TypedFactStore(extracted=facts)
        if arm != "typed_extraction":
            store = build_fact_store(
                facts, records, scenario.scenario_id, scenario.question, self.confidence_threshold
            )
        conclusion_facts = facts if arm == "typed_extraction" else store.accepted
        support = None
        schema_valid = generation.schema_valid
        if not conclusion_facts:
            return (
                "Insufficient evidence: no usable atomic facts were produced.",
                [],
                attempts,
                store,
                support,
                schema_valid,
            )
        constrained = arm == "typed_constrained"
        system = (
            CONCLUSION_SYSTEM
            if constrained
            else "Answer the question using only the supplied atomic facts. Do not add outside facts. If they are insufficient, say so. Return a concise plain-text answer."
        )
        instruction = (
            "Return JSON with conclusion, used_fact_ids, and mode."
            if constrained
            else "Return a concise answer based only on these facts."
        )
        conclusion_messages = [
            ChatMessage(role="system", content=system),
            ChatMessage(
                role="user",
                content=f"Question:\n{scenario.question}\n\nAvailable facts:\n{visible_facts(conclusion_facts)}\n\n{instruction}",
            ),
        ]
        if constrained:
            result = self.structured.generate(
                self._request(
                    conclusion_messages,
                    schema=ConstrainedConclusion.model_json_schema(),
                    max_tokens=self.max_tokens_conclusion,
                    seed=seed + 1,
                ),
                ConstrainedConclusion,
            )
            attempts.append(self._attempt("constrained_conclusion", result))
            schema_valid = schema_valid and result.schema_valid
            if result.value is None:
                return (
                    "Insufficient evidence: no valid supported conclusion was produced.",
                    [],
                    attempts,
                    store,
                    support,
                    schema_valid,
                )
            support = verify_conclusion_support(result.value, store)
            if support.supported:
                return result.value.conclusion, [], attempts, store, support, schema_valid
            return (
                "Insufficient evidence: the proposed conclusion was not fully supported by accepted facts.",
                [],
                attempts,
                store,
                support,
                schema_valid,
            )
        result = self.backend.generate(
            self._request(
                conclusion_messages,
                schema=None,
                max_tokens=self.max_tokens_conclusion,
                seed=seed + 1,
            )
        )
        attempts.append(
            AttemptRecord(
                stage="fact_conclusion",
                raw_output=result.text,
                usage=result.usage,
                schema_valid=True,
            )
        )
        return (
            result.text.strip() or "No conclusion was generated.",
            [],
            attempts,
            store,
            support,
            schema_valid,
        )

    def run(
        self,
        scenario,
        records: list[EvidenceRecord],
        arm: str,
        *,
        seed: int,
        retrieval_step: ToolStep | None = None,
    ) -> Phase12Trace:
        if arm not in ARMS:
            raise ValueError(f"unknown arm: {arm}")
        self._active_scenario = scenario
        self._active_records = records
        if arm in TYPED_ARMS:
            conclusion, claims, attempts, store, support, schema_valid = self._typed(
                scenario, records, arm, seed
            )
        else:
            conclusion, claims, attempts, schema_valid = self._legacy(scenario, records, arm, seed)
            store = TypedFactStore()
            support = None
        return Phase12Trace(
            scenario_id=scenario.scenario_id,
            arm=arm,
            conclusion=conclusion,
            claims=claims,
            observed_evidence_ids=[record.evidence_id for record in records],
            steps=[retrieval_step] if retrieval_step is not None else [],
            attempts=attempts,
            fact_store=store,
            support=support,
            schema_valid=schema_valid,
        )
