from __future__ import annotations

from hypothesis import given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from evident.domain import (
    CoverageReport,
    EvidenceClaim,
    EvidenceDismissal,
    InvestigationOutput,
    Scenario,
)
from evident.evidence.coverage import compute_coverage
from evident.verification.verifier import verify_output


def scenario() -> Scenario:
    return Scenario(
        scenario_id="property-scenario",
        domain="security",
        question="Which account initiated the activity?",
        expected_answer="alice",
        claims=[
            {"claim_id": "C1", "text": "Alice logged in.", "supporting_evidence_ids": ["ev-1"]},
            {"claim_id": "C2", "text": "A process started.", "supporting_evidence_ids": ["ev-2"]},
        ],
        required_claim_ids=["C1", "C2"],
        retrieval_sql="SELECT * FROM evidence ORDER BY timestamp",
        temporal_order=["ev-1", "ev-2"],
    )


def test_coverage_requires_citations_or_unique_dismissals() -> None:
    output = InvestigationOutput(
        conclusion="Alice logged in.",
        claims=[EvidenceClaim(claim_id="M1", statement="Alice logged in.", evidence_ids=["ev-1"])],
        dismissals=[
            EvidenceDismissal(evidence_id="ev-2", reason="Unrelated process from another host")
        ],
    )
    report = compute_coverage(scenario(), output, ["ev-1", "ev-2"])
    assert report.covered_evidence_ids == ["ev-1", "ev-2"]
    assert report.accounted_claim_ids == ["C1"]
    assert report.missing_claim_ids == ["C2"]
    assert report.passed is False


def test_claim_accounting_uses_support_overlap_not_local_id_matching() -> None:
    output = InvestigationOutput(
        conclusion="Both events occurred.",
        claims=[
            EvidenceClaim(claim_id="local-a", statement="Login", evidence_ids=["ev-1"]),
            EvidenceClaim(claim_id="local-b", statement="Process", evidence_ids=["ev-2"]),
        ],
    )
    report = compute_coverage(scenario(), output, ["ev-1", "ev-2"])
    assert report.accounted_claim_ids == ["C1", "C2"]
    assert report.passed is True


def test_duplicate_claim_ids_receive_no_coverage_credit() -> None:
    output = InvestigationOutput(
        conclusion="Duplicate claims",
        claims=[
            EvidenceClaim(claim_id="M1", statement="Login", evidence_ids=["ev-1"]),
            EvidenceClaim(claim_id="M1", statement="Process", evidence_ids=["ev-2"]),
        ],
    )
    report = compute_coverage(scenario(), output, ["ev-1", "ev-2"])
    assert report.covered_evidence_ids == []
    assert report.passed is False


def test_unknown_ids_do_not_count() -> None:
    output = InvestigationOutput(
        conclusion="Invented",
        claims=[EvidenceClaim(claim_id="M1", statement="Invented", evidence_ids=["ev-unknown"])],
    )
    assert compute_coverage(scenario(), output, ["ev-1", "ev-2"]).passed is False


def test_verifier_reports_unknown_unsupported_and_order_issues() -> None:
    output = InvestigationOutput(
        conclusion="Wrong order",
        claims=[EvidenceClaim(claim_id="M1", statement="Claim", evidence_ids=["ev-unknown"])],
        timeline=["ev-2 happened", "ev-1 happened"],
    )
    report = verify_output(scenario(), output, ["ev-1", "ev-2"])
    codes = {issue.code for issue in report.issues}
    assert "unknown_evidence_id" in codes
    assert "unsupported_claim" in codes
    assert "timeline_order" in codes
    assert report.passed is False


def test_verifier_flags_missing_required_claim() -> None:
    output = InvestigationOutput(
        conclusion="Alice logged in.",
        claims=[EvidenceClaim(claim_id="M1", statement="Alice logged in.", evidence_ids=["ev-1"])],
    )
    report = verify_output(scenario(), output, ["ev-1", "ev-2"])
    assert any(issue.code == "missing_required_claim" for issue in report.issues)
    assert report.passed is False


@hypothesis_settings(max_examples=100, deadline=None)
@given(
    citations=st.lists(st.sampled_from(["ev-1", "ev-2", "ev-unknown"]), max_size=8),
    dismissal_ids=st.lists(st.sampled_from(["ev-1", "ev-2", "ev-unknown"]), max_size=8),
)
def test_coverage_invariants(citations: list[str], dismissal_ids: list[str]) -> None:
    output = InvestigationOutput(
        conclusion="Property test",
        claims=[EvidenceClaim(claim_id="M1", statement="Property claim", evidence_ids=citations)],
        dismissals=[
            EvidenceDismissal(evidence_id=evidence_id, reason="Property reason")
            for evidence_id in dismissal_ids
        ],
    )
    report: CoverageReport = compute_coverage(scenario(), output, ["ev-1", "ev-2"])
    assert set(report.covered_evidence_ids) <= set(report.required_evidence_ids)
    assert set(report.missing_evidence_ids) <= set(report.required_evidence_ids)
    assert set(report.covered_evidence_ids).isdisjoint(report.missing_evidence_ids)
    assert len(report.covered_evidence_ids) + len(report.missing_evidence_ids) == len(
        report.required_evidence_ids
    )
    assert report.passed == (not report.missing_evidence_ids and not report.missing_claim_ids)
