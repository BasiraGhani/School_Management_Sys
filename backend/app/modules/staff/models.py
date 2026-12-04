"""Staff (DATA_MODEL.md: staff)."""

from datetime import date
from enum import StrEnum

from sqlalchemy import Date, ForeignKey, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import str_enum
from app.modules.users.models import User


class StaffGender(StrEnum):
    MALE = "male"
    FEMALE = "female"


class StaffType(StrEnum):
    TEACHER = "teacher"
    ADMINISTRATIVE = "administrative"
    SUPPORT = "support"


class StaffStatus(StrEnum):
    ACTIVE = "active"
    ON_LEAVE = "on_leave"
    LEFT = "left"


class Staff(TimestampMixin, Base):
    __tablename__ = "staff"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    staff_no: Mapped[str] = mapped_column(String(30), unique=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    father_name: Mapped[str | None] = mapped_column(String(100))
    gender: Mapped[StaffGender] = mapped_column(str_enum(StaffGender))
    phone: Mapped[str | None] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text)
    tazkira_no: Mapped[str | None] = mapped_column(String(50))
    staff_type: Mapped[StaffType] = mapped_column(str_enum(StaffType), index=True)
    qualification: Mapped[str | None] = mapped_column(String(200))
    hire_date: Mapped[date | None] = mapped_column(Date)
    # Money is a whole number in the school's currency (CLAUDE.md rule 4).
    base_salary: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    status: Mapped[StaffStatus] = mapped_column(
        str_enum(StaffStatus), default=StaffStatus.ACTIVE, index=True
    )
    # The day the status became `left` (cleared on return): staff attendance stops expecting
    # them from that date (P5-03).
    left_on: Mapped[date | None] = mapped_column(Date)
    # A user account belongs to at most one staff record (unique).
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), unique=True
    )
    photo_path: Mapped[str | None] = mapped_column(String(500))
    # Names, staff number and phone, normalised (core.text); kept up to date by the service.
    search_text: Mapped[str] = mapped_column(String(400), index=True)

    user: Mapped[User | None] = relationship()
