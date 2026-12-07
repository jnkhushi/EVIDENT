"""Policy explorer examples, restricted mode, and run explanations."""

from __future__ import annotations

import pytest

from evident.lab import explain, policy


@pytest.mark.parametrize("example", policy.EXAMPLES, ids=lambda e: e.key)
def test_examples_match_their_labels(example: policy.PolicyExample) -> None:
    verdict = policy.preview(example.sql)
    assert verdict.allowed is (example.expectation in {"allowed", "timeout"})
    assert verdict.reason


def test_preview_rejects_empty_and_oversized_sql() -> None:
    assert not policy.preview("").allowed
    assert not policy.preview("SELECT 1 " + "x" * 9000).allowed


def test_lab_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EVIDENT_LAB_MODE", raising=False)
    assert policy.lab_mode() == "local"
    for value in ("restricted", "PUBLIC", "shared"):
        monkeypatch.setenv("EVIDENT_LAB_MODE", value)
        assert policy.lab_mode() == "restricted"
    monkeypatch.setenv("EVIDENT_LAB_MODE", "anything-else")
    assert policy.lab_mode() == "local"


def test_restricted_mode_only_sends_curated_queries() -> None:
    custom = "SELECT evidence_id FROM evidence WHERE source = 'x'"
    assert policy.may_execute(custom, "local")
    assert not policy.may_execute(custom, "restricted")
    for example in policy.EXAMPLES:
        assert policy.may_execute(example.sql, "restricted")


def _trace(**overrides: object) -> dict[str, object]:
    trace: dict[str, object] = {
        "schema_valid": True,
        "repair_attempts": 2,
        "coverage": {"passed": True, "missing_evidence_ids": []},
        "verification": {
            "passed": False,
            "issues": [
                {"code": "unsupported_claim", "severity": "error"},
                {"code": "unmapped_citation", "severity": "warning"},
            ],
        },
        "generations": [{"backend": "fixture", "model": "m", "prompt_tokens": 1}],
    }
    trace.update(overrides)
    return trace


def test_outcome_checks_explain_failures() -> None:
    metrics = {"coverage_rate": 1.0, "task_completed": True, "answer_correct": False}
    checks = {c.name: c for c in explain.outcome_checks(_trace(), metrics)}
    assert checks["Schema"].status == "pass" and "2 repair" in checks["Schema"].detail
    assert checks["Deterministic verification"].status == "fail"
    assert "1 error(s) and 1 warning(s)" in checks["Deterministic verification"].detail
    assert checks["Answer rule-correct"].status == "fail"
    headline = explain.headline("completed", list(checks.values()))
    assert "deterministic verification" in headline and "answer rule-correct" in headline


def test_missing_fields_are_not_guessed() -> None:
    checks = explain.outcome_checks({}, {})
    assert all(c.status == "not recorded" for c in checks)
    assert explain.headline("failed", checks).startswith("The run failed")
    assert explain.headline("completed", []) == "Every recorded check passed."


def test_tool_rows_hold_metadata_only() -> None:
    execution = {
        "events": [
            {"kind": "lifecycle"},
            {
                "tool": "scenario_sql",
                "outcome": "TIMEOUT",
                "attempt": 1,
                "input_meta": {"bytes": 140},
                "output_meta": {"bytes": 0, "isolation": "process", "terminated": True},
                "evidence_refs": ["e1"],
            },
        ]
    }
    rows = explain.tool_rows(execution)
    assert len(rows) == 1
    assert rows[0]["terminated"] is True and rows[0]["isolation"] == "process"
    assert rows[0]["input"] == '{"bytes": 140}'


def test_run_parts_and_privacy() -> None:
    run = {"owner": "key:abc", "result": {"execution": {"a": 1}, "trace": {"b": 2}, "metrics": {}}}
    execution, trace, metrics = explain.run_parts(run)
    assert execution == {"a": 1} and trace == {"b": 2} and metrics == {}
    assert "owner" not in explain.strip_private(run)
    assert explain.backend_label(_trace()) == "fixture"
    assert explain.backend_label({}) == "not recorded"
    assert explain.generation_rows(_trace())[0]["role"] == "initial"
