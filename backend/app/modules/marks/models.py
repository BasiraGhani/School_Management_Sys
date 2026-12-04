"""Mark sheets and marks (DATA_MODEL.md: mark_sheets, marks)."""

import datetime
from enum import StrEnum

from sqlalchemy import ForeignKey, Integer, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import UTCDateTime, str_enum
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment
from app.modules.exams.models import Exam
from app.modules.subjects.models import Subject
from app.modules.users.models import User


class SheetStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    LOCKED = "locked"


class MarkSheet(TimestampMixin, Base):
    """One exam, one section, one subject (FR-EXM-2, FR-EXM-3)."""

    __tablename__ = "mark_sheets"
    __table_args__ = (UniqueConstraint("exam_id", "section_id", "subject_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="RESTRICT"), index=True)
    section_id: Mapped[int] = mapped_column(
        ForeignKey("sections.id", ondelete="RESTRICT"), index=True
    )
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[SheetStatus] = mapped_column(str_enum(SheetStatus), default=SheetStatus.DRAFT)
    submitted_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    submitted_at: Mapped[datetime.datetime | None] = mapped_column(UTCDateTime)
    locked_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    locked_at: Mapped[datetime.datetime | None] = mapped_column(UTCDateTime)

    exam: Mapped[Exam] = relationship()
    section: Mapped[Section] = relationship()
    subject: Mapped[Subject] = relationship()
    submitter: Mapped[User | None] = relationship(foreign_keys=[submitted_by])
    locker: Mapped[User | None] = relationship(foreign_keys=[locked_by])
    marks: Mapped[list["Mark"]] = relationship(
        back_populates="sheet", cascade="all, delete-orphan", passive_deletes=True
    )


class Mark(TimestampMixin, Base):
    """A student's mark on a sheet, or absent (NFR-DATA-2: an integer)."""

    __tablename__ = "marks"
    __table_args__ = (UniqueConstraint("mark_sheet_id", "enrollment_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mark_sheet_id: Mapped[int] = mapped_column(
        ForeignKey("mark_sheets.id", ondelete="CASCADE"), index=True
    )
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), index=True
    )
    marks_obtained: Mapped[int | None] = mapped_column(Integer)
    is_absent: Mapped[bool] = mapped_column(default=False, server_default=false())
    entered_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)

    sheet: Mapped[MarkSheet] = relationship(back_populates="marks")
    enrollment: Mapped[Enrollment] = relationship()
