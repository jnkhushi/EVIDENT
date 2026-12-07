from __future__ import annotations

import json

from evident.agents.parser import parse_baseline_output
from evident.domain import EvidenceRecord, InvestigationOutput, ToolStep
from evident.inference.base import ChatMessage, GenerationRequest
from evident.inference.structured import StructuredGenerator
from evident.storage.sql_tool import ScenarioSQLTool
from harness.contracts import (
    AttemptRecord,
    MinimalOutput,
    Phase11Trace,
    to_investigation_output,
)

ARMS = ("baseline", "structured", "coverage", "coverage_verification")

BASELINE_SYSTEM = """You are an evidence analyst.
Use only the observed evidence. Answer the question directly.
If the evidence is insufficient, say so. Do not invent facts or evidence IDs."""

STRUCTURED_SYSTEM = """You are an evidence analyst.
Use only the observed evidence. Return only JSON matching the supplied schema.
Include at least one factual claim. Every claim must cite one or more observed evidence IDs.
You may dismiss irrelevant evidence with a specific reason. Do not invent facts or evidence IDs."""


def visible_records(records: list[EvidenceRecord]) -> str:
    visible = [
        {
            "evidence_id": record.evidence_id,
            "timestamp": record.timestamp.isoformat(),
            "source": record.source,
            "entity": record.entity,
            "content": record.content,
        }
        for record in records
    ]
    return json.dumps(visible, ensure_ascii=False, separators=(",", ":"))


def build_messages(
    question: str,
    records: list[EvidenceRecord],
    *,
    structured: bool,
) -> list[ChatMessage]:
    instruction = (
        "Return the complete JSON investigation with at least one cited claim."
        if structured
        else (
            "Return a concise plain-text answer. Put [evidence_id] immediately after "
            "each factual claim."
        )
    )
    evidence = visible_records(records)
    return [
        ChatMessage(role="system", content=STRUCTURED_SYSTEM if structured else BASELINE_SYSTEM),
        ChatMessage(
            role="user",
            content=(f"Question:\n{question}\n\nObserved evidence:\n{evidence}\n\n{instruction}"),
        ),
    ]


class Phase11Agent:
    def __init__(
        self,
        backend,
        sql_tool: ScenarioSQLTool,
        *,
        max_tokens: int = 384,
        max_repairs: int = 1,
        temperature: float = 0.2,
    ) -> None:
        self.backend = backend
        self.sql_tool = sql_tool
        self.max_tokens = max_tokens
        self.max_repairs = max_repairs
        self.temperature = temperature
        self.structured_generator = StructuredGenerator(backend)

    def _retrieve(self, scenario):
        result = self.sql_tool.run(scenario.retrieval_sql, scenario_id=scenario.scenario_id)
        records = []
        for evidence_id in result.evidence_ids:
            record = self.sql_tool.repository.get(evidence_id)
            if record is not None and record.scenario_id == scenario.scenario_id:
                records.append(record)
        return (
            records,
            result,
            ToolStep(
                tool="scenario_sql",
                input=scenario.retrieval_sql,
                row_count=result.row_count,
                evidence_ids=result.evidence_ids,
                latency_ms=result.latency_ms,
            ),
        )

    def _request(
        self, messages: list[ChatMessage], *, structured: bool, seed: int
    ) -> GenerationRequest:
        return GenerationRequest(
            messages=messages,
            json_schema=MinimalOutput.model_json_schema() if structured else None,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            seed=seed,
        )

    def _structured_attempt(self, messages: list[ChatMessage], *, seed: int, feedback: str | None):
        generation = self.structured_generator.generate(
            self._request(messages, structured=True, seed=seed),
            MinimalOutput,
        )
        if generation.value is None:
            output = InvestigationOutput(
                conclusion="No valid structured response was produced.",
                claims=[],
                confidence=0.0,
            )
        else:
            output = to_investigation_output(generation.value)
        attempt = AttemptRecord(
            raw_output=generation.raw_output,
            usage=generation.usage,
            schema_valid=generation.schema_valid,
            errors=generation.errors,
            repair_feedback=feedback,
        )
        return output, attempt

    def run(self, scenario, arm: str, *, seed: int) -> Phase11Trace:
        if arm not in ARMS:
            raise ValueError(f"unknown arm: {arm}")
        records, _retrieval, retrieval_step = self._retrieve(scenario)
        observed_ids = [record.evidence_id for record in records]
        messages = build_messages(scenario.question, records, structured=arm != "baseline")
        attempts: list[AttemptRecord] = []
        if arm == "baseline":
            result = self.backend.generate(self._request(messages, structured=False, seed=seed))
            output = parse_baseline_output(result.text)
            attempts.append(
                AttemptRecord(
                    raw_output=result.text,
                    usage=result.usage,
                    schema_valid=True,
                )
            )
            schema_valid = True
        else:
            output, attempt = self._structured_attempt(messages, seed=seed, feedback=None)
            attempts.append(attempt)
            schema_valid = attempt.schema_valid

        from evident.evidence.coverage import compute_coverage
        from harness.evaluator import evaluate_answer, verify_phase11

        coverage = compute_coverage(scenario, output, observed_ids)
        answer = evaluate_answer(scenario, output.conclusion)
        verification = verify_phase11(scenario, output, observed_ids, coverage, answer)
        repair_attempts = 0
        while arm in {"coverage", "coverage_verification"} and repair_attempts < self.max_repairs:
            ready = coverage.passed and schema_valid
            if arm == "coverage_verification":
                ready = ready and verification.passed
            if ready:
                break
            from harness.repair import build_repair_feedback

            feedback = build_repair_feedback(
                coverage,
                verification if arm == "coverage_verification" else None,
                attempts[-1].errors,
            )
            messages = [
                *messages,
                ChatMessage(role="assistant", content=attempts[-1].raw_output),
                ChatMessage(role="user", content=feedback),
            ]
            output, attempt = self._structured_attempt(messages, seed=seed, feedback=feedback)
            attempts.append(attempt)
            repair_attempts += 1
            schema_valid = attempt.schema_valid
            coverage = compute_coverage(scenario, output, observed_ids)
            answer = evaluate_answer(scenario, output.conclusion)
            verification = verify_phase11(scenario, output, observed_ids, coverage, answer)

        return Phase11Trace(
            scenario_id=scenario.scenario_id,
            arm=arm,
            output=output,
            attempts=attempts,
            observed_evidence_ids=observed_ids,
            steps=[retrieval_step],
            coverage=coverage,
            verification=verification,
            repair_attempts=repair_attempts,
            schema_valid=schema_valid,
        )
