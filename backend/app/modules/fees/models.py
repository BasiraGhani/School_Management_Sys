"""Fee types, fee plans and student discounts (DATA_MODEL.md: fee_types, fee_plans,
student_discounts). Money is a whole number in the school's currency (CLAUDE.md rule 4)."""

import datetime
from enum import StrEnum

from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import str_enum
from app.modules.academics.models import AcademicYear
from app.modules.classes.models import GradeLevel
from app.modules.enrollments.models import Enrollment
from app.modules.users.models import User


class FeeFrequency(StrEnum):
    MONTHLY = "monthly"
    TERM = "term"
    ANNUAL = "annual"
    ONE_TIME = "one_time"


class DiscountKind(StrEnum):
    PERCENT = "percent"
    FIXED = "fixed"


class FeeType(TimestampMixin, Base):
    __tablename__ = "fee_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    code: Mapped[str] = mapped_column(String(30), unique=True)
    frequency: Mapped[FeeFrequency] = mapped_column(str_enum(FeeFrequency))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())


class FeePlan(TimestampMixin, Base):
    """The amount of a fee type for a grade in a year (FR-FEE-2)."""

    __tablename__ = "fee_plans"
    __table_args__ = (UniqueConstraint("academic_year_id", "grade_level_id", "fee_type_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[int] = mapped_column(
        ForeignKey("academic_years.id", ondelete="RESTRICT"), index=True
    )
    grade_level_id: Mapped[int] = mapped_column(
        ForeignKey("grade_levels.id", ondelete="RESTRICT"), index=True
    )
    fee_type_id: Mapped[int] = mapped_column(
        ForeignKey("fee_types.id", ondelete="RESTRICT"), index=True
    )
    amount: Mapped[int] = mapped_column(Integer)

    academic_year: Mapped[AcademicYear] = relationship()
    grade_level: Mapped[GradeLevel] = relationship()
    fee_type: Mapped[FeeType] = relationship()


class StudentDiscount(TimestampMixin, Base):
    """A reduction on one fee type (or all) for an enrollment (FR-FEE-3)."""

    __tablename__ = "student_discounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), index=True
    )
    fee_type_id: Mapped[int | None] = mapped_column(
        ForeignKey("fee_types.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[DiscountKind] = mapped_column(str_enum(DiscountKind))
    value: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(255))
    approved_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    valid_from: Mapped[datetime.date | None] = mapped_column(Date)
    valid_to: Mapped[datetime.date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())

    enrollment: Mapped[Enrollment] = relationship()
    fee_type: Mapped[FeeType | None] = relationship()
    approver: Mapped[User] = relationship()
