from __future__ import annotations

import re
from typing import Any

from harness.contracts import AtomicFact, GoldFact, Phase12Metrics, Phase12Trace
from harness.validator import normalize, tokens

from evident.domain import Scenario

DEFAULT_REFUSALS = (
    "insufficient",
    "cannot determine",
    "could not determine",
    "not enough evidence",
    "unable to answer",
    "answer is unknown",
)


def _aliases(value: Any) -> list[list[str]]:
    if not isinstance(value, list):
        return []
    return [
        group
        for group in value
        if isinstance(group, list) and all(isinstance(item, str) for item in group)
    ]


def _evaluation_normalize(value: Any) -> str:
    return normalize(re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", str(value)))


def _present(text: str, group: list[str]) -> bool:
    return any(_evaluation_normalize(alias) in text for alias in group)


def evaluate_answer(scenario: Scenario, conclusion: str) -> dict[str, Any]:
    rules = scenario.metadata.get("answer_evaluation", {})
    mode = str(rules.get("mode", "answerable"))
    text = _evaluation_normalize(conclusion)
    required = _aliases(rules.get("required"))
    forbidden = _aliases(rules.get("forbidden"))
    ordered = _aliases(rules.get("ordered"))
    markers = rules.get("refusal_markers", list(DEFAULT_REFUSALS))
    refused = any(_evaluation_normalize(marker) in text for marker in markers)
    missing = [index for index, group in enumerate(required) if not _present(text, group)]
    matched_forbidden = [index for index, group in enumerate(forbidden) if _present(text, group)]
    positions = []
    for group in ordered:
        present = [
            text.find(_evaluation_normalize(alias))
            for alias in group
            if _evaluation_normalize(alias) in text
        ]
        positions.append(min(present) if present else -1)
    order_ok = all(position >= 0 for position in positions) and positions == sorted(positions)
    canonical = _evaluation_normalize(scenario.expected_answer) in text
    required_ok = not missing or canonical
    forbidden_ok = not matched_forbidden
    correct = (
        required_ok
        and forbidden_ok
        and order_ok
        and (refused if mode == "insufficient" else not refused)
    )
    return {
        "mode": mode,
        "correct": correct,
        "refused": refused,
        "required_ok": required_ok,
        "forbidden_ok": forbidden_ok,
        "order_ok": order_ok,
        "missing": missing,
        "forbidden": matched_forbidden,
    }


def _field_match(
    value: str, canonical: str, aliases: list[str], *, require_all_aliases: bool
) -> bool:
    text = _evaluation_normalize(value)
    primary_tokens = tokens(_evaluation_normalize(canonical))
    if primary_tokens and all(token in text for token in primary_tokens):
        return True
    if aliases:
        if require_all_aliases:
            return all(_evaluation_normalize(alias) in text for alias in aliases)
        return any(_evaluation_normalize(alias) in text for alias in aliases)
    return _evaluation_normalize(canonical) in text


def match_facts(predictions: list[AtomicFact], gold: list[GoldFact]) -> list[tuple[int, int]]:
    candidates: list[tuple[int, int, int]] = []
    for p_index, prediction in enumerate(predictions):
        for g_index, target in enumerate(gold):
            if prediction.predicate != target.predicate or not set(prediction.evidence_ids) & set(
                target.evidence_ids
            ):
                continue
            subject_ok = _field_match(
                prediction.subject,
                target.subject,
                target.subject_aliases,
                require_all_aliases=False,
            )
            object_ok = _field_match(
                prediction.object, target.object, target.object_aliases, require_all_aliases=True
            )
            score = int(subject_ok) + int(object_ok)
            candidates.append((score, p_index, g_index))
    used_predictions: set[int] = set()
    used_gold: set[int] = set()
    matched: list[tuple[int, int]] = []
    for _, p_index, g_index in sorted(candidates, key=lambda item: (-item[0], item[1], item[2])):
        if p_index in used_predictions or g_index in used_gold:
            continue
        used_predictions.add(p_index)
        used_gold.add(g_index)
        matched.append((p_index, g_index))
    return matched


def match_field(
    predictions: list[AtomicFact], gold: list[GoldFact], field: str
) -> list[tuple[int, int]]:
    candidates = []
    for p_index, prediction in enumerate(predictions):
        for g_index, target in enumerate(gold):
            if field == "predicate":
                matches = prediction.predicate == target.predicate
            else:
                matches = _field_match(
                    getattr(prediction, field),
                    getattr(target, field),
                    getattr(target, f"{field}_aliases"),
                    require_all_aliases=field == "object",
                )
            if matches:
                candidates.append((p_index, g_index))
    used_predictions: set[int] = set()
    used_gold: set[int] = set()
    matched = []
    for p_index, g_index in candidates:
        if p_index in used_predictions or g_index in used_gold:
            continue
        used_predictions.add(p_index)
        used_gold.add(g_index)
        matched.append((p_index, g_index))
    return matched


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def gold_facts(scenario: Scenario) -> list[GoldFact]:
    return [GoldFact.model_validate(item) for item in scenario.metadata.get("typed_gold", [])]


def compute_metrics(
    scenario: Scenario, trace: Phase12Trace, *, latency: float, peak_rss: int
) -> Phase12Metrics:
    answer = evaluate_answer(scenario, trace.conclusion)
    gold = gold_facts(scenario)
    predictions = trace.fact_store.extracted
    matched = match_facts(predictions, gold)
    exact = sum(
        _field_match(
            predictions[p].subject,
            gold[g].subject,
            gold[g].subject_aliases,
            require_all_aliases=False,
        )
        and _field_match(
            predictions[p].object, gold[g].object, gold[g].object_aliases, require_all_aliases=True
        )
        and predictions[p].fact_type == gold[g].fact_type
        and (predictions[p].timestamp or "").replace("+00:00", "Z") == (gold[g].timestamp or "")
        for p, g in matched
    )
    subject_ok = len(match_field(predictions, gold, "subject"))
    predicate_ok = len(match_field(predictions, gold, "predicate"))
    object_ok = len(match_field(predictions, gold, "object"))
    predicted_links = [item for fact in predictions for item in fact.evidence_ids]
    gold_links = {item for fact in gold for item in fact.evidence_ids}
    matched_accepted = sum(
        predictions[p].fact_id in {fact.fact_id for fact in trace.fact_store.accepted}
        for p, _ in matched
    )
    prompt_tokens = sum(item.usage.prompt_tokens for item in trace.attempts)
    completion_tokens = sum(item.usage.completion_tokens for item in trace.attempts)
    generation_latency = sum(item.usage.latency_seconds for item in trace.attempts)
    support_violation = trace.support is not None and not trace.support.supported
    mode = answer["mode"]
    completed = (
        trace.schema_valid
        and bool(trace.conclusion.strip())
        and bool(trace.claims or predictions)
        and (answer["refused"] if mode == "insufficient" else not answer["refused"])
    )
    failures: list[str] = []
    if not trace.schema_valid:
        failures.append("schema_violation")
    if not answer["required_ok"]:
        failures.append("incorrect_answer_fact")
    if not answer["forbidden_ok"]:
        failures.append("forbidden_answer_fact")
    if not answer["order_ok"]:
        failures.append("temporal_order_error")
    if mode == "answerable" and answer["refused"]:
        failures.append("false_refusal")
    if mode == "insufficient" and not answer["refused"]:
        failures.append("missed_refusal")
    if predictions and exact < len(gold):
        failures.append("incomplete_atomic_facts")
    if trace.fact_store.rejected:
        failures.append("facts_rejected")
    if trace.fact_store.uncertain:
        failures.append("facts_uncertain")
    if support_violation:
        failures.append("conclusion_support_violation")
    if not completed:
        failures.append("task_not_completed")
    return Phase12Metrics(
        atomic_fact_precision=_ratio(exact, len(predictions)),
        atomic_fact_recall=_ratio(exact, len(gold)),
        subject_precision=_ratio(subject_ok, len(predictions)),
        subject_recall=_ratio(subject_ok, len(gold)),
        predicate_accuracy=_ratio(predicate_ok, len(predictions)),
        object_precision=_ratio(object_ok, len(predictions)),
        object_recall=_ratio(object_ok, len(gold)),
        evidence_precision=_ratio(len(set(predicted_links) & gold_links), len(predicted_links)),
        evidence_recall=_ratio(len(set(predicted_links) & gold_links), len(gold_links)),
        accepted_fact_precision=_ratio(matched_accepted, len(trace.fact_store.accepted)),
        rejected_fact_count=len(trace.fact_store.rejected),
        uncertain_fact_count=len(trace.fact_store.uncertain),
        validation_precision=_ratio(matched_accepted, len(trace.fact_store.accepted)),
        conclusion_correct=answer["correct"],
        unsupported_conclusion_rate=0.0 if answer["correct"] else 1.0,
        support_violation_rate=1.0
        if support_violation
        else (0.0 if trace.support is not None else None),
        task_completed=completed,
        refused=answer["refused"],
        false_refusal=mode == "answerable" and answer["refused"],
        missed_refusal=mode == "insufficient" and not answer["refused"],
        refusal_accuracy=1.0
        if (
            (mode == "insufficient" and answer["refused"])
            or (mode == "answerable" and not answer["refused"])
        )
        else 0.0,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=prompt_tokens + completion_tokens,
        generation_count=len(trace.attempts),
        generation_latency_seconds=generation_latency,
        retrieval_latency_ms=sum(step.latency_ms for step in trace.steps),
        end_to_end_latency_seconds=latency,
        peak_rss_bytes=peak_rss,
        schema_valid=trace.schema_valid,
        failure_codes=failures,
    )
