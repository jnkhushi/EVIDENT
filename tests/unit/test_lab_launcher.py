"""The ``python -m evident.lab`` launcher: loopback only, key never inherited or exposed."""

from __future__ import annotations

import socket
from pathlib import Path

import pytest

from evident.api.security import key_digest
from evident.lab import __main__ as launcher

PARENT = {
    "PATH": "x",
    "EVIDENT_API_KEYS": "inherited-plaintext-key",
    "EVIDENT_API_KEY_SHA256": "inherited-digest",
    "EVIDENT_API_KEYS_FILE": "/inherited/keys",
    "evident_api_key": "lowercase-inherited",
}


def test_api_environment_pins_a_safe_local_configuration(tmp_path: Path) -> None:
    key = "fresh-random-key-abcdef"
    env = launcher.api_environment(
        PARENT,
        digest=key_digest(key),
        port=8123,
        data_dir=tmp_path,
        dataset_dir=tmp_path / "data",
        tool_timeout=5.0,
    )
    assert env["EVIDENT_API_KEY_SHA256"] == key_digest(key)
    assert key not in env.values()
    assert "EVIDENT_API_KEYS" not in env and "EVIDENT_API_KEYS_FILE" not in env
    assert "evident_api_key" not in env
    assert env["EVIDENT_API_HOST"] == "127.0.0.1"
    assert env["EVIDENT_BACKEND"] == "fixture"
    assert env["EVIDENT_TOOL_ISOLATION"] == "process"
    assert env["EVIDENT_API_DOCS_ENABLED"] == "false"
    assert int(env["EVIDENT_RATE_LIMIT_PER_MINUTE"]) > 0
    assert env["EVIDENT_DB_PATH"].startswith(str(tmp_path))
    assert env["EVIDENT_TRACE_STORE_DIR"].startswith(str(tmp_path))


def test_ui_environment_points_at_loopback(tmp_path: Path) -> None:
    env = launcher.ui_environment(
        PARENT, key="k-123456789", api_port=8123, tool_timeout=2.5, root=tmp_path
    )
    assert env["EVIDENT_API_URL"] == "http://127.0.0.1:8123"
    assert env["EVIDENT_API_KEY"] == "k-123456789"
    assert env["EVIDENT_LAB_TOOL_TIMEOUT_SECONDS"] == "2.5"
    assert env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] == "false"
    assert "EVIDENT_API_KEYS" not in env


def test_ui_command_binds_loopback() -> None:
    command = launcher.ui_command(8765)
    assert command[1:4] == ["-m", "streamlit", "run"]
    assert command[-4:] == ["--server.address", "127.0.0.1", "--server.port", "8765"]
    assert "--theme.base" in command


def test_api_command_uses_the_hardened_entry_point() -> None:
    assert launcher.api_command()[-1] == "from evident.api.main import main; main()"


def test_busy_port_is_refused(capsys: pytest.CaptureFixture[str]) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as holder:
        holder.bind(("127.0.0.1", 0))
        holder.listen(1)
        port = holder.getsockname()[1]
        assert not launcher.port_free(port)
        with pytest.raises(SystemExit):
            launcher.main(["--api-port", str(port)])
    assert "already in use" in capsys.readouterr().err


def test_stale_data_dirs_are_removed_only_when_their_launcher_is_gone(tmp_path: Path) -> None:
    import os

    import psutil

    dead_pid = max(psutil.pids()) + 100_000
    stale = tmp_path / f"{launcher.DATA_PREFIX}stale"
    live = tmp_path / f"{launcher.DATA_PREFIX}live"
    unmarked = tmp_path / f"{launcher.DATA_PREFIX}unmarked"
    for directory in (stale, live, unmarked):
        directory.mkdir()
    (stale / launcher.PID_FILE).write_text(str(dead_pid), encoding="ascii")
    (live / launcher.PID_FILE).write_text(str(os.getpid()), encoding="ascii")
    assert launcher.remove_stale_data_dirs(tmp_path) == [stale]
    assert not stale.exists() and live.exists() and unmarked.exists()


def test_tool_timeout_bounds() -> None:
    with pytest.raises(SystemExit):
        launcher.main(["--tool-timeout", "0.1"])
