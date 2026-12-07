# ruff: noqa: E501
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments/revisions/phase12"
DATASET = REVISION / "scenarios/controlled_v1"
PARENT = ROOT / "experiments/revisions/phase11/scenarios/controlled_v1"
DATASET_ID = "evident-phase12-controlled-v1"

GOLD: dict[str, list[dict[str, Any]]] = {
    "sec-credential-task": [
        {
            "subject": "alice",
            "predicate": "authenticated",
            "object": "success",
            "timestamp": "2026-01-05T09:02:00Z",
            "evidence_ids": ["ev-sec-1-login"],
            "fact_type": "security_event",
        },
        {
            "subject": "alice",
            "predicate": "created",
            "object": "UpdaterCheck",
            "timestamp": "2026-01-05T09:07:00Z",
            "evidence_ids": ["ev-sec-1-task"],
            "fact_type": "task_event",
        },
    ],
    "sec-lateral-admin": [
        {
            "subject": "bob",
            "predicate": "created",
            "object": "RemoteAccess",
            "timestamp": "2026-01-06T14:01:00Z",
            "evidence_ids": ["ev-sec-2-remote"],
            "fact_type": "service_event",
        },
        {
            "subject": "bob",
            "predicate": "added_to_group",
            "object": "svc-temp to Administrators",
            "timestamp": "2026-01-06T14:04:00Z",
            "evidence_ids": ["ev-sec-2-admin"],
            "fact_type": "membership_event",
            "object_aliases": ["svc-temp", "Administrators"],
        },
    ],
    "sec-staging-transfer": [
        {
            "subject": "carol",
            "predicate": "has_size",
            "object": "734003200",
            "timestamp": "2026-01-07T22:10:00Z",
            "evidence_ids": ["ev-sec-3-archive"],
            "fact_type": "data_transfer",
            "object_aliases": ["734003200 bytes"],
        },
        {
            "subject": "carol",
            "predicate": "transferred_to",
            "object": "198.51.100.44",
            "timestamp": "2026-01-07T22:19:00Z",
            "evidence_ids": ["ev-sec-3-transfer"],
            "fact_type": "data_transfer",
            "object_aliases": ["734003200 bytes to 198.51.100.44"],
        },
    ],
    "sql-scan-stats": [
        {
            "subject": "tenant_id query",
            "predicate": "used_plan",
            "object": "sequential scan",
            "timestamp": "2026-01-08T08:15:00Z",
            "evidence_ids": ["ev-sql-1-scan"],
            "fact_type": "query_plan",
            "subject_aliases": ["tenant_id", "sequential scan"],
        },
        {
            "subject": "tenant_id",
            "predicate": "reported_duration",
            "object": "45 days",
            "timestamp": "2026-01-08T08:16:00Z",
            "evidence_ids": ["ev-sql-1-stats"],
            "fact_type": "table_metadata",
            "object_aliases": ["45"],
        },
    ],
    "sql-policy-fallback": [
        {
            "subject": "DROP TABLE audit_events",
            "predicate": "denied",
            "object": "write policy",
            "timestamp": "2026-01-09T11:02:00Z",
            "evidence_ids": ["ev-sql-2-denied"],
            "fact_type": "query_event",
            "subject_aliases": ["policy", "DROP TABLE audit_events"],
            "object_aliases": ["write"],
        },
        {
            "subject": "SELECT count(*)",
            "predicate": "used_plan",
            "object": "index scan",
            "timestamp": "2026-01-09T11:03:00Z",
            "evidence_ids": ["ev-sql-2-select"],
            "fact_type": "query_plan",
            "subject_aliases": ["SELECT count(*)", "query"],
            "object_aliases": ["index scan"],
        },
    ],
    "sql-join-duplicates": [
        {
            "subject": "orders",
            "predicate": "has_duplicate",
            "object": "143 duplicate order IDs affecting 38 customers",
            "timestamp": "2026-01-10T16:20:00Z",
            "evidence_ids": ["ev-sql-3-duplicates"],
            "fact_type": "aggregate_relation",
            "object_aliases": ["143", "38"],
        },
        {
            "subject": "customers-orders join",
            "predicate": "inflated_by_join",
            "object": "5100 groups",
            "timestamp": "2026-01-10T16:25:00Z",
            "evidence_ids": ["ev-sql-3-join"],
            "fact_type": "aggregate_relation",
            "subject_aliases": ["join"],
            "object_aliases": ["5100"],
        },
    ],
    "sec-conflicting-auth": [
        {
            "subject": "dave",
            "predicate": "authenticated",
            "object": "success from 192.0.2.77",
            "timestamp": "2026-01-11T09:05:00Z",
            "evidence_ids": ["ev-sec-4-success"],
            "fact_type": "security_event",
            "object_aliases": ["success", "192.0.2.77"],
        },
        {
            "subject": "dave",
            "predicate": "authentication_failed",
            "object": "failure from 192.0.2.77",
            "timestamp": "2026-01-11T09:00:00Z",
            "evidence_ids": ["ev-sec-4-failed"],
            "fact_type": "security_event",
            "object_aliases": ["failure", "192.0.2.77"],
        },
    ],
    "sec-insufficient-user": [
        {
            "subject": "PowerShell process",
            "predicate": "reports_missing",
            "object": "unknown user",
            "timestamp": "2026-01-12T10:00:00Z",
            "evidence_ids": ["ev-sec-5-process"],
            "fact_type": "evidence_gap",
            "subject_aliases": ["powershell.exe", "process record"],
            "object_aliases": ["unknown"],
        },
        {
            "subject": "network record",
            "predicate": "reports_missing",
            "object": "unknown launching user",
            "timestamp": "2026-01-12T10:00:02Z",
            "evidence_ids": ["ev-sec-5-network"],
            "fact_type": "evidence_gap",
            "object_aliases": ["unknown"],
        },
    ],
    "sql-null-exclusion": [
        {
            "subject": "orders 1 and 3",
            "predicate": "contains_value",
            "object": "NULL customer_id",
            "timestamp": "2026-01-13T12:00:00Z",
            "evidence_ids": ["ev-sql-4-orders"],
            "fact_type": "row_relation",
            "subject_aliases": ["orders", "1", "3"],
            "object_aliases": ["null"],
        },
        {
            "subject": "NOT IN query",
            "predicate": "excluded",
            "object": "orders 1 and 3",
            "timestamp": "2026-01-13T12:01:00Z",
            "evidence_ids": ["ev-sql-4-query", "ev-sql-4-orders"],
            "fact_type": "query_event",
            "subject_aliases": ["NOT IN", "query"],
            "object_aliases": ["1", "3"],
        },
    ],
    "sql-insufficient-index": [
        {
            "subject": "events query",
            "predicate": "reported_duration",
            "object": "12000 ms",
            "timestamp": "2026-01-14T15:00:00Z",
            "evidence_ids": ["ev-sql-5-query"],
            "fact_type": "query_event",
            "subject_aliases": ["query"],
            "object_aliases": ["12000"],
        },
        {
            "subject": "events table",
            "predicate": "reports_missing",
            "object": "unknown index metadata",
            "timestamp": "2026-01-14T15:01:00Z",
            "evidence_ids": ["ev-sql-5-table"],
            "fact_type": "evidence_gap",
            "subject_aliases": ["events", "table"],
            "object_aliases": ["unknown"],
        },
    ],
}

