from __future__ import annotations

import subprocess
import sys


def test_runtime_and_inference_modules_import_in_fresh_process() -> None:
    code = (
        "import evident.runtime\n"
        "import evident.runtime.engine\n"
        "import evident.inference.reliability\n"
        "from evident.runtime import RuntimeEngine\n"
        "from evident.inference.reliability import ReliableInferenceBackend\n"
        "assert RuntimeEngine and ReliableInferenceBackend\n"
    )
    result = subprocess.run(  # noqa: S603 - fixed local Python executable and literal code
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
