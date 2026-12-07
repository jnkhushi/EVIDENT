from __future__ import annotations

import pytest

from evident.exceptions import QueryPolicyError
from evident.storage.query_policy import validate_select


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM evidence",
        "WITH recent AS (SELECT * FROM evidence) SELECT * FROM recent",
        "SELECT evidence_id, count(*) FROM evidence GROUP BY evidence_id",
        "SELECT * FROM evidence WHERE scenario_id = ?",
    ],
)
def test_read_only_queries_are_allowed(sql: str) -> None:
    validate_select(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "DELETE FROM evidence",
        "SELECT * FROM evidence; DELETE FROM evidence",
        "SELECT * FROM secret_table",
        "SELECT * FROM read_csv_auto('C:/Windows/win.ini')",
        "SELECT * FROM read_parquet('data.parquet')",
        "SELECT current_setting('data_directory')",
        "ATTACH 'other.duckdb' AS other",
        "PRAGMA database_list",
        "COPY evidence TO 'out.csv'",
        "SELECT * FROM evidence WHERE 'delete' = 'delete'",
    ],
)
def test_unsafe_queries_are_rejected(sql: str) -> None:
    with pytest.raises(QueryPolicyError):
        validate_select(sql)
