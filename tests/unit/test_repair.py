from __future__ import annotations

from evident.domain import (
    CoverageReport,
    VerificationIssue,
    VerificationReport,
)
from evident.inference.base import ChatMessage
from evident.reliability.repair import append_repair_messages, build_repair_feedback


def test_repair_feedback_names_missing_items_without_gold_mapping() -> None:
    coverage = CoverageReport(
        required_evidence_ids=["ev-secret-support"],
        missing_evidence_ids=["ev-secret-support"],
        missing_claim_ids=["C1"],
    )
    verification = VerificationReport(
        passed=False,
        issues=[VerificationIssue(code="unknown_evidence_id", severity="error", message="bad ID")],
    )
    feedback = build_repair_feedback(coverage, verification, ["invalid JSON"])
    assert "ev-secret-support" in feedback
    assert "invalid JSON" in feedback
    assert "unknown_evidence_id" in feedback
    assert "Alice logged in" not in feedback


def test_repair_messages_preserve_history_and_roles() -> None:
    original = [ChatMessage(role="user", content="question")]
    repaired = append_repair_messages(original, '{"conclusion":"draft"}', "fix citations")
    assert [message.role for message in repaired] == ["user", "assistant", "user"]
    assert repaired[1].content == '{"conclusion":"draft"}'
    assert repaired[2].content == "fix citations"
    assert len(original) == 1


def test_empty_repair_feedback_is_explicit() -> None:
    feedback = build_repair_feedback(CoverageReport(passed=True), None, [])
    assert feedback.endswith("No repair is needed.")
