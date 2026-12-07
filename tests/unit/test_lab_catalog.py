"""The lab's recorded-results catalog: read-only, never pooled, numbers match the artifacts."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from evident.lab import catalog

ROOT = Path(__file__).resolve().parents[2]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_every_catalogued_experiment_is_present() -> None:
    present = catalog.available_experiments(ROOT)
    assert [e.key for e in present] == [e.key for e in catalog.EXPERIMENTS]
    assert len(present) == 8


def test_loading_does_not_modify_artifacts() -> None:
    paths = [ROOT / e.results_path for e in catalog.EXPERIMENTS]
    before = {p: _sha(p) for p in paths}
    for experiment in catalog.EXPERIMENTS:
        catalog.load_experiment(experiment, ROOT)
        catalog.read_report(experiment, ROOT)
    assert {p: _sha(p) for p in paths} == before


def test_phase13_is_no_go_and_matches_its_report() -> None:
    experiment = catalog.get_experiment("phase13")
    assert experiment.verdict == "NO-GO"
    assert experiment.kind == "go_nogo"
    loaded = catalog.load_experiment(experiment, ROOT)
    summary = {row["arm"]: row for row in catalog.arm_summary(loaded.units, loaded.arms)}
    assert set(summary) == {"structured", "always_on", "adaptive", "adaptive_fallback"}
    assert all(row["units"] == 16 for row in summary.values())
    assert summary["adaptive_fallback"]["completed"] == pytest.approx(0.375)
    # Best completion stays below the pre-registered 0.60 floor.
    assert max(row["completed"] for row in summary.values()) < 0.60
    result = catalog.paired_bootstrap(loaded.units, "correct", "adaptive_fallback", "structured")
    assert result.mean_difference == pytest.approx(0.1875)
    assert (result.ci_low, result.ci_high) == pytest.approx((0.0, 0.375))
    assert result.pairs == 16
    cited = {c.metric: c for c in experiment.cited_intervals}
    assert cited["conclusion_correct"].ci_low == result.ci_low


def test_bootstrap_reproduces_a_recorded_phase12_interval() -> None:
    loaded = catalog.load_experiment(catalog.get_experiment("phase12"), ROOT)
    recorded = next(
        d
        for d in loaded.recorded_differences
        if d["metric"] == "conclusion_correct"
        and d["left_arm"] == "typed_validation"
        and d["right_arm"] == "structured"
    )
    result = catalog.paired_bootstrap(loaded.units, "correct", "typed_validation", "structured")
    assert result.mean_difference == pytest.approx(recorded["mean_difference"])
    assert result.ci_low == pytest.approx(recorded["ci_low"])
    assert result.ci_high == pytest.approx(recorded["ci_high"])
    assert result.clusters == 16 and result.pairs == 32


def test_recorded_aggregates_agree_with_unit_means() -> None:
    loaded = catalog.load_experiment(catalog.get_experiment("phase11"), ROOT)
    summary = {row["arm"]: row for row in catalog.arm_summary(loaded.units, loaded.arms)}
    assert summary["baseline"]["correct"] == pytest.approx(0.3)
    assert summary["coverage_verification"]["correct"] == 0.0
    assert summary["structured"]["completed"] == pytest.approx(0.8)
    assert summary["structured"]["correct_n"] == 20


def test_no_machine_paths_reach_the_ui() -> None:
    for experiment in catalog.EXPERIMENTS:
        loaded = catalog.load_experiment(experiment, ROOT)
        text = " ".join(
            [
                loaded.model,
                loaded.backend,
                loaded.dataset_id,
                loaded.run_id,
                experiment.results_path,
            ]
            + [str(item) for item in loaded.recorded_differences]
        )
        assert ":\\" not in text and "/home/" not in text and "models\\" not in text
        assert not Path(experiment.results_path).is_absolute()


def test_fixture_runs_are_labelled_as_harness_checks() -> None:
    fixtures = [e for e in catalog.EXPERIMENTS if e.key.startswith("fixture-")]
    assert len(fixtures) == 2
    for experiment in fixtures:
        assert experiment.kind == "harness_check"
        loaded = catalog.load_experiment(experiment, ROOT)
        assert loaded.backend == "fixture"
        assert "fixture" in loaded.model


def test_domain_filter_and_sample_sizes() -> None:
    loaded = catalog.load_experiment(catalog.get_experiment("phase12"), ROOT)
    assert {u.domain for u in loaded.units} == {"security", "sql"}
    sql_only = catalog.filter_units(loaded.units, domains=["sql"])
    assert sql_only and all(u.domain == "sql" for u in sql_only)
    rows = catalog.arm_summary(sql_only, ["structured"])
    assert rows[0]["units"] == len([u for u in sql_only if u.arm == "structured"])


def _unit(arm: str, scenario: str, value: float) -> catalog.Unit:
    return catalog.Unit(arm, scenario, "sql", 1, {"correct": value}, False)


def test_bootstrap_edge_cases() -> None:
    assert catalog.paired_bootstrap([], "correct", "a", "b").pairs == 0
    same = [_unit("a", f"s{i}", 1.0) for i in range(4)] + [
        _unit("b", f"s{i}", 0.0) for i in range(4)
    ]
    result = catalog.paired_bootstrap(same, "correct", "a", "b", resamples=200)
    assert result.degenerate and result.mean_difference == 1.0
    assert result.ci_low == result.ci_high == 1.0
    unpaired = [_unit("a", "s1", 1.0), _unit("b", "s2", 0.0)]
    assert catalog.paired_bootstrap(unpaired, "correct", "a", "b").pairs == 0
