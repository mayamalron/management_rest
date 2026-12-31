"""Slows down password guessing. Kept in memory: the API runs as one process, and a restart
only forgets recent failures."""

import threading
import time
from collections import defaultdict, deque

WINDOW_SECONDS = 15 * 60
PER_EMAIL = 10  # failures for one email from one address
PER_ADDRESS = 50  # failures from one address, whatever the email


class LoginLimit:
    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.failures: dict[tuple[str, ...], deque[float]] = defaultdict(deque)
        self.lock = threading.Lock()

    def _recent(self, key: tuple[str, ...], now: float) -> deque[float]:
        times = self.failures[key]
        while times and times[0] <= now - WINDOW_SECONDS:
            times.popleft()
        return times

    def wait_seconds(self, address: str, email: str) -> int:
        """0 when another attempt is allowed."""
        now, waits = self.clock(), [0]
        with self.lock:
            for key, limit in (((address, email), PER_EMAIL), ((address,), PER_ADDRESS)):
                times = self._recent(key, now)
                if len(times) >= limit:
                    waits.append(int(times[-limit] + WINDOW_SECONDS - now) + 1)
        return max(waits)

    def failed(self, address: str, email: str) -> None:
        now = self.clock()
        with self.lock:
            for key in [k for k in self.failures if not self._recent(k, now)]:
                del self.failures[key]  # don't grow forever
            self.failures[(address, email)].append(now)
            self.failures[(address,)].append(now)

    def succeeded(self, address: str, email: str) -> None:
        with self.lock:
            self.failures.pop((address, email), None)


_limit = LoginLimit()


def get_login_limit() -> LoginLimit:
    return _limit
