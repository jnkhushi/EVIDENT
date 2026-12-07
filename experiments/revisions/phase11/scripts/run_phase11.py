from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from evident.config import Settings
from evident.evaluation.dataset import load_dataset
from evident.evaluation.resources import ResourceSampler
from evident.inference.backends import LlamaCppBackend, create_backend
from evident.utils import utc_now, write_json

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments/revisions/phase11"
sys.path.insert(0, str(REVISION))

from harness.experiment import run_phase11_experiment  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phase 11 controlled four-arm experiment")
    parser.add_argument("--dataset", type=Path, default=REVISION / "scenarios/controlled_v1")
    parser.add_argument("--output-dir", type=Path, default=REVISION / "results/runs")
    parser.add_argument(
        "--capability", type=Path, default=REVISION / "results/capability_1_5b.json"
    )
    parser.add_argument(
        "--model", type=Path, default=ROOT / "models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
    )
    parser.add_argument("--backend", choices=("fixture", "llama"), default="llama")
    parser.add_argument("--seed", type=int, default=5511)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--max-repairs", type=int, default=1)
    parser.add_argument("--max-tokens", type=int, default=384)
    parser.add_argument("--bootstrap-resamples", type=int, default=1000)
    parser.add_argument("--scenario-limit", type=int)
    args = parser.parse_args()
    dataset = load_dataset(args.dataset)
    started = time.perf_counter()
    with ResourceSampler(interval=0.1).measure() as load_resources:
        if args.backend == "llama":
            backend = LlamaCppBackend(
                model_path=args.model,
                model_name="Qwen2.5-1.5B-Instruct-Q4_K_M-Phase11",
                n_ctx=2048,
                threads=2,
                seed=args.seed,
            )
        else:
            settings = Settings(_env_file=None, backend="fixture", max_tokens=args.max_tokens)
            backend = create_backend(settings)
    load_metadata = {
        "load_seconds": time.perf_counter() - started,
        "resources": load_resources.model_dump(mode="json"),
        "loaded_at": utc_now().isoformat(),
    }
    write_json(args.output_dir / "backend_load.json", load_metadata)
    try:
        results = run_phase11_experiment(
            dataset,
            backend,
            output_dir=args.output_dir,
            capability_path=args.capability,
            revision_root=REVISION,
            seed=args.seed,
            repeats=args.repeats,
            max_repairs=args.max_repairs,
            max_tokens=args.max_tokens,
            bootstrap_resamples=args.bootstrap_resamples,
            scenario_limit=args.scenario_limit,
        )
    finally:
        backend.close()
    failures = sum(result.error is not None for result in results.results)
    print(f"run_id={results.run_id}")
    print(f"units={len(results.results)} failures={failures}")
    print(f"results={args.output_dir / results.run_id / 'results.json'}")
    print(f"report={args.output_dir / results.run_id / 'report.md'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
