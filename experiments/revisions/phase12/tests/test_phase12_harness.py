from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest
from harness.agent import (
    ARMS,
    EXTRACTION_SYSTEM,
    Phase12Agent,
    extraction_requirements,
    extraction_schema,
    visible_records,
)
from harness.analysis import bootstrap
from harness.contracts import (
    PREDICATES,
    AtomicFact,
    ConstrainedConclusion,
    GoldFact,
    Phase12ExperimentResults,
    Phase12Metrics,
    Phase12RunResult,
    Phase12Trace,
    TypedExtraction,
    TypedFactStore,
)
from harness.controls import deterministic_trace, oracle_trace
from harness.evaluator import compute_metrics, evaluate_answer, match_facts, match_field
from harness.experiment import _source_hashes
from harness.validator import build_fact_store, provenance_texts, verify_conclusion_support

from evident.domain import EvidenceRecord, GenerationUsage
from evident.evaluation.dataset import load_dataset
from evident.inference.base import GenerationResult
from evident.utils import sha256_file

ROOT = Path(__file__).resolve().parents[4]
DATASET = ROOT / "experiments/revisions/phase12/scenarios/controlled_v1"


@pytest.fixture(scope="module")
def dataset():
    return load_dataset(DATASET)


@pytest.fixture()
def auth_record():
    return EvidenceRecord(
        evidence_id="ev-auth",
        scenario_id="sec-auth",
        dataset_id="test",
        source="auth.log",
        timestamp="2026-01-01T10:00:00Z",
        entity="host-1",
        content={
            "event": "authentication",
            "user": "alice",
            "result": "success",
            "source_ip": "192.0.2.1",
        },
    )


def auth_fact(**updates):
    values = {
        "fact_id": "F1",
        "subject": "alice",
        "predicate": "authenticated",
        "object": "success from 192.0.2.1",
        "timestamp": "2026-01-01T10:00:00Z",
        "evidence_ids": ["ev-auth"],
        "confidence": 0.9,
        "fact_type": "security_event",
        "provenance": [{"evidence_id": "ev-auth", "quote": '"event": "authentication"'}],
        "uncertainty": None,
    }
    values.update(updates)
    return AtomicFact.model_validate(values)


def test_run_source_inventory_covers_production_inference():
    hashes = _source_hashes(ROOT / "experiments/revisions/phase12")
    name = "src/evident/inference/structured.py"
    assert hashes[name]["sha256"] == sha256_file(ROOT / name)
    assert hashes[name]["bytes"] == (ROOT / name).stat().st_size


def test_dataset_is_complete_and_stratified(dataset):
    assert len(dataset.scenarios) == 16
    assert len(dataset.records) == 48
    assert sum(item.domain == "security" for item in dataset.scenarios) == 8
    assert (
        sum(item.metadata["stratum"] == "nonsecurity_transfer" for item in dataset.scenarios) == 8
    )
    assert {item.metadata["case_type"] for item in dataset.scenarios} >= {
        "straightforward",
        "ambiguous",
        "multiple_actor",
        "conflicting_timestamp",
        "distractor_event",
        "insufficient_evidence",
        "false_relationship",
        "duplicate_event",
    }
    assert all(len(item.metadata["typed_gold"]) >= 2 for item in dataset.scenarios)


def test_valid_fact_is_accepted(auth_record):
    store = build_fact_store(
        [auth_fact()], [auth_record], "sec-auth", "Which user authenticated successfully?", 0.65
    )
    assert len(store.accepted) == 1
    assert not store.rejected and not store.uncertain


def test_timestamp_is_required_but_nullable(auth_record):
    payload = auth_fact().model_dump()
    del payload["timestamp"]
    with pytest.raises(ValueError):
        AtomicFact.model_validate(payload)
    assert auth_fact(timestamp=None).timestamp is None


def test_extraction_requirements_use_observed_metadata(auth_record):
    requirements = extraction_requirements([auth_record])
    assert "- ev-auth: authentication" in requirements
    assert "fact_type=security_event" in requirements
    observed_timestamp = auth_record.model_dump(mode="json")["timestamp"]
    assert f"timestamp={observed_timestamp}" in requirements


def test_equivalent_utc_timestamp_format_is_accepted(auth_record):
    store = build_fact_store(
        [auth_fact(timestamp="2026-01-01T10:00:00+00:00")],
        [auth_record],
        "sec-auth",
        "Which user authenticated successfully?",
        0.65,
    )
    assert len(store.accepted) == 1


