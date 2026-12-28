"""
Shared retry/backoff helper for Gemini API calls. Free-tier calls hit
transient server overload (503) and rate limits (429) often enough that
every script making API calls should use this instead of failing outright.
"""

import time

from google.genai import errors

# Total seconds spent sleeping between retries, across the whole process.
# The eval subtracts it from latency: waiting out a 429/503 is the free
# tier's queue, not time the engine spent answering.
retry_sleep_seconds = 0.0


def _sleep(delay: float) -> None:
    global retry_sleep_seconds
    time.sleep(delay)
    retry_sleep_seconds += delay


def call_with_retry(fn, max_retries: int = 5, base_delay: float = 10.0):
    """Retry on transient server overload (503) or rate limits (429)
    with exponential backoff. Anything else raises immediately."""
    for attempt in range(max_retries):
        try:
            return fn()
        except errors.ServerError as e:
            if attempt == max_retries - 1:
                raise
            delay = base_delay * (2**attempt)
            print(f"  ({e.code} server error, retrying in {delay:.0f}s...)")
            _sleep(delay)
        except errors.ClientError as e:
            if e.code != 429 or attempt == max_retries - 1:
                raise
            delay = base_delay * (2**attempt)
            print(f"  (429 rate limited, retrying in {delay:.0f}s...)")
            _sleep(delay)
