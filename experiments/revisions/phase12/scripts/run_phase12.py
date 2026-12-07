# ruff: noqa: E501
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from evident.config import Settings
from evident.evaluation.dataset import load_dataset
from evident.evaluation.resources import ResourceSampler
from evident.inference.backends import LlamaCppBackend, create_backend
from evident.utils import sha256_file, utc_now, write_json

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments/revisions/phase12"
sys.path.insert(0, str(REVISION))

from harness.capability import run_capability  # noqa: E402
from harness.experiment import run_experiment  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run Phase 12 capability, pilot, or full controlled experiment"
    )
    parser.add_argument("--mode", choices=("capability", "pilot", "full"), required=True)
    parser.add_argument("--dataset", type=Path, default=REVISION / "scenarios/controlled_v1")
    parser.add_argument("--output-dir", type=Path, default=REVISION / "results")
    parser.add_argument(
        "--capability", type=Path, default=REVISION / "results/capability_1_5b.json"
    )
    parser.add_argument(
        "--config", type=Path, default=REVISION / "analysis/experimental_config_phase12.json"
    )
    parser.add_argument(
        "--model", type=Path, default=ROOT / "models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
    )
    parser.add_argument("--backend", choices=("fixture", "llama"), default="llama")
    parser.add_argument("--seed", type=int, default=4401)
    parser.add_argument("--repeats", type=int)
    args = parser.parse_args()
    if args.mode != "capability" and not args.capability.is_file():
        raise FileNotFoundError(f"capability gate artifact is missing: {args.capability}")
    dataset = load_dataset(args.dataset)
    started = time.perf_counter()
    with ResourceSampler(interval=0.1).measure() as load_resources:
        if args.backend == "llama":
            backend = LlamaCppBackend(
                model_path=args.model,
                model_name="Qwen2.5-1.5B-Instruct-Q4_K_M-Phase12",
                n_ctx=4096,
                threads=2,
                seed=args.seed,
            )
        else:
            settings = Settings(_env_file=None, backend="fixture", max_tokens=512)
            backend = create_backend(settings)
    load_metadata = {
        "loaded_at": utc_now().isoformat(),
        "load_seconds": time.perf_counter() - started,
        "resources": load_resources.model_dump(mode="json"),
        "model_sha256": sha256_file(args.model) if args.backend == "llama" else None,
    }
    write_json(args.output_dir / f"backend_load_{args.mode}.json", load_metadata)
    try:
        if args.mode == "capability":
            payload = run_capability(
                backend, output_path=args.capability, max_tokens=512, seed=args.seed
            )
            print(
                f"gate_passed={payload['gate_passed']} valid={payload['valid_count']} exact={payload['exact_accepted_fact_count']}"
            )
            return 0 if payload["gate_passed"] else 1
        results = run_experiment(
            dataset,
            backend,
            output_dir=args.output_dir / "runs",
            capability_path=args.capability,
            config_path=args.config,
            revision_root=REVISION,
            mode=args.mode,
            repeats=args.repeats,
        )
    finally:
        backend.close()
    failures = sum(item.error is not None for item in results.results)
    schema_failures = sum(
        item.trace is not None and not item.trace.schema_valid for item in results.results
    )
    print(f"run_id={results.run_id} units={len(results.results)} failures={failures}")
    print(f"schema_failures={schema_failures}")
    print(f"results={args.output_dir / 'runs' / results.run_id / 'results.json'}")
    return 1 if failures or schema_failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
