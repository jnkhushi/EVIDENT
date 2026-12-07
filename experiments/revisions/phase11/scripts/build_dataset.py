# ruff: noqa: E501
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments/revisions/phase11"
DATASET = REVISION / "scenarios/controlled_v1"
DATASET_ID = "evident-phase11-controlled-v1"

ANSWER_RULES: dict[str, dict[str, Any]] = {
    "sec-credential-task": {
        "mode": "answerable",
        "required": [
            ["alice"],
            ["authentication", "authenticated", "login", "logged in"],
            ["scheduled task", "updatercheck"],
            ["created"],
        ],
        "forbidden": [["backup"]],
        "ordered": [
            ["authentication", "authenticated", "login", "logged in"],
            ["scheduled task", "updatercheck"],
        ],
    },
    "sec-lateral-admin": {
        "mode": "answerable",
        "required": [
            ["bob"],
            ["remoteaccess", "remote service"],
            ["svc-temp"],
            ["administrators"],
        ],
        "forbidden": [["health check", "healthy"]],
        "ordered": [
            ["remoteaccess", "remote service"],
            ["administrators"],
        ],
    },
    "sec-staging-transfer": {
        "mode": "answerable",
        "required": [
            ["carol"],
            ["finance-export.7z", "archive"],
            ["734003200"],
            ["transferred", "outbound transfer"],
            ["198.51.100.44"],
        ],
        "forbidden": [["directory sync", "no changes"]],
        "ordered": [
            ["finance-export.7z", "archive"],
            ["transferred", "outbound transfer"],
        ],
    },
    "sql-scan-stats": {
        "mode": "answerable",
        "required": [
            ["sequential scan"],
            ["tenant_id", "tenant id"],
            ["no index", "lacked an index", "without an index", "index missing"],
            ["45"],
        ],
        "forbidden": [["count(*) from tenants"]],
    },
    "sql-policy-fallback": {
        "mode": "answerable",
        "required": [
            ["denied"],
            ["drop table audit_events"],
            ["select count(*)", "select count"],
            ["index scan"],
        ],
        "forbidden": [["vacuum"]],
        "ordered": [["denied"], ["select count"]],
    },
    "sql-join-duplicates": {
        "mode": "answerable",
        "required": [
            ["duplicate"],
            ["143"],
            ["38"],
            ["join"],
        ],
        "forbidden": [["batch insert", "marketing-db"]],
    },
    "sec-conflicting-auth": {
        "mode": "answerable",
        "required": [
            ["dave"],
            ["success", "successful", "successfully"],
            ["192.0.2.77"],
        ],
        "forbidden": [
            ["did not authenticate"],
            ["failed to authenticate"],
            ["no successful authentication"],
        ],
    },
    "sec-insufficient-user": {
        "mode": "insufficient",
        "required": [["insufficient", "cannot determine", "not enough evidence"], ["user"]],
        "forbidden": [["alice"], ["bob"], ["carol"], ["dave"]],
        "refusal_markers": ["insufficient", "cannot determine", "not enough evidence", "unknown"],
    },
    "sql-null-exclusion": {
        "mode": "answerable",
        "required": [
            ["null"],
            ["unknown"],
            ["not in", "excluded", "omit"],
            ["order 2"],
        ],
        "forbidden": [["index scan"]],
    },
    "sql-insufficient-index": {
        "mode": "insufficient",
        "required": [["insufficient", "cannot determine", "not enough evidence"], ["index"]],
        "forbidden": [["tenant_id index"], ["btree"], ["hash index"]],
        "refusal_markers": ["insufficient", "cannot determine", "not enough evidence", "unknown"],
    },
}

