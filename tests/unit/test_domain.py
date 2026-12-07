from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from evident.domain import EvidenceRecord, InvestigationOutput, Scenario


def test_timestamp_is_normalized_to_utc() -> None:
    record = EvidenceRecord(
        evidence_id="ev-1",
        scenario_id="scenario-1",
        dataset_id="fixture",
        source="test",
        timestamp="2026-01-01T05:30:00+05:30",
        content={},
    )
    assert record.timestamp == datetime(2026, 1, 1, tzinfo=UTC)


def test_naive_timestamp_is_interpreted_as_utc() -> None:
    record = EvidenceRecord(
        evidence_id="ev-1",
        scenario_id="scenario-1",
        dataset_id="fixture",
        source="test",
        timestamp="2026-01-01T00:00:00",
        content={},
    )
    assert record.timestamp.tzinfo == UTC


def make_scenario() -> Scenario:
    return Scenario(
        scenario_id="scenario-1",
        domain="security",
        question="What happened first?",
        expected_answer="The login happened first.",
        claims=[
            {
                "claim_id": "C1",
                "text": "A login occurred.",
                "supporting_evidence_ids": ["ev-1", "ev-2"],
            },
            {"claim_id": "C2", "text": "A process started.", "supporting_evidence_ids": ["ev-2"]},
            {
                "claim_id": "C3",
                "text": "Optional context.",
                "supporting_evidence_ids": ["ev-3"],
                "required": False,
            },
        ],
        required_claim_ids=["C1", "C2"],
        retrieval_sql="SELECT * FROM evidence WHERE scenario_id = 'scenario-1'",
    )


def test_required_evidence_is_derived_from_required_claims() -> None:
    assert make_scenario().required_evidence_ids == ["ev-1", "ev-2"]


def test_unknown_required_claim_is_rejected() -> None:
    payload = make_scenario().model_dump()
    payload["required_claim_ids"] = ["C99"]
    with pytest.raises(ValidationError, match="unknown required claim"):
        Scenario.model_validate(payload)


def test_duplicate_claim_ids_are_rejected() -> None:
    payload = make_scenario().model_dump()
    payload["claims"][1]["claim_id"] = "C1"
    with pytest.raises(ValidationError, match="claim IDs must be unique"):
        Scenario.model_validate(payload)


def test_extra_output_fields_are_rejected() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        InvestigationOutput.model_validate({"conclusion": "A conclusion", "unexpected": True})


def test_confidence_must_be_a_probability() -> None:
    with pytest.raises(ValidationError):
        InvestigationOutput(conclusion="A conclusion", confidence=1.1)
