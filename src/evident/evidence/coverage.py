from __future__ import annotations

from collections import Counter

from evident.domain import CoverageReport, EvidenceDismissal, InvestigationOutput, Scenario


def compute_coverage(
    scenario: Scenario,
    output: InvestigationOutput,
    observed_evidence_ids: list[str],
) -> CoverageReport:
    observed = set(observed_evidence_ids)
    claim_counts = Counter(claim.claim_id for claim in output.claims)
    unique_claims = [claim for claim in output.claims if claim_counts[claim.claim_id] == 1]
    valid_citations = {
        evidence_id
        for claim in unique_claims
        for evidence_id in claim.evidence_ids
        if evidence_id in observed
    }
    accounted_claim_ids = [
        claim.claim_id
        for claim in scenario.claims
        if claim.claim_id in scenario.required_claim_ids
        and any(
            evidence_id in observed and evidence_id in valid_citations
            for evidence_id in claim.supporting_evidence_ids
        )
    ]
    dismissal_counts = Counter(item.evidence_id for item in output.dismissals)
    dismissed = {
        item.evidence_id
        for item in output.dismissals
        if dismissal_counts[item.evidence_id] == 1
        and item.evidence_id in observed
        and bool(item.reason.strip())
    }
    required = scenario.required_evidence_ids
    covered = [
        evidence_id for evidence_id in required if evidence_id in valid_citations | dismissed
    ]
    missing = [evidence_id for evidence_id in required if evidence_id not in covered]
    missing_claims = [
        claim_id for claim_id in scenario.required_claim_ids if claim_id not in accounted_claim_ids
    ]
    return CoverageReport(
        required_evidence_ids=required,
        covered_evidence_ids=covered,
        missing_evidence_ids=missing,
        accounted_claim_ids=accounted_claim_ids,
        missing_claim_ids=missing_claims,
        passed=not missing and not missing_claims,
    )


def valid_dismissals(
    output: InvestigationOutput, observed_evidence_ids: list[str]
) -> list[EvidenceDismissal]:
    observed = set(observed_evidence_ids)
    counts = Counter(item.evidence_id for item in output.dismissals)
    return [
        item
        for item in output.dismissals
        if counts[item.evidence_id] == 1 and item.evidence_id in observed and item.reason.strip()
    ]
