from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from evident.domain import InvestigationTrace, Scenario


class MetricSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    required_evidence_total: int = 0
    covered_evidence_total: int = 0
    retrieved_evidence_count: int = 0
    retrieval_precision: float | None = None
    retrieval_recall: float | None = None
    coverage_rate: float | None = None
    required_claim_total: int = 0
    accounted_claim_total: int = 0
    claim_accounting_rate: float | None = None
    predicted_claim_count: int = 0
    cited_claim_count: int = 0
    supported_claim_count: int = 0
    citation_count: int = 0
    valid_citation_count: int = 0
    unknown_citation_count: int = 0
    citation_precision: float | None = None
    citation_recall: float | None = None
    attribution_accuracy: float | None = None
    unsupported_claim_rate: float | None = None
    incorrect_citation_rate: float | None = None
    unknown_citation_rate: float | None = None
    dismissal_count: int = 0
    dismissal_rate: float | None = None
    schema_valid: bool = False
    verification_passed: bool = False
    task_completed: bool = False
    answer_correct: bool | None = None
    temporal_order_accuracy: bool | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_tokens: bool = True
    generation_count: int = 0
    repair_attempts: int = 0
    generation_latency_seconds: float = 0.0
    retrieval_latency_ms: float = 0.0
    end_to_end_latency_seconds: float = 0.0
    output_tokens_per_second: float | None = None


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def compute_metrics(
    scenario: Scenario,
    trace: InvestigationTrace,
    *,
    end_to_end_latency_seconds: float,
) -> MetricSet:
    observed = set(trace.observed_evidence_ids)
    gold_support = {
        evidence_id for claim in scenario.claims for evidence_id in claim.supporting_evidence_ids
    }
    required = set(scenario.required_evidence_ids)
    citations = [evidence_id for claim in trace.output.claims for evidence_id in claim.evidence_ids]
    valid_citations = [evidence_id for evidence_id in citations if evidence_id in observed]
    unknown_citations = [evidence_id for evidence_id in citations if evidence_id not in observed]
    required_cited = {evidence_id for evidence_id in valid_citations if evidence_id in required}
    cited_claims = [claim for claim in trace.output.claims if claim.evidence_ids]
    supported_claims = [
        claim
        for claim in trace.output.claims
        if any(
            evidence_id in observed and evidence_id in gold_support
            for evidence_id in claim.evidence_ids
        )
    ]
    unsupported_claims = [
        claim
        for claim in trace.output.claims
        if not any(evidence_id in observed for evidence_id in claim.evidence_ids)
    ]
    incorrect_claims = [
        claim
        for claim in cited_claims
        if any(evidence_id in observed for evidence_id in claim.evidence_ids)
        and not any(
            evidence_id in observed and evidence_id in gold_support
            for evidence_id in claim.evidence_ids
        )
    ]
    prompt_tokens = sum(usage.prompt_tokens for usage in trace.generations)
    completion_tokens = sum(usage.completion_tokens for usage in trace.generations)
    generation_latency = sum(usage.latency_seconds for usage in trace.generations)
    estimated = all(usage.estimated_tokens for usage in trace.generations)
    required_terms = scenario.metadata.get("required_answer_terms")
    answer_correct = None
    if isinstance(required_terms, list):
        conclusion = trace.output.conclusion.casefold()
        answer_correct = all(
            isinstance(term, str) and term.casefold() in conclusion for term in required_terms
        )
    temporal_accuracy = None
    if scenario.temporal_order:
        temporal_accuracy = not any(
            issue.code == "timeline_order" and issue.severity == "error"
            for issue in (trace.verification.issues if trace.verification else [])
        )
    retrieval_latency = sum(step.latency_ms for step in trace.steps if step.tool == "scenario_sql")
    return MetricSet(
        required_evidence_total=len(required),
        covered_evidence_total=(
            len(trace.coverage.covered_evidence_ids) if trace.coverage is not None else 0
        ),
        retrieved_evidence_count=len(observed),
        retrieval_precision=_ratio(len(observed & gold_support), len(observed)),
        retrieval_recall=_ratio(len(observed & gold_support), len(gold_support)),
        coverage_rate=_ratio(
            len(trace.coverage.covered_evidence_ids) if trace.coverage is not None else 0,
            len(required),
        ),
        required_claim_total=len(scenario.required_claim_ids),
        accounted_claim_total=(
            len(trace.coverage.accounted_claim_ids) if trace.coverage is not None else 0
        ),
        claim_accounting_rate=_ratio(
            len(trace.coverage.accounted_claim_ids) if trace.coverage is not None else 0,
            len(scenario.required_claim_ids),
        ),
        predicted_claim_count=len(trace.output.claims),
        cited_claim_count=len(cited_claims),
        supported_claim_count=len(supported_claims),
        citation_count=len(citations),
        valid_citation_count=len(valid_citations),
        unknown_citation_count=len(unknown_citations),
        citation_precision=_ratio(len(valid_citations), len(citations)),
        citation_recall=_ratio(len(required_cited), len(required)),
        attribution_accuracy=_ratio(len(supported_claims), len(trace.output.claims)),
        unsupported_claim_rate=_ratio(len(unsupported_claims), len(trace.output.claims)),
        incorrect_citation_rate=_ratio(len(incorrect_claims), len(cited_claims)),
        unknown_citation_rate=_ratio(len(unknown_citations), len(citations)),
        dismissal_count=len(trace.output.dismissals),
        dismissal_rate=_ratio(len(trace.output.dismissals), len(observed)),
        schema_valid=trace.schema_valid,
        verification_passed=trace.verification.passed if trace.verification else False,
        task_completed=(
            trace.schema_valid
            and bool(trace.output.conclusion.strip())
            and bool(trace.output.claims)
        ),
        answer_correct=answer_correct,
        temporal_order_accuracy=temporal_accuracy,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
        estimated_tokens=estimated,
        generation_count=len(trace.generations),
        repair_attempts=trace.repair_attempts,
        generation_latency_seconds=generation_latency,
        retrieval_latency_ms=retrieval_latency,
        end_to_end_latency_seconds=end_to_end_latency_seconds,
        output_tokens_per_second=(
            completion_tokens / generation_latency
            if completion_tokens > 0 and generation_latency > 0 and not estimated
            else None
        ),
    )