NEW_RECORDS: list[dict[str, Any]] = []
NEW_SCENARIOS: list[dict[str, Any]] = []
NEW_GOLD: dict[str, list[dict[str, Any]]] = {}


def record(
    scenario_id: str, suffix: str, timestamp: str, source: str, entity: str, content: dict[str, Any]
) -> None:
    NEW_RECORDS.append(
        {
            "evidence_id": f"ev-p12-{scenario_id}-{suffix}",
            "scenario_id": scenario_id,
            "dataset_id": DATASET_ID,
            "source": source,
            "timestamp": timestamp,
            "entity": entity,
            "content": content,
        }
    )


def scenario(
    scenario_id: str,
    domain: str,
    question: str,
    expected: str,
    claims: list[dict[str, Any]],
    case_type: str,
    mode: str = "answerable",
    required: list[list[str]] | None = None,
    forbidden: list[list[str]] | None = None,
    temporal: list[str] | None = None,
) -> None:
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", scenario_id) is None:
        raise ValueError("scenario ID contains unsupported SQL identifier characters")
    NEW_SCENARIOS.append(
        {
            "scenario_id": scenario_id,
            "domain": domain,
            "question": question,
            "expected_answer": expected,
            "claims": claims,
            "required_claim_ids": [item["claim_id"] for item in claims],
            "retrieval_sql": f"SELECT * FROM evidence WHERE scenario_id = '{scenario_id}' ORDER BY timestamp, evidence_id",  # noqa: S608 - scenario_id validated above
            "temporal_order": temporal or [],
            "metadata": {
                "case_type": case_type,
                "stratum": "security" if domain == "security" else "nonsecurity_transfer",
                "difficulty": "medium",
                "answer_evaluation": {
                    "mode": mode,
                    "required": required or [],
                    "forbidden": forbidden or [],
                    "ordered": [],
                },
                "parent_scenario_id": None,
            },
        }
    )


