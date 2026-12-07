"""The CI workflow's supply-chain hardening and its dependency-audit gate.

The workflow and the gate are protected files (`tests/integrity`), so they cannot change without
an authorized manifest update. These tests state what the hardening is, so that an authorized
change cannot silently drop part of it either.
"""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
GATE = ROOT / ".github" / "scripts" / "audit_gate.py"


def _workflow() -> str:
    return WORKFLOW.read_text(encoding="utf-8")


def _gate():
    spec = importlib.util.spec_from_file_location("audit_gate", GATE)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- Workflow ---


def test_every_action_is_pinned_to_a_full_commit_sha() -> None:
    uses = re.findall(r"^\s*-?\s*uses:\s*(\S+)(.*)$", _workflow(), flags=re.MULTILINE)
    assert uses, "the workflow uses no actions"
    for ref, comment in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), f"not SHA-pinned: {ref}"
        assert re.search(r"#\s*v\d+\.\d+\.\d+", comment), f"no release comment: {ref}"


def test_expected_action_versions() -> None:
    text = _workflow()
    assert "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1" in text
    assert "astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2" in text


def test_token_permissions_are_minimal_and_credentials_not_persisted() -> None:
    text = _workflow()
    assert re.search(r"^permissions: \{\}$", text, flags=re.MULTILINE)
    assert re.findall(r"^\s+permissions:\n\s+contents: read$", text, flags=re.MULTILINE)
    assert "write" not in text
    assert "pull_request_target" not in text
    assert "secrets." not in text
    checkouts = text.count("actions/checkout@")
    assert checkouts == text.count("persist-credentials: false") == 1


def test_uv_is_pinned_and_checksum_verified() -> None:
    text = _workflow()
    assert re.search(r'^\s+version: "\d+\.\d+\.\d+"$', text, flags=re.MULTILINE)
    assert "require-checksums: true" in text


def test_python_matrix_and_quality_gates_are_kept() -> None:
    text = _workflow()
    assert 'python-version: ["3.12", "3.13"]' in text
    for command in (
        "uv sync --frozen --extra dev --extra llama",
        "uv lock --check",
        "uv run ruff format --check src tests",
        "uv run ruff check src tests",
        "uv run pytest -q tests/integrity",
        "uv run pytest -q\n",
    ):
        assert command in text, command


def test_dependency_audits_are_blocking() -> None:
    text = _workflow()
    assert "continue-on-error" not in text
    assert "--ignore-vuln" not in text
    assert "--extra dev --extra models -o audit-supported.txt" in text
    assert "pip-audit -r audit-supported.txt" in text
    assert "--all-extras -o audit-full.txt" in text
    assert "audit_gate.py audit-full.json" in text


# --- Audit gate ---

KNOWN = {
    "id": "PYSEC-2026-2447",
    "fix_versions": [],
    "aliases": ["GHSA-w8v5-vhqr-4h9v", "CVE-2025-69872"],
}


def _report(*deps: dict) -> dict:
    base = [{"name": "fastapi", "version": "1.0", "vulns": []}]
    return {"dependencies": base + list(deps), "fixes": []}


def _diskcache(*vulns: dict, version: str = "5.6.3") -> dict:
    return {"name": "diskcache", "version": version, "vulns": list(vulns)}


def test_gate_reports_the_known_advisory_without_failing() -> None:
    # pip-audit 2.10 lists this advisory twice; it must be reported once.
    errors, warnings = _gate().evaluate(_report(_diskcache(KNOWN, KNOWN)), 1)
    assert errors == []
    assert len(warnings) == 1 and "PYSEC-2026-2447" in warnings[0]


def test_gate_passes_a_clean_report() -> None:
    assert _gate().evaluate(_report(), 0) == ([], [])


@pytest.mark.parametrize(
    ("report", "code", "message"),
    [
        (
            _report(
                _diskcache(KNOWN),
                {
                    "name": "requests",
                    "version": "1.0",
                    "vulns": [{"id": "GHSA-new", "fix_versions": ["1.1"]}],
                },
            ),
            1,
            "requests 1.0: GHSA-new",
        ),
        (_report(_diskcache(KNOWN, {"id": "PYSEC-2099-1", "fix_versions": []})), 1, "PYSEC-2099-1"),
        (_report(_diskcache(dict(KNOWN, fix_versions=["5.6.4"]))), 1, "a fix is now available"),
        (_report(_diskcache(KNOWN, version="5.7.0")), 1, "diskcache 5.7.0"),
        (_report({"name": "x", "version": "1", "skip_reason": "not on PyPI"}), 0, "not audited"),
        ({"dependencies": []}, 0, "did not run"),
        ({}, 1, "did not run"),
        ([], 1, "not a JSON object"),
        (_report(), 1, "exited 1 but reported no vulnerability"),
        (_report(_diskcache(KNOWN)), 0, "exited 0 but reported"),
        (_report(), 2, "exit code 2"),
    ],
)
def test_gate_fails(report: dict, code: int, message: str) -> None:
    errors, _ = _gate().evaluate(report, code)
    assert any(message in error for error in errors), errors


def test_gate_command_line(tmp_path: Path) -> None:
    report = tmp_path / "audit.json"
    report.write_text(json.dumps(_report(_diskcache(KNOWN))), encoding="utf-8")

    def run(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(  # noqa: S603 - fixed interpreter and script
            [sys.executable, str(GATE), *args], capture_output=True, text=True, check=False
        )

    ok = run(str(report), "1")
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "::warning::" in ok.stdout and "::error::" not in ok.stdout
    assert run(str(report), "0").returncode == 1
    assert run(str(tmp_path / "missing.json"), "1").returncode == 1
    assert run(str(report), "x").returncode == 1
    assert run().returncode == 2
