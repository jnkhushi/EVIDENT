from __future__ import annotations

import argparse
import os
from pathlib import Path
from urllib.parse import urlsplit

from evident.utils import sha256_file

REPOSITORY = "Qwen/Qwen2.5-0.5B-Instruct-GGUF"
FILENAME = "qwen2.5-0.5b-instruct-q4_k_m.gguf"
EXPECTED_SIZE = 491_400_032
EXPECTED_SHA256 = "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"


def _valid_no_proxy_entry(entry: str) -> bool:
    if "[" in entry or "]" in entry:
        return False
    try:
        parsed = urlsplit(f"//{entry}")
        if not parsed.hostname:
            return False
        _ = parsed.port
        return True
    except ValueError:
        return False


def _sanitize_no_proxy() -> None:
    for key in ("NO_PROXY", "no_proxy"):
        value = os.environ.pop(key, "")
        entries = [entry.strip() for entry in value.split(",") if entry.strip()]
        valid = [entry for entry in entries if _valid_no_proxy_entry(entry)]
        if valid:
            os.environ[key] = ",".join(valid)


def main() -> None:
    _sanitize_no_proxy()
    from huggingface_hub import hf_hub_download

    parser = argparse.ArgumentParser(
        description="Download and verify the pinned EVIDENT GGUF model"
    )
    parser.add_argument("--local-dir", type=Path, default=Path("models"))
    args = parser.parse_args()
    downloaded = Path(
        hf_hub_download(
            repo_id=REPOSITORY,
            filename=FILENAME,
            local_dir=args.local_dir,
        )
    )
    size = downloaded.stat().st_size
    digest = sha256_file(downloaded)
    print(f"path={downloaded}")
    print(f"bytes={size}")
    print(f"sha256={digest}")
    if size != EXPECTED_SIZE or digest != EXPECTED_SHA256:
        raise SystemExit("model verification failed; upstream size/SHA-256 do not match")
    print("verification=PASS")


if __name__ == "__main__":
    main()
