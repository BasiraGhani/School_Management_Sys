"""The sliding-window rate limiter (P9-02)."""

import pytest

from app.core.errors import TooManyRequests
from app.core.ratelimit import Limit, RateLimiter

LIMIT = Limit(count=3, window=60)


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def test_the_attempt_after_the_limit_is_refused_with_the_wait(clock: FakeClock) -> None:
    limiter = RateLimiter(clock)
    for _ in range(3):
        limiter.hit("login", "1.2.3.4", LIMIT)
        clock.now += 10

    with pytest.raises(TooManyRequests) as refused:
        limiter.hit("login", "1.2.3.4", LIMIT)

    # The first attempt (at 1000) leaves the window at 1060; now is 1030.
    assert refused.value.details == {"retry_after": 30}
    assert refused.value.headers == {"Retry-After": "30"}


def test_attempts_leave_the_window(clock: FakeClock) -> None:
    limiter = RateLimiter(clock)
    for _ in range(3):
        limiter.hit("login", "a", LIMIT)

    clock.now += 60

    limiter.hit("login", "a", LIMIT)


def test_refused_attempts_do_not_extend_the_wait(clock: FakeClock) -> None:
    limiter = RateLimiter(clock)
    for _ in range(3):
        limiter.hit("login", "a", LIMIT)
    for _ in range(5):
        with pytest.raises(TooManyRequests):
            limiter.hit("login", "a", LIMIT)

    clock.now += 60

    limiter.hit("login", "a", LIMIT)


def test_keys_and_scopes_are_counted_apart(clock: FakeClock) -> None:
    limiter = RateLimiter(clock)
    for _ in range(3):
        limiter.hit("login", "a", LIMIT)

    limiter.hit("login", "b", LIMIT)
    limiter.hit("refresh", "a", LIMIT)


def test_the_wait_is_at_least_one_second(clock: FakeClock) -> None:
    limiter = RateLimiter(clock)
    for _ in range(3):
        limiter.hit("login", "a", LIMIT)
    clock.now += 59.9

    with pytest.raises(TooManyRequests) as refused:
        limiter.hit("login", "a", LIMIT)

    assert refused.value.details == {"retry_after": 1}


def test_idle_keys_are_forgotten(clock: FakeClock) -> None:
    limiter = RateLimiter(clock)
    for n in range(10_001):
        limiter.hit("login", str(n), LIMIT)
    clock.now += 61

    limiter.hit("login", "new", LIMIT)

    assert len(limiter._hits) == 1
