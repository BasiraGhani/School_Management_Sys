"""Human-facing running numbers (admission, staff, invoice, receipt): CLAUDE.md rule 7.

`next_sequence` reads and increments inside the caller's transaction, so a rolled-back
request does not consume a number. `with_for_update()` locks the row on PostgreSQL.
"""

from sqlalchemy import Integer, String, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.core.db import Base


class SequenceCounter(Base):
    __tablename__ = "sequences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(50), unique=True)
    next_value: Mapped[int] = mapped_column(Integer, default=1)


def next_sequence(db: Session, key: str) -> int:
    """Return the next number for `key` (1, 2, 3, …) and advance the counter."""
    counter = _locked_counter(db, key)
    if counter is None:
        try:
            # Savepoint: if another transaction created the row first, only this insert is undone.
            with db.begin_nested():
                db.add(SequenceCounter(key=key, next_value=1))
        except IntegrityError:
            pass
        counter = _locked_counter(db, key)
        assert counter is not None
    value = counter.next_value
    counter.next_value = value + 1
    db.flush()
    return value


def _locked_counter(db: Session, key: str) -> SequenceCounter | None:
    """The counter row, locked until the transaction ends (PostgreSQL), and read from the
    database even if this session already holds it: a waiting transaction must see the value
    the one before it committed, not a copy from earlier."""
    stmt = (
        select(SequenceCounter)
        .where(SequenceCounter.key == key)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return db.scalars(stmt).one_or_none()
