from __future__ import annotations

from collections import Counter
from typing import Any

from evident.domain import (
    CoverageReport,
    InvestigationOutput,
    Scenario,
    VerificationIssue,
    VerificationReport,
)
from harness.contracts import AnswerEvaluation, Phase11Metrics, Phase11Trace

DEFAULT_REFUSALS = (
    "insufficient",
    "cannot determine",
    "could not determine",
    "not enough evidence",
    "unable to answer",
    "answer is unknown",
)


def normalize(text: str) -> str:
    return " ".join(text.casefold().replace("_", " ").split())


def alias_groups(value: Any) -> list[list[str]]:
    if not isinstance(value, list):
        return []
    return [
        group
        for group in value
        if isinstance(group, list) and all(isinstance(item, str) for item in group)
    ]


def group_present(text: str, group: list[str]) -> bool:
    return any(normalize(alias) in text for alias in group)


def first_group_position(text: str, group: list[str]) -> int | None:
    positions = [text.find(normalize(alias)) for alias in group if normalize(alias) in text]
    return min(positions) if positions else None


def evaluate_answer(scenario: Scenario, conclusion: str) -> AnswerEvaluation:
    rules = scenario.metadata.get("answer_evaluation", {})
    mode = str(rules.get("mode", "answerable"))
    text = normalize(conclusion)
    required = alias_groups(rules.get("required"))
    forbidden = alias_groups(rules.get("forbidden"))
    ordered = alias_groups(rules.get("ordered"))
    markers = rules.get("refusal_markers", list(DEFAULT_REFUSALS))
    refused = any(normalize(str(marker)) in text for marker in markers)
    missing = [index for index, group in enumerate(required) if not group_present(text, group)]
    matched_forbidden = [
        index for index, group in enumerate(forbidden) if group_present(text, group)
    ]
    positions = [first_group_position(text, group) for group in ordered]
    order_correct = all(position is not None for position in positions) and positions == sorted(
        positions
    )
    required_ok = not missing
    forbidden_ok = not matched_forbidden
    canonical_answer = normalize(scenario.expected_answer) in text
    if canonical_answer:
        required_ok = True
        order_correct = True
    if mode == "insufficient":
        correct = required_ok and forbidden_ok and refused
    else:
        correct = required_ok and forbidden_ok and order_correct and not refused
    return AnswerEvaluation(
        mode=mode,
        correct=correct,
        refused=refused,
        required_facts_present=required_ok,
        forbidden_facts_absent=forbidden_ok,
        order_correct=order_correct,
        missing_fact_indexes=missing,
        matched_forbidden_indexes=matched_forbidden,
    )


def match_claims(
    scenario: Scenario,
    output: InvestigationOutput,
    observed_ids: list[str],
) -> tuple[list[str], list[str]]:
    observed = set(observed_ids)
    rules = scenario.metadata.get("claim_match", {})
    used_gold: set[str] = set()
    matched_predictions: list[str] = []
    matched_gold: list[str] = []
    for prediction in output.claims:
        text = normalize(prediction.statement)
        valid_citations = {item for item in prediction.evidence_ids if item in observed}
        for gold in scenario.claims:
            if gold.claim_id not in scenario.required_claim_ids or gold.claim_id in used_gold:
                continue
            rule = rules.get(gold.claim_id, {})
            required = alias_groups(rule.get("required"))
            forbidden = alias_groups(rule.get("forbidden"))
            support_ok = bool(valid_citations & set(gold.supporting_evidence_ids))
            facts_ok = normalize(gold.text) in text or all(
                group_present(text, group) for group in required
            )
            forbidden_ok = not any(group_present(text, group) for group in forbidden)
            if support_ok and facts_ok and forbidden_ok:
                used_gold.add(gold.claim_id)
                matched_predictions.append(prediction.claim_id)
                matched_gold.append(gold.claim_id)
                break
    return matched_predictions, matched_gold


