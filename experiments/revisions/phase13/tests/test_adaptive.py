from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments/revisions/phase13"
sys.path.insert(0, str(REVISION))

from harness.adaptive import run_arm, score  # noqa: E402

from evident.domain import (  # noqa: E402
    ClaimDefinition,
    EvidenceRecord,
    Scenario,
)
from evident.inference.structured import StructuredGenerator  # noqa: E402


class Gen:
    def __init__(self, text: str):
        self.text = text
        self.model = "fixture"
        self.backend = "fixture"
        self.usage = type(
            "U", (), {"prompt_tokens": 1, "completion_tokens": 1, "latency_seconds": 0.0}
        )()


class FakeBackend:
    def __init__(self, text: str):
        self.text = text
        self.calls = 0

    def generate(self, request, **kwargs):
        self.calls += 1
        return Gen(self.text)


def make_scenario():
    return Scenario(
        scenario_id="t1",
        domain="security",
        question="What happened?",
        expected_answer="Alice authenticated successfully.",
        claims=[
            ClaimDefinition(
                claim_id="C1", text="Alice authenticated", supporting_evidence_ids=["ev-1"]
            )
        ],
        required_claim_ids=["C1"],
        retrieval_sql="SELECT 1 FROM t",
        metadata={
            "answer_evaluation": {
                "mode": "answerable",
                "required": [["alice"], ["authenticated", "success", "successfully"]],
                "forbidden": [["backup"]],
                "ordered": [],
            },
            "deterministic_baseline": {"conclusion": "Alice authenticated successfully."},
            "distractor_ids": ["ev-bad"],
        },
    )


def make_records():
    return [
        EvidenceRecord(
            evidence_id="ev-1",
            scenario_id="t1",
            dataset_id="d",
            source="s",
            timestamp="2026-01-05T09:02:00Z",
            entity="host-a",
            content={"event": "authentication", "actor": "Alice", "result": "success"},
        ),
        EvidenceRecord(
            evidence_id="ev-bad",
            scenario_id="t1",
            dataset_id="d",
            source="s",
            timestamp="2026-01-05T09:03:00Z",
            entity="host-a",
            content={"event": "backup", "actor": "bob"},
        ),
    ]


def _output(confidence=0.9, claims=None):
    claims = claims or [
        {"claim_id": "c1", "statement": "Alice authenticated", "evidence_ids": ["ev-1"]}
    ]
    return json.dumps(
        {
            "conclusion": "Alice authenticated successfully.",
            "claims": claims,
            "confidence": confidence,
        }
    )


def test_structured_policy_accepts():
    backend = FakeBackend(_output())
    gen = StructuredGenerator(backend)
    r = run_arm(backend, gen, make_scenario(), make_records(), "structured")
    assert r["schema_valid"] and not r["used_fallback"]
    assert score(r, make_scenario())["conclusion_correct"]
    assert backend.calls == 1


def test_always_on_refuses_on_distractor():
    claims = [
        {"claim_id": "c1", "statement": "Alice authenticated", "evidence_ids": ["ev-1", "ev-bad"]}
    ]
    backend = FakeBackend(_output(claims=claims))
    gen = StructuredGenerator(backend)
    r = run_arm(backend, gen, make_scenario(), make_records(), "always_on")
    assert r["verification"] is not None and not r["verification"]["passed"]
    assert r["refused"] and not r["completed"]
    assert backend.calls == 1  # verification is deterministic, no extra model call


def test_adaptive_skips_verification_when_no_trigger():
    backend = FakeBackend(
        _output(
            confidence=0.9,
            claims=[
                {"claim_id": "c1", "statement": "Alice authenticated", "evidence_ids": ["ev-1"]}
            ],
        )
    )
    gen = StructuredGenerator(backend)
    r = run_arm(backend, gen, make_scenario(), make_records(), "adaptive")
    assert r["triggers"]["triggered"] is False
    assert r["verification"] is None
    assert r["completed"]
    assert backend.calls == 1


def test_adaptive_fallback_grounds_prose_on_failure():
    claims = [
        {"claim_id": "c1", "statement": "Alice authenticated", "evidence_ids": ["ev-1", "ev-bad"]}
    ]
    backend = FakeBackend(_output(confidence=0.2, claims=claims))
    gen = StructuredGenerator(backend)
    r = run_arm(backend, gen, make_scenario(), make_records(), "adaptive_fallback")
    assert r["used_fallback"]
    assert r["conclusion"] == "Alice authenticated successfully."
    assert score(r, make_scenario())["conclusion_correct"]
    assert backend.calls == 1


def test_adaptive_hard_refusal_without_fallback():
    claims = [
        {"claim_id": "c1", "statement": "Alice authenticated", "evidence_ids": ["ev-1", "ev-bad"]}
    ]
    backend = FakeBackend(_output(confidence=0.2, claims=claims))
    gen = StructuredGenerator(backend)
    r = run_arm(backend, gen, make_scenario(), make_records(), "adaptive")
    assert r["refused"] and not r["completed"]


def test_schema_invalid_triggers_fallback():
    backend = FakeBackend("not json at all")
    gen = StructuredGenerator(backend)
    r = run_arm(backend, gen, make_scenario(), make_records(), "adaptive_fallback")
    assert not r["schema_valid"] and r["used_fallback"]
    assert score(r, make_scenario())["conclusion_correct"]
