from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EvidenceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
    scenario_id: str = Field(min_length=1, max_length=128)
    dataset_id: str = Field(min_length=1, max_length=128)
    source: str = Field(min_length=1, max_length=256)
    timestamp: datetime
    entity: str | None = Field(default=None, max_length=256)
    content: dict[str, Any]
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("timestamp", mode="before")
    @classmethod
    def normalize_timestamp(cls, value: Any) -> datetime:
        parsed = (
            value
            if isinstance(value, datetime)
            else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        )
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)


class ClaimDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(pattern=r"^C[0-9]+$")
    text: str = Field(min_length=3, max_length=1000)
    supporting_evidence_ids: list[str] = Field(min_length=1)
    required: bool = True


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
    domain: Literal["security", "sql"]
    question: str = Field(min_length=5, max_length=4000)
    expected_answer: str = Field(min_length=1, max_length=1000)
    claims: list[ClaimDefinition] = Field(min_length=1)
    required_claim_ids: list[str] = Field(min_length=1)
    retrieval_sql: str = Field(min_length=10, max_length=4000)
    temporal_order: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("required_claim_ids")
    @classmethod
    def unique_required_claims(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("required_claim_ids must be unique")
        return value

    def model_post_init(self, __context: Any) -> None:
        claim_ids = [claim.claim_id for claim in self.claims]
        if len(claim_ids) != len(set(claim_ids)):
            raise ValueError("claim IDs must be unique")
        unknown = set(self.required_claim_ids) - set(claim_ids)
        if unknown:
            raise ValueError(f"unknown required claim IDs: {sorted(unknown)}")
        if any(
            claim.claim_id in self.required_claim_ids and not claim.required
            for claim in self.claims
        ):
            raise ValueError("a required claim cannot be marked optional")

    @property
    def required_evidence_ids(self) -> list[str]:
        required = set(self.required_claim_ids)
        evidence: list[str] = []
        for claim in self.claims:
            if claim.claim_id in required:
                for evidence_id in claim.supporting_evidence_ids:
                    if evidence_id not in evidence:
                        evidence.append(evidence_id)
        return evidence


class EvidenceClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: str = Field(min_length=1, max_length=128)
    statement: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list)


class EvidenceDismissal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=5, max_length=1000)


class InvestigationOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conclusion: str = Field(min_length=1, max_length=4000)
    claims: list[EvidenceClaim] = Field(default_factory=list)
    dismissals: list[EvidenceDismissal] = Field(default_factory=list)
    timeline: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.5, ge=0.0, le=1.0)


class CoverageReport(BaseModel):
    required_evidence_ids: list[str] = Field(default_factory=list)
    covered_evidence_ids: list[str] = Field(default_factory=list)
    missing_evidence_ids: list[str] = Field(default_factory=list)
    accounted_claim_ids: list[str] = Field(default_factory=list)
    missing_claim_ids: list[str] = Field(default_factory=list)
    passed: bool = False


class VerificationIssue(BaseModel):
    code: str
    severity: Literal["error", "warning"]
    message: str
    claim_id: str | None = None
    evidence_id: str | None = None


class VerificationReport(BaseModel):
    passed: bool
    issues: list[VerificationIssue] = Field(default_factory=list)


class ToolStep(BaseModel):
    tool: str
    input: str
    row_count: int = 0
    evidence_ids: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0
    error: str | None = None


class GenerationUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_seconds: float = 0.0
    model: str = ""
    backend: str = ""
    estimated_tokens: bool = False


class InvestigationTrace(BaseModel):
    scenario_id: str
    arm: str
    output: InvestigationOutput
    raw_output: str
    raw_outputs: list[str] = Field(default_factory=list)
    observed_evidence_ids: list[str] = Field(default_factory=list)
    steps: list[ToolStep] = Field(default_factory=list)
    generations: list[GenerationUsage] = Field(default_factory=list)
    coverage: CoverageReport | None = None
    verification: VerificationReport | None = None
    repair_attempts: int = 0
    schema_valid: bool = True
