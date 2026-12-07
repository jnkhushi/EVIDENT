from __future__ import annotations

from pathlib import Path

from evident.config import Settings
from evident.utils.doctor import build_report, main


def test_doctor_verifies_dataset_without_network(tmp_path: Path, capsys) -> None:
    root = Path(__file__).resolve().parents[2]
    settings = Settings(
        _env_file=None,
        dataset_dir=root / "data" / "synthetic",
        db_path=tmp_path / "unused.duckdb",
        backend="fixture",
    )
    report = build_report(settings)
    assert report["python_supported"] is True
    assert report["dataset"]["valid"] is True
    assert report["dataset"]["records"] == 18
    assert report["dataset"]["scenarios"] == 6
    assert main(["--dataset", str(settings.dataset_dir)]) == 0
    assert '"dataset_id": "evident-synthetic-v1"' in capsys.readouterr().out