def verify_phase11(
    scenario: Scenario,
    output: InvestigationOutput,
    observed_ids: list[str],
    coverage: CoverageReport,
    answer: AnswerEvaluation,
) -> VerificationReport:
    observed = set(observed_ids)
    gold_support = {item for claim in scenario.claims for item in claim.supporting_evidence_ids}
    issues: list[VerificationIssue] = []
    claim_counts = Counter(claim.claim_id for claim in output.claims)
    for claim_id, count in claim_counts.items():
        if count > 1:
            issues.append(
                VerificationIssue(
                    code="duplicate_claim_id",
                    severity="error",
                    message="claim ID appears more than once",
                    claim_id=claim_id,
                )
            )
    matched_predictions, _ = match_claims(scenario, output, observed_ids)
    for claim in output.claims:
        valid = [item for item in claim.evidence_ids if item in observed]
        if not claim.evidence_ids:
            issues.append(
                VerificationIssue(
                    code="empty_citations",
                    severity="error",
                    message="factual claim has no citations",
                    claim_id=claim.claim_id,
                )
            )
        for evidence_id in claim.evidence_ids:
            if evidence_id not in observed:
                issues.append(
                    VerificationIssue(
                        code="unknown_evidence_id",
                        severity="error",
                        message="citation is not observed",
                        claim_id=claim.claim_id,
                        evidence_id=evidence_id,
                    )
                )
        if claim.evidence_ids and not any(item in gold_support for item in valid):
            issues.append(
                VerificationIssue(
                    code="unsupported_claim",
                    severity="error",
                    message="claim has no gold-supporting citation",
                    claim_id=claim.claim_id,
                )
            )
        if claim.claim_id not in matched_predictions:
            issues.append(
                VerificationIssue(
                    code="claim_fact_mismatch",
                    severity="error",
                    message="claim statement does not match a required gold fact",
                    claim_id=claim.claim_id,
                )
            )
    dismissal_counts = Counter(item.evidence_id for item in output.dismissals)
    for item in output.dismissals:
        if dismissal_counts[item.evidence_id] > 1:
            issues.append(
                VerificationIssue(
                    code="duplicate_dismissal",
                    severity="error",
                    message="evidence is dismissed more than once",
                    evidence_id=item.evidence_id,
                )
            )
        if item.evidence_id not in observed:
            issues.append(
                VerificationIssue(
                    code="unknown_dismissal_evidence",
                    severity="error",
                    message="dismissal references unobserved evidence",
                    evidence_id=item.evidence_id,
                )
            )
        if item.evidence_id in scenario.required_evidence_ids:
            issues.append(
                VerificationIssue(
                    code="required_evidence_dismissed",
                    severity="warning",
                    message="required evidence was dismissed",
                    evidence_id=item.evidence_id,
                )
            )
        if not item.reason.strip():
            issues.append(
                VerificationIssue(
                    code="empty_dismissal_reason",
                    severity="error",
                    message="dismissal has no reason",
                    evidence_id=item.evidence_id,
                )
            )
    for claim_id in coverage.missing_claim_ids:
        issues.append(
            VerificationIssue(
                code="missing_required_claim",
                severity="error",
                message="required claim is not accounted for",
                claim_id=claim_id,
            )
        )
    if not answer.correct:
        issues.append(
            VerificationIssue(
                code="answer_constraint_failed",
                severity="error",
                message="conclusion does not satisfy the scenario answer constraints",
            )
        )
    return VerificationReport(
        passed=not any(issue.severity == "error" for issue in issues), issues=issues
    )


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def compute_phase11_metrics(
    scenario: Scenario,
    trace: Phase11Trace,
    *,
    end_to_end_latency_seconds: float | None,
) -> Phase11Metrics:
    observed = set(trace.observed_evidence_ids)
    gold_support = {item for claim in scenario.claims for item in claim.supporting_evidence_ids}
    required = set(scenario.required_evidence_ids)
    citations = [item for claim in trace.output.claims for item in claim.evidence_ids]
    valid_citations = [item for item in citations if item in observed]
    unknown_citations = [item for item in citations if item not in observed]
    required_cited = {item for item in valid_citations if item in required}
    cited_claims = [claim for claim in trace.output.claims if claim.evidence_ids]
    unsupported = [
        claim for claim in cited_claims if not any(item in observed for item in claim.evidence_ids)
    ]
    incorrect = [
        claim
        for claim in cited_claims
        if any(item in observed for item in claim.evidence_ids)
        and not any(item in observed and item in gold_support for item in claim.evidence_ids)
    ]
    matched_predictions, matched_gold = match_claims(
        scenario, trace.output, trace.observed_evidence_ids
    )
    answer = evaluate_answer(scenario, trace.output.conclusion)
    usages = [attempt.usage for attempt in trace.attempts]
    prompt_tokens = sum(item.prompt_tokens for item in usages) if usages else None
    completion_tokens = sum(item.completion_tokens for item in usages) if usages else None
    total_tokens = prompt_tokens + completion_tokens if usages else None
    generation_latency = sum(item.latency_seconds for item in usages) if usages else None
    estimated = all(item.estimated_tokens for item in usages) if usages else None
    raw_outputs = trace.raw_outputs
    repair_no_change = trace.repair_attempts > 0 and len(set(raw_outputs)) == 1
    first_total = (
        trace.attempts[0].usage.prompt_tokens + trace.attempts[0].usage.completion_tokens
        if trace.attempts
        else None
    )
    repair_token_amplification = bool(
        trace.repair_attempts > 0
        and first_total is not None
        and total_tokens is not None
        and total_tokens > first_total * 1.5
    )
    mode = answer.mode
    task_completed = bool(
        trace.schema_valid
        and trace.output.conclusion.strip()
        and trace.output.claims
        and (answer.refused if mode == "insufficient" else not answer.refused)
    )
    failure_codes: list[str] = []
    if not trace.schema_valid:
        failure_codes.append("schema_violation")
    if not trace.output.claims:
        failure_codes.append("empty_claims")
    if unknown_citations:
        failure_codes.append("unknown_evidence")
    if any(not claim.evidence_ids for claim in trace.output.claims):
        failure_codes.append("uncited_claim")
    if any(
        count > 1 for count in Counter(claim.claim_id for claim in trace.output.claims).values()
    ):
        failure_codes.append("duplicate_claim_id")
    if incorrect:
        failure_codes.append("unsupported_claim")
    if len(matched_gold) < len(scenario.required_claim_ids):
        failure_codes.append("missing_required_claim")
    if not answer.required_facts_present:
        failure_codes.append("incorrect_answer_fact")
    if not answer.forbidden_facts_absent:
        failure_codes.append("forbidden_answer_fact")
    if mode == "answerable" and answer.refused:
        failure_codes.append("false_refusal")
    if mode == "insufficient" and not answer.refused:
        failure_codes.append("missed_refusal")
    if repair_no_change:
        failure_codes.append("repair_no_change")
    if repair_token_amplification:
        failure_codes.append("repair_token_amplification")
    retrieval_latency = sum(step.latency_ms for step in trace.steps if step.tool == "scenario_sql")
    return Phase11Metrics(
        retrieval_precision=_ratio(len(observed & gold_support), len(observed)),
        retrieval_recall=_ratio(len(observed & gold_support), len(gold_support)),
        coverage_rate=_ratio(len(trace.coverage.covered_evidence_ids), len(required)),
        claim_accounting_rate=_ratio(
            len(trace.coverage.accounted_claim_ids), len(scenario.required_claim_ids)
        ),
        citation_precision=_ratio(len(valid_citations), len(citations)),
        citation_recall=_ratio(len(required_cited), len(required)),
        attribution_precision=_ratio(len(matched_predictions), len(trace.output.claims)),
        attribution_recall=_ratio(len(matched_gold), len(scenario.required_claim_ids)),
        unsupported_claim_rate=_ratio(len(unsupported), len(cited_claims)),
        incorrect_citation_rate=_ratio(len(incorrect), len(cited_claims)),
        unknown_citation_rate=_ratio(len(unknown_citations), len(citations)),
        claim_fact_mismatch_rate=_ratio(
            len(trace.output.claims) - len(matched_predictions), len(trace.output.claims)
        ),
        predicted_claim_count=len(trace.output.claims),
        matched_claim_count=len(matched_predictions),
        citation_count=len(citations),
        valid_citation_count=len(valid_citations),
        dismissal_count=len(trace.output.dismissals),
        schema_valid=trace.schema_valid,
        verification_passed=trace.verification.passed,
        task_completed=task_completed,
        answer_correct=answer.correct,
        answer_mode=mode,
        refused=answer.refused,
        false_refusal=mode == "answerable" and answer.refused,
        missed_refusal=mode == "insufficient" and not answer.refused,
        repair_no_change=repair_no_change,
        repair_token_amplification=repair_token_amplification,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        estimated_tokens=estimated,
        generation_count=len(trace.attempts),
        repair_attempts=trace.repair_attempts,
        generation_latency_seconds=generation_latency,
        retrieval_latency_ms=retrieval_latency if trace.steps else None,
        end_to_end_latency_seconds=end_to_end_latency_seconds,
        output_tokens_per_second=(
            completion_tokens / generation_latency
            if completion_tokens is not None
            and generation_latency is not None
            and completion_tokens > 0
            and generation_latency > 0
            and estimated is False
            else None
        ),
        failure_codes=list(dict.fromkeys(failure_codes)),
    )