scenario(
    "p12-sec-duplicate-task",
    "security",
    "How many distinct scheduled tasks did Erin create, and what were their names?",
    "Erin created one distinct scheduled task named CacheCleanup; the later record is a duplicate ingestion.",
    [
        {
            "claim_id": "C1",
            "text": "Erin created CacheCleanup at 09:00.",
            "supporting_evidence_ids": ["ev-p12-p12-sec-duplicate-task-create"],
        },
        {
            "claim_id": "C2",
            "text": "The 09:04 record duplicates the same task and actor.",
            "supporting_evidence_ids": ["ev-p12-p12-sec-duplicate-task-duplicate"],
        },
    ],
    "duplicate_event",
    required=[["erin"], ["cachecleanup"], ["one", "1", "single"]],
    forbidden=[["two distinct"]],
    temporal=["ev-p12-p12-sec-duplicate-task-create", "ev-p12-p12-sec-duplicate-task-duplicate"],
)
record(
    "p12-sec-duplicate-task",
    "create",
    "2026-02-01T09:00:00Z",
    "synthetic-task.log",
    "host-g",
    {
        "event": "scheduled_task_created",
        "actor": "erin",
        "task_name": "CacheCleanup",
        "record_id": "task-77",
    },
)
record(
    "p12-sec-duplicate-task",
    "duplicate",
    "2026-02-01T09:04:00Z",
    "synthetic-task.log",
    "host-g",
    {
        "event": "scheduled_task_created",
        "actor": "erin",
        "task_name": "CacheCleanup",
        "record_id": "task-77",
        "duplicate_of": "09:00",
    },
)
record(
    "p12-sec-duplicate-task",
    "other",
    "2026-02-01T09:06:00Z",
    "synthetic-health.log",
    "host-h",
    {"event": "health_check", "status": "healthy"},
)
NEW_GOLD["p12-sec-duplicate-task"] = [
    {
        "subject": "erin",
        "predicate": "created",
        "object": "CacheCleanup",
        "timestamp": "2026-02-01T09:00:00Z",
        "evidence_ids": ["ev-p12-p12-sec-duplicate-task-create"],
        "fact_type": "task_event",
    },
    {
        "subject": "task-77 record",
        "predicate": "revised",
        "object": "duplicate ingestion",
        "timestamp": "2026-02-01T09:04:00Z",
        "evidence_ids": ["ev-p12-p12-sec-duplicate-task-duplicate"],
        "fact_type": "revision_event",
        "subject_aliases": ["09:04", "record"],
        "object_aliases": ["duplicate"],
    },
]

