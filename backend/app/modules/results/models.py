"""Stored annual results (DATA_MODEL.md: annual_results, annual_result_subjects)."""

import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import UTCDateTime, str_enum
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment
from app.modules.results.engine import Outcome
from app.modules.subjects.models import Subject
from app.modules.users.models import User


class FinalOutcome(StrEnum):
    """After retakes (P6-06)."""

    PASS = "pass"
    FAIL = "fail"
    DEPRIVED = "deprived"


class AnnualResult(TimestampMixin, Base):
    """A student's computed year: the snapshot the engine returned (FR-RES-1…3)."""

    __tablename__ = "annual_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), unique=True
    )
    section_id: Mapped[int] = mapped_column(
        ForeignKey("sections.id", ondelete="RESTRICT"), index=True
    )
    total: Mapped[int] = mapped_column(Integer)
    max_total: Mapped[int] = mapped_column(Integer)
    percentage_x100: Mapped[int] = mapped_column(Integer)
    absence_percent_x100: Mapped[int] = mapped_column(Integer)
    failed_subjects: Mapped[int] = mapped_column(Integer)
    outcome: Mapped[Outcome] = mapped_column(str_enum(Outcome))
    rank: Mapped[int | None] = mapped_column(Integer)
    final_outcome: Mapped[FinalOutcome | None] = mapped_column(str_enum(FinalOutcome))
    override_reason: Mapped[str | None] = mapped_column(String(500))
    overridden_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    computed_at: Mapped[datetime.datetime] = mapped_column(UTCDateTime)
    finalized_at: Mapped[datetime.datetime | None] = mapped_column(UTCDateTime)

    enrollment: Mapped[Enrollment] = relationship()
    section: Mapped[Section] = relationship()
    overrider: Mapped[User | None] = relationship()
    subjects: Mapped[list["AnnualResultSubject"]] = relationship(
        back_populates="result",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AnnualResultSubject.id",
    )


class AnnualResultSubject(TimestampMixin, Base):
    __tablename__ = "annual_result_subjects"
    __table_args__ = (UniqueConstraint("annual_result_id", "subject_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    annual_result_id: Mapped[int] = mapped_column(
        ForeignKey("annual_results.id", ondelete="CASCADE"), index=True
    )
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), index=True
    )
    midterm_marks: Mapped[int | None] = mapped_column(Integer)
    final_marks: Mapped[int | None] = mapped_column(Integer)
    retake_marks: Mapped[int | None] = mapped_column(Integer)
    subject_total: Mapped[int] = mapped_column(Integer)
    passed: Mapped[bool] = mapped_column()
    midterm_absent: Mapped[bool] = mapped_column(default=False, server_default=false())
    final_absent: Mapped[bool] = mapped_column(default=False, server_default=false())

    result: Mapped[AnnualResult] = relationship(back_populates="subjects")
    subject: Mapped[Subject] = relationship()
