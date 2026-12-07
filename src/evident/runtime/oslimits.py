"""Operating-system resource limits for tool worker processes (standard library only).

Windows: each worker is placed in its own Job Object with a per-process committed-memory
limit, an active-process limit of 1 (the worker cannot start child processes) and
kill-on-close (the worker dies if the API process dies). Termination uses
``TerminateJobObject``, which ends every process in the job.

Linux: the worker applies ``setrlimit`` to itself before it handles any request (data
memory, open files, core dumps, file size) and asks the kernel to kill it when its parent
dies (``PR_SET_PDEATHSIG``). It runs in its own session, so the whole process group can be
signalled.

These are resource limits and process isolation. They are **not** a security sandbox:
a worker can still use the network and read files the account can read.
"""

from __future__ import annotations

import os
import sys
from typing import Any

IS_WINDOWS = sys.platform == "win32"

# Environment variables a worker may inherit. Everything else (API keys, digests, key-file
# and TLS paths, cloud credentials, ...) is dropped.
_ENV_ALLOW_WINDOWS = ("SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP", "PATH", "PATHEXT")
_ENV_ALLOW_POSIX = ("PATH", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TZ")


def worker_environment(base: dict[str, str] | None = None) -> dict[str, str]:
    source = os.environ if base is None else base
    allowed = _ENV_ALLOW_WINDOWS if IS_WINDOWS else _ENV_ALLOW_POSIX
    upper = {key.upper(): key for key in source}
    env = {name: source[upper[name]] for name in allowed if name in upper}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    return env


class LimitError(OSError):
    """A required OS limit could not be applied (workers must then not run)."""


# --- POSIX (applied by the worker to itself, before it reads any request) -------------


def apply_posix_limits(memory_bytes: int, *, max_files: int = 256, max_file_bytes: int) -> dict:
    import resource

    # Memory is capped with RLIMIT_DATA (private writable memory, which on Linux >= 4.7
    # includes anonymous mmap), not RLIMIT_AS (virtual address space). Measured on Linux:
    # after warm-up a worker reserves ~1.26 GB of address space but uses ~165 MB resident
    # and ~509 MB of data; RLIMIT_AS = 1 GiB stopped it before it was ready. RLIMIT_DATA is
    # closer to the committed-memory limit of the Windows Job Object.
    applied: dict[str, Any] = {}
    for name, value in (
        ("RLIMIT_DATA", memory_bytes),
        ("RLIMIT_NOFILE", max_files),
        ("RLIMIT_CORE", 0),
        ("RLIMIT_FSIZE", max_file_bytes),
    ):
        limit = getattr(resource, name)
        try:
            resource.setrlimit(limit, (value, value))
        except (ValueError, OSError) as exc:
            raise LimitError(f"cannot apply {name}") from exc
        applied[name] = resource.getrlimit(limit)[0]
    return applied


def set_parent_death_signal() -> bool:
    """Linux only: have the kernel SIGKILL this process when its parent exits."""
    if not sys.platform.startswith("linux"):
        return False
    import ctypes
    import signal

    libc = ctypes.CDLL(None, use_errno=True)
    pr_set_pdeathsig = 1
    return libc.prctl(pr_set_pdeathsig, signal.SIGKILL, 0, 0, 0) == 0


# --- Windows Job Objects (applied by the parent) ---------------------------------------

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class _IOCounters(ctypes.Structure):
        _fields_ = [
            (name, ctypes.c_ulonglong)
            for name in (
                "ReadOperationCount",
                "WriteOperationCount",
                "OtherOperationCount",
                "ReadTransferCount",
                "WriteTransferCount",
                "OtherTransferCount",
            )
        ]

    class _BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimits),
            ("IoInfo", _IOCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    _JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
    _JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
    _JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION = 0x00000400
    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    _PROCESS_SET_QUOTA = 0x0100
    _PROCESS_TERMINATE = 0x0001

    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    _kernel32.SetInformationJobObject.restype = wintypes.BOOL
    _kernel32.SetInformationJobObject.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    _kernel32.QueryInformationJobObject.restype = wintypes.BOOL
    _kernel32.QueryInformationJobObject.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    )
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    _kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    _kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    _kernel32.TerminateJobObject.restype = wintypes.BOOL
    _kernel32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
    _kernel32.CloseHandle.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)


class WindowsJob:
    """One Job Object per worker process (Windows only)."""

    def __init__(self, memory_bytes: int) -> None:
        if not IS_WINDOWS:
            raise LimitError("Job Objects are Windows-only")
        handle = _kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise LimitError("CreateJobObjectW failed")
        self._handle = handle
        info = _ExtendedLimits()
        info.BasicLimitInformation.LimitFlags = (
            _JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            | _JOB_OBJECT_LIMIT_PROCESS_MEMORY
            | _JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION
            | _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        )
        info.BasicLimitInformation.ActiveProcessLimit = 1
        info.ProcessMemoryLimit = memory_bytes
        if not _kernel32.SetInformationJobObject(
            handle, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, ctypes.byref(info), ctypes.sizeof(info)
        ):
            self.close()
            raise LimitError("SetInformationJobObject failed")

    def assign(self, pid: int) -> None:
        process = _kernel32.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE, False, pid)
        if not process:
            raise LimitError("OpenProcess failed")
        try:
            if not _kernel32.AssignProcessToJobObject(self._handle, process):
                raise LimitError("AssignProcessToJobObject failed")
        finally:
            _kernel32.CloseHandle(process)

    def limits(self) -> dict[str, int]:
        info = _ExtendedLimits()
        if not _kernel32.QueryInformationJobObject(
            self._handle,
            _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(info),
            ctypes.sizeof(info),
            None,
        ):
            raise LimitError("QueryInformationJobObject failed")
        return {
            "process_memory_limit": int(info.ProcessMemoryLimit),
            "active_process_limit": int(info.BasicLimitInformation.ActiveProcessLimit),
            "limit_flags": int(info.BasicLimitInformation.LimitFlags),
        }

    def terminate(self, exit_code: int = 137) -> bool:
        if not self._handle:
            return False
        return bool(_kernel32.TerminateJobObject(self._handle, exit_code))

    def close(self) -> None:
        if self._handle:
            _kernel32.CloseHandle(self._handle)
            self._handle = None
