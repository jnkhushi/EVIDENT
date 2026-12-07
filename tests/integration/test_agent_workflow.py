from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from evident.agents.parser import parse_baseline_output
from evident.agents.prompts import build_messages
from evident.agents.query_loop import QueryLoopAgent
from evident.agents.runner import InvestigationAgent
from evident.domain import EvidenceRecord, GenerationUsage, Scenario
from evident.inference.base import GenerationRequest, GenerationResult, InferenceBackend
from evident.storage.repository import EvidenceRepository
from evident.storage.sql_tool import ScenarioSQLTool


class SequenceBackend(InferenceBackend):
    name = "sequence"

    def __init__(self, responses: list[str]) -> None:
        self.responses = iter(responses)
        self.requests: list[GenerationRequest] = []

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self.requests.append(request)
        try:
            text = next(self.responses)
        except StopIteration as exc:
            raise AssertionError("unexpected generation") from exc
        return GenerationResult(
            text=text,
            usage=GenerationUsage(
                prompt_tokens=10,
                completion_tokens=5,
                model="sequence",
                backend=self.name,
            ),
        )

    def describe(self) -> dict[str, Any]:
        return {"backend": self.name}


@pytest.fixture
def scenario() -> Scenario:
    return Scenario(
        scenario_id="agent-scenario",
        domain="security",
        question="What happened in the observed evidence?",
        expected_answer="root persistence",
        claims=[
            {
                "claim_id": "C1",
                "text": "Stolen credentials were used.",
                "supporting_evidence_ids": ["ev-1"],
            },
            {
                "claim_id": "C2",
                "text": "A scheduled task was created.",
                "supporting_evidence_ids": ["ev-2"],
            },
        ],
        required_claim_ids=["C1", "C2"],
        retrieval_sql="SELECT * FROM evidence ORDER BY timestamp",
        temporal_order=["ev-1", "ev-2"],
        metadata={"required_answer_terms": ["scheduled task"]},
    )


@pytest.fixture
def sql_tool(tmp_path: Path) -> ScenarioSQLTool:
    repository = EvidenceRepository(tmp_path / "evidence.duckdb")
    repository.upsert(
        [
            EvidenceRecord(
                evidence_id="ev-1",
                scenario_id="agent-scenario",
                dataset_id="fixture",
                source="auth.log",
                timestamp=datetime(2026, 1, 1, 10, tzinfo=UTC),
                entity="host-a",
                content={"event": "login", "user": "alice"},
                metadata={"hidden_gold_support": "C1"},
            ),
            EvidenceRecord(
                evidence_id="ev-2",
                scenario_id="agent-scenario",
                dataset_id="fixture",
                source="tasks.log",
                timestamp=datetime(2026, 1, 1, 11, tzinfo=UTC),
                entity="host-a",
                content={"event": "scheduled task"},
                metadata={"hidden_gold_support": "C2"},
            ),
        ]
    )
    tool = ScenarioSQLTool(repository)
    yield tool
    repository.close()


def structured_output(ids: list[str], *, timeline: list[str] | None = None) -> str:
    return json.dumps(
        {
            "conclusion": "A scheduled task was created after the login.",
            "claims": [
                {
                    "claim_id": f"M{index}",
                    "statement": f"Observed event {evidence_id}.",
                    "evidence_ids": [evidence_id],
                }
                for index, evidence_id in enumerate(ids, start=1)
            ],
            "dismissals": [],
            "timeline": timeline if timeline is not None else ids,
            "confidence": 0.5,
        }
    )


