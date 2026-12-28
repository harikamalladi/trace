"""
Per-visitor limits for the public demo. Trace runs on Gemini's free tier,
whose daily quota is shared by everyone, so one visitor must not be able
to use it all up.

A sliding window: remember when each visitor (by IP address) last did
something, and refuse once they've done it `limit` times within `window`
seconds. Kept in memory, so a restart resets everyone's count. That's
fine for a demo: the worst case is a few extra questions.
"""

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int, action: str):
        self.limit = limit
        self.window = window_seconds
        self.action = action  # e.g. "questions", used in the error message
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, request: Request) -> None:
        """Count one use for this visitor, or raise 429 if they're over the limit."""
        visitor = client_ip(request)
        now = time.monotonic()
        with self._lock:
            hits = self._hits[visitor]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                # the oldest use in the window frees up first (a limit of 0 never frees up)
                wait = int(self.window - (now - hits[0])) + 1 if hits else self.window
                raise HTTPException(
                    status_code=429,
                    detail=f"Limit reached: {self.limit} {self.action} per {_describe(self.window, per=True)}. "
                    f"Try again in {_describe(wait)}.",
                )
            hits.append(now)


def client_ip(request: Request) -> str:
    # On Render, requests arrive through a proxy that puts the visitor's real
    # address first in X-Forwarded-For. Locally there's no proxy.
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _describe(seconds: int, per: bool = False) -> str:
    """'per hour' / 'in 1 hour': `per` drops the 1 for a single unit."""
    if seconds >= 86_400:
        n, unit = round(seconds / 86_400), "day"
    elif seconds >= 3600:
        n, unit = round(seconds / 3600), "hour"
    else:
        n, unit = max(1, round(seconds / 60)), "minute"
    if n == 1:
        return unit if per else f"1 {unit}"
    return f"{n} {unit}s"


# Each question is 1 to ~7 model calls; each new repo can be hundreds of embeddings.
questions_limiter = RateLimiter(limit=30, window_seconds=3600, action="questions")
new_repos_limiter = RateLimiter(limit=3, window_seconds=86_400, action="new repos")
