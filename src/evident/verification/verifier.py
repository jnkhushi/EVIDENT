from __future__ import annotations

import re
from collections import Counter

from evident.domain import (
    InvestigationOutput,
    Scenario,
    VerificationIssue,
    VerificationReport,
)
from evident.evidence.coverage import compute_coverage


def _issue(
    code: str,
    message: str,
    *,
    severity: str = "error",
    claim_id: str | None = None,
    evidence_id: str | None = None,
) -> VerificationIssue:
    return VerificationIssue(
        code=code,
        severity=severity,
        message=message,
        claim_id=claim_id,
        evidence_id=evidence_id,
    )


def _timeline_index(timeline: list[str], token: str) -> int | None:
    pattern = re.compile(rf"(?<![A-Za-z0-9._:-]){re.escape(token)}(?![A-Za-z0-9._:-])")
    for index, entry in enumerate(timeline):
        if pattern.search(entry):
            return index
    return None


def verify_output(
    scenario: Scenario,
    output: InvestigationOutput,
    observed_evidence_ids: list[str],
) -> VerificationReport:
    observed = set(observed_evidence_ids)
    gold_support = {
        evidence_id for claim in scenario.claims for evidence_id in claim.supporting_evidence_ids
    }
    issues: list[VerificationIssue] = []
    claim_counts = Counter(claim.claim_id for claim in output.claims)
    for claim_id, count in claim_counts.items():
        if count > 1:
            issues.append(
                _issue(
                    "duplicate_claim_id",
                    f"claim ID appears {count} times",
                    claim_id=claim_id,
                )
            )
    for claim in output.claims:
        if not claim.evidence_ids:
            issues.append(
                _issue(
                    "empty_citations",
                    "factual claim has no evidence citations",
                    claim_id=claim.claim_id,
                )
            )
        valid = [evidence_id for evidence_id in claim.evidence_ids if evidence_id in observed]
        for evidence_id in claim.evidence_ids:
            if evidence_id not in observed:
                code = (
                    "unobserved_evidence_id"
                    if evidence_id in gold_support
                    else "unknown_evidence_id"
                )
                issues.append(
                    _issue(
                        code,
                        "citation is not in the observed evidence set",
                        claim_id=claim.claim_id,
                        evidence_id=evidence_id,
                    )
                )
        if claim.evidence_ids and not any(evidence_id in gold_support for evidence_id in valid):
            issues.append(
                _issue(
                    "unsupported_claim",
                    "claim has no citation overlapping any gold support item",
                    claim_id=claim.claim_id,
                )
            )
        for evidence_id in valid:
            if evidence_id not in gold_support:
                issues.append(
                    _issue(
                        "unmapped_citation",
                        "citation is observed but not mapped to a gold claim",
                        severity="warning",
                        claim_id=claim.claim_id,
                        evidence_id=evidence_id,
                    )
                )
    dismissal_counts = Counter(item.evidence_id for item in output.dismissals)
    for item in output.dismissals:
        if dismissal_counts[item.evidence_id] > 1:
            issues.append(
                _issue(
                    "duplicate_dismissal",
                    "evidence item is dismissed more than once",
                    evidence_id=item.evidence_id,
                )
            )
        if item.evidence_id not in observed:
            issues.append(
                _issue(
                    "unknown_dismissal_evidence",
                    "dismissal references unobserved evidence",
                    evidence_id=item.evidence_id,
                )
            )
        if item.evidence_id in scenario.required_evidence_ids:
            issues.append(
                _issue(
                    "required_evidence_dismissed",
                    "required evidence was dismissed instead of cited",
                    severity="warning",
                    evidence_id=item.evidence_id,
                )
            )
        if not item.reason.strip():
            issues.append(
                _issue(
                    "empty_dismissal_reason",
                    "dismissal has no reason",
                    evidence_id=item.evidence_id,
                )
            )
    coverage = compute_coverage(scenario, output, observed_evidence_ids)
    for claim_id in coverage.missing_claim_ids:
        issues.append(
            _issue(
                "missing_required_claim",
                "required claim is not accounted for",
                claim_id=claim_id,
            )
        )
    timeline_positions = {
        token: _timeline_index(output.timeline, token) for token in scenario.temporal_order
    }
    for left, right in zip(scenario.temporal_order, scenario.temporal_order[1:], strict=False):
        left_index = timeline_positions[left]
        right_index = timeline_positions[right]
        if left_index is not None and right_index is not None and left_index > right_index:
            issues.append(
                _issue(
                    "timeline_order",
                    f"timeline places {right} before {left}",
                    evidence_id=left,
                )
            )
    required_terms = scenario.metadata.get("required_answer_terms", [])
    if isinstance(required_terms, list):
        conclusion = output.conclusion.casefold()
        for term in required_terms:
            if isinstance(term, str) and term.casefold() not in conclusion:
                issues.append(
                    _issue(
                        "answer_term_missing",
                        "conclusion omits a required answer term",
                    )
                )
    return VerificationReport(
        passed=not any(issue.severity == "error" for issue in issues),
        issues=issues,
    )
