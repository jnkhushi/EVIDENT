"""Decide whether a `pip-audit --format json` report passes CI.

Usage: python .github/scripts/audit_gate.py <report.json> <pip-audit exit code>

Every vulnerability fails the build, except one known advisory that has no fixed release:
diskcache 5.6.3, PYSEC-2026-2447 / CVE-2025-69872 / GHSA-w8v5-vhqr-4h9v. It reaches the
lockfile only through the optional `llama` extra (llama-cpp-python requires it). That advisory is
not hidden: it is printed as a workflow warning on every run. It stops being accepted as soon as
any of these holds:

* a fixed version is published (the build fails until diskcache is upgraded);
* it appears for another diskcache version or another package;
* another advisory appears for diskcache.

The gate also fails if the report is missing, malformed or empty, or if pip-audit's exit code does
not agree with the report, so an audit that did not run cannot pass.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

KNOWN_UNFIXED = {
    ("diskcache", "5.6.3"): frozenset({"PYSEC-2026-2447", "CVE-2025-69872", "GHSA-w8v5-vhqr-4h9v"}),
}


def evaluate(report: dict, exit_code: int) -> tuple[list[str], list[str]]:
    """Return (errors, warnings). The build passes only when errors is empty."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(report, dict):
        return ["the audit report is not a JSON object; the audit did not run"], warnings
    dependencies = report.get("dependencies")
    if not isinstance(dependencies, list) or not dependencies:
        return ["the audit report lists no dependencies; the audit did not run"], warnings
    if exit_code not in (0, 1):
        errors.append(f"pip-audit failed with exit code {exit_code}")

    found = 0
    for dependency in dependencies:
        name = str(dependency.get("name", "")).lower()
        version = str(dependency.get("version", ""))
        if "skip_reason" in dependency:
            errors.append(f"{name} {version} was not audited: {dependency['skip_reason']}")
        seen: set[str] = set()
        for vuln in dependency.get("vulns") or []:
            vuln_id = str(vuln.get("id", ""))
            if vuln_id in seen:
                continue
            seen.add(vuln_id)
            found += 1
            ids = {vuln_id, *map(str, vuln.get("aliases") or [])}
            fixes = list(vuln.get("fix_versions") or [])
            known = KNOWN_UNFIXED.get((name, version), frozenset())
            aliases = ", ".join(sorted(ids - {vuln_id})) or "no aliases"
            label = f"{name} {version}: {vuln_id} ({aliases})"
            if ids & known and not fixes:
                warnings.append(
                    f"known advisory with no fixed release, reachable only through the optional "
                    f"llama extra: {label}"
                )
            elif ids & known:
                errors.append(f"a fix is now available for {label}: {', '.join(fixes)}; upgrade")
            else:
                errors.append(f"vulnerability: {label}; fixed in: {', '.join(fixes) or 'none'}")

    if exit_code == 1 and found == 0:
        errors.append("pip-audit exited 1 but reported no vulnerability")
    if exit_code == 0 and found:
        errors.append("pip-audit exited 0 but reported vulnerabilities")
    return errors, warnings


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: audit_gate.py <report.json> <pip-audit exit code>", file=sys.stderr)
        return 2
    path, code = Path(argv[1]), argv[2]
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        exit_code = int(code)
    except (OSError, ValueError) as exc:
        print(f"::error::cannot read the audit result: {exc}")
        return 1
    errors, warnings = evaluate(report, exit_code)
    for message in warnings:
        print(f"::warning::{message}")
    for message in errors:
        print(f"::error::{message}")
    audited = len(report.get("dependencies") or []) if isinstance(report, dict) else 0
    print(
        f"{audited} packages audited; {len(errors)} blocking, {len(warnings)} known and reported."
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