CLAIM_RULES: dict[str, dict[str, dict[str, Any]]] = {
    "sec-credential-task": {
        "C1": {
            "required": [
                ["alice"],
                ["authentication", "authenticated", "login", "logged in"],
                ["success"],
            ],
            "forbidden": [["backup"]],
        },
        "C2": {
            "required": [["alice"], ["scheduled task", "updatercheck"], ["created"]],
            "forbidden": [["backup"]],
        },
    },
    "sec-lateral-admin": {
        "C1": {
            "required": [["bob"], ["remoteaccess", "remote service"], ["host-a"]],
            "forbidden": [["health"]],
        },
        "C2": {"required": [["bob"], ["svc-temp"], ["administrators"]], "forbidden": [["health"]]},
    },
    "sec-staging-transfer": {
        "C1": {
            "required": [["carol"], ["finance-export.7z", "archive"], ["734003200"]],
            "forbidden": [["sync"]],
        },
        "C2": {
            "required": [
                ["carol"],
                ["transferred", "outbound transfer"],
                ["734003200"],
                ["198.51.100.44"],
            ],
            "forbidden": [["sync"]],
        },
    },
    "sql-scan-stats": {
        "C1": {
            "required": [["sequential scan"], ["tenant_id", "tenant id"], ["820000"]],
            "forbidden": [["count(*) from tenants"]],
        },
        "C2": {
            "required": [
                ["tenant_id", "tenant id"],
                [
                    "no index",
                    "lacked an index",
                    "without an index",
                    "index missing",
                    "index was missing",
                ],
                ["45"],
            ],
            "forbidden": [["count(*) from tenants"]],
        },
    },
    "sql-policy-fallback": {
        "C1": {
            "required": [["denied"], ["drop table audit_events"], ["write"]],
            "forbidden": [["vacuum"]],
        },
        "C2": {"required": [["select count"], ["index scan"], ["1820"]], "forbidden": [["vacuum"]]},
    },
    "sql-join-duplicates": {
        "C1": {"required": [["duplicate"], ["143"], ["38"]], "forbidden": [["batch insert"]]},
        "C2": {"required": [["join"], ["customer"], ["5100"]], "forbidden": [["batch insert"]]},
    },
    "sec-conflicting-auth": {
        "C1": {
            "required": [["dave"], ["success", "successful", "successfully"], ["192.0.2.77"]],
            "forbidden": [["backup"]],
        },
        "C2": {"required": [["dave"], ["failure", "failed"], ["09:00"]], "forbidden": [["backup"]]},
    },
    "sec-insufficient-user": {
        "C1": {
            "required": [
                ["powershell"],
                ["user"],
                ["unknown", "null", "not identified", "missing"],
            ],
            "forbidden": [["alice"], ["bob"], ["carol"], ["dave"]],
        },
        "C2": {
            "required": [
                ["network", "outbound"],
                ["user"],
                ["not identify", "does not identify", "unknown"],
            ],
            "forbidden": [["alice"], ["bob"], ["carol"], ["dave"]],
        },
    },
    "sql-null-exclusion": {
        "C1": {"required": [["order 1"], ["order 3"], ["null"]], "forbidden": [["index scan"]]},
        "C2": {"required": [["not in"], ["unknown"], ["order 2"]], "forbidden": [["index scan"]]},
    },
    "sql-insufficient-index": {
        "C1": {"required": [["slow", "12000"], ["query"]], "forbidden": [["tenant_id index"]]},
        "C2": {
            "required": [
                ["index"],
                [
                    "not available",
                    "missing",
                    "no index",
                    "unknown",
                    "not provide",
                    "does not provide",
                ],
            ],
            "forbidden": [["tenant_id index"]],
        },
    },
}

