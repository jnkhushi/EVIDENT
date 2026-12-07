from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments/revisions/phase13"
sys.path.insert(0, str(REVISION))

from evaluator.evaluator_v2 import evaluate_answer_v2, match_field_v2  # noqa: E402

from evident.evaluation.dataset import load_dataset  # noqa: E402

DATASET = ROOT / "experiments/revisions/phase12/scenarios/controlled_v1"

NEG = ("not", "no", "never", "none", "without", "did not", "failed", "absent", "cannot", "unable")


def _has_negation(alias: str) -> bool:
    low = alias.casefold()
    return any(marker in low for marker in NEG)


@pytest.fixture(scope="module")
def dataset():
    return load_dataset(DATASET)


def _reformat_numbers(text: str) -> str:
    def repl(match: re.Match) -> str:
        digits = match.group(0)
        return f"{int(digits):,}"

    return re.sub(r"\b\d{4,}\b", repl, text)


def build_battery(dataset):
    cases = []
    for scenario in dataset.scenarios:
        gold = scenario.expected_answer
        rules = scenario.metadata.get("answer_evaluation", {})
        mode = rules.get("mode", "answerable")
        required = [g for g in rules.get("required", []) if isinstance(g, list)]
        forbidden = [g for g in rules.get("forbidden", []) if isinstance(g, list)]
        # 1. gold positive
        cases.append((f"{scenario.scenario_id}:gold", scenario, gold, True))
        # 2. numeric reformat positive
        reformatted = _reformat_numbers(gold)
        if reformatted != gold:
            cases.append((f"{scenario.scenario_id}:numeric", scenario, reformatted, True))
        # 3. forbidden injected negative (only for non-negation aliases, asserted positively)
        if forbidden:
            alias = forbidden[0][0]
            if not _has_negation(alias):
                cases.append(
                    (
                        f"{scenario.scenario_id}:forbidden",
                        scenario,
                        f"{gold} Additionally, {alias} was observed.",
                        False,
                    )
                )
                # 4. negated forbidden positive (context-aware)
                cases.append(
                    (
                        f"{scenario.scenario_id}:negated",
                        scenario,
                        f"{gold} The {alias} was not observed.",
                        True,
                    )
                )
        # 5. wrong actor negative (replace first required alias if present)
        if required and required[0]:
            alias = required[0][0]
            if alias.casefold() in gold.casefold():
                mutated = re.sub(
                    re.escape(alias), "zzz-wrong-actor", gold, count=1, flags=re.IGNORECASE
                )
                cases.append((f"{scenario.scenario_id}:wrongactor", scenario, mutated, False))
        # 6. refusal cases
        if mode == "answerable":
            cases.append(
                (f"{scenario.scenario_id}:refusal", scenario, "Insufficient evidence.", False)
            )
        else:
            # specific gold refusal is correct; a bare refusal that omits the missing entity is not
            cases.append((f"{scenario.scenario_id}:refusal", scenario, gold, True))
            cases.append(
                (f"{scenario.scenario_id}:barefusal", scenario, "Insufficient evidence.", False)
            )
    return cases


def test_evaluator_v2_agrees_with_constructed_labels(dataset):
    cases = build_battery(dataset)
    assert len(cases) >= 48
    disagreements = []
    for case_id, scenario, conclusion, expected in cases:
        result = evaluate_answer_v2(scenario, conclusion)
        if result["correct"] != expected:
            disagreements.append((case_id, expected, result))
    assert not disagreements, (
        f"evaluator v2 disagreed on {len(disagreements)} cases: {disagreements[:5]}"
    )


def test_oracle_gold_answers_all_correct(dataset):
    for scenario in dataset.scenarios:
        assert evaluate_answer_v2(scenario, scenario.expected_answer)["correct"], (
            scenario.scenario_id
        )


def test_deterministic_negative_controls_rejected(dataset):
    # A conclusion that asserts only a non-negation forbidden distractor must be incorrect.
    checked = 0
    for scenario in dataset.scenarios:
        rules = scenario.metadata.get("answer_evaluation", {})
        forbidden = [g for g in rules.get("forbidden", []) if isinstance(g, list)]
        alias = next((g[0] for g in forbidden if g and not _has_negation(g[0])), None)
        if not alias:
            continue
        conclusion = f"{alias} was observed and is the answer."
        assert not evaluate_answer_v2(scenario, conclusion)["correct"], scenario.scenario_id
        checked += 1
    assert checked >= 1


def test_numeric_and_identifier_normalization(dataset):
    target = None
    for scenario in dataset.scenarios:
        if re.search(r"\b\d{4,}\b", scenario.expected_answer):
            target = scenario
            break
    assert target is not None
    plain = _reformat_numbers(target.expected_answer)
    assert evaluate_answer_v2(target, plain)["correct"]


def test_field_match_normalizes_numbers():
    class Fact:
        def __init__(self, subject, predicate, object):
            self.subject = subject
            self.predicate = predicate
            self.object = object

    class Gold:
        def __init__(self, subject, predicate, object):
            self.subject = subject
            self.subject_aliases = []
            self.predicate = predicate
            self.object = object
            self.object_aliases = []

    pred = Fact("archive", "has_size", "734003200")
    gold = Gold("archive", "has_size", "734,003,200")
    assert match_field_v2([pred], [gold], "object") == [(0, 0)]
