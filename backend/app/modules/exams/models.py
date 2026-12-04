"""Exams of an academic year (DATA_MODEL.md: exams; D-009)."""

import datetime
from enum import StrEnum

from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import str_enum
from app.modules.academics.models import AcademicYear, Term


class ExamKind(StrEnum):
    MIDTERM = "midterm"
    FINAL = "final"
    RETAKE = "retake"


class ExamStatus(StrEnum):
    DRAFT = "draft"
    OPEN = "open"
    CLOSED = "closed"


class Exam(TimestampMixin, Base):
    """One midterm, one final and one retake exam per year (FR-EXM-1)."""

    __tablename__ = "exams"
    __table_args__ = (UniqueConstraint("academic_year_id", "kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[int] = mapped_column(
        ForeignKey("academic_years.id", ondelete="RESTRICT"), index=True
    )
    term_id: Mapped[int | None] = mapped_column(
        ForeignKey("terms.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[ExamKind] = mapped_column(str_enum(ExamKind))
    max_marks: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[datetime.date | None] = mapped_column(Date)
    end_date: Mapped[datetime.date | None] = mapped_column(Date)
    status: Mapped[ExamStatus] = mapped_column(str_enum(ExamStatus), default=ExamStatus.DRAFT)

    academic_year: Mapped[AcademicYear] = relationship()
    term: Mapped[Term | None] = relationship()
