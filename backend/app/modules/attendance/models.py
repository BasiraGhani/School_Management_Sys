"""Daily attendance (DATA_MODEL.md: attendance_sessions, student_attendance, staff_attendance)."""

import datetime
from enum import StrEnum

from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import str_enum
from app.modules.classes.models import Section
from app.modules.enrollments.models import Enrollment
from app.modules.staff.models import Staff
from app.modules.users.models import User


class AttendanceStatus(StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    LATE = "late"
    SICK = "sick"
    LEAVE = "leave"


class AttendanceSession(TimestampMixin, Base):
    """Attendance taken for one section on one day (FR-ATT-1); `updated_at` is when it was last
    saved and `taken_by` who saved it."""

    __tablename__ = "attendance_sessions"
    __table_args__ = (UniqueConstraint("section_id", "date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    section_id: Mapped[int] = mapped_column(
        ForeignKey("sections.id", ondelete="RESTRICT"), index=True
    )
    date: Mapped[datetime.date] = mapped_column(Date)
    taken_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)

    section: Mapped[Section] = relationship()
    taker: Mapped[User] = relationship()
    records: Mapped[list["StudentAttendance"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", passive_deletes=True
    )


class StudentAttendance(TimestampMixin, Base):
    """One student's status on one day."""

    __tablename__ = "student_attendance"
    __table_args__ = (UniqueConstraint("enrollment_id", "date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("attendance_sessions.id", ondelete="CASCADE"), index=True
    )
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), index=True
    )
    date: Mapped[datetime.date] = mapped_column(Date)
    status: Mapped[AttendanceStatus] = mapped_column(str_enum(AttendanceStatus))
    note: Mapped[str | None] = mapped_column(String(255))

    session: Mapped[AttendanceSession] = relationship(back_populates="records")
    enrollment: Mapped[Enrollment] = relationship()


class StaffAttendance(TimestampMixin, Base):
    """One staff member's status on one day (FR-ATT-6); `marked_by` saved it last."""

    __tablename__ = "staff_attendance"
    __table_args__ = (UniqueConstraint("staff_id", "date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id", ondelete="RESTRICT"), index=True)
    date: Mapped[datetime.date] = mapped_column(Date)
    status: Mapped[AttendanceStatus] = mapped_column(str_enum(AttendanceStatus))
    note: Mapped[str | None] = mapped_column(String(255))
    marked_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)

    staff: Mapped[Staff] = relationship()
    marker: Mapped[User] = relationship()