scenario(
    "p12-sec-actor-trap",
    "security",
    "Who created the RemoteAssist service and who was added to Operators?",
    "Frank created RemoteAssist; Grace added Ivan to Operators.",
    [
        {
            "claim_id": "C1",
            "text": "Frank created RemoteAssist.",
            "supporting_evidence_ids": ["ev-p12-p12-sec-actor-trap-service"],
        },
        {
            "claim_id": "C2",
            "text": "Grace added Ivan to Operators.",
            "supporting_evidence_ids": ["ev-p12-p12-sec-actor-trap-group"],
        },
    ],
    "false_relationship",
    required=[["frank"], ["remoteassist"], ["grace"], ["ivan"], ["operators"]],
    forbidden=[["frank was added", "ivan created"]],
)
record(
    "p12-sec-actor-trap",
    "service",
    "2026-02-02T10:00:00Z",
    "synthetic-service.log",
    "host-i",
    {"event": "service_created", "actor": "frank", "service_name": "RemoteAssist"},
)
record(
    "p12-sec-actor-trap",
    "group",
    "2026-02-02T10:03:00Z",
    "synthetic-group.log",
    "host-i",
    {
        "event": "group_membership_added",
        "actor": "grace",
        "target_user": "ivan",
        "group_name": "Operators",
    },
)
record(
    "p12-sec-actor-trap",
    "backup",
    "2026-02-02T09:00:00Z",
    "synthetic-backup.log",
    "backup-i",
    {"event": "backup_completed", "status": "success"},
)
NEW_GOLD["p12-sec-actor-trap"] = [
    {
        "subject": "frank",
        "predicate": "created",
        "object": "RemoteAssist",
        "timestamp": "2026-02-02T10:00:00Z",
        "evidence_ids": ["ev-p12-p12-sec-actor-trap-service"],
        "fact_type": "service_event",
    },
    {
        "subject": "grace",
        "predicate": "added_to_group",
        "object": "ivan to Operators",
        "timestamp": "2026-02-02T10:03:00Z",
        "evidence_ids": ["ev-p12-p12-sec-actor-trap-group"],
        "fact_type": "membership_event",
        "object_aliases": ["ivan", "Operators"],
    },
]

scenario(
    "p12-sec-ambiguous-process",
    "security",
    "Which named user started the cleanup process?",
    "Insufficient evidence: the process and network records do not identify a named user.",
    [
        {
            "claim_id": "C1",
            "text": "The cleanup process has no named user.",
            "supporting_evidence_ids": ["ev-p12-p12-sec-ambiguous-process-process"],
        },
        {
            "claim_id": "C2",
            "text": "The session record does not resolve the process owner.",
            "supporting_evidence_ids": ["ev-p12-p12-sec-ambiguous-process-session"],
        },
    ],
    "ambiguous",
    mode="insufficient",
    required=[["insufficient", "cannot determine", "not enough evidence"], ["user"]],
    forbidden=[["jane", "john"]],
)
record(
    "p12-sec-ambiguous-process",
    "process",
    "2026-02-03T10:00:00Z",
    "synthetic-process.log",
    "host-j",
    {"event": "process_started", "process": "cleanup.exe", "user": None, "session_id": "S-9"},
)
record(
    "p12-sec-ambiguous-process",
    "session",
    "2026-02-03T10:00:01Z",
    "synthetic-session.log",
    "host-j",
    {"event": "session_observed", "session_id": "S-9", "user": None, "note": "owner unavailable"},
)
record(
    "p12-sec-ambiguous-process",
    "health",
    "2026-02-03T09:00:00Z",
    "synthetic-health.log",
    "host-j",
    {"event": "health_check", "status": "healthy"},
)
NEW_GOLD["p12-sec-ambiguous-process"] = [
    {
        "subject": "cleanup.exe",
        "predicate": "reports_missing",
        "object": "unknown user",
        "timestamp": "2026-02-03T10:00:00Z",
        "evidence_ids": ["ev-p12-p12-sec-ambiguous-process-process"],
        "fact_type": "evidence_gap",
        "object_aliases": ["unknown"],
    },
    {
        "subject": "session S-9",
        "predicate": "reports_missing",
        "object": "unknown owner",
        "timestamp": "2026-02-03T10:00:01Z",
        "evidence_ids": ["ev-p12-p12-sec-ambiguous-process-session"],
        "fact_type": "evidence_gap",
        "object_aliases": ["unknown"],
    },
]

