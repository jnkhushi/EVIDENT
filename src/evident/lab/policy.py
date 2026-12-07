"""SQL policy explorer support: labelled examples and a local policy preview.

The preview calls the same ``validate_select`` the API enforces, so the verdict shown before a
query is sent is the verdict the server will reach. The server remains authoritative: it checks
the policy again, and the worker process checks it a third time.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from evident.exceptions import QueryPolicyError
from evident.storage.query_policy import validate_select

LONG_QUERY = (
    "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM r WHERE n < 2000000000) "
    "SELECT count(*) AS c FROM r"
)


@dataclass(frozen=True)
class PolicyExample:
    key: str
    label: str
    sql: str
    expectation: str  # "allowed", "rejected" or "timeout"
    explanation: str


EXAMPLES: tuple[PolicyExample, ...] = (
    PolicyExample(
        "select-evidence",
        "Read evidence for the scenario",
        "SELECT evidence_id, source, timestamp FROM evidence ORDER BY timestamp LIMIT 10",
        "allowed",
        "A single read-only SELECT on the allow-listed `evidence` table.",
    ),
    PolicyExample(
        "aggregate",
        "Aggregate by source",
        "SELECT source, count(*) AS records FROM evidence GROUP BY source ORDER BY records DESC",
        "allowed",
        "Aggregations and ordering are allowed inside one SELECT.",
    ),
    PolicyExample(
        "cte",
        "Common table expression",
        "WITH recent AS (SELECT * FROM evidence ORDER BY timestamp DESC LIMIT 3) "
        "SELECT evidence_id, source FROM recent",
        "allowed",
        "CTEs are allowed when they only read from `evidence`.",
    ),
    PolicyExample(
        "drop",
        "Drop the table",
        "DROP TABLE evidence",
        "rejected",
        "Only SELECT/WITH queries are allowed; DDL and DML are refused.",
    ),
    PolicyExample(
        "read-file",
        "Read a local file",
        "SELECT * FROM read_csv('secrets.csv')",
        "rejected",
        "File-reading table functions are deny-listed, and the worker disables external access.",
    ),
    PolicyExample(
        "stacked",
        "Two statements",
        "SELECT 1; SELECT 2",
        "rejected",
        "Exactly one statement is allowed, which blocks stacked queries.",
    ),
    PolicyExample(
        "other-table",
        "Another table",
        "SELECT * FROM information_schema.tables",
        "rejected",
        "Qualified and non-allow-listed tables are refused.",
    ),
    PolicyExample(
        "settings",
        "Read engine settings",
        "SELECT current_setting('threads')",
        "rejected",
        "Functions that expose engine configuration are deny-listed.",
    ),
    PolicyExample(
        "long",
        "Runaway recursive query",
        LONG_QUERY,
        "timeout",
        "Allowed by the policy, but it cannot finish in time. The tool timeout fires, the worker "
        "process running it is terminated, and the pool replaces it.",
    ),
)


@dataclass(frozen=True)
class PolicyVerdict:
    allowed: bool
    reason: str


def preview(sql: str) -> PolicyVerdict:
    try:
        validate_select(sql)
    except QueryPolicyError as exc:
        return PolicyVerdict(False, str(exc))
    return PolicyVerdict(True, "Passes the read-only SELECT policy.")


def get_example(key: str) -> PolicyExample:
    for example in EXAMPLES:
        if example.key == key:
            return example
    raise KeyError(key)


PUBLIC_MODES = frozenset({"public", "shared"})


def _mode_value() -> str:
    return os.environ.get("EVIDENT_LAB_MODE", "local").strip().lower()


def lab_mode() -> str:
    """``local`` (default) or ``restricted``.

    Restricted mode is for any shared deployment: only the curated examples above can be sent
    to the API, so a visitor cannot submit their own SQL. The policy preview stays available,
    because it runs locally and never touches data. The hosted entry point (``streamlit_app.py``)
    forces public mode itself, so it does not depend on this value being spelled correctly.
    """
    return "restricted" if _mode_value() in {"restricted"} | PUBLIC_MODES else "local"


def is_public() -> bool:
    """Public mode: restricted SQL, plus the access-code gate, the embedded loopback API and
    per-session limits (see ``evident.lab.gate``, ``hosted`` and ``limits``)."""
    return _mode_value() in PUBLIC_MODES


def may_execute(sql: str, mode: str | None = None) -> bool:
    if (mode or lab_mode()) == "local":
        return True
    return any(sql.strip() == example.sql for example in EXAMPLES)
