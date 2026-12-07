from __future__ import annotations

import argparse
import sys
from pathlib import Path

from evident.inference.backends import LlamaCppBackend

ROOT = Path(__file__).resolve().parents[4]
REVISION = ROOT / "experiments/revisions/phase11"
sys.path.insert(0, str(REVISION))

from harness.capability import run_capability  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the Phase 11 development capability gate")
    parser.add_argument(
        "--model", type=Path, default=ROOT / "models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
    )
    parser.add_argument("--output", type=Path, default=REVISION / "results/capability_1_5b.json")
    parser.add_argument("--max-tokens", type=int, default=192)
    args = parser.parse_args()
    backend = LlamaCppBackend(
        model_path=args.model,
        model_name="Qwen2.5-1.5B-Instruct-Q4_K_M-Phase11",
        n_ctx=2048,
        threads=2,
        seed=4401,
    )
    try:
        payload = run_capability(backend, output_path=args.output, max_tokens=args.max_tokens)
    finally:
        backend.close()
    print(f"gate_passed={payload['gate_passed']}")
    print(
        f"valid={payload['valid_applicable_count']} correct_cited={payload['correct_cited_count']}"
    )
    print(f"output={args.output}")
    return 0 if payload["gate_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
