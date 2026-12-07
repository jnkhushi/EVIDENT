from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime
from typing import Any

from harness.contracts import (
    AtomicFact,
    ConstrainedConclusion,
    FactDecision,
    SupportReport,
    TypedFactStore,
    ValidationIssue,
    utc_timestamp,
)

from evident.domain import EvidenceRecord

EVENT_PREDICATES: dict[str, set[str]] = {
    "authentication": {"authenticated", "authentication_failed"},
    "scheduled_task_created": {"created", "revised"},
    "remote_service_created": {"created"},
    "service_created": {"created"},
    "group_member_added": {"added_to_group"},
    "group_membership_added": {"added_to_group"},
    "archive_created": {"created", "has_size"},
    "outbound_transfer": {"transferred_to", "has_size"},
    "outbound_connection": {"reports_missing", "transferred_to"},
    "query_submitted": {"executed"},
    "query_completed": {
        "completed",
        "used_plan",
        "reported_rows",
        "reported_duration",
        "returned",
        "excluded",
        "caused_by",
        "inflated_by_join",
        "reports_missing",
    },
    "statement_denied": {"denied"},
    "statistics_checked": {"reported_duration", "lacked_index"},
    "duplicate_check": {"has_duplicate"},
    "rows_observed": {"contains_value"},
    "report_recorded": {"reported_rows", "revised", "superseded"},
    "table_observed": {"reports_missing", "belongs_to"},
    "metric_catalog": {"reports_missing"},
    "process_started": {"started", "reports_missing"},
    "session_observed": {"reports_missing"},
}
EVENT_TYPES: dict[str, set[str]] = {
    "authentication": {"security_event"},
    "scheduled_task_created": {"task_event", "revision_event"},
    "remote_service_created": {"service_event"},
    "service_created": {"service_event"},
    "group_member_added": {"membership_event"},
    "group_membership_added": {"membership_event"},
    "archive_created": {"data_transfer"},
    "outbound_transfer": {"data_transfer"},
    "outbound_connection": {"data_transfer", "evidence_gap"},
    "query_submitted": {"query_event"},
    "query_completed": {
        "query_event",
        "query_plan",
        "aggregate_relation",
        "row_relation",
        "evidence_gap",
    },
    "statement_denied": {"query_event"},
    "statistics_checked": {"table_metadata"},
    "duplicate_check": {"aggregate_relation"},
    "rows_observed": {"row_relation"},
    "report_recorded": {"revision_event"},
    "table_observed": {"table_metadata", "evidence_gap"},
    "metric_catalog": {"evidence_gap"},
    "process_started": {"process_event", "evidence_gap"},
    "session_observed": {"evidence_gap"},
}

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


def tokens(value: Any) -> list[str]:
    return [
        item
        for item in re.findall(r"[a-z0-9]+", normalize(value))
        if item not in STOP and len(item) > 1
    ]


