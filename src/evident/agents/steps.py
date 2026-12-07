from __future__ import annotations

import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, ClassVar

from evident.agents.parser import parse_baseline_output
from evident.agents.prompts import build_messages
from evident.domain import (
    CoverageReport,
    EvidenceRecord,
    GenerationUsage,
    InvestigationOutput,
    InvestigationTrace,
    Scenario,
    ToolStep,
    VerificationReport,
)
from evident.evidence.coverage import compute_coverage
from evident.exceptions import ExecutionCancelled
from evident.inference.base import ChatMessage, GenerationRequest
from evident.inference.structured import StructuredGenerator
from evident.reliability.repair import append_repair_messages, build_repair_feedback
from evident.storage.repository import EvidenceRepository
from evident.utils import utc_now
from evident.verification.verifier import verify_output


class StepOutcome(str, Enum):  # noqa: UP042
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    TIMED_OUT = "TIMED_OUT"


@dataclass(frozen=True)
class StepResult:
    """Redacted, per-step execution metadata suitable for future observability."""

    execution_id: str
    step_id: str
    name: str
    started_at: str
    finished_at: str
    duration_ms: float
    outcome: StepOutcome
    error: str | None = None


@dataclass
class RunContext:
    """Mutable state for exactly one investigation execution.

    The context is the only shared mutable object passed between steps. It is not
    shared across executions; callers must create one context per run.
    """

    execution_id: str
    request_id: str
    scenario: Scenario
    arm: str
    seed: int
    tool_runner: Callable[..., Any]
    repository: EvidenceRepository
    structured_generator: StructuredGenerator
    max_tokens: int
    max_repairs: int
    cancel_event: threading.Event | None = None
    deadline_mono: float | None = None
    records: list[EvidenceRecord] = field(default_factory=list)
    observed_evidence_ids: list[str] = field(default_factory=list)
    messages: list[ChatMessage] = field(default_factory=list)
    generations: list[GenerationUsage] = field(default_factory=list)
    raw_outputs: list[str] = field(default_factory=list)
    schema_errors: list[str] = field(default_factory=list)
    output: InvestigationOutput | None = None
    result_text: str = ""
    schema_valid: bool = True
    coverage: CoverageReport | None = None
    verification: VerificationReport | None = None
    repair_attempts: int = 0
    steps: list[ToolStep] = field(default_factory=list)
    step_results: list[StepResult] = field(default_factory=list)
    trace: InvestigationTrace | None = None

    def check_cancelled(self) -> None:
        if self.cancel_event is not None and self.cancel_event.is_set():
            raise ExecutionCancelled("cancelled")

    def check_deadline(self) -> None:
        if self.deadline_mono is not None and time.monotonic() >= self.deadline_mono:
            raise TimeoutError("deadline_exceeded")

    def remaining_seconds(self) -> float | None:
        if self.deadline_mono is None:
            return None
        return max(0.0, self.deadline_mono - time.monotonic())


class Step(ABC):
    """Small, explicit unit of investigation work.

    ``run`` owns metadata collection and error classification; subclasses only
    implement ``execute``. Failures are recorded and re-raised so the existing
    runtime lifecycle remains authoritative.
    """

    step_id: ClassVar[str]
    name: ClassVar[str]

    def run(self, context: RunContext) -> StepResult:
        context.check_cancelled()
        context.check_deadline()
        started_mono = time.monotonic()
        started_at = utc_now()
        outcome = StepOutcome.SUCCESS
        error: str | None = None
        result: StepResult
        try:
            self.execute(context)
        except ExecutionCancelled:
            outcome = StepOutcome.CANCELLED
            error = "cancelled"
            raise
        except TimeoutError as exc:
            outcome = StepOutcome.TIMED_OUT
            error = str(exc) or "timeout"
            raise
        except Exception as exc:
            outcome = StepOutcome.FAILED
            error = type(exc).__name__
            raise
        finally:
            finished_at = utc_now()
            result = StepResult(
                execution_id=context.execution_id,
                step_id=self.step_id,
                name=self.name,
                started_at=started_at.isoformat(),
                finished_at=finished_at.isoformat(),
                duration_ms=(time.monotonic() - started_mono) * 1000,
                outcome=outcome,
                error=error,
            )
            context.step_results.append(result)
        return result

    @abstractmethod
    def execute(self, context: RunContext) -> None:
        raise NotImplementedError


class StepOrchestrator:
    """Deterministic sequence runner with cancellation and deadline checks."""

    def __init__(self, steps: Sequence[Step]) -> None:
        self.steps = tuple(steps)

    def run(self, context: RunContext) -> list[StepResult]:
        for step in self.steps:
            context.check_cancelled()
            context.check_deadline()
            step.run(context)
            context.check_cancelled()
            context.check_deadline()
        return list(context.step_results)


def _structured_request(context: RunContext, messages: list[ChatMessage]) -> GenerationRequest:
    return GenerationRequest(
        messages=messages,
        json_schema=InvestigationOutput.model_json_schema(),
        max_tokens=context.max_tokens,
        temperature=0.0,
        seed=context.seed,
    )


