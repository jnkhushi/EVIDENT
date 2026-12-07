from __future__ import annotations

import re

import duckdb
import sqlglot
from sqlglot import exp

from evident.exceptions import QueryPolicyError

DENIED_FUNCTION_PREFIXES = (
    "read_",
    "httpfs_",
    "shell_",
    "system_",
    "pragma_",
    "sqlite_",
    "postgres_",
    "mysql_",
)
DENIED_FUNCTIONS = {
    "glob",
    "current_setting",
    "duckdb_settings",
    "setseed",
    "nextval",
    "install",
    "load",
    "attach",
    "detach",
    "copy",
}
SAFE_ANONYMOUS_FUNCTIONS = {
    "json_extract",
    "json_extract_string",
    "json_array_length",
    "json_keys",
    "list_value",
    "struct_pack",
    "strftime",
    "strptime",
    "date_trunc",
    "date_part",
    "regexp_matches",
    "regexp_extract",
    "regexp_replace",
    "concat",
    "concat_ws",
    "substring",
    "left",
    "right",
    "length",
    "lower",
    "upper",
    "trim",
    "coalesce",
    "nullif",
    "least",
    "greatest",
    "epoch",
    "epoch_ms",
}


def validate_select(sql: str, *, max_length: int = 8192) -> None:
    if not sql or not sql.strip():
        raise QueryPolicyError("SQL query is empty")
    if len(sql) > max_length:
        raise QueryPolicyError(f"SQL query exceeds {max_length} characters")
    try:
        statements = sqlglot.parse(sql, read="duckdb")
    except Exception as exc:
        raise QueryPolicyError(f"SQL parse failed: {exc}") from exc
    if len(statements) != 1 or statements[0] is None:
        raise QueryPolicyError("exactly one SQL statement is required")
    expression = statements[0]
    if not isinstance(expression, exp.Query):
        raise QueryPolicyError("only SELECT/WITH queries are allowed")
    if isinstance(expression, exp.Command):
        raise QueryPolicyError("SQL commands are not allowed")
    cte_names = {cte.alias_or_name.lower() for cte in expression.find_all(exp.CTE)}
    for table in expression.find_all(exp.Table):
        name = table.name.lower()
        if table.db or table.catalog:
            raise QueryPolicyError("qualified tables are not allowed")
        if name not in cte_names and name != "evidence":
            raise QueryPolicyError(f"table is not allowed: {table.name}")
    for function in expression.find_all(exp.Func):
        name = function.sql_name().lower()
        if name in DENIED_FUNCTIONS or name.startswith(DENIED_FUNCTION_PREFIXES):
            raise QueryPolicyError(f"function is not allowed: {name}")
        if isinstance(function, exp.Anonymous) and name not in SAFE_ANONYMOUS_FUNCTIONS:
            raise QueryPolicyError(f"function is not allowed: {name}")
    if re.search(
        r"\b(attach|detach|copy|install|load|pragma|create|insert|update|delete|drop|alter|call|export|import)\b",
        sql,
        re.I,
    ):
        raise QueryPolicyError("SQL contains a forbidden keyword")
    try:
        connection = duckdb.connect(":memory:")
        try:
            parsed = connection.extract_statements(sql)
        finally:
            connection.close()
    except duckdb.Error as exc:
        raise QueryPolicyError(f"DuckDB rejected SQL: {exc}") from exc
    if len(parsed) != 1 or parsed[0].type != duckdb.StatementType.SELECT:
        raise QueryPolicyError("DuckDB statement must be SELECT")
