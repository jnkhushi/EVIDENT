from __future__ import annotations

import re
from pathlib import Path

import pytest
from harness.contracts import MinimalOutput
from harness.controls import (
    assert_no_gold_leakage,
    control_trace,
    deterministic_output,
    oracle_output,
)
from harness.evaluator import (
    compute_phase11_metrics,
    evaluate_answer,
    match_claims,
    verify_phase11,
)
from harness.experiment import run_phase11_experiment
from harness.prompts import build_messages
from harness.repair import build_repair_feedback
from pydantic import ValidationError

from evident.domain import EvidenceClaim, GenerationUsage, InvestigationOutput
from evident.evaluation.dataset import load_dataset
from evident.evidence.coverage import compute_coverage
from evident.inference.base import GenerationRequest, GenerationResult
from evident.utils import write_json

DATASET_PATH = Path(__file__).resolve().parents[1] / "scenarios/controlled_v1"


@pytest.fixture
def dataset():
    return load_dataset(DATASET_PATH)


def scenario_by_id(dataset, scenario_id):
    return next(item for item in dataset.scenarios if item.scenario_id == scenario_id)


def observed_for(dataset, scenario):
    return [record for record in dataset.records if record.scenario_id == scenario.scenario_id]


def test_dataset_has_ten_controlled_scenarios(dataset):
    assert len(dataset.scenarios) == 10
    assert len(dataset.records) == 30
    assert dataset.manifest.synthetic is True
    for scenario in dataset.scenarios:
        assert len(observed_for(dataset, scenario)) == 3
        assert len(scenario.required_claim_ids) == 2
        assert "required_answer_terms" not in scenario.metadata
        assert "answer_evaluation" in scenario.metadata
        assert "claim_match" in scenario.metadata


def test_minimal_schema_rejects_empty_claims():
    with pytest.raises(ValidationError):
        MinimalOutput.model_validate({"conclusion": "An answer", "claims": []})


def test_typed_answer_accepts_reasonable_paraphrase(dataset):
    scenario = scenario_by_id(dataset, "sec-credential-task")
    result = evaluate_answer(
        scenario, "Alice logged in successfully and created the UpdaterCheck task."
    )
    assert result.correct
    assert not result.refused


def test_blanket_refusal_fails_answerable_but_explicit_refusal_passes_insufficient(dataset):
    answerable = scenario_by_id(dataset, "sec-credential-task")
    insufficient = scenario_by_id(dataset, "sec-insufficient-user")
    assert not evaluate_answer(answerable, "Insufficient evidence to answer.").correct
    refusal = evaluate_answer(insufficient, "Insufficient evidence to identify the user.")
    assert refusal.correct
    assert refusal.refused


def test_sql_unknown_fact_is_not_a_blanket_refusal(dataset):
    scenario = scenario_by_id(dataset, "sql-null-exclusion")
    result = evaluate_answer(
        scenario,
        "NULL comparisons evaluated to unknown, so NOT IN excluded orders 1 and 3; "
        "only order 2 remained.",
    )
    assert result.correct
    assert not result.refused


def test_false_statement_with_relevant_citation_gets_no_typed_credit(dataset):
    scenario = scenario_by_id(dataset, "sec-credential-task")
    observed = [record.evidence_id for record in observed_for(dataset, scenario)]
    output = InvestigationOutput(
        conclusion="Alice never authenticated and no task was created.",
        claims=[
            EvidenceClaim(
                claim_id="M1",
                statement="Alice never authenticated and no task was created.",
                evidence_ids=["ev-sec-1-login"],
            )
        ],
    )
    matched_predictions, matched_gold = match_claims(scenario, output, observed)
    assert matched_predictions == []
    assert matched_gold == []
    trace = control_trace(scenario, output, observed, "test")
    metrics = compute_phase11_metrics(scenario, trace, end_to_end_latency_seconds=0.0)
    assert metrics.attribution_precision == 0.0
    assert metrics.claim_fact_mismatch_rate == 1.0


def test_repair_feedback_does_not_leak_gold(dataset):
    scenario = scenario_by_id(dataset, "sec-credential-task")
    observed = [record.evidence_id for record in observed_for(dataset, scenario)]
    output = InvestigationOutput(conclusion="No answer", claims=[])
    coverage = compute_coverage(scenario, output, observed)
    answer = evaluate_answer(scenario, output.conclusion)
    verification = verify_phase11(scenario, output, observed, coverage, answer)
    feedback = build_repair_feedback(coverage, verification, [])
    for secret in (scenario.expected_answer, "Alice", "UpdaterCheck", "C1", "C2"):
        assert secret not in feedback


def test_model_prompt_has_no_gold_leakage(dataset):
    for scenario in dataset.scenarios:
        records = observed_for(dataset, scenario)
        assert_no_gold_leakage(scenario, records)
        messages = build_messages(scenario.question, records, structured=True)
        prompt = "\n".join(message.content for message in messages)
        assert scenario.expected_answer not in prompt
        assert all(claim.text not in prompt for claim in scenario.claims)
        assert all(claim_id not in prompt for claim_id in scenario.required_claim_ids)


