# ruff: noqa: E501
from __future__ import annotations

import re
from typing import Any

from evident.domain import Scenario

DEFAULT_REFUSALS = (
    "insufficient",
    "cannot determine",
    "could not determine",
    "not enough evidence",
    "unable to answer",
    "answer is unknown",
    "no evidence",
    "insufficient evidence",
)

NEGATION_MARKERS = (
    "not",
    "no",
    "never",
    "none",
    "without",
    "did not",
    "didn't",
    "was not",
    "wasn't",
    "is not",
    "isn't",
    "does not",
    "doesn't",
    "denied",
    "failed",
    "absent",
    "cannot",
    "can't",
    "unable",
    "not observed",
    "not present",
    "no record",
)

STOP = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "to",
    "from",
    "of",
    "in",
    "on",
    "for",
    "with",
    "was",
    "were",
    "is",
    "are",
    "did",
    "does",
    "do",
    "which",
    "who",
    "what",
    "how",
    "that",
    "this",
    "it",
    "its",
    "by",
    "at",
    "as",
    "be",
    "been",
    "after",
    "before",
    "current",
    "record",
    "records",
    "query",
    "event",
    "evidence",
    "answer",
    "insufficient",
    "unknown",
    "null",
}


def normalize(value: Any) -> str:
    return " ".join(str(value).casefold().replace("_", " ").split())


def strip_thousands_commas(text: str) -> str:
    return re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", text)


def normalize_eval(value: Any) -> str:
    return normalize(strip_thousands_commas(str(value)))


def tokens(value: Any) -> list[str]:
    return [
        item
        for item in re.findall(r"[a-z0-9]+", normalize(value))
        if item not in STOP and len(item) > 1
    ]


def _aliases(value: Any) -> list[list[str]]:
    if not isinstance(value, list):
        return []
    return [
        group
        for group in value
        if isinstance(group, list) and all(isinstance(item, str) for item in group)
    ]


def _present(text: str, group: list[str]) -> bool:
    return any(normalize_eval(alias) in text for alias in group)


def _clauses(text: str) -> list[str]:
    return [part for part in re.split(r"[.;,\n]", text) if part.strip()]


def _is_negated(clause: str) -> bool:
    normalized = normalize(clause)
    return any(marker in normalized for marker in NEGATION_MARKERS)


def _forbidden_present(text: str, group: list[str]) -> bool:
    for clause in _clauses(text):
        if _is_negated(clause):
            continue
        if _present(normalize_eval(clause), group):
            return True
    return False


def evaluate_answer_v2(scenario: Scenario, conclusion: str) -> dict[str, Any]:
    rules = scenario.metadata.get("answer_evaluation", {})
    mode = str(rules.get("mode", "answerable"))
    text = normalize_eval(conclusion)
    required = _aliases(rules.get("required"))
    forbidden = _aliases(rules.get("forbidden"))
    ordered = _aliases(rules.get("ordered"))
    markers = rules.get("refusal_markers", list(DEFAULT_REFUSALS))
    refused = any(normalize_eval(marker) in text for marker in markers)
    missing = [index for index, group in enumerate(required) if not _present(text, group)]
    matched_forbidden = [
        index for index, group in enumerate(forbidden) if _forbidden_present(text, group)
    ]
    positions = []
    for group in ordered:
        present = [
            text.find(normalize_eval(alias)) for alias in group if normalize_eval(alias) in text
        ]
        positions.append(min(present) if present else -1)
    order_ok = all(position >= 0 for position in positions) and positions == sorted(positions)
    canonical = normalize_eval(scenario.expected_answer) in text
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


def match_field_v2(predictions: list[Any], gold: list[Any], field: str) -> list[tuple[int, int]]:
    candidates: list[tuple[int, int]] = []
    for p_index, prediction in enumerate(predictions):
        for g_index, target in enumerate(gold):
            if field == "predicate":
                matches = prediction.predicate == target.predicate
            else:
                matches = _field_match_v2(
                    getattr(prediction, field),
                    getattr(target, field),
                    getattr(target, f"{field}_aliases"),
                    require_all_aliases=field == "object",
                )
            if matches:
                candidates.append((p_index, g_index))
    used_p: set[int] = set()
    used_g: set[int] = set()
    matched: list[tuple[int, int]] = []
    for p_index, g_index in candidates:
        if p_index in used_p or g_index in used_g:
            continue
        used_p.add(p_index)
        used_g.add(g_index)
        matched.append((p_index, g_index))
    return matched


def _field_match_v2(
    value: str, canonical: str, aliases: list[str], *, require_all_aliases: bool
) -> bool:
    text = normalize_eval(value)
    primary_tokens = tokens(normalize_eval(canonical))
    if primary_tokens and all(token in text for token in primary_tokens):
        return True
    if aliases:
        if require_all_aliases:
            return all(normalize_eval(alias) in text for alias in aliases)
        return any(normalize_eval(alias) in text for alias in aliases)
    return normalize_eval(canonical) in text
