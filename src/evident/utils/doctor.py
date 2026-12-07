from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import shutil
import sys
from pathlib import Path
from typing import Any

from evident.config import Settings
from evident.evaluation.dataset import load_dataset


def build_report(settings: Settings) -> dict[str, Any]:
    python_supported = (3, 12) <= sys.version_info[:2] < (3, 14)
    disk = shutil.disk_usage(Path.cwd())
    report: dict[str, Any] = {
        "python_supported": python_supported,
        "python": sys.version,
        "platform": platform.platform(),
        "logical_cpu_count": os.cpu_count(),
        "disk_free_gib": round(disk.free / (1024**3), 3),
        "configured_backend": settings.backend,
        "optional_packages": {
            package: importlib.util.find_spec(package) is not None
            for package in ("llama_cpp", "huggingface_hub")
        },
        "model": {
            "path": str(settings.model_path),
            "exists": settings.model_path.is_file(),
            "bytes": settings.model_path.stat().st_size if settings.model_path.is_file() else None,
        },
    }
    try:
        dataset = load_dataset(settings.dataset_dir)
    except Exception as exc:
        report["dataset"] = {"valid": False, "error": f"{type(exc).__name__}: {exc}"}
    else:
        report["dataset"] = {
            "valid": True,
            "dataset_id": dataset.manifest.dataset_id,
            "synthetic": dataset.manifest.synthetic,
            "records": len(dataset.records),
            "scenarios": len(dataset.scenarios),
        }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Report offline EVIDENT environment readiness")
    parser.add_argument("--dataset", type=Path)
    args = parser.parse_args(argv)
    settings = Settings(_env_file=None)
    if args.dataset is not None:
        settings.dataset_dir = args.dataset
    report = build_report(settings)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["python_supported"] and report["dataset"]["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
