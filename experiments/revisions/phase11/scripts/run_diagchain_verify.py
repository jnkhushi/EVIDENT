from __future__ import annotations

import os
import runpy
import sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[4]
SCRIPT = PROJECT / ".dc" / "pkg" / "scripts" / "verify_package.py"
EXTENDED_PREFIX = "\\\\?\\"


def extended(path: Path) -> Path:
    text = os.fspath(path)
    if os.path.isabs(text) and not text.startswith(EXTENDED_PREFIX):
        return Path(EXTENDED_PREFIX + text)
    return path


def normal(path: Path) -> Path:
    text = os.fspath(path)
    if text.startswith(EXTENDED_PREFIX):
        return Path(text[len(EXTENDED_PREFIX) :])
    return Path(text)


original_open = Path.open
original_stat = Path.stat
original_mkdir = Path.mkdir
original_glob = Path.glob
original_rglob = Path.rglob


def open_extended(path: Path, *args: object, **kwargs: object):
    return original_open(extended(path), *args, **kwargs)


def stat_extended(path: Path, *args: object, **kwargs: object):
    return original_stat(extended(path), *args, **kwargs)


def mkdir_extended(path: Path, *args: object, **kwargs: object):
    return original_mkdir(extended(path), *args, **kwargs)


def glob_extended(path: Path, pattern: str, *args: object, **kwargs: object):
    for item in original_glob(extended(path), pattern, *args, **kwargs):
        yield normal(item)


def rglob_extended(path: Path, pattern: str, *args: object, **kwargs: object):
    for item in original_rglob(extended(path), pattern, *args, **kwargs):
        yield normal(item)


Path.open = open_extended
Path.stat = stat_extended
Path.mkdir = mkdir_extended
Path.glob = glob_extended
Path.rglob = rglob_extended
sys.argv = [str(SCRIPT)]
try:
    runpy.run_path(str(SCRIPT), run_name="__main__")
finally:
    Path.open = original_open
    Path.stat = original_stat
    Path.mkdir = original_mkdir
    Path.glob = original_glob
    Path.rglob = original_rglob
