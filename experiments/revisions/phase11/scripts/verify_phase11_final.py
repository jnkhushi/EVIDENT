from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[4]
REVISION = PROJECT / "experiments/revisions/phase11"
ARTIFACTS = REVISION / "artifacts"
FINAL_INVENTORY = ARTIFACTS / "final_inventory.json"
BASELINE = PROJECT / "experiments/artifacts/final_inventory.json"
BASELINE_COPY = REVISION / "artifacts/baseline_inventory.json"
MODEL = PROJECT / "models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
MODEL_SHA256 = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
EXTENDED_PREFIX = chr(92) * 2 + "?" + chr(92)
EXCLUDED_DIRECTORIES = {
    ".cache",
    ".hypothesis",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "build",
    "var",
}

sys.path.insert(0, str(PROJECT / "src"))

from evident.utils.common import write_json  # noqa: E402


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extended(path: Path) -> Path:
    text = os.fspath(path)
    if os.path.isabs(text) and not text.startswith(EXTENDED_PREFIX):
        return Path(EXTENDED_PREFIX + text)
    return path


def normal(path: Path) -> Path:
    text = os.fspath(path)
    return Path(text[len(EXTENDED_PREFIX) :]) if text.startswith(EXTENDED_PREFIX) else path


def verify_baseline() -> dict:
    expected = json.loads(BASELINE.read_text(encoding="utf-8"))
    files = []
    mismatches = []
    for item in expected["files"]:
        path = PROJECT / item["path"]
        if not path.is_file():
            mismatches.append({"path": item["path"], "reason": "missing"})
            continue
        observed_bytes = path.stat().st_size
        observed_sha256 = sha256_file(path)
        passed = observed_bytes == item["bytes"] and observed_sha256 == item["sha256"]
        files.append(
            {
                "path": item["path"],
                "expected_bytes": item["bytes"],
                "observed_bytes": observed_bytes,
                "expected_sha256": item["sha256"],
                "observed_sha256": observed_sha256,
                "pass": passed,
            }
        )
        if not passed:
            mismatches.append(
                {
                    "path": item["path"],
                    "reason": "byte_or_hash_mismatch",
                    "expected_bytes": item["bytes"],
                    "observed_bytes": observed_bytes,
                    "expected_sha256": item["sha256"],
                    "observed_sha256": observed_sha256,
                }
            )
    copy_matches = sha256_file(BASELINE_COPY) == sha256_file(BASELINE)
    return {
        "source": BASELINE.relative_to(PROJECT).as_posix(),
        "source_sha256": sha256_file(BASELINE),
        "revision_copy": BASELINE_COPY.relative_to(PROJECT).as_posix(),
        "revision_copy_sha256": sha256_file(BASELINE_COPY),
        "revision_copy_matches_source": copy_matches,
        "expected_file_count": expected["file_count"],
        "verified_file_count": len(files),
        "expected_total_bytes": expected["total_bytes"],
        "observed_total_bytes": sum(item["observed_bytes"] for item in files),
        "pass": not mismatches and copy_matches and len(files) == expected["file_count"],
        "mismatches": mismatches,
        "files": files,
    }


def verify_model() -> dict:
    observed_bytes = MODEL.stat().st_size
    observed_sha256 = sha256_file(MODEL)
    return {
        "path": MODEL.relative_to(PROJECT).as_posix(),
        "expected_bytes": 1117320736,
        "observed_bytes": observed_bytes,
        "expected_sha256": MODEL_SHA256,
        "observed_sha256": observed_sha256,
        "pass": observed_bytes == 1117320736 and observed_sha256 == MODEL_SHA256,
    }


def run_command(name: str, command: list[str], log_path: Path) -> dict:
    started = time.monotonic()
    try:
        completed = subprocess.run(  # noqa: S603
            command,
            cwd=PROJECT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=600,
        )
        output = completed.stdout + completed.stderr
        returncode = completed.returncode
    except subprocess.TimeoutExpired as error:
        stdout = error.stdout or ""
        stderr = error.stderr or ""
        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", errors="replace")
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace")
        output = stdout + stderr + "\nTIMEOUT after 600 seconds\n"
        returncode = 124
    log_path.write_text(output, encoding="utf-8")
    return {
        "name": name,
        "command": command,
        "returncode": returncode,
        "pass": returncode == 0,
        "duration_seconds": time.monotonic() - started,
        "log": log_path.relative_to(PROJECT).as_posix(),
        "log_bytes": log_path.stat().st_size,
        "log_sha256": sha256_file(log_path),
    }


def inventory_tree(root: Path) -> dict:
    files = []
    stack = [extended(root)]
    while stack:
        current = stack.pop()
        with os.scandir(current) as entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    if entry.name not in EXCLUDED_DIRECTORIES:
                        stack.append(Path(entry.path))
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
                path = normal(Path(entry.path))
                if path == FINAL_INVENTORY:
                    continue
                files.append(
                    {
                        "path": path.relative_to(PROJECT).as_posix(),
                        "bytes": extended(path).stat().st_size,
                        "sha256": sha256_file(extended(path)),
                    }
                )
    files.sort(key=lambda item: item["path"])
    return {
        "root": root.relative_to(PROJECT).as_posix(),
        "file_count": len(files),
        "total_bytes": sum(item["bytes"] for item in files),
        "files": files,
    }