@pytest.mark.parametrize(
    "updates,code",
    [
        ({"evidence_ids": ["ev-unknown"]}, "unknown_or_cross_scenario_evidence"),
        (
            {"provenance": [{"evidence_id": "ev-auth", "quote": "not in record"}]},
            "provenance_quote_absent",
        ),
        ({"subject": "bob"}, "actor_identity_mismatch"),
        ({"predicate": "authentication_failed"}, "authentication_result_mismatch"),
        ({"timestamp": "2026-01-01T11:00:00Z"}, "timestamp_mismatch"),
        ({"object": "failure"}, "object_not_grounded"),
        ({"fact_type": "process_event"}, "fact_type_event_incompatible"),
    ],
)
def test_invalid_facts_are_rejected_and_retained(auth_record, updates, code):
    store = build_fact_store(
        [auth_fact(**updates)],
        [auth_record],
        "sec-auth",
        "Which user authenticated successfully?",
        0.65,
    )
    assert len(store.rejected) == 1
    assert code in {issue.code for issue in store.decisions[0].issues}
    assert len(store.extracted) == 1


def test_uncertain_and_duplicate_facts_are_not_accepted(auth_record):
    low = build_fact_store(
        [auth_fact(confidence=0.2)],
        [auth_record],
        "sec-auth",
        "Which user authenticated successfully?",
        0.65,
    )
    assert len(low.uncertain) == 1
    store = build_fact_store(
        [auth_fact(), auth_fact(fact_id="F2")],
        [auth_record],
        "sec-auth",
        "Which user authenticated successfully?",
        0.65,
    )
    assert len(store.rejected) == 2


def test_membership_actor_swap_is_rejected():
    record = EvidenceRecord(
        evidence_id="ev-group",
        scenario_id="sec-group",
        dataset_id="test",
        source="group.log",
        timestamp="2026-01-01T10:00:00Z",
        entity="host",
        content={
            "event": "group_membership_added",
            "actor": "grace",
            "target_user": "ivan",
            "group_name": "Operators",
        },
    )
    fact = auth_fact(
        fact_id="F1",
        subject="ivan",
        predicate="added_to_group",
        object="ivan to Operators",
        fact_type="membership_event",
        evidence_ids=["ev-group"],
        provenance=[{"evidence_id": "ev-group", "quote": '"actor": "grace"'}],
    )
    store = build_fact_store([fact], [record], "sec-group", "Who added Ivan to Operators?", 0.65)
    assert "actor_identity_mismatch" in {issue.code for issue in store.decisions[0].issues}


@pytest.mark.parametrize(
    "content,question,subject,predicate,object,fact_type",
    [
        (
            {
                "event": "group_membership_added",
                "actor": "grace",
                "target_user": "ivan",
                "group_name": "Operators",
            },
            "Who added Ivan to Operators?",
            "grace",
            "added_to_group",
            "ivan to Operators",
            "membership_event",
        ),
        (
            {"event": "report_recorded", "report": "daily", "rows_returned": 420},
            "What is the current daily report row count?",
            "daily",
            "reported_rows",
            "420",
            "revision_event",
        ),
        (
            {"event": "process_started", "process": "cleanup.exe", "user": None},
            "Which named user started cleanup.exe?",
            "cleanup.exe",
            "reports_missing",
            "unknown user",
            "evidence_gap",
        ),
    ],
)
def test_underscore_event_names_use_supported_mappings(
    content, question, subject, predicate, object, fact_type
):
    record = EvidenceRecord(
        evidence_id="ev-event",
        scenario_id="event-case",
        dataset_id="test",
        source="events.log",
        timestamp="2026-01-01T10:00:00Z",
        entity="host",
        content=content,
    )
    fact = auth_fact(
        subject=subject,
        predicate=predicate,
        object=object,
        fact_type=fact_type,
        evidence_ids=["ev-event"],
        provenance=[{"evidence_id": "ev-event", "quote": json.dumps(content["event"])}],
    )
    store = build_fact_store([fact], [record], "event-case", question, 0.65)
    assert len(store.accepted) == 1
    assert not store.rejected


def test_support_requires_accepted_ids_and_grounded_values(auth_record):
    store = build_fact_store(
        [auth_fact()], [auth_record], "sec-auth", "Which user authenticated successfully?", 0.65
    )
    good = verify_conclusion_support(
        ConstrainedConclusion(
            conclusion="Alice authenticated; success.", used_fact_ids=["F1"], mode="answerable"
        ),
        store,
    )
    assert good.supported
    bad = verify_conclusion_support(
        ConstrainedConclusion(
            conclusion="Alice authenticated from 203.0.113.99.",
            used_fact_ids=["F1"],
            mode="answerable",
        ),
        store,
    )
    assert not bad.supported
    assert bad.ungrounded_value_issues