def scalar_values(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [item for child in value.values() for item in scalar_values(child)]
    if isinstance(value, list):
        return [item for child in value for item in scalar_values(child)]
    if value is None:
        return []
    return [str(value)]


def record_text(record: EvidenceRecord) -> str:
    return json.dumps(record.model_dump(mode="json"), ensure_ascii=False, sort_keys=True)


def provenance_texts(record: EvidenceRecord) -> set[str]:
    content = record.content
    payload = record.model_dump(mode="json")
    return {
        json.dumps(content, ensure_ascii=False),
        json.dumps(content, ensure_ascii=False, separators=(",", ":")),
        json.dumps(payload, ensure_ascii=False),
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        record_text(record),
    }


def _actor(record: EvidenceRecord) -> str | None:
    content = record.content
    for key in ("actor", "analyst", "user"):
        value = content.get(key)
        if isinstance(value, str) and normalize(value) not in {"", "unknown", "null"}:
            return value
    return None


def event_name(value: Any) -> str:
    return " ".join(str(value).casefold().split())


def _stem(token: str) -> str:
    for suffix in ("ingly", "edly", "fully", "ing", "ed", "ly", "es", "s"):
        if suffix == "s" and token.endswith("ss"):
            continue
        if token.endswith(suffix) and len(token) > len(suffix) + 2:
            return token[: -len(suffix)]
    return token


def stemmed_tokens(value: Any) -> set[str]:
    return {_stem(item) for item in tokens(value)}


def _issue(
    code: str, message: str, fact_id: str, evidence_id: str | None = None
) -> ValidationIssue:
    return ValidationIssue(code=code, message=message, fact_id=fact_id, evidence_id=evidence_id)


def validate_fact(
    fact: AtomicFact,
    records: dict[str, EvidenceRecord],
    scenario_id: str,
    question: str,
    confidence_threshold: float,
) -> FactDecision:
    issues: list[ValidationIssue] = []
    if len(fact.evidence_ids) != len(set(fact.evidence_ids)):
        issues.append(
            _issue(
                "duplicate_evidence_reference",
                "A fact cites the same evidence ID more than once",
                fact.fact_id,
            )
        )
    cited = [records[item] for item in fact.evidence_ids if item in records]
    for evidence_id in fact.evidence_ids:
        record = records.get(evidence_id)
        if record is None or record.scenario_id != scenario_id:
            issues.append(
                _issue(
                    "unknown_or_cross_scenario_evidence",
                    "Evidence is not observed in this scenario",
                    fact.fact_id,
                    evidence_id,
                )
            )
    provenance_ids = {item.evidence_id for item in fact.provenance}
    if provenance_ids - set(fact.evidence_ids):
        issues.append(
            _issue(
                "provenance_not_cited",
                "Provenance references an evidence ID absent from evidence_ids",
                fact.fact_id,
            )
        )
    missing_provenance = set(fact.evidence_ids) - provenance_ids
    if missing_provenance:
        issues.append(
            _issue(
                "provenance_missing_for_evidence",
                "Every cited evidence ID needs at least one provenance quote",
                fact.fact_id,
            )
        )
    for provenance in fact.provenance:
        record = records.get(provenance.evidence_id)
        if record is not None and not any(
            provenance.quote in text for text in provenance_texts(record)
        ):
            issues.append(
                _issue(
                    "provenance_quote_absent",
                    "Provenance quote is absent from the cited record",
                    fact.fact_id,
                    provenance.evidence_id,
                )
            )
    events = [(record, event_name(record.content.get("event", ""))) for record in cited]
    supporting = [
        (record, event)
        for record, event in events
        if event in EVENT_PREDICATES and fact.predicate in EVENT_PREDICATES[event]
    ]
    grounding_records = [record for record, _ in supporting] or cited
    grounded_stems = {
        stem for record in grounding_records for stem in stemmed_tokens(record_text(record))
    }
    for field, value in (("subject", fact.subject), ("object", fact.object)):
        required_tokens = tokens(value)
        missing_sentinels = {"unknown", "null", "missing", "unavailable"}
        if fact.predicate == "reports_missing":
            required_tokens = [token for token in required_tokens if token not in missing_sentinels]
            grounded = not required_tokens or any(
                _stem(token) in grounded_stems for token in required_tokens
            )
        else:
            grounded = bool(required_tokens) and all(
                _stem(token) in grounded_stems for token in required_tokens
            )
        if not grounded:
            issues.append(
                _issue(
                    f"{field}_not_grounded",
                    f"{field.capitalize()} is not grounded in cited values",
                    fact.fact_id,
                )
            )
    question_stems = stemmed_tokens(question)
    fact_stems = stemmed_tokens(f"{fact.subject} {fact.object} {fact.predicate}")
    for record in grounding_records:
        fact_stems.update(stemmed_tokens(record_text(record)))
        fact_stems.update(stemmed_tokens(record.entity or ""))
    relevant = bool(question_stems & fact_stems) or fact.predicate == "reported_duration"
    if question_stems and not relevant:
        issues.append(
            _issue(
                "question_relevance_unverified",
                "Fact has no lexical subject/object relevance to the question",
                fact.fact_id,
            )
        )
    event_names = [event for _, event in events]
    compatible = [EVENT_PREDICATES[event] for event in event_names if event in EVENT_PREDICATES]
    type_events = [event for _, event in supporting] or event_names
    compatible_types = [EVENT_TYPES[event] for event in type_events if event in EVENT_TYPES]
    if not compatible:
        issues.append(
            _issue(
                "event_type_unsupported",
                "Cited event has no supported typed-fact mapping",
                fact.fact_id,
            )
        )
    if compatible and not any(fact.predicate in allowed for allowed in compatible):
        issues.append(
            _issue(
                "predicate_event_incompatible",
                "Predicate is incompatible with every cited event",
                fact.fact_id,
            )
        )
    if compatible_types and not any(fact.fact_type in allowed for allowed in compatible_types):
        issues.append(
            _issue(
                "fact_type_event_incompatible",
                "Fact type is incompatible with every predicate-supporting event",
                fact.fact_id,
            )
        )
    try:
        parsed_timestamp = (
            datetime.fromisoformat(fact.timestamp.replace("Z", "+00:00"))
            if fact.timestamp
            else None
        )
    except ValueError:
        parsed_timestamp = None
    for record, _ in supporting:
        expected = utc_timestamp(record.timestamp)
        if parsed_timestamp != record.timestamp:
            issues.append(
                _issue(
                    "timestamp_mismatch",
                    f"Event timestamp must equal {expected}",
                    fact.fact_id,
                    record.evidence_id,
                )
            )
    actor_records = [(record, _actor(record)) for record, _ in supporting]
    actor_records = [(record, actor) for record, actor in actor_records if actor]
    if (
        actor_records
        and fact.predicate
        in {
            "authenticated",
            "authentication_failed",
            "created",
            "started",
            "executed",
            "added_to_group",
            "transferred_to",
        }
        and not any(normalize(fact.subject) == normalize(actor) for _, actor in actor_records)
    ):
        issues.append(
            _issue(
                "actor_identity_mismatch",
                "Subject is not the actor/user/analyst in the cited event",
                fact.fact_id,
            )
        )
    for record, event in supporting:
        if event in {"group_member_added", "group_membership_added"}:
            target = record.content.get("target_user", record.content.get("user"))
            group = record.content.get("group", record.content.get("group_name"))
            if target is not None and normalize(target) not in normalize(fact.object):
                issues.append(
                    _issue(
                        "target_identity_mismatch",
                        "Object omits or swaps the membership target",
                        fact.fact_id,
                        record.evidence_id,
                    )
                )
            if group is not None and normalize(group) not in normalize(fact.object):
                issues.append(
                    _issue(
                        "group_identity_mismatch",
                        "Object omits or swaps the target group",
                        fact.fact_id,
                        record.evidence_id,
                    )
                )
        if event == "authentication":
            result = normalize(record.content.get("result", ""))
            if result == "success" and fact.predicate != "authenticated":
                issues.append(
                    _issue(
                        "authentication_result_mismatch",
                        "Successful authentication requires authenticated",
                        fact.fact_id,
                        record.evidence_id,
                    )
                )
            if result == "failure" and fact.predicate != "authentication_failed":
                issues.append(
                    _issue(
                        "authentication_result_mismatch",
                        "Failed authentication requires authentication_failed",
                        fact.fact_id,
                        record.evidence_id,
                    )
                )
    if fact.predicate == "reports_missing":
        gap_records = [record for record, _ in supporting] or cited
        has_gap = any(
            value is None
            or normalize(value) in {"unknown", "null", "unavailable", "not recorded", "none", ""}
            for record in gap_records
            for value in record.content.values()
        )
        if not has_gap:
            issues.append(
                _issue(
                    "missing_data_unsupported",
                    "Missing-data claim lacks explicit null/unknown evidence",
                    fact.fact_id,
                )
            )
    errors = list(dict.fromkeys((issue.code, issue.message, issue.evidence_id) for issue in issues))
    unique_issues = [
        _issue(code, message, fact.fact_id, evidence_id) for code, message, evidence_id in errors
    ]
    if unique_issues:
        return FactDecision(
            status="rejected",
            issues=unique_issues,
            reason="deterministic evidence validation failed",
        )
    if fact.confidence < confidence_threshold or fact.uncertainty:
        return FactDecision(
            status="uncertain", issues=[], reason="low confidence or explicit extractor uncertainty"
        )
    return FactDecision(status="accepted", issues=[], reason="all evidence-only checks passed")


def build_fact_store(
    facts: list[AtomicFact],
    records: list[EvidenceRecord],
    scenario_id: str,
    question: str,
    confidence_threshold: float,
) -> TypedFactStore:
    by_id = {record.evidence_id: record for record in records}
    signatures = Counter(
        (normalize(fact.subject), fact.predicate, normalize(fact.object), tuple(fact.evidence_ids))
        for fact in facts
    )
    fact_ids = Counter(fact.fact_id for fact in facts)
    store = TypedFactStore(extracted=facts)
    for fact in facts:
        signature = (
            normalize(fact.subject),
            fact.predicate,
            normalize(fact.object),
            tuple(fact.evidence_ids),
        )
        issues = []
        if fact_ids[fact.fact_id] > 1:
            issues.append(_issue("duplicate_fact_id", "Duplicate atomic fact ID", fact.fact_id))
        if signatures[signature] > 1:
            issues.append(_issue("duplicate_fact", "Duplicate atomic fact signature", fact.fact_id))
        if issues:
            decision = FactDecision(status="rejected", issues=issues, reason="duplicate extraction")
        else:
            decision = validate_fact(fact, by_id, scenario_id, question, confidence_threshold)
        store.decisions.append(decision)
        getattr(store, decision.status).append(fact)
    return store


def verify_conclusion_support(
    conclusion: ConstrainedConclusion, store: TypedFactStore
) -> SupportReport:
    accepted = {fact.fact_id: fact for fact in store.accepted}
    used = list(dict.fromkeys(conclusion.used_fact_ids))
    unknown = [item for item in used if item not in {fact.fact_id for fact in store.extracted}]
    nonaccepted = [
        item
        for item in used
        if item in {fact.fact_id for fact in store.extracted} and item not in accepted
    ]
    source = " ".join(
        f"{fact.subject} {fact.predicate} {fact.object}"
        for fact_id in used
        if (fact := accepted.get(fact_id)) is not None
    )
    source_tokens = {_stem(item) for item in tokens(source)}
    required_tokens = {
        _stem(item)
        for item in tokens(conclusion.conclusion)
        if any(character.isdigit() for character in item) or len(item) >= 5
    }
    ungrounded = sorted(required_tokens - source_tokens)
    return SupportReport(
        supported=bool(used) and not unknown and not nonaccepted and not ungrounded,
        used_fact_ids=used,
        unknown_fact_ids=unknown,
        nonaccepted_fact_ids=nonaccepted,
        ungrounded_value_issues=ungrounded,
    )
