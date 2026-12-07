"""Per-session and global action limits for a shared lab.

The API's own rate limit is per API key, and in a hosted lab every visitor shares the lab's key,
so it acts as a global ceiling. These limits sit in front of it in the UI (Streamlit server)
process, so a browser cannot skip them by re-enabling a control or replaying a message: each
browser session gets its own budget per action, all sessions share a global budget, and the
timeout demo (which deliberately occupies a worker until the tool timeout fires) runs one at a
time.

Actions:

* ``run``, ``query``, ``demo``: things a visitor starts (each started run counts once);
* ``lookup``: fetching a run or its stored trace for the explorer (cached results are free);
* ``poll``: one automatic status check of one active run;
* ``cancel``: one cancellation request;
* ``api``: every HTTP request the session makes to the API, whatever caused it. This is the
  backstop for anything not covered above; the client refuses the request when it is spent.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

WINDOW_SECONDS = 600.0
# action -> (per-session limit, global limit) per WINDOW_SECONDS. Each started run counts once.
PUBLIC_BUDGETS: dict[str, tuple[int, int]] = {
    "run": (40, 600),
    "query": (40, 600),
    "demo": (10, 120),
    "lookup": (120, 1_000),
    "poll": (300, 2_000),
    "cancel": (20, 200),
    # Below the API's shared-key limit over the same window (300 per minute), so visitors are
    # refused politely here before the API starts refusing everyone.
    "api": (600, 2_400),
}
LOCAL_BUDGETS: dict[str, tuple[int, int]] = dict.fromkeys(PUBLIC_BUDGETS, (10_000, 100_000))
MAX_TRACKED_SESSIONS = 5_000
# Automatic status polling of active runs (the browser's timer only asks; the server decides).
PUBLIC_POLL_INTERVAL_SECONDS = 2.0
LOCAL_POLL_INTERVAL_SECONDS = 1.0
# A run is polled automatically for at most this long after it was submitted (the hosted API's
# job timeout is 120 s); after that the visitor refreshes it from the explorer.
MAX_POLL_SECONDS = 180.0
# The sidebar's API health check is reused for this long instead of running on every rerun.
HEALTH_CACHE_SECONDS = 15.0


@dataclass
class ActionLimiter:
    budgets: dict[str, tuple[int, int]]
    window: float = WINDOW_SECONDS
    clock: Callable[[], float] = time.monotonic
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _global: dict[str, deque[float]] = field(default_factory=dict, repr=False)
    _sessions: dict[tuple[str, str], deque[float]] = field(default_factory=dict, repr=False)

    def _prune(self, events: deque[float], now: float) -> None:
        while events and now - events[0] > self.window:
            events.popleft()

    def acquire(self, session: str, action: str, cost: int = 1) -> float:
        """Record ``cost`` uses and return 0, or return the seconds to wait without recording."""
        return self.acquire_many(session, {action: cost})

    def acquire_many(self, session: str, costs: dict[str, int]) -> float:
        """All-or-nothing: record every cost and return 0, or record none and return the
        longest wait. Unknown actions raise ``KeyError`` (a missing budget is a bug)."""
        budgets = {action: self.budgets[action] for action in costs}
        with self._lock:
            now = self.clock()
            if len(self._sessions) > MAX_TRACKED_SESSIONS:
                self._sessions = {
                    k: v for k, v in self._sessions.items() if v and now - v[-1] <= self.window
                }
            waits: list[float] = []
            queues = []
            for action, cost in costs.items():
                per_session, global_limit = budgets[action]
                mine = self._sessions.setdefault((session, action), deque())
                shared = self._global.setdefault(action, deque())
                self._prune(mine, now)
                self._prune(shared, now)
                if len(mine) + cost > per_session:
                    waits.append(self.window - (now - mine[0]) if mine else self.window)
                if len(shared) + cost > global_limit:
                    waits.append(self.window - (now - shared[0]) if shared else self.window)
                queues.append((mine, shared, cost))
            if waits:
                return max(1.0, max(waits))
            for mine, shared, cost in queues:
                mine.extend([now] * cost)
                shared.extend([now] * cost)
            return 0.0


# The timeout demo holds a SQL worker until the tool timeout fires; one at a time per process.
TIMEOUT_DEMO_LOCK = threading.Lock()