def test_evaluator_keeps_field_metrics_independent(dataset):
    scenario = dataset.scenarios[0]
    gold = scenario.metadata["typed_gold"]
    record = next(
        item for item in dataset.records if item.evidence_id == gold[0]["evidence_ids"][0]
    )
    prediction = auth_fact(
        subject="alice",
        predicate=gold[0]["predicate"],
        object=gold[0]["object"],
        timestamp=gold[0]["timestamp"],
        evidence_ids=gold[0]["evidence_ids"],
        fact_type=gold[0]["fact_type"],
        provenance=[
            {"evidence_id": record.evidence_id, "quote": json.dumps(record.content, sort_keys=True)}
        ],
    )
    assert len(match_facts([prediction], [GoldFact.model_validate(gold[0])])) == 1


def test_controls_do_not_leak_and_evaluate(dataset):
    for scenario in dataset.scenarios:
        records = [item for item in dataset.records if item.scenario_id == scenario.scenario_id]
        deterministic = deterministic_trace(scenario, records)
        oracle = oracle_trace(scenario, records)
        assert evaluate_answer(scenario, deterministic.conclusion)["correct"]
        assert evaluate_answer(scenario, oracle.conclusion)["correct"]
        assert compute_metrics(scenario, deterministic, latency=0.0, peak_rss=0).conclusion_correct
        assert compute_metrics(scenario, oracle, latency=0.0, peak_rss=0).atomic_fact_recall == 1.0


class ScriptedBackend:
    def describe(self):
        return {"backend": "scripted", "model": "test"}

    def generate(self, request):
        schema = request.json_schema or {}
        properties = schema.get("properties", {})
        if "facts" in properties:
            payload = {
                "facts": [
                    {
                        "fact_id": "F1",
                        "subject": "alice",
                        "predicate": "authenticated",
                        "object": "success",
                        "timestamp": "2026-01-05T09:02:00Z",
                        "evidence_ids": ["ev-sec-1-login"],
                        "confidence": 0.9,
                        "fact_type": "security_event",
                        "provenance": [
                            {"evidence_id": "ev-sec-1-login", "quote": "authentication"}
                        ],
                        "uncertainty": None,
                    }
                ]
            }
            text = json.dumps(payload)
        elif "used_fact_ids" in properties:
            text = json.dumps(
                {
                    "conclusion": "Alice authenticated; success.",
                    "used_fact_ids": ["F1"],
                    "mode": "answerable",
                }
            )
        elif "claims" in properties:
            text = json.dumps(
                {
                    "conclusion": "Alice authenticated successfully [ev-sec-1-login].",
                    "claims": [
                        {
                            "claim_id": "C1",
                            "statement": "Alice authenticated successfully.",
                            "evidence_ids": ["ev-sec-1-login"],
                        }
                    ],
                    "dismissals": [],
                }
            )
        else:
            text = "Alice authenticated successfully [ev-sec-1-login]."
        return GenerationResult(
            text=text,
            usage=GenerationUsage(
                prompt_tokens=10,
                completion_tokens=5,
                latency_seconds=0.1,
                model="scripted",
                backend="scripted",
            ),
        )


def test_all_six_arms_execute_without_gold_leakage(dataset):
    scenario = dataset.scenarios[0]
    records = [item for item in dataset.records if item.scenario_id == scenario.scenario_id]
    agent = Phase12Agent(ScriptedBackend())
    for arm in ARMS:
        trace = agent.run(scenario, records, arm, seed=1)
        assert trace.schema_valid
        assert trace.conclusion
        assert trace.attempts
        if arm.startswith("typed_"):
            assert len(trace.fact_store.extracted) == 1


def test_extraction_prompt_requires_wrapper_and_schema_caps_facts():
    assert '{"facts":[...]}' in EXTRACTION_SYSTEM
    assert TypedExtraction.model_json_schema()["properties"]["facts"]["maxItems"] == 3
    payload = auth_fact().model_dump(mode="json")
    with pytest.raises(ValueError):
        TypedExtraction.model_validate(
            {"facts": [{**payload, "fact_id": f"F{index}"} for index in range(1, 5)]}
        )


