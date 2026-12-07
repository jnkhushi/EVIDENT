from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from evident.domain import (
    CoverageReport,
    EvidenceClaim,
    EvidenceDismissal,
    GenerationUsage,
    InvestigationOutput,
    ToolStep,
    VerificationReport,
)


class MinimalClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1, max_length=64)
    statement: str = Field(min_length=1, max_length=1200)
    evidence_ids: list[str] = Field(min_length=1)


class MinimalDismissal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=5, max_length=800)


class MinimalOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conclusion: str = Field(min_length=1, max_length=2000)
    claims: list[MinimalClaim] = Field(min_length=1)
    dismissals: list[MinimalDismissal] = Field(default_factory=list)


def to_investigation_output(output: MinimalOutput) -> InvestigationOutput:
    return InvestigationOutput(
        conclusion=output.conclusion,
        claims=[
            EvidenceClaim(
                claim_id=claim.claim_id,
                statement=claim.statement,
                evidence_ids=claim.evidence_ids,
            )
            for claim in output.claims
        ],
        dismissals=[
            EvidenceDismissal(evidence_id=item.evidence_id, reason=item.reason)
            for item in output.dismissals
        ],
        timeline=[],
        confidence=0.5,
    )


class AttemptRecord(BaseModel):
    raw_output: str
    usage: GenerationUsage
    schema_valid: bool
    errors: list[str] = Field(default_factory=list)
    repair_feedback: str | None = None


class Phase11Trace(BaseModel):
    scenario_id: str
    arm: str
    output: InvestigationOutput
    attempts: list[AttemptRecord]
    observed_evidence_ids: list[str]
    steps: list[ToolStep]
    coverage: CoverageReport
    verification: VerificationReport
    repair_attempts: int = 0
    schema_valid: bool = True

    @property
    def raw_outputs(self) -> list[str]:
        return [attempt.raw_output for attempt in self.attempts]


class AnswerEvaluation(BaseModel):
    mode: str
    correct: bool
    refused: bool
    required_facts_present: bool
    forbidden_facts_absent: bool
    order_correct: bool
    missing_fact_indexes: list[int] = Field(default_factory=list)
    matched_forbidden_indexes: list[int] = Field(default_factory=list)


class Phase11Metrics(BaseModel):
    retrieval_precision: float | None = None
    retrieval_recall: float | None = None
    coverage_rate: float | None = None
    claim_accounting_rate: float | None = None
    citation_precision: float | None = None
    citation_recall: float | None = None
    attribution_precision: float | None = None
    attribution_recall: float | None = None
    unsupported_claim_rate: float | None = None
    incorrect_citation_rate: float | None = None
    unknown_citation_rate: float | None = None
    claim_fact_mismatch_rate: float | None = None
    predicted_claim_count: int = 0
    matched_claim_count: int = 0
    citation_count: int = 0
    valid_citation_count: int = 0
    dismissal_count: int = 0
    schema_valid: bool = False
    verification_passed: bool = False
    task_completed: bool = False
    answer_correct: bool = False
    answer_mode: str = "answerable"
    refused: bool = False
    false_refusal: bool = False
    missed_refusal: bool = False
    repair_no_change: bool = False
    repair_token_amplification: bool = False
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    estimated_tokens: bool | None = None
    generation_count: int = 0
    repair_attempts: int = 0
    generation_latency_seconds: float | None = None
    retrieval_latency_ms: float | None = None
    end_to_end_latency_seconds: float | None = None
    output_tokens_per_second: float | None = None
    failure_codes: list[str] = Field(default_factory=list)