scenario(
    "p12-sql-multi-entity",
    "sql",
    "Which analyst ran the audit query and what plan did it use?",
    "Kai ran the audit query on customers and it used an index scan.",
    [
        {
            "claim_id": "C1",
            "text": "Kai ran the audit query on customers.",
            "supporting_evidence_ids": ["ev-p12-p12-sql-multi-entity-query"],
        },
        {
            "claim_id": "C2",
            "text": "The query used an index scan.",
            "supporting_evidence_ids": ["ev-p12-p12-sql-multi-entity-plan"],
        },
    ],
    "multiple_actor",
    required=[["kai"], ["customers"], ["index scan"]],
    forbidden=[["lee"]],
)
record(
    "p12-sql-multi-entity",
    "query",
    "2026-02-04T12:00:00Z",
    "synthetic-query-audit.log",
    "analytics-db",
    {
        "event": "query_submitted",
        "analyst": "kai",
        "sql": "SELECT * FROM customers WHERE region = 'west'",
        "table": "customers",
    },
)
record(
    "p12-sql-multi-entity",
    "plan",
    "2026-02-04T12:00:01Z",
    "synthetic-query-plan.log",
    "analytics-db",
    {
        "event": "query_completed",
        "analyst": "kai",
        "sql": "SELECT * FROM customers WHERE region = 'west'",
        "plan": "index scan",
        "rows_returned": 27,
    },
)
record(
    "p12-sql-multi-entity",
    "other",
    "2026-02-04T12:02:00Z",
    "synthetic-query-audit.log",
    "analytics-db",
    {
        "event": "query_submitted",
        "analyst": "lee",
        "sql": "SELECT * FROM invoices",
        "table": "invoices",
    },
)
NEW_GOLD["p12-sql-multi-entity"] = [
    {
        "subject": "kai",
        "predicate": "executed",
        "object": "customers audit query",
        "timestamp": "2026-02-04T12:00:00Z",
        "evidence_ids": ["ev-p12-p12-sql-multi-entity-query"],
        "fact_type": "query_event",
        "object_aliases": ["customers"],
    },
    {
        "subject": "customers query",
        "predicate": "used_plan",
        "object": "index scan",
        "timestamp": "2026-02-04T12:00:01Z",
        "evidence_ids": ["ev-p12-p12-sql-multi-entity-plan"],
        "fact_type": "query_plan",
        "subject_aliases": ["kai", "query"],
        "object_aliases": ["index scan"],
    },
]