def test_extraction_schema_constrains_quotes_to_observed_values(auth_record):
    schema = extraction_schema([auth_record])
    values = schema["$defs"]["Provenance"]["properties"]["quote"]["enum"]
    assert {"authentication", "alice", "success", "192.0.2.1"} <= set(values)
    observed_timestamp = auth_record.model_dump(mode="json")["timestamp"]
    assert observed_timestamp in values
    assert observed_timestamp in visible_records([auth_record])
    assert auth_record.timestamp.isoformat() not in values
    assert not any("event=" in value or "fact_type=" in value for value in values)
    serializations = provenance_texts(auth_record)
    assert all(any(value in text for text in serializations) for value in values)


def test_duplicate_fact_ids_are_rejected_and_retained(auth_record):
    facts = [auth_fact(), auth_fact(predicate="authentication_failed")]
    store = build_fact_store(facts, [auth_record], "sec-auth", "Who authenticated?", 0.65)
    assert len(store.extracted) == 2
    assert len(store.rejected) == 2
    assert all(
        "duplicate_fact_id" in {issue.code for issue in decision.issues}
        for decision in store.decisions
    )


def test_duplicate_evidence_references_are_rejected(auth_record):
    fact = auth_fact(evidence_ids=["ev-auth", "ev-auth"])
    store = build_fact_store([fact], [auth_record], "sec-auth", "Who authenticated?", 0.65)
    assert "duplicate_evidence_reference" in {issue.code for issue in store.decisions[0].issues}


def test_every_cited_record_needs_provenance(auth_record):
    second = auth_record.model_copy(update={"evidence_id": "ev-auth-2"})
    fact = auth_fact(evidence_ids=["ev-auth", "ev-auth-2"])
    store = build_fact_store([fact], [auth_record, second], "sec-auth", "Who authenticated?", 0.65)
    assert "provenance_missing_for_evidence" in {issue.code for issue in store.decisions[0].issues}


def test_provenance_is_an_exact_substring(auth_record):
    compact = auth_fact(
        provenance=[{"evidence_id": "ev-auth", "quote": '"event":"authentication"'}]
    )
    wrong_case = auth_fact(
        provenance=[{"evidence_id": "ev-auth", "quote": '"event":"AUTHENTICATION"'}]
    )
    accepted = build_fact_store([compact], [auth_record], "sec-auth", "Who authenticated?", 0.65)
    rejected = build_fact_store([wrong_case], [auth_record], "sec-auth", "Who authenticated?", 0.65)
    assert len(accepted.accepted) == 1
    assert "provenance_quote_absent" in {issue.code for issue in rejected.decisions[0].issues}


def test_distractor_actor_and_type_cannot_launder_a_fact(auth_record):
    distractor = auth_record.model_copy(
        update={
            "evidence_id": "ev-service",
            "content": {"event": "service_created", "actor": "bob", "service": "svc-temp"},
        }
    )
    provenance = [
        {"evidence_id": "ev-auth", "quote": "authentication"},
        {"evidence_id": "ev-service", "quote": "service_created"},
    ]
    wrong_actor = auth_fact(
        subject="bob", evidence_ids=["ev-auth", "ev-service"], provenance=provenance
    )
    wrong_type = auth_fact(
        fact_type="service_event",
        evidence_ids=["ev-auth", "ev-service"],
        provenance=provenance,
    )
    actor_store = build_fact_store(
        [wrong_actor], [auth_record, distractor], "sec-auth", "Who authenticated?", 0.65
    )
    type_store = build_fact_store(
        [wrong_type], [auth_record, distractor], "sec-auth", "Who authenticated?", 0.65
    )
    assert "actor_identity_mismatch" in {issue.code for issue in actor_store.decisions[0].issues}
    assert "fact_type_event_incompatible" in {
        issue.code for issue in type_store.decisions[0].issues
    }


def test_all_predicate_supporting_timestamps_are_checked(auth_record):
    second = auth_record.model_copy(
        update={
            "evidence_id": "ev-auth-2",
            "timestamp": datetime.fromisoformat("2026-01-01T11:00:00+00:00"),
        }
    )
    fact = auth_fact(
        evidence_ids=["ev-auth", "ev-auth-2"],
        provenance=[
            {"evidence_id": "ev-auth", "quote": "authentication"},
            {"evidence_id": "ev-auth-2", "quote": "authentication"},
        ],
    )
    store = build_fact_store([fact], [auth_record, second], "sec-auth", "Who authenticated?", 0.65)
    assert any(
        issue.code == "timestamp_mismatch" and issue.evidence_id == "ev-auth-2"
        for issue in store.decisions[0].issues
    )


