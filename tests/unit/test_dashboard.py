from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from evident import dashboard


def test_dashboard_console_entrypoint_launches_streamlit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def fake_main() -> int:
        calls.append(sys.argv.copy())
        return 0

    monkeypatch.setattr("streamlit.web.cli.main", fake_main)
    monkeypatch.setattr(sys, "argv", sys.argv.copy())
    monkeypatch.setenv("EVIDENT_DASHBOARD_HOST", "0.0.0.0")  # noqa: S104 - container binding
    monkeypatch.setenv("EVIDENT_DASHBOARD_PORT", "9501")
    monkeypatch.setenv("STREAMLIT_BROWSER_GATHER_USAGE_STATS", "true")
    try:
        dashboard.run()
    except SystemExit as exc:
        assert exc.code == 0
    else:
        raise AssertionError("dashboard.run did not exit with the Streamlit status")
    assert calls[0][:3] == ["streamlit", "run", str(Path(dashboard.__file__).resolve())]
    expected_tail = ["--server.address", "0.0.0.0", "--server.port", "9501"]  # noqa: S104
    assert calls[0][-4:] == expected_tail
    assert os.environ["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] == "false"
