"""`next_sequence` under real concurrency: two sessions, two connections (P9-01)."""

import threading
import time
from collections.abc import Callable, Iterator

import pytest
from sqlalchemy import Engine, delete
from sqlalchemy.orm import Session

from app.core.db import create_db_engine
from app.core.sequences import SequenceCounter, next_sequence


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    """A separate engine: these sessions commit for real, outside the test's transaction."""
    engine = create_db_engine(database_url)
    yield engine
    with Session(engine) as db, db.begin():
        db.execute(delete(SequenceCounter).where(SequenceCounter.key.like("concurrency-%")))
    engine.dispose()


def in_thread(work: Callable[[], int]) -> tuple[threading.Thread, list[int]]:
    result: list[int] = []
    thread = threading.Thread(target=lambda: result.append(work()), daemon=True)
    thread.start()
    return thread, result


def take(engine: Engine, key: str, hold: float = 0.0) -> int:
    with Session(engine) as db, db.begin():
        value = next_sequence(db, key)
        time.sleep(hold)  # keep the row locked for a while before committing
        return value


def test_a_second_session_waits_for_the_first_and_gets_the_next_number(engine: Engine) -> None:
    take(engine, "concurrency-a")  # the counter exists: next is 2
    with Session(engine) as first, first.begin():
        mine = next_sequence(first, "concurrency-a")
        waiting, theirs = in_thread(lambda: take(engine, "concurrency-a"))
        time.sleep(0.5)
        assert waiting.is_alive()  # blocked on the row lock while `first` is open
    waiting.join(timeout=10)

    assert (mine, theirs) == (2, [3])


def test_two_sessions_creating_the_counter_at_once_get_different_numbers(engine: Engine) -> None:
    barrier = threading.Barrier(2)

    def race() -> int:
        barrier.wait()
        return take(engine, "concurrency-new", hold=0.2)

    one, first = in_thread(race)
    two, second = in_thread(race)
    one.join(timeout=10)
    two.join(timeout=10)

    assert sorted(first + second) == [1, 2]


def test_many_takers_never_share_a_number(engine: Engine) -> None:
    threads = [in_thread(lambda: take(engine, "concurrency-many")) for _ in range(8)]
    for thread, _ in threads:
        thread.join(timeout=20)

    numbers = sorted(n for _, result in threads for n in result)
    assert numbers == list(range(1, 9))
