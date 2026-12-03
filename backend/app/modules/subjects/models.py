"""Subjects and the curriculum of each grade (DATA_MODEL.md: subjects, grade_subjects)."""

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin


class Subject(TimestampMixin, Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    # Stored in upper case, so the unique constraint ignores case on every database.
    code: Mapped[str] = mapped_column(String(20), unique=True)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())


class GradeSubject(TimestampMixin, Base):
    __tablename__ = "grade_subjects"
    __table_args__ = (UniqueConstraint("grade_level_id", "subject_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    grade_level_id: Mapped[int] = mapped_column(
        ForeignKey("grade_levels.id", ondelete="RESTRICT"), index=True
    )
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), index=True
    )
    sort_order: Mapped[int] = mapped_column(Integer)
    counts_in_total: Mapped[bool] = mapped_column(default=True, server_default=true())

    subject: Mapped[Subject] = relationship()
