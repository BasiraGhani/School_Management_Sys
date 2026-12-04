"""Grade levels, shifts and sections (DATA_MODEL.md: grade_levels, shifts, sections)."""

from datetime import time
from enum import StrEnum

from sqlalchemy import ForeignKey, Integer, String, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import str_enum
from app.modules.academics.models import AcademicYear
from app.modules.staff.models import Staff


class SectionGender(StrEnum):
    BOYS = "boys"
    GIRLS = "girls"
    MIXED = "mixed"


class GradeLevel(TimestampMixin, Base):
    __tablename__ = "grade_levels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    level_number: Mapped[int] = mapped_column(Integer, unique=True)


class Shift(TimestampMixin, Base):
    __tablename__ = "shifts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    start_time: Mapped[time | None] = mapped_column(Time)
    end_time: Mapped[time | None] = mapped_column(Time)


class Section(TimestampMixin, Base):
    __tablename__ = "sections"
    __table_args__ = (UniqueConstraint("academic_year_id", "grade_level_id", "name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[int] = mapped_column(
        ForeignKey("academic_years.id", ondelete="RESTRICT"), index=True
    )
    grade_level_id: Mapped[int] = mapped_column(
        ForeignKey("grade_levels.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(50))
    shift_id: Mapped[int | None] = mapped_column(
        ForeignKey("shifts.id", ondelete="RESTRICT"), index=True
    )
    gender: Mapped[SectionGender] = mapped_column(str_enum(SectionGender))
    capacity: Mapped[int | None] = mapped_column(Integer)
    room: Mapped[str | None] = mapped_column(String(50))
    class_teacher_id: Mapped[int | None] = mapped_column(
        ForeignKey("staff.id", ondelete="RESTRICT"), index=True
    )

    academic_year: Mapped[AcademicYear] = relationship()
    grade_level: Mapped[GradeLevel] = relationship()
    shift: Mapped[Shift | None] = relationship()
    class_teacher: Mapped[Staff | None] = relationship()
