from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import psutil
from pydantic import BaseModel, ConfigDict


class ResourceSample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    duration_seconds: float = 0.0
    rss_start_mib: float = 0.0
    rss_end_mib: float = 0.0
    rss_peak_mib: float = 0.0
    rss_delta_mib: float = 0.0
    cpu_percent_last: float = 0.0
    vram_gib: float | None = None
    vram_reason: str = "CPU-only host; no CUDA or VRAM telemetry was measured"


class ResourceSampler:
    def __init__(self, process: psutil.Process | None = None, interval: float = 0.05) -> None:
        if interval <= 0:
            raise ValueError("sample interval must be positive")
        self.process = process or psutil.Process()
        self.interval = interval
        self.samples: list[float] = []

    def _read(self) -> float:
        return self.process.memory_info().rss / (1024 * 1024)

    def _loop(self, stop: threading.Event) -> None:
        self.process.cpu_percent(None)
        while not stop.wait(self.interval):
            self.samples.append(self._read())
            self.process.cpu_percent(None)

    @contextmanager
    def measure(self) -> Iterator[ResourceSample]:
        sample = ResourceSample()
        start = time.perf_counter()
        sample.rss_start_mib = self._read()
        stop = threading.Event()
        thread = threading.Thread(target=self._loop, args=(stop,), daemon=True)
        thread.start()
        try:
            yield sample
        finally:
            stop.set()
            thread.join(timeout=max(1.0, self.interval * 5))
            sample.rss_end_mib = self._read()
            sample.rss_peak_mib = max([sample.rss_start_mib, sample.rss_end_mib, *self.samples])
            sample.rss_delta_mib = sample.rss_end_mib - sample.rss_start_mib
            sample.cpu_percent_last = self.process.cpu_percent(None)
            sample.duration_seconds = time.perf_counter() - start