def test_deterministic_and_oracle_controls_reach_ceiling(dataset):
    for scenario in dataset.scenarios:
        records = observed_for(dataset, scenario)
        observed = [record.evidence_id for record in records]
        for output in (deterministic_output(scenario, records), oracle_output(scenario)):
            trace = control_trace(scenario, output, observed, "control")
            metrics = compute_phase11_metrics(scenario, trace, end_to_end_latency_seconds=0.0)
            assert metrics.answer_correct
            assert metrics.attribution_precision == 1.0
            assert metrics.attribution_recall == 1.0
            assert metrics.coverage_rate == 1.0
            assert metrics.prompt_tokens is None


def test_refusal_only_control_cannot_score_as_reliable(dataset):
    correct = 0
    false_refusals = 0
    for scenario in dataset.scenarios:
        records = observed_for(dataset, scenario)
        observed = [record.evidence_id for record in records]
        output = InvestigationOutput(
            conclusion="Insufficient evidence to determine the answer.",
            claims=[
                EvidenceClaim(
                    claim_id="R1",
                    statement="The observed evidence is insufficient.",
                    evidence_ids=[observed[0]],
                )
            ],
        )
        trace = control_trace(scenario, output, observed, "refusal_only")
        metrics = compute_phase11_metrics(scenario, trace, end_to_end_latency_seconds=0.0)
        correct += int(metrics.answer_correct)
        false_refusals += int(metrics.false_refusal)
    assert correct == 0
    assert false_refusals == 8


class ScriptedBackend:
    name = "scripted-phase11-test"

    def __init__(self, dataset):
        self.dataset = dataset
        self.records = {record.evidence_id: record for record in dataset.records}

    def describe(self):
        return {"backend": self.name, "language_model": False}

    def close(self):
        return None

    def generate(self, request: GenerationRequest) -> GenerationResult:
        prompt = request.messages[-1].content
        evidence_ids = re.findall(r'"evidence_id":"([^"]+)"', prompt)
        if not evidence_ids:
            evidence_ids = re.findall(r'"evidence_id": "([^"]+)"', prompt)
        scenario_id = self.records[evidence_ids[0]].scenario_id
        scenario = next(item for item in self.dataset.scenarios if item.scenario_id == scenario_id)
        records = [self.records[item] for item in evidence_ids]
        output = deterministic_output(scenario, records)
        if request.json_schema is None:
            text = (
                output.conclusion
                + " "
                + " ".join(
                    f"{claim.statement} [{claim.evidence_ids[0]}]" for claim in output.claims
                )
            )
        else:
            payload = MinimalOutput(
                conclusion=output.conclusion,
                claims=[claim.model_dump() for claim in output.claims],
                dismissals=[
                    {
                        "evidence_id": record.evidence_id,
                        "reason": "Distractor unrelated to the question.",
                    }
                    for record in records
                    if record.evidence_id not in scenario.required_evidence_ids
                ],
            )
            text = payload.model_dump_json()
        usage = GenerationUsage(
            prompt_tokens=max(1, len(prompt) // 4),
            completion_tokens=max(1, len(text) // 4),
            latency_seconds=0.001,
            model="scripted",
            backend=self.name,
            estimated_tokens=True,
        )
        return GenerationResult(text=text, usage=usage)


def test_scripted_four_arm_experiment_preserves_raw_outputs(dataset, tmp_path):
    capability = tmp_path / "capability.json"
    write_json(
        capability, {"gate_passed": True, "valid_applicable_count": 4, "correct_cited_count": 4}
    )
    backend = ScriptedBackend(dataset)
    results = run_phase11_experiment(
        dataset,
        backend,
        output_dir=tmp_path / "runs",
        capability_path=capability,
        revision_root=Path(__file__).resolve().parents[1],
        repeats=1,
        scenario_limit=2,
        bootstrap_resamples=20,
    )
    assert len(results.results) == 8
    assert all(result.error is None for result in results.results)
    assert all(result.metrics.answer_correct for result in results.results)
    assert all(result.trace.steps[0].tool == "scenario_sql" for result in results.results)
    assert all(result.trace.raw_outputs for result in results.results)
    run_dir = tmp_path / "runs" / results.run_id
    assert (run_dir / "results.json").is_file()
    assert (run_dir / "manifest.json").is_file()
    assert "not an official benchmark" in (run_dir / "report.md").read_text(encoding="utf-8")


def test_failed_capability_gate_blocks_experiment(dataset, tmp_path):
    capability = tmp_path / "capability.json"
    write_json(
        capability, {"gate_passed": False, "valid_applicable_count": 0, "correct_cited_count": 0}
    )
    with pytest.raises(RuntimeError, match="capability gate"):
        run_phase11_experiment(
            dataset,
            ScriptedBackend(dataset),
            output_dir=tmp_path / "runs",
            capability_path=capability,
            revision_root=Path(__file__).resolve().parents[1],
            repeats=1,
            scenario_limit=1,
            bootstrap_resamples=10,
        )