def test_oracle_control_handles_inflections_and_session_relevance(dataset):
    rejected = []
    for scenario in dataset.scenarios:
        records = [item for item in dataset.records if item.scenario_id == scenario.scenario_id]
        store = oracle_trace(scenario, records).fact_store
        rejected.extend(
            (scenario.scenario_id, decision)
            for decision in store.decisions
            if decision.status == "rejected"
        )
    assert len(rejected) == 1
    scenario_id, decision = rejected[0]
    assert scenario_id == "p12-sec-duplicate-task"
    assert "object_not_grounded" in {issue.code for issue in decision.issues}


def test_field_metrics_are_independent_and_one_to_one(dataset):
    scenario = dataset.scenarios[0]
    target = GoldFact.model_validate(scenario.metadata["typed_gold"][0])
    gold_predicates = {item["predicate"] for item in scenario.metadata["typed_gold"]}
    wrong_predicate = next(
        predicate for predicate in PREDICATES if predicate not in gold_predicates
    )
    predictions = [
        auth_fact(
            fact_id="F1",
            subject=target.subject,
            predicate=wrong_predicate,
            object="wrong object",
            evidence_ids=["ev-other"],
        ),
        auth_fact(
            fact_id="F2",
            subject="wrong subject",
            predicate=target.predicate,
            object="wrong object",
            evidence_ids=["ev-other"],
        ),
        auth_fact(
            fact_id="F3",
            subject="wrong subject",
            predicate=wrong_predicate,
            object=target.object,
            evidence_ids=["ev-other"],
        ),
    ]
    trace = Phase12Trace(
        scenario_id=scenario.scenario_id,
        arm="typed_extraction",
        conclusion=scenario.expected_answer,
        observed_evidence_ids=[],
        fact_store=TypedFactStore(extracted=predictions),
    )
    metrics = compute_metrics(scenario, trace, latency=0.0, peak_rss=0)
    assert (
        metrics.subject_precision == metrics.predicate_accuracy == metrics.object_precision == 1 / 3
    )
    assert metrics.subject_recall == metrics.object_recall == 0.5
    assert metrics.atomic_fact_precision == 0.0
    assert len(match_field(predictions[:2], [target], "subject")) == 1


def test_answer_and_field_evaluation_normalize_thousands_commas(dataset):
    scenario = dataset.scenarios[0].model_copy(
        update={
            "metadata": {
                **dataset.scenarios[0].metadata,
                "answer_evaluation": {"mode": "answerable", "required": [["734,003,200"]]},
            }
        }
    )
    assert evaluate_answer(scenario, "The transfer size was 734003200 bytes.")["correct"]
    target = GoldFact(
        fact_id="T1",
        subject="archive",
        predicate="has_size",
        object="734,003,200",
        timestamp="2026-01-01T10:00:00Z",
        evidence_ids=["ev-size"],
        fact_type="data_transfer",
    )
    prediction = auth_fact(
        subject="archive",
        predicate="has_size",
        object="734003200",
        evidence_ids=["ev-size"],
        fact_type="data_transfer",
    )
    assert len(match_field([prediction], [target], "object")) == 1


def test_support_accepts_successful_inflection(auth_record):
    store = build_fact_store(
        [auth_fact()], [auth_record], "sec-auth", "Which user authenticated successfully?", 0.65
    )
    support = verify_conclusion_support(
        ConstrainedConclusion(
            conclusion="Alice authenticated successfully.",
            used_fact_ids=["F1"],
            mode="answerable",
        ),
        store,
    )
    assert support.supported


def test_bootstrap_resamples_scenario_clustered_paired_differences():
    runs = []

    def add(scenario_id, arm, repeat, value):
        runs.append(
            Phase12RunResult(
                scenario_id=scenario_id,
                arm=arm,
                repeat=repeat,
                seed=repeat,
                metrics=Phase12Metrics(total_tokens=value),
            )
        )

    for repeat, left, right in ((1, 10, 0), (2, 30, 0)):
        add("scenario-a", "left", repeat, left)
        add("scenario-a", "right", repeat, right)
    for repeat, left, right in ((1, 0, 10), (2, 0, 30)):
        add("scenario-b", "left", repeat, left)
        add("scenario-b", "right", repeat, right)
    results = Phase12ExperimentResults(
        run_id="test",
        dataset_id="test",
        synthetic=True,
        started_at="2026-01-01T00:00:00Z",
        completed_at="2026-01-01T00:00:00Z",
        backend={},
        config={},
        run_order=[],
        results=runs,
    )
    output = bootstrap(results, "total_tokens", "left", "right", seed=7, resamples=200)
    assert output["pairs"] == 2
    assert output["repeat_pairs"] == 4
    assert output["cluster_unit"] == "scenario"
    assert output["mean_difference"] == 0.0
    assert output["ci_low"] <= 0.0 <= output["ci_high"]