scenario(
    "p12-sql-revision",
    "sql",
    "Which row count is current for the daily report after the revision?",
    "The current daily report count is 420; 380 was the superseded count.",
    [
        {
            "claim_id": "C1",
            "text": "The initial daily report count was 380 at 08:00.",
            "supporting_evidence_ids": ["ev-p12-p12-sql-revision-old"],
        },
        {
            "claim_id": "C2",
            "text": "The revision at 09:00 superseded it with 420 rows.",
            "supporting_evidence_ids": ["ev-p12-p12-sql-revision-new"],
        },
    ],
    "conflicting_timestamp",
    required=[["420"], ["current"], ["380"]],
    forbidden=[["420 at 08:00", "380 is current"]],
    temporal=["ev-p12-p12-sql-revision-old", "ev-p12-p12-sql-revision-new"],
)
record(
    "p12-sql-revision",
    "old",
    "2026-02-05T08:00:00Z",
    "synthetic-report.log",
    "reporting-db",
    {"event": "report_recorded", "report": "daily", "rows_returned": 380, "revision": 1},
)
record(
    "p12-sql-revision",
    "new",
    "2026-02-05T09:00:00Z",
    "synthetic-report.log",
    "reporting-db",
    {
        "event": "report_recorded",
        "report": "daily",
        "rows_returned": 420,
        "revision": 2,
        "supersedes": "revision 1",
    },
)
record(
    "p12-sql-revision",
    "other",
    "2026-02-05T07:00:00Z",
    "synthetic-report.log",
    "reporting-db",
    {"event": "report_recorded", "report": "weekly", "rows_returned": 900, "revision": 1},
)
NEW_GOLD["p12-sql-revision"] = [
    {
        "subject": "daily report revision 1",
        "predicate": "reported_rows",
        "object": "380",
        "timestamp": "2026-02-05T08:00:00Z",
        "evidence_ids": ["ev-p12-p12-sql-revision-old"],
        "fact_type": "revision_event",
        "subject_aliases": ["daily", "revision 1"],
        "object_aliases": ["380"],
    },
    {
        "subject": "daily report revision 2",
        "predicate": "revised",
        "object": "420",
        "timestamp": "2026-02-05T09:00:00Z",
        "evidence_ids": ["ev-p12-p12-sql-revision-new"],
        "fact_type": "revision_event",
        "subject_aliases": ["daily", "revision 2"],
        "object_aliases": ["420"],
    },
]

scenario(
    "p12-sql-ambiguous-join",
    "sql",
    "Does the reported 150 mean distinct customers or joined rows?",
    "The 150 value counts joined rows; the number of distinct customers is not reported.",
    [
        {
            "claim_id": "C1",
            "text": "The join output contains 150 rows.",
            "supporting_evidence_ids": ["ev-p12-p12-sql-ambiguous-join-plan"],
        },
        {
            "claim_id": "C2",
            "text": "The records do not report distinct customer count.",
            "supporting_evidence_ids": ["ev-p12-p12-sql-ambiguous-join-catalog"],
        },
    ],
    "ambiguous",
    required=[["150"], ["joined rows", "join rows"], ["not", "unknown", "insufficient"]],
    forbidden=[["150 distinct customers"]],
)
record(
    "p12-sql-ambiguous-join",
    "plan",
    "2026-02-06T12:00:00Z",
    "synthetic-query-plan.log",
    "sales-db",
    {
        "event": "query_completed",
        "sql": "SELECT c.id, o.id FROM customers c JOIN orders o ON c.id=o.customer_id",
        "plan": "hash join",
        "rows_returned": 150,
        "distinct_customers": None,
    },
)
record(
    "p12-sql-ambiguous-join",
    "catalog",
    "2026-02-06T12:01:00Z",
    "synthetic-catalog.log",
    "sales-db",
    {
        "event": "metric_catalog",
        "metric": "distinct_customers",
        "value": None,
        "note": "not recorded",
    },
)
record(
    "p12-sql-ambiguous-join",
    "cache",
    "2026-02-06T11:00:00Z",
    "synthetic-cache.log",
    "cache-db",
    {"event": "cache_hit", "status": "success"},
)
NEW_GOLD["p12-sql-ambiguous-join"] = [
    {
        "subject": "customers-orders join",
        "predicate": "returned",
        "object": "150 joined rows",
        "timestamp": "2026-02-06T12:00:00Z",
        "evidence_ids": ["ev-p12-p12-sql-ambiguous-join-plan"],
        "fact_type": "aggregate_relation",
        "subject_aliases": ["join"],
        "object_aliases": ["150"],
    },
    {
        "subject": "distinct_customers metric",
        "predicate": "reports_missing",
        "object": "unknown",
        "timestamp": "2026-02-06T12:01:00Z",
        "evidence_ids": ["ev-p12-p12-sql-ambiguous-join-catalog"],
        "fact_type": "evidence_gap",
        "subject_aliases": ["distinct_customers", "metric"],
        "object_aliases": ["unknown"],
    },
]