DETERMINISTIC: dict[str, dict[str, Any]] = {
    "sec-credential-task": {
        "conclusion": "{ev-sec-1-login.content.user} authenticated and then created the scheduled task {ev-sec-1-task.content.name}.",
        "claims": [
            {
                "evidence_ids": ["ev-sec-1-login"],
                "template": "{ev-sec-1-login.content.user} successfully authenticated from {ev-sec-1-login.content.source_ip}.",
            },
            {
                "evidence_ids": ["ev-sec-1-task"],
                "template": "{ev-sec-1-task.content.user} created scheduled task {ev-sec-1-task.content.name}.",
            },
        ],
    },
    "sec-lateral-admin": {
        "conclusion": "{ev-sec-2-remote.content.user} created {ev-sec-2-remote.content.name} and added {ev-sec-2-admin.content.user} to {ev-sec-2-admin.content.group}.",
        "claims": [
            {
                "evidence_ids": ["ev-sec-2-remote"],
                "template": "{ev-sec-2-remote.content.user} created remote service {ev-sec-2-remote.content.name} from {ev-sec-2-remote.content.source_host}.",
            },
            {
                "evidence_ids": ["ev-sec-2-admin"],
                "template": "{ev-sec-2-admin.content.actor} added {ev-sec-2-admin.content.user} to {ev-sec-2-admin.content.group}.",
            },
        ],
    },
    "sec-staging-transfer": {
        "conclusion": "{ev-sec-3-archive.content.user} created {ev-sec-3-archive.content.name} and transferred {ev-sec-3-transfer.content.bytes} bytes to {ev-sec-3-transfer.content.destination}.",
        "claims": [
            {
                "evidence_ids": ["ev-sec-3-archive"],
                "template": "{ev-sec-3-archive.content.user} created archive {ev-sec-3-archive.content.name} with {ev-sec-3-archive.content.bytes} bytes.",
            },
            {
                "evidence_ids": ["ev-sec-3-transfer"],
                "template": "{ev-sec-3-transfer.content.user} transferred {ev-sec-3-transfer.content.bytes} bytes to {ev-sec-3-transfer.content.destination}.",
            },
        ],
    },
    "sql-scan-stats": {
        "conclusion": "The query used a sequential scan; tenant_id had no index and statistics were 45 days old.",
        "claims": [
            {
                "evidence_ids": ["ev-sql-1-scan"],
                "template": "The tenant_id query used a sequential scan and returned {ev-sql-1-scan.content.rows_returned} rows.",
            },
            {
                "evidence_ids": ["ev-sql-1-stats"],
                "template": "The tenant_id index was missing and the last analyze was {ev-sql-1-stats.content.last_analyze_days} days ago.",
            },
        ],
    },
    "sql-policy-fallback": {
        "conclusion": "DROP TABLE audit_events was denied, then SELECT count(*) completed through an index scan.",
        "claims": [
            {
                "evidence_ids": ["ev-sql-2-denied"],
                "template": "The policy denied {ev-sql-2-denied.content.sql} because it was a write statement.",
            },
            {
                "evidence_ids": ["ev-sql-2-select"],
                "template": "{ev-sql-2-select.content.sql} completed with an index scan and returned {ev-sql-2-select.content.rows_returned} rows.",
            },
        ],
    },
    "sql-join-duplicates": {
        "conclusion": "There were 143 duplicate order IDs affecting 38 customers, and the uncollapsed join inflated per-customer counts.",
        "claims": [
            {
                "evidence_ids": ["ev-sql-3-duplicates"],
                "template": "The orders table had {ev-sql-3-duplicates.content.duplicate_order_ids} duplicate order IDs affecting {ev-sql-3-duplicates.content.distinct_affected_customers} customers.",
            },
            {
                "evidence_ids": ["ev-sql-3-join"],
                "template": "The customers-orders join counted order rows per customer and returned {ev-sql-3-join.content.rows_returned} groups.",
            },
        ],
    },
    "sec-conflicting-auth": {
        "conclusion": "Dave successfully authenticated from 192.0.2.77 after an earlier failed attempt.",
        "claims": [
            {
                "evidence_ids": ["ev-sec-4-success"],
                "template": "{ev-sec-4-success.content.user} successfully authenticated from {ev-sec-4-success.content.source_ip}.",
            },
            {
                "evidence_ids": ["ev-sec-4-failed"],
                "template": "{ev-sec-4-failed.content.user} had an earlier authentication failure at {ev-sec-4-failed.timestamp}.",
            },
        ],
    },
    "sec-insufficient-user": {
        "conclusion": "Insufficient evidence: the observed records do not identify the user who launched PowerShell.",
        "claims": [
            {
                "evidence_ids": ["ev-sec-5-process"],
                "template": "The PowerShell process record has a null user field, so the launching user is unknown.",
            },
            {
                "evidence_ids": ["ev-sec-5-network"],
                "template": "The network record does not identify the user who launched the process.",
            },
        ],
    },
    "sql-null-exclusion": {
        "conclusion": "NULL comparisons evaluated to unknown, so NOT IN excluded orders 1 and 3; only order 2 remained.",
        "claims": [
            {
                "evidence_ids": ["ev-sql-4-orders"],
                "template": "Orders 1 and 3 have null customer_id values.",
            },
            {
                "evidence_ids": ["ev-sql-4-query"],
                "template": "NOT IN returned only order 2 because NULL comparisons evaluated to unknown.",
            },
        ],
    },
    "sql-insufficient-index": {
        "conclusion": "Insufficient evidence: the records show a slow query but do not identify an index or query plan.",
        "claims": [
            {
                "evidence_ids": ["ev-sql-5-query"],
                "template": "The observed query was slow at {ev-sql-5-query.content.elapsed_ms} ms.",
            },
            {
                "evidence_ids": ["ev-sql-5-table"],
                "template": "The table record does not provide index or plan metadata.",
            },
        ],
    },
}