def test_baseline_parses_plain_text_and_does_not_request_schema(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    backend = SequenceBackend(["Login occurred [ev-1]. Task followed [ev-2]."])
    trace = InvestigationAgent(backend, sql_tool).run(scenario, "baseline")
    assert backend.requests[0].json_schema is None
    assert len(trace.output.claims) == 2
    assert trace.output.claims[0].evidence_ids == ["ev-1"]
    assert trace.coverage is not None and trace.coverage.passed
    assert trace.repair_attempts == 0
    assert trace.raw_outputs == [trace.raw_output]


def test_structured_arm_generates_once_without_repair(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    backend = SequenceBackend([structured_output(["ev-1"])])
    trace = InvestigationAgent(backend, sql_tool).run(scenario, "structured")
    assert len(backend.requests) == 1
    assert backend.requests[0].json_schema is not None
    assert trace.repair_attempts == 0
    assert trace.coverage is not None and not trace.coverage.passed


def test_coverage_arm_repairs_missing_evidence_and_preserves_attempts(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    backend = SequenceBackend([structured_output(["ev-1"]), structured_output(["ev-1", "ev-2"])])
    trace = InvestigationAgent(backend, sql_tool).run(scenario, "coverage")
    assert len(backend.requests) == 2
    assert trace.repair_attempts == 1
    assert len(trace.raw_outputs) == 2
    assert len(trace.generations) == 2
    assert trace.coverage is not None and trace.coverage.passed
    repair = backend.requests[1].messages[-1].content
    assert "ev-2" in repair
    assert "Stolen credentials were used" not in repair
    assert "root persistence" not in repair
    assert "C1" not in repair


def test_coverage_arm_does_not_repair_verification_only_errors(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    backend = SequenceBackend([structured_output(["ev-1", "ev-2"], timeline=["ev-2", "ev-1"])])
    trace = InvestigationAgent(backend, sql_tool).run(scenario, "coverage")
    assert len(backend.requests) == 1
    assert trace.coverage is not None and trace.coverage.passed
    assert trace.verification is not None and not trace.verification.passed


def test_verification_arm_repairs_timeline_errors(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    backend = SequenceBackend(
        [
            structured_output(["ev-1", "ev-2"], timeline=["ev-2", "ev-1"]),
            structured_output(["ev-1", "ev-2"]),
        ]
    )
    trace = InvestigationAgent(backend, sql_tool).run(scenario, "coverage_verification")
    assert len(backend.requests) == 2
    assert trace.repair_attempts == 1
    assert trace.verification is not None and trace.verification.passed
    assert "timeline_order" in backend.requests[1].messages[-1].content


def test_verification_repair_does_not_reveal_required_answer_terms(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    payload = json.loads(structured_output(["ev-1", "ev-2"]))
    payload["conclusion"] = "An incident occurred."
    backend = SequenceBackend([json.dumps(payload), structured_output(["ev-1", "ev-2"])])
    trace = InvestigationAgent(backend, sql_tool).run(scenario, "coverage_verification")
    assert trace.repair_attempts == 1
    feedback = backend.requests[1].messages[-1].content
    assert "answer_term_missing" in feedback
    assert "scheduled task" not in feedback
    assert "root persistence" not in feedback


def test_invalid_structured_output_is_repaired_without_hiding_raw_text(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    backend = SequenceBackend(["not json", structured_output(["ev-1", "ev-2"])])
    trace = InvestigationAgent(backend, sql_tool).run(scenario, "coverage")
    assert trace.schema_valid
    assert trace.raw_outputs[0] == "not json"
    assert trace.repair_attempts == 1
    assert "invalid JSON" in backend.requests[1].messages[-1].content


def test_prompt_excludes_hidden_answers_support_maps_and_metadata(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    records = [sql_tool.repository.get(evidence_id) for evidence_id in ["ev-1", "ev-2"]]
    visible = [record for record in records if record is not None]
    for structured in (False, True):
        messages = build_messages(scenario.question, visible, structured=structured)
        prompt = "\n".join(message["content"] for message in messages)
        assert "ev-1" in prompt and "ev-2" in prompt
        assert "root persistence" not in prompt
        assert "Stolen credentials were used" not in prompt
        assert "hidden_gold_support" not in prompt
        assert '"C1"' not in prompt and '"C2"' not in prompt


def test_baseline_parser_ignores_ordinary_words_and_supports_json() -> None:
    parsed = parse_baseline_output("Evidence was reviewed. A login occurred [ev-1].")
    assert len(parsed.claims) == 1
    assert parsed.claims[0].evidence_ids == ["ev-1"]
    structured = parse_baseline_output(structured_output(["ev-1"]))
    assert structured.claims[0].evidence_ids == ["ev-1"]


def test_baseline_parser_does_not_treat_citation_only_output_as_a_factual_claim() -> None:
    parsed = parse_baseline_output("[ev-1, ev-2]")
    assert parsed.claims == []
    assert parsed.timeline == ["ev-1", "ev-2"]


def test_query_loop_retrieves_evidence_and_excludes_metadata_from_tool_prompt(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    backend = SequenceBackend(
        [
            json.dumps(
                {
                    "action": "query",
                    "sql": "SELECT evidence_id, metadata AS content FROM evidence",
                }
            ),
            json.dumps({"action": "final"}),
            structured_output(["ev-1", "ev-2"]),
        ]
    )
    trace = QueryLoopAgent(backend, sql_tool).run(scenario)
    assert trace.arm == "query_loop"
    assert trace.observed_evidence_ids == ["ev-1", "ev-2"]
    assert len(trace.steps) == 1
    assert len(backend.requests) == 3
    tool_prompt = backend.requests[1].messages[-1].content
    assert '"ev-1"' in tool_prompt
    assert "hidden_gold_support" not in tool_prompt
    assert "root persistence" not in tool_prompt
    assert trace.coverage is not None and trace.coverage.passed
    assert trace.verification is not None and trace.verification.passed


def test_query_loop_records_rejected_write_without_executing_it(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    backend = SequenceBackend(
        [
            json.dumps({"action": "query", "sql": "DELETE FROM evidence"}),
            json.dumps({"action": "query", "sql": "SELECT * FROM evidence"}),
            json.dumps({"action": "final"}),
            structured_output(["ev-1", "ev-2"]),
        ]
    )
    trace = QueryLoopAgent(backend, sql_tool).run(scenario)
    assert len(trace.steps) == 2
    assert trace.steps[0].error is not None
    assert trace.steps[1].row_count == 2
    assert sql_tool.repository.count_scenario(scenario.scenario_id) == 2


def test_query_loop_preserves_invalid_action_as_schema_failure(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    backend = SequenceBackend(["not json"])
    trace = QueryLoopAgent(backend, sql_tool).run(scenario)
    assert not trace.schema_valid
    assert trace.raw_outputs == ["not json"]
    assert trace.steps == []
    assert "No valid tool action" in trace.output.conclusion


def test_query_loop_stops_at_query_limit_without_claiming_completion(
    scenario: Scenario, sql_tool: ScenarioSQLTool
) -> None:
    query = json.dumps({"action": "query", "sql": "SELECT * FROM evidence"})
    backend = SequenceBackend([query, query])
    trace = QueryLoopAgent(backend, sql_tool, max_queries=2).run(scenario)
    assert len(trace.steps) == 2
    assert trace.observed_evidence_ids == ["ev-1", "ev-2"]
    assert not trace.schema_valid
    assert "Query limit reached" in trace.output.conclusion