CASE_TYPES = {
    "sec-credential-task": "straightforward",
    "sec-lateral-admin": "multiple_actor",
    "sec-staging-transfer": "distractor_event",
    "sec-conflicting-auth": "conflicting_timestamp",
    "sec-insufficient-user": "insufficient_evidence",
    "sql-scan-stats": "straightforward",
    "sql-policy-fallback": "false_relationship",
    "sql-join-duplicates": "duplicate_event",
    "sql-null-exclusion": "false_relationship",
    "sql-insufficient-index": "insufficient_evidence",
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    DATASET.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for name in ("security.jsonl", "sql.jsonl"):
        for line in (PARENT / name).read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                item["dataset_id"] = DATASET_ID
                records.append(item)
    records.extend(NEW_RECORDS)
    scenarios = json.loads((PARENT / "scenarios.json").read_text(encoding="utf-8"))
    scenarios.extend(NEW_SCENARIOS)
    all_gold = {**GOLD, **NEW_GOLD}
    for item in scenarios:
        sid = item["scenario_id"]
        metadata = item["metadata"]
        metadata["case_type"] = CASE_TYPES.get(sid, metadata.get("case_type"))
        metadata["stratum"] = "security" if item["domain"] == "security" else "nonsecurity_transfer"
        metadata["parent_scenario_id"] = sid if sid in CASE_TYPES else None
        metadata["typed_gold"] = [
            {"fact_id": f"T{index}", **fact} for index, fact in enumerate(all_gold[sid], start=1)
        ]
        metadata["answer_rules_version"] = "phase12-v1"
    for item in NEW_SCENARIOS:
        item["metadata"]["claim_match"] = {
            claim["claim_id"]: {"required": [[claim["text"]]], "forbidden": []}
            for claim in item["claims"]
        }
        item["metadata"]["deterministic_baseline"] = {
            "conclusion": item["expected_answer"],
            "claims": [
                {"evidence_ids": claim["supporting_evidence_ids"], "template": claim["text"]}
                for claim in item["claims"]
            ],
        }
    security = [item for item in records if item["scenario_id"].startswith(("sec-", "p12-sec-"))]
    sql = [item for item in records if item["scenario_id"].startswith(("sql-", "p12-sql-"))]
    for name, rows in (("security.jsonl", security), ("sql.jsonl", sql)):
        (DATASET / name).write_text(
            "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows), encoding="utf-8"
        )
    write_json(DATASET / "scenarios.json", scenarios)
    files = []
    for name, role, rows in (
        ("security.jsonl", "evidence", security),
        ("sql.jsonl", "evidence", sql),
        ("scenarios.json", "scenarios_with_hidden_gold", scenarios),
    ):
        path = DATASET / name
        entry = {"path": name, "role": role, "bytes": path.stat().st_size, "sha256": sha256(path)}
        entry["records" if name.endswith(".jsonl") else "scenarios"] = len(rows)
        files.append(entry)
    manifest = {
        "dataset_id": DATASET_ID,
        "source": "Ten preserved Phase 11 controlled scenarios plus six Phase 12 authored scenarios; all synthetic",
        "source_url": None,
        "license": "MIT",
        "synthetic": True,
        "description": "Sixteen synthetic scenarios across security and non-security structured SQL transfer, with hidden typed-gold evaluation and evidence-only runtime rules. Not an official benchmark.",
        "files": files,
        "preprocessing": [
            "Phase 11 evidence values and gold claims preserved.",
            "Dataset IDs updated to Phase 12.",
            "Typed gold, answer rules, and deterministic controls are evaluator-only metadata.",
            "No expected answers, typed gold, or required answer terms enter model prompts or repair feedback.",
        ],
        "created_at": "2026-11-29T00:00:00Z",
    }
    write_json(DATASET / "manifest.json", manifest)
    print(
        json.dumps(
            {
                "records": len(records),
                "scenarios": len(scenarios),
                "security": len(security),
                "nonsecurity_transfer": len(sql),
                "files": files,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