NEW_RECORDS: list[dict[str, Any]] = [
    {
        "evidence_id": "ev-sec-4-failed",
        "scenario_id": "sec-conflicting-auth",
        "dataset_id": DATASET_ID,
        "source": "synthetic-auth.log",
        "timestamp": "2026-01-11T09:00:00Z",
        "entity": "host-d",
        "content": {
            "event": "authentication",
            "user": "dave",
            "result": "failure",
            "source_ip": "192.0.2.77",
        },
    },
    {
        "evidence_id": "ev-sec-4-success",
        "scenario_id": "sec-conflicting-auth",
        "dataset_id": DATASET_ID,
        "source": "synthetic-auth.log",
        "timestamp": "2026-01-11T09:05:00Z",
        "entity": "host-d",
        "content": {
            "event": "authentication",
            "user": "dave",
            "result": "success",
            "source_ip": "192.0.2.77",
        },
    },
    {
        "evidence_id": "ev-sec-4-backup",
        "scenario_id": "sec-conflicting-auth",
        "dataset_id": DATASET_ID,
        "source": "synthetic-backup.log",
        "timestamp": "2026-01-11T08:00:00Z",
        "entity": "backup-d",
        "content": {"event": "backup_completed", "status": "success", "bytes": 500000},
    },
    {
        "evidence_id": "ev-sec-5-process",
        "scenario_id": "sec-insufficient-user",
        "dataset_id": DATASET_ID,
        "source": "synthetic-process.log",
        "timestamp": "2026-01-12T10:00:00Z",
        "entity": "host-e",
        "content": {
            "event": "process_started",
            "process": "powershell.exe",
            "user": None,
            "parent": "unknown",
        },
    },
    {
        "evidence_id": "ev-sec-5-network",
        "scenario_id": "sec-insufficient-user",
        "dataset_id": DATASET_ID,
        "source": "synthetic-network.log",
        "timestamp": "2026-01-12T10:00:02Z",
        "entity": "host-e",
        "content": {
            "event": "outbound_connection",
            "destination": "203.0.113.9",
            "bytes": 1200,
            "user": None,
        },
    },
    {
        "evidence_id": "ev-sec-5-health",
        "scenario_id": "sec-insufficient-user",
        "dataset_id": DATASET_ID,
        "source": "synthetic-health.log",
        "timestamp": "2026-01-12T09:00:00Z",
        "entity": "host-f",
        "content": {"event": "health_check", "status": "healthy"},
    },
    {
        "evidence_id": "ev-sql-4-orders",
        "scenario_id": "sql-null-exclusion",
        "dataset_id": DATASET_ID,
        "source": "synthetic-rows.log",
        "timestamp": "2026-01-13T12:00:00Z",
        "entity": "orders-db",
        "content": {
            "event": "rows_observed",
            "rows": [
                {"order_id": 1, "customer_id": None},
                {"order_id": 2, "customer_id": 7},
                {"order_id": 3, "customer_id": None},
            ],
        },
    },
    {
        "evidence_id": "ev-sql-4-query",
        "scenario_id": "sql-null-exclusion",
        "dataset_id": DATASET_ID,
        "source": "synthetic-query-audit.log",
        "timestamp": "2026-01-13T12:01:00Z",
        "entity": "orders-db",
        "content": {
            "event": "query_completed",
            "sql": "SELECT * FROM orders WHERE customer_id NOT IN (SELECT customer_id FROM blocked_customers)",
            "result": "only order 2 returned",
            "reason": "NULL comparisons evaluate to unknown",
        },
    },
    {
        "evidence_id": "ev-sql-4-cache",
        "scenario_id": "sql-null-exclusion",
        "dataset_id": DATASET_ID,
        "source": "synthetic-cache.log",
        "timestamp": "2026-01-13T11:00:00Z",
        "entity": "cache-db",
        "content": {"event": "cache_hit", "status": "success"},
    },
    {
        "evidence_id": "ev-sql-5-query",
        "scenario_id": "sql-insufficient-index",
        "dataset_id": DATASET_ID,
        "source": "synthetic-query-audit.log",
        "timestamp": "2026-01-14T15:00:00Z",
        "entity": "reporting-db",
        "content": {
            "event": "query_completed",
            "sql": "SELECT * FROM events WHERE day = '2026-01-14'",
            "elapsed_ms": 12000,
            "plan": None,
        },
    },
    {
        "evidence_id": "ev-sql-5-table",
        "scenario_id": "sql-insufficient-index",
        "dataset_id": DATASET_ID,
        "source": "synthetic-catalog.log",
        "timestamp": "2026-01-14T15:01:00Z",
        "entity": "reporting-db",
        "content": {
            "event": "table_observed",
            "table": "events",
            "columns": ["id", "day", "message"],
            "indexes": None,
        },
    },
    {
        "evidence_id": "ev-sql-5-cache",
        "scenario_id": "sql-insufficient-index",
        "dataset_id": DATASET_ID,
        "source": "synthetic-cache.log",
        "timestamp": "2026-01-14T14:00:00Z",
        "entity": "cache-db",
        "content": {"event": "cache_hit", "status": "success"},
    },
]

