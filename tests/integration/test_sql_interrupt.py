from __future__ import annotations

import threading
import time
from pathlib import Path

from evident.evaluation.dataset import load_dataset
from evident.exceptions import QueryPolicyError
from evident.storage.repository import EvidenceRepository
from evident.storage.sql_tool import ScenarioSQLTool

ROOT = Path(__file__).resolve().parents[2]
LONG_SQL = (
    "WITH RECURSIVE t(x) AS ("
    "SELECT 1 UNION ALL SELECT x + 1 FROM t WHERE x < 2000000"
    ") SELECT count(*) FROM t"
)


def _tool(tmp_path: Path) -> ScenarioSQLTool:
    dataset = load_dataset(ROOT / "data" / "synthetic")
    repository = EvidenceRepository(tmp_path / "interrupt.duckdb")
    repository.upsert(dataset.records)
    return ScenarioSQLTool(repository)


def _wait_for_connection(tool: ScenarioSQLTool, timeout: float = 5.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if tool.active_connections == 1:
            return True
        time.sleep(0.01)
    return False


def test_real_duckdb_interrupt_stops_query(tmp_path: Path) -> None:
    tool = _tool(tmp_path)
    errors: list[str] = []
    started = threading.Event()

    def run() -> None:
        started.set()
        try:
            tool.run(LONG_SQL, scenario_id="sec-credential-task")
        except QueryPolicyError as exc:
            errors.append(str(exc))

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    try:
        assert started.wait(timeout=2)
        assert _wait_for_connection(tool), "query did not start"
        time.sleep(0.2)
        tool.interrupt_all()
        thread.join(timeout=8)
        assert not thread.is_alive(), "DuckDB interrupt did not stop the query"
        assert errors, "interrupted query should raise QueryPolicyError"
        assert tool.active_connections == 0
    finally:
        tool.interrupt_all()


def test_sql_tool_serializes_queries(tmp_path: Path) -> None:
    tool = _tool(tmp_path)
    first = threading.Thread(target=lambda: _safe_run(tool, LONG_SQL), daemon=True)
    first.start()
    try:
        assert _wait_for_connection(tool), "first query did not start"
        second_done = threading.Event()

        def second() -> None:
            _safe_run(tool, "SELECT evidence_id FROM evidence ORDER BY evidence_id")
            second_done.set()

        thread = threading.Thread(target=second, daemon=True)
        thread.start()
        assert not second_done.wait(timeout=0.3), "second query overlapped the first"
        tool.interrupt_all()
        first.join(timeout=8)
        thread.join(timeout=8)
        assert second_done.is_set(), "second query should run after serialization"
        assert tool.active_connections == 0
    finally:
        tool.interrupt_all()


def _safe_run(tool: ScenarioSQLTool, sql: str) -> None:
    try:
        tool.run(sql, scenario_id="sec-credential-task")
    except QueryPolicyError:
        return