class RetrieveStep(Step):
    step_id = "retrieve"
    name = "Retrieve evidence"

    def execute(self, context: RunContext) -> None:
        result = context.tool_runner(
            context.scenario.retrieval_sql, scenario_id=context.scenario.scenario_id
        )
        records: list[EvidenceRecord] = []
        for evidence_id in result.evidence_ids:
            record = context.repository.get(evidence_id)
            if record is not None and record.scenario_id == context.scenario.scenario_id:
                records.append(record)
        context.records = records
        context.observed_evidence_ids = [record.evidence_id for record in records]
        context.steps.append(
            ToolStep(
                tool="scenario_sql",
                input=context.scenario.retrieval_sql,
                row_count=result.row_count,
                evidence_ids=result.evidence_ids,
                latency_ms=result.latency_ms,
            )
        )


class GenerateStep(Step):
    step_id = "generate"
    name = "Generate investigation"

    def execute(self, context: RunContext) -> None:
        context.messages = [
            ChatMessage(**message)
            for message in build_messages(
                context.scenario.question,
                context.records,
                structured=context.arm != "baseline",
            )
        ]
        if context.arm == "baseline":
            request = GenerationRequest(
                messages=context.messages,
                json_schema=None,
                max_tokens=context.max_tokens,
                temperature=0.0,
                seed=context.seed,
            )
            result = context.structured_generator.backend.generate(request)
            context.output = parse_baseline_output(result.text)
            context.result_text = result.text
            context.raw_outputs.append(result.text)
            context.generations.append(result.usage)
            context.schema_valid = True
            return
        generation = context.structured_generator.generate(
            _structured_request(context, context.messages), InvestigationOutput
        )
        context.output = generation.value or InvestigationOutput(
            conclusion="No valid structured response was produced.",
            confidence=0.0,
        )
        context.result_text = generation.result.text
        context.raw_outputs.append(generation.result.text)
        context.generations.append(generation.result.usage)
        context.schema_errors = generation.errors
        context.schema_valid = generation.schema_valid


class VerifyStep(Step):
    step_id = "verify"
    name = "Verify coverage and evidence"

    def execute(self, context: RunContext) -> None:
        assert context.output is not None
        context.coverage = compute_coverage(
            context.scenario, context.output, context.observed_evidence_ids
        )
        context.verification = verify_output(
            context.scenario, context.output, context.observed_evidence_ids
        )


class RepairStep(Step):
    step_id = "repair"
    name = "Repair coverage or verification"

    def execute(self, context: RunContext) -> None:
        while (
            context.arm in {"coverage", "coverage_verification"}
            and context.repair_attempts < context.max_repairs
        ):
            context.check_cancelled()
            context.check_deadline()
            assert context.coverage is not None
            ready = context.coverage.passed and context.schema_valid
            if context.arm == "coverage_verification":
                assert context.verification is not None
                ready = ready and context.verification.passed
            if ready:
                break
            feedback = build_repair_feedback(
                context.coverage,
                context.verification if context.arm == "coverage_verification" else None,
                context.schema_errors,
            )
            context.messages = append_repair_messages(
                context.messages, context.result_text, feedback
            )
            generation = context.structured_generator.generate(
                _structured_request(context, context.messages), InvestigationOutput
            )
            context.output = generation.value or InvestigationOutput(
                conclusion="No valid structured response was produced.",
                confidence=0.0,
            )
            context.result_text = generation.result.text
            context.raw_outputs.append(generation.result.text)
            context.generations.append(generation.result.usage)
            context.schema_errors = generation.errors
            context.schema_valid = generation.schema_valid
            context.repair_attempts += 1
            context.coverage = compute_coverage(
                context.scenario, context.output, context.observed_evidence_ids
            )
            context.verification = verify_output(
                context.scenario, context.output, context.observed_evidence_ids
            )


class FinalizeStep(Step):
    step_id = "finalize"
    name = "Finalize investigation trace"

    def execute(self, context: RunContext) -> None:
        assert context.output is not None
        context.trace = InvestigationTrace(
            scenario_id=context.scenario.scenario_id,
            arm=context.arm,
            output=context.output,
            raw_output=context.result_text,
            raw_outputs=context.raw_outputs,
            observed_evidence_ids=context.observed_evidence_ids,
            steps=context.steps,
            generations=context.generations,
            coverage=context.coverage,
            verification=context.verification,
            repair_attempts=context.repair_attempts,
            schema_valid=context.schema_valid,
        )


def default_steps() -> list[Step]:
    return [RetrieveStep(), GenerateStep(), VerifyStep(), RepairStep(), FinalizeStep()]


__all__ = [
    "FinalizeStep",
    "GenerateStep",
    "RepairStep",
    "RetrieveStep",
    "RunContext",
    "Step",
    "StepOrchestrator",
    "StepOutcome",
    "StepResult",
    "VerifyStep",
    "default_steps",
]
