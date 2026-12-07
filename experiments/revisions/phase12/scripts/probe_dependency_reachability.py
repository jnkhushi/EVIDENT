# ruff: noqa: E501, S101
from __future__ import annotations

import hashlib
import importlib.metadata as metadata
import json
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
OUTPUT = ROOT / "experiments/revisions/phase12/analysis/dependency_reachability_phase12.json"
MODEL = ROOT / "models/qwen2.5-1.5b-instruct-q4_k_m.gguf"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def distribution_record(name: str) -> dict[str, Any]:
    distribution = metadata.distribution(name)
    result: dict[str, Any] = {"version": distribution.version}
    for suffix in ("METADATA", "RECORD"):
        relative = next(
            item for item in distribution.files or [] if str(item).endswith(f".dist-info/{suffix}")
        )
        path = Path(distribution.locate_file(relative))
        result[suffix.lower()] = {
            "path": str(path),
            "sha256": sha256(path),
            "bytes": path.stat().st_size,
        }
    requirements = distribution.requires or []
    result["requirements"] = [item for item in requirements if "diskcache" in item.casefold()]
    return result


def cache_inventory(root: Path) -> list[dict[str, Any]]:
    cache = root / ".cache/llama_cache"
    if not cache.exists():
        return []
    return [
        {"path": str(path.relative_to(root)).replace("\\", "/"), "bytes": path.stat().st_size}
        for path in sorted(cache.rglob("*"))
        if path.is_file()
    ]


def main() -> None:
    import diskcache
    import psutil

    original_cache = diskcache.Cache
    constructor_calls: list[dict[str, Any]] = []

    class ForbiddenCache:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            constructor_calls.append({"args": str(args), "kwargs": str(kwargs)})
            raise RuntimeError(
                "diskcache.Cache construction is forbidden by the reachability probe"
            )

    diskcache.Cache = ForbiddenCache
    sys.path.insert(0, str(ROOT / "src"))

    from evident.inference.backends import LlamaCppBackend
    from evident.inference.base import ChatMessage, GenerationRequest

    process = psutil.Process()
    rss_before = process.memory_info().rss
    cache_before = cache_inventory(ROOT)
    backend = LlamaCppBackend(
        model_path=MODEL,
        model_name="Qwen2.5-1.5B-Instruct-Q4_K_M",
        n_ctx=4096,
        threads=4,
        seed=1337,
    )
    rss_after_load = process.memory_info().rss
    result = backend.generate(
        GenerationRequest(
            messages=[ChatMessage(role="user", content="Reply with exactly: OK")],
            max_tokens=1,
            temperature=0.0,
            seed=1337,
        )
    )
    rss_after_generation = process.memory_info().rss
    description = backend.describe()
    backend.close()
    diskcache.Cache = original_cache

    import llama_cpp

    llama_source = Path(llama_cpp.__file__).parent / "llama.py"
    cache_source = Path(llama_cpp.__file__).parent / "llama_cache.py"
    server_source = Path(llama_cpp.__file__).parent / "server/model.py"
    evident_source = ROOT / "src/evident/inference/backends.py"
    report = {
        "probe_id": "phase12-dependency-reachability-01",
        "generated_at_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "cwd": str(Path.cwd()),
        },
        "packages": {
            name: distribution_record(name)
            for name in ("diskcache", "llama-cpp-python", "pip-audit")
        },
        "preserved_inputs": {
            "uv_lock": {"path": "uv.lock", "sha256": sha256(ROOT / "uv.lock")},
            "pyproject": {"path": "pyproject.toml", "sha256": sha256(ROOT / "pyproject.toml")},
            "evident_backend": {
                "path": "src/evident/inference/backends.py",
                "sha256": sha256(evident_source),
            },
            "model": {
                "path": "models/qwen2.5-1.5b-instruct-q4_k_m.gguf",
                "sha256": sha256(MODEL),
                "bytes": MODEL.stat().st_size,
            },
        },
        "static_reachability": {
            "llama_module_imports_disk_cache": "LlamaDiskCache"
            in llama_source.read_text(encoding="utf-8"),
            "disk_cache_constructs_diskcache": "diskcache.Cache("
            in cache_source.read_text(encoding="utf-8"),
            "server_can_construct_disk_cache": "LlamaDiskCache("
            in server_source.read_text(encoding="utf-8"),
            "evident_direct_backend_constructs_disk_cache": "LlamaDiskCache("
            in evident_source.read_text(encoding="utf-8"),
            "evident_direct_backend_passes_cache_parameters": any(
                token in evident_source.read_text(encoding="utf-8")
                for token in ("cache_type=", "cache_size=", "LlamaDiskCache")
            ),
            "llama_source_sha256": sha256(llama_source),
            "cache_source_sha256": sha256(cache_source),
            "server_source_sha256": sha256(server_source),
        },
        "live_probe": {
            "method": "Replace diskcache.Cache with a constructor that raises, then load the real GGUF through EVIDENT and generate one token.",
            "constructor_calls": constructor_calls,
            "completed": True,
            "text": result.text,
            "usage": result.usage.model_dump(mode="json"),
            "backend_description": description,
            "rss_bytes_before": rss_before,
            "rss_bytes_after_load": rss_after_load,
            "rss_bytes_after_generation": rss_after_generation,
            "cache_files_before": cache_before,
            "cache_files_after": cache_inventory(ROOT),
        },
        "interpretation": {
            "direct_evident_path_avoids_disk_cache": not constructor_calls,
            "package_removed_or_remediated": False,
            "security_cleared": False,
            "limitation": "This probe covers the current direct LlamaCppBackend path only. It does not prove that optional llama-cpp-python server or disk-cache configurations are safe, and it does not remove the vulnerable installed package.",
        },
    }
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {"output": str(OUTPUT), "completed": True, "constructor_calls": constructor_calls},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
