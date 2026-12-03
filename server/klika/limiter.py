# server/klika/limiter.py
"""In-memory brute-force limiter, keyed by client IP."""
from __future__ import annotations

import ipaddress
import threading
import time
from collections import deque
from collections.abc import Callable

MAX_FAILURES = 10
WINDOW_SECONDS = 600
LOCKOUT_SECONDS = 900
MAX_TRACKED_IPS = 10_000


def client_ip(headers: dict[bytes, bytes], peer: str | None) -> str:
    """Last X-Forwarded-For entry (appended by the reverse proxy; earlier ones are client-controlled)."""
    forwarded = headers.get(b"x-forwarded-for", b"").decode("latin-1")
    last = forwarded.split(",")[-1].strip()
    try:
        return str(ipaddress.ip_address(last))
    except ValueError:
        return peer or "unknown"


class BruteForceLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._failures: dict[str, deque[float]] = {}
        self._locked_until: dict[str, float] = {}
        self._lock = threading.Lock()

    def retry_after(self, ip: str) -> int:
        """Seconds the IP stays locked out, 0 when it may proceed."""
        with self._lock:
            until = self._locked_until.get(ip, 0.0)
            now = self._clock()
            if until <= now:
                self._locked_until.pop(ip, None)
                return 0
            return int(until - now) + 1

    def record_failure(self, ip: str) -> None:
        with self._lock:
            now = self._clock()
            if len(self._failures) >= MAX_TRACKED_IPS:
                self._prune(now)
            hits = self._failures.setdefault(ip, deque())
            hits.append(now)
            while hits and hits[0] <= now - WINDOW_SECONDS:
                hits.popleft()
            if len(hits) >= MAX_FAILURES:
                self._locked_until[ip] = now + LOCKOUT_SECONDS
                del self._failures[ip]

    def _prune(self, now: float) -> None:
        for ip in [i for i, h in self._failures.items() if not h or h[-1] <= now - WINDOW_SECONDS]:
            del self._failures[ip]
        for ip in [i for i, u in self._locked_until.items() if u <= now]:
            del self._locked_until[ip]
