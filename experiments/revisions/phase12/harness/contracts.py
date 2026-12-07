from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from evident.domain import GenerationUsage, ToolStep

FactStatus = Literal["accepted", "rejected", "uncertain"]
AnswerMode = Literal["answerable", "insufficient"]
FACT_TYPES = (
    "security_event",
    "process_event",
    "task_event",
    "service_event",
    "membership_event",
    "data_transfer",
    "query_event",
    "query_plan",
    "table_metadata",
    "row_relation",
    "aggregate_relation",
    "schema_metadata",
    "evidence_gap",
    "revision_event",
)
PREDICATES = (
    "authenticated",
    "authentication_failed",
    "created",
    "started",
    "added_to_group",
    "transferred_to",
    "has_size",
    "executed",
    "completed",
    "denied",
    "used_plan",
    "lacked_index",
    "reported_rows",
    "reported_duration",
    "contains_value",
    "excluded",
    "returned",
    "caused_by",
    "has_duplicate",
    "inflated_by_join",
    "revised",
    "superseded",
    "reports_missing",
    "belongs_to",
)


class Provenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
    quote: str = Field(min_length=1, max_length=500)


class AtomicFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact_id: str = Field(pattern=r"^F[0-9]{1,4}$")
    subject: str = Field(min_length=1, max_length=256)
    predicate: Literal[*PREDICATES]
    object: str = Field(min_length=1, max_length=256)
    timestamp: str | None = Field(max_length=64)
    evidence_ids: list[str] = Field(min_length=1, max_length=5)
    confidence: float = Field(ge=0.0, le=1.0)
    fact_type: Literal[*FACT_TYPES]
    provenance: list[Provenance] = Field(min_length=1, max_length=5)
    uncertainty: str | None = Field(default=None, max_length=500)


class TypedExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    facts: list[AtomicFact] = Field(min_length=1, max_length=3)


class ConstrainedConclusion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conclusion: str = Field(min_length=1, max_length=2000)
    used_fact_ids: list[str] = Field(min_length=1, max_length=8)
    mode: AnswerMode


class ValidationIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    fact_id: str
    evidence_id: str | None = None


class FactDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: FactStatus
    issues: list[ValidationIssue] = Field(default_factory=list)
    reason: str


class TypedFactStore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extracted: list[AtomicFact] = Field(default_factory=list)
    accepted: list[AtomicFact] = Field(default_factory=list)
    rejected: list[AtomicFact] = Field(default_factory=list)
    uncertain: list[AtomicFact] = Field(default_factory=list)
    decisions: list[FactDecision] = Field(default_factory=list)


class SupportReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supported: bool
    used_fact_ids: list[str] = Field(default_factory=list)
    unknown_fact_ids: list[str] = Field(default_factory=list)
    nonaccepted_fact_ids: list[str] = Field(default_factory=list)
    ungrounded_value_issues: list[str] = Field(default_factory=list)


class AttemptRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    stage: str
    raw_output: str
    usage: GenerationUsage
    schema_valid: bool
    errors: list[str] = Field(default_factory=list)


class Phase12Trace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    arm: str
    conclusion: str
    claims: list[dict[str, Any]] = Field(default_factory=list)
    observed_evidence_ids: list[str]
    steps: list[ToolStep] = Field(default_factory=list)
    attempts: list[AttemptRecord] = Field(default_factory=list)
    fact_store: TypedFactStore = Field(default_factory=TypedFactStore)
    support: SupportReport | None = None
    answer_mode: AnswerMode = "answerable"
    schema_valid: bool = True

    @property
    def raw_outputs(self) -> list[str]:
        return [attempt.raw_output for attempt in self.attempts]


class Phase12Metrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    atomic_fact_precision: float | None = None
    atomic_fact_recall: float | None = None
    subject_precision: float | None = None
    subject_recall: float | None = None
    predicate_accuracy: float | None = None
    object_precision: float | None = None
    object_recall: float | None = None
    evidence_precision: float | None = None
    evidence_recall: float | None = None
    accepted_fact_precision: float | None = None
    rejected_fact_count: int = 0
    uncertain_fact_count: int = 0
    validation_precision: float | None = None
    conclusion_correct: bool = False
    unsupported_conclusion_rate: float | None = None
    support_violation_rate: float | None = None
    task_completed: bool = False
    refused: bool = False
    false_refusal: bool = False
    missed_refusal: bool = False
    refusal_accuracy: float | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    generation_count: int = 0
    generation_latency_seconds: float = 0.0
    retrieval_latency_ms: float = 0.0
    end_to_end_latency_seconds: float = 0.0
    peak_rss_bytes: int = 0
    schema_valid: bool = False
    failure_codes: list[str] = Field(default_factory=list)


class Phase12RunResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    arm: str
    repeat: int
    seed: int
    trace: Phase12Trace | None = None
    metrics: Phase12Metrics | None = None
    end_to_end_latency_seconds: float = 0.0
    peak_rss_bytes: int = 0
    error: str | None = None


class Phase12ExperimentResults(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    dataset_id: str
    synthetic: bool
    started_at: str
    completed_at: str
    backend: dict[str, Any]
    config: dict[str, Any]
    run_order: list[dict[str, Any]]
    results: list[Phase12RunResult]
    aggregates: list[dict[str, Any]] = Field(default_factory=list)
    paired_differences: list[dict[str, Any]] = Field(default_factory=list)


class GoldFact(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fact_id: str
    subject: str
    subject_aliases: list[str] = Field(default_factory=list)
    predicate: Literal[*PREDICATES]
    object: str
    object_aliases: list[str] = Field(default_factory=list)
    timestamp: str | None = None
    evidence_ids: list[str] = Field(min_length=1)
    fact_type: Literal[*FACT_TYPES]


def utc_timestamp(value: datetime | None) -> str | None:
    return value.isoformat().replace("+00:00", "Z") if value is not None else None
