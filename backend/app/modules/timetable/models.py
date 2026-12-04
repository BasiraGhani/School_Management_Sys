"""Periods and the weekly timetable (DATA_MODEL.md: periods, timetable_entries)."""

from datetime import time

from sqlalchemy import ForeignKey, Integer, String, Time, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.modules.classes.models import Section, Shift
from app.modules.staff.models import Staff
from app.modules.subjects.models import Subject


class Period(TimestampMixin, Base):
    """A lesson slot or a break in a shift's day (FR-TCH-3)."""

    __tablename__ = "periods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    shift_id: Mapped[int | None] = mapped_column(
        ForeignKey("shifts.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(50))
    sort_order: Mapped[int] = mapped_column(Integer)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    is_break: Mapped[bool] = mapped_column(default=False, server_default=false())

    shift: Mapped[Shift | None] = relationship()


class TimetableEntry(TimestampMixin, Base):
    """One subject in one section at one period of one weekday (FR-TCH-4)."""

    __tablename__ = "timetable_entries"
    __table_args__ = (
        UniqueConstraint("section_id", "day_of_week", "period_id"),
        # A teacher is in one place at a time.
        UniqueConstraint("academic_year_id", "staff_id", "day_of_week", "period_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[int] = mapped_column(
        ForeignKey("academic_years.id", ondelete="RESTRICT"), index=True
    )
    section_id: Mapped[int] = mapped_column(
        ForeignKey("sections.id", ondelete="CASCADE"), index=True
    )
    day_of_week: Mapped[int] = mapped_column(Integer)  # 0 = Saturday … 6 = Friday
    period_id: Mapped[int] = mapped_column(
        ForeignKey("periods.id", ondelete="RESTRICT"), index=True
    )
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), index=True
    )
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id", ondelete="RESTRICT"), index=True)

    section: Mapped[Section] = relationship()
    period: Mapped[Period] = relationship()
    subject: Mapped[Subject] = relationship()
    staff: Mapped[Staff] = relationship()
