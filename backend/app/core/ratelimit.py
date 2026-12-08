"""In-memory sliding-window rate limits (NFR-SEC, P9-02).

Used for the public sign-in endpoints: a request is refused with 429 `rate_limited` once a key
(an IP address or a username) has made `limit` attempts in the last `window` seconds. Attempts
are counted whether or not they succeed, so guessing passwords and flooding refresh both slow
down. The counts live in the process: one installation runs one server process (D-076); with
several workers each keeps its own counts, which only makes the limit looser, never stricter.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from app.core.errors import TooManyRequests


@dataclass(frozen=True)
class Limit:
    """At most `count` attempts per key in `window` seconds."""

    count: int
    window: float


class RateLimiter:
    """Thread-safe: FastAPI runs synchronous endpoints on a thread pool."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: dict[tuple[str, str], deque[float]] = {}

    def hit(self, scope: str, key: str, limit: Limit) -> None:
        """Count one attempt by `key`, or raise TooManyRequests if it has no attempts left.

        A refused attempt is not counted, so waiting out `Retry-After` is always enough."""
        now = self._clock()
        with self._lock:
            hits = self._hits.setdefault((scope, key), deque())
            while hits and hits[0] <= now - limit.window:
                hits.popleft()
            if len(hits) >= limit.count:
                raise TooManyRequests(retry_after=max(1, math.ceil(hits[0] + limit.window - now)))
            hits.append(now)
            if len(self._hits) > 10_000:
                self._forget_idle(now, limit.window)

    def _forget_idle(self, now: float, window: float) -> None:
        """Drop keys with no recent attempts, so the table cannot grow without bound."""
        for key in [k for k, hits in self._hits.items() if not hits or hits[-1] <= now - window]:
            del self._hits[key]