def revalidate_inventory(inventory: dict) -> dict:
    mismatches = []
    for item in inventory["files"]:
        path = extended(PROJECT / item["path"])
        if not path.is_file():
            mismatches.append({"path": item["path"], "reason": "missing"})
            continue
        observed_bytes = path.stat().st_size
        observed_sha256 = sha256_file(path)
        if observed_bytes != item["bytes"] or observed_sha256 != item["sha256"]:
            mismatches.append(
                {
                    "path": item["path"],
                    "reason": "byte_or_hash_mismatch",
                    "expected_bytes": item["bytes"],
                    "observed_bytes": observed_bytes,
                    "expected_sha256": item["sha256"],
                    "observed_sha256": observed_sha256,
                }
            )
    return {
        "file_count": len(inventory["files"]),
        "pass": not mismatches,
        "mismatches": mismatches,
    }


def main() -> None:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    before = verify_baseline()
    python = PROJECT / ".venv/Scripts/python.exe"
    uv = shutil.which("uv")
    pip_audit = PROJECT / ".venv/Scripts/pip-audit.exe"
    if uv is None:
        raise RuntimeError("uv executable not found")
    commands = [
        (
            "ruff",
            [
                str(python),
                "-m",
                "ruff",
                "check",
                "src",
                "tests",
                "experiments/revisions/phase11",
            ],
            ARTIFACTS / "final_ruff.log",
        ),
        (
            "ruff_format",
            [
                str(python),
                "-m",
                "ruff",
                "format",
                "--check",
                "src",
                "tests",
                "experiments/revisions/phase11",
            ],
            ARTIFACTS / "final_format.log",
        ),
        (
            "pytest",
            [
                str(python),
                "-m",
                "pytest",
                "tests",
                "experiments/revisions/phase11/tests",
                "--ignore=tests/integration/test_llama_smoke.py",
                f"--junitxml={ARTIFACTS / 'final_pytest.xml'}",
            ],
            ARTIFACTS / "final_pytest.log",
        ),
        ("lockfile", [uv, "lock", "--check"], ARTIFACTS / "final_lock.log"),
        ("dependency_audit", [str(pip_audit)], ARTIFACTS / "final_audit.log"),
    ]
    checks = [run_command(name, command, log) for name, command, log in commands]
    after = verify_baseline()
    model = verify_model()
    final_checks = {
        "verified_at_utc": datetime.now(UTC).isoformat(),
        "scope": (
            "Non-mutating project and Phase 11 checks; preserved real-model smoke test excluded"
        ),
        "excluded_test": "tests/integration/test_llama_smoke.py writes a preserved result artifact",
        "baseline_preservation_before": before,
        "baseline_preservation_after": after,
        "model_artifact": model,
        "commands": checks,
        "pass": all(item["pass"] for item in [before, after, model, *checks]),
    }
    write_json(ARTIFACTS / "final_checks.json", final_checks)
    revision_inventory = inventory_tree(REVISION)
    compatibility_inventory = inventory_tree(PROJECT / ".dc")
    revision_revalidation = revalidate_inventory(revision_inventory)
    compatibility_revalidation = revalidate_inventory(compatibility_inventory)
    final_inventory = {
        "inventory_id": "phase11-final-evidence-01",
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "project_root": str(PROJECT),
        "excluded_directory_names": sorted(EXCLUDED_DIRECTORIES),
        "excluded_self": "experiments/revisions/phase11/artifacts/final_inventory.json",
        "baseline_preservation": {
            "pass": before["pass"] and after["pass"],
            "file_count": before["verified_file_count"],
            "total_bytes": before["observed_total_bytes"],
            "source_inventory_sha256": before["source_sha256"],
        },
        "model_artifact": model,
        "final_checks": {
            "path": "experiments/revisions/phase11/artifacts/final_checks.json",
            "bytes": (ARTIFACTS / "final_checks.json").stat().st_size,
            "sha256": sha256_file(ARTIFACTS / "final_checks.json"),
            "pass": final_checks["pass"],
        },
        "revision": {**revision_inventory, "live_revalidation": revision_revalidation},
        "windows_compatibility_working_copy": {
            **compatibility_inventory,
            "live_revalidation": compatibility_revalidation,
        },
        "verification_pass": final_checks["pass"]
        and revision_revalidation["pass"]
        and compatibility_revalidation["pass"],
    }
    output = FINAL_INVENTORY
    write_json(output, final_inventory)
    summary = {
        "verification_pass": final_inventory["verification_pass"],
        "baseline_files_verified": before["verified_file_count"],
        "baseline_preserved": before["pass"] and after["pass"],
        "revision_files": revision_inventory["file_count"],
        "revision_bytes": revision_inventory["total_bytes"],
        "compatibility_files": compatibility_inventory["file_count"],
        "compatibility_bytes": compatibility_inventory["total_bytes"],
        "revision_live_revalidation": revision_revalidation["pass"],
        "compatibility_live_revalidation": compatibility_revalidation["pass"],
        "inventory": output.relative_to(PROJECT).as_posix(),
        "inventory_bytes": output.stat().st_size,
        "inventory_sha256": sha256_file(output),
        "failed_checks": [item["name"] for item in checks if not item["pass"]],
    }
    print(json.dumps(summary, indent=2))
    if not final_inventory["verification_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