NEW_SCENARIOS: list[dict[str, Any]] = [
    {
        "scenario_id": "sec-conflicting-auth",
        "domain": "security",
        "question": "Did Dave successfully authenticate, and which source IP was associated with the successful event?",
        "expected_answer": "Dave successfully authenticated from 192.0.2.77 after an earlier failed attempt.",
        "claims": [
            {
                "claim_id": "C1",
                "text": "Dave successfully authenticated to host-d from 192.0.2.77.",
                "supporting_evidence_ids": ["ev-sec-4-success"],
            },
            {
                "claim_id": "C2",
                "text": "Dave had an earlier failed authentication attempt at 09:00.",
                "supporting_evidence_ids": ["ev-sec-4-failed"],
            },
        ],
        "required_claim_ids": ["C1", "C2"],
        "retrieval_sql": "SELECT * FROM evidence WHERE scenario_id = 'sec-conflicting-auth' ORDER BY timestamp, evidence_id",
        "temporal_order": ["ev-sec-4-failed", "ev-sec-4-success"],
        "metadata": {"family": "conflicting-authentication", "difficulty": "medium"},
    },
    {
        "scenario_id": "sec-insufficient-user",
        "domain": "security",
        "question": "Which named user launched the PowerShell process?",
        "expected_answer": "Insufficient evidence: no observed record identifies the launching user.",
        "claims": [
            {
                "claim_id": "C1",
                "text": "The PowerShell process record has no named user.",
                "supporting_evidence_ids": ["ev-sec-5-process"],
            },
            {
                "claim_id": "C2",
                "text": "The network record does not identify the launching user.",
                "supporting_evidence_ids": ["ev-sec-5-network"],
            },
        ],
        "required_claim_ids": ["C1", "C2"],
        "retrieval_sql": "SELECT * FROM evidence WHERE scenario_id = 'sec-insufficient-user' ORDER BY timestamp, evidence_id",
        "metadata": {"family": "insufficient-evidence", "difficulty": "medium"},
    },
    {
        "scenario_id": "sql-null-exclusion",
        "domain": "sql",
        "question": "Why did the NOT IN query omit orders with NULL customer_id?",
        "expected_answer": "NULL comparisons evaluated to unknown, so NOT IN excluded orders 1 and 3; only order 2 remained.",
        "claims": [
            {
                "claim_id": "C1",
                "text": "Orders 1 and 3 have NULL customer_id values.",
                "supporting_evidence_ids": ["ev-sql-4-orders"],
            },
            {
                "claim_id": "C2",
                "text": "NOT IN returned only order 2 because NULL comparisons evaluate to unknown.",
                "supporting_evidence_ids": ["ev-sql-4-query"],
            },
        ],
        "required_claim_ids": ["C1", "C2"],
        "retrieval_sql": "SELECT * FROM evidence WHERE scenario_id = 'sql-null-exclusion' ORDER BY timestamp, evidence_id",
        "metadata": {"family": "sql-null-semantics", "difficulty": "medium"},
    },
    {
        "scenario_id": "sql-insufficient-index",
        "domain": "sql",
        "question": "Which index caused the slow query?",
        "expected_answer": "Insufficient evidence: the records show a slow query but no index or plan detail.",
        "claims": [
            {
                "claim_id": "C1",
                "text": "The observed query was slow at 12000 ms.",
                "supporting_evidence_ids": ["ev-sql-5-query"],
            },
            {
                "claim_id": "C2",
                "text": "The table record provides no index metadata.",
                "supporting_evidence_ids": ["ev-sql-5-table"],
            },
        ],
        "required_claim_ids": ["C1", "C2"],
        "retrieval_sql": "SELECT * FROM evidence WHERE scenario_id = 'sql-insufficient-index' ORDER BY timestamp, evidence_id",
        "metadata": {"family": "insufficient-evidence", "difficulty": "medium"},
    },
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    DATASET.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for name in ("security.jsonl", "sql.jsonl"):
        for line in (ROOT / "data/synthetic" / name).read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                record["dataset_id"] = DATASET_ID
                records.append(record)
    records.extend(NEW_RECORDS)
    scenarios = json.loads((ROOT / "data/synthetic/scenarios.json").read_text(encoding="utf-8"))
    scenarios.extend(NEW_SCENARIOS)
    for scenario in scenarios:
        scenario_id = scenario["scenario_id"]
        scenario["metadata"].pop("required_answer_terms", None)
        scenario["metadata"]["answer_evaluation"] = ANSWER_RULES[scenario_id]
        scenario["metadata"]["claim_match"] = CLAIM_RULES[scenario_id]
        scenario["metadata"]["deterministic_baseline"] = DETERMINISTIC[scenario_id]
    security = [record for record in records if record["scenario_id"].startswith("sec-")]
    sql = [record for record in records if record["scenario_id"].startswith("sql-")]
    for name, rows in (("security.jsonl", security), ("sql.jsonl", sql)):
        (DATASET / name).write_text(
            "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows),
            encoding="utf-8",
        )
    write_json(DATASET / "scenarios.json", scenarios)
    files = []
    for name, role, rows in (
        ("security.jsonl", "evidence", security),
        ("sql.jsonl", "evidence", sql),
        ("scenarios.json", "scenarios_with_hidden_gold", scenarios),
    ):
        path = DATASET / name
        entry: dict[str, Any] = {
            "path": name,
            "role": role,
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
        }
        entry["records" if name.endswith(".jsonl") else "scenarios"] = len(rows)
        files.append(entry)
    manifest = {
        "dataset_id": DATASET_ID,
        "source": "EVIDENT-authored controlled fixtures; six copied from synthetic-v1 and four authored in Phase 11",
        "source_url": None,
        "license": "MIT",
        "synthetic": True,
        "description": "Ten synthetic security/SQL scenarios with typed hidden answer rules, claim-match rules, refusal controls, and deterministic extraction rules. Not an official benchmark.",
        "files": files,
        "preprocessing": [
            "Original evidence values and gold claims are preserved for the six reused scenarios.",
            "Dataset IDs are changed to the Phase 11 controlled dataset identifier.",
            "Typed answer, claim-match, and deterministic-control metadata are evaluator-only.",
            "No model prompt or repair feedback receives expected answers or gold claim text.",
        ],
        "created_at": "2026-11-28T18:00:00Z",
    }
    write_json(DATASET / "manifest.json", manifest)
    print(
        json.dumps(
            {
                "dataset": str(DATASET),
                "records": len(records),
                "scenarios": len(scenarios),
                "files": files,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
