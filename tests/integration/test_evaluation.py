from __future__ import annotations

import json
from pathlib import Path

from evident.agents.runner import ARMS
from evident.domain import (
    EvidenceClaim,
    GenerationUsage,
    InvestigationOutput,
    InvestigationTrace,
)
from evident.evaluation.dataset import LoadedDataset, load_dataset
from evident.evaluation.metrics import compute_metrics
from evident.evaluation.resources import ResourceSampler
from evident.evaluation.runner import run_experiment
from evident.evaluation.statistics import bootstrap_paired_difference
from evident.exceptions import GenerationError
from evident.inference.backends import FixtureBackend
from evident.inference.base import GenerationRequest, InferenceBackend
from evident.utils import sha256_file


def dataset() -> LoadedDataset:
    return load_dataset(Path(__file__).resolve().parents[2] / "data" / "synthetic")


def test_synthetic_dataset_loads_with_live_hash_verification() -> None:
    loaded = dataset()
    assert loaded.manifest.synthetic is True
    assert len(loaded.records) == 18
    assert len(loaded.scenarios) == 6
    assert {scenario.domain for scenario in loaded.scenarios} == {"security", "sql"}


def test_metrics_separate_coverage_citation_recall_and_attribution() -> None:
    loaded = dataset()
    scenario = loaded.scenarios[0]
    output = InvestigationOutput(
        conclusion="Alice created a scheduled task.",
        claims=[
            EvidenceClaim(
                claim_id="M1",
                statement="login",
                evidence_ids=[scenario.claims[0].supporting_evidence_ids[0]],
            ),
            EvidenceClaim(claim_id="M2", statement="backup", evidence_ids=["ev-sec-1-backup"]),
            EvidenceClaim(claim_id="M3", statement="invented", evidence_ids=["ev-unknown"]),
            EvidenceClaim(claim_id="M4", statement="uncited", evidence_ids=[]),
        ],
    )
    trace = InvestigationTrace(
        scenario_id=scenario.scenario_id,
        arm="structured",
        output=output,
        raw_output="raw",
        observed_evidence_ids=["ev-sec-1-login", "ev-sec-1-task", "ev-sec-1-backup"],
        generations=[
            GenerationUsage(
                prompt_tokens=10,
                completion_tokens=5,
                latency_seconds=0.5,
                estimated_tokens=True,
            )
        ],
    )
    from evident.evidence.coverage import compute_coverage
    from evident.verification.verifier import verify_output

    trace.coverage = compute_coverage(scenario, output, trace.observed_evidence_ids)
    trace.verification = verify_output(scenario, output, trace.observed_evidence_ids)
    metrics = compute_metrics(scenario, trace, end_to_end_latency_seconds=0.8)
    assert metrics.coverage_rate == 0.5
    assert metrics.retrieval_precision == 2 / 3
    assert metrics.retrieval_recall == 1.0
    assert metrics.citation_recall == 0.5
    assert metrics.citation_precision == 2 / 3
    assert metrics.attribution_accuracy == 0.25
    assert metrics.unsupported_claim_rate == 0.5
    assert metrics.incorrect_citation_rate == 1 / 3
    assert metrics.unknown_citation_rate == 1 / 3
    assert metrics.answer_correct is True
    assert metrics.output_tokens_per_second is None
    assert metrics.estimated_tokens is True


def test_resource_sampler_populates_peak_and_null_vram() -> None:
    sampler = ResourceSampler(interval=0.01)
    with sampler.measure() as sample:
        pass
    assert sample.duration_seconds > 0
    assert sample.rss_peak_mib >= sample.rss_start_mib
    assert sample.rss_peak_mib >= sample.rss_end_mib
    assert sample.vram_gib is None


def test_four_arm_runner_writes_hashed_artifacts_and_paired_intervals(
    tmp_path: Path,
) -> None:
    backend = FixtureBackend()
    results = run_experiment(
        dataset(),
        backend,
        output_dir=tmp_path,
        repeats=2,
        scenario_limit=2,
        bootstrap_resamples=50,
    )
    assert len(results.results) == 16
    assert {result.arm for result in results.results} == set(ARMS)
    assert all(result.error is None for result in results.results)
    assert all(result.metrics is not None for result in results.results)
    assert all(result.metrics.estimated_tokens for result in results.results if result.metrics)
    assert all(result.resources.vram_gib is None for result in results.results)
    assert len(results.aggregates) == 4
    assert all(item.pairs == 4 for item in results.paired_differences)
    run_dir = tmp_path / results.run_id
    for name in ("results.json", "report.md", "manifest.json", "evidence.duckdb"):
        assert (run_dir / name).is_file()
    stored = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))
    assert stored["synthetic"] is True
    assert len(stored["results"]) == 16
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    for name, entry in manifest["result_files"].items():
        assert entry["sha256"] == sha256_file(run_dir / name)
    assert "not language-model measurements" in (run_dir / "report.md").read_text(encoding="utf-8")
    first = bootstrap_paired_difference(
        results,
        "coverage_rate",
        left_arm="coverage",
        right_arm="structured",
        seed=1337,
        resamples=50,
    )
    second = bootstrap_paired_difference(
        results,
        "coverage_rate",
        left_arm="coverage",
        right_arm="structured",
        seed=1337,
        resamples=50,
    )
    assert first == second


def test_runner_preserves_generation_failures(tmp_path: Path) -> None:
    class FailingBackend(InferenceBackend):
        name = "failing"

        def generate(self, request: GenerationRequest):
            raise GenerationError("scripted failure")

        def describe(self) -> dict[str, object]:
            return {"backend": self.name}

    results = run_experiment(
        dataset(),
        FailingBackend(),
        output_dir=tmp_path,
        scenario_limit=1,
        bootstrap_resamples=10,
    )
    assert len(results.results) == 4
    assert all(result.error == "GenerationError: scripted failure" for result in results.results)
    assert all(result.trace is None and result.metrics is None for result in results.results)
    assert all(item.coverage_rate_mean is None for item in results.aggregates)
    assert all(item.failures == 1 for item in results.aggregates)
