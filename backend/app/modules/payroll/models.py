"""Salary advances and monthly payroll (DATA_MODEL.md: staff_advances, payroll_runs,
payroll_items)."""

import datetime
from enum import StrEnum

from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import UTCDateTime, str_enum
from app.modules.payments.models import PaymentMethod
from app.modules.staff.models import Staff
from app.modules.users.models import User


class PayrollStatus(StrEnum):
    DRAFT = "draft"
    FINALIZED = "finalized"
    PAID = "paid"


class StaffAdvance(TimestampMixin, Base):
    __tablename__ = "staff_advances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id", ondelete="RESTRICT"), index=True)
    advance_date: Mapped[datetime.date] = mapped_column(Date)
    amount: Mapped[int] = mapped_column(Integer)
    settled_amount: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    note: Mapped[str | None] = mapped_column(String(255))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)

    staff: Mapped[Staff] = relationship()
    creator: Mapped[User] = relationship()


class PayrollRun(TimestampMixin, Base):
    __tablename__ = "payroll_runs"
    __table_args__ = (UniqueConstraint("period_year", "period_month"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period_year: Mapped[int] = mapped_column(Integer)
    period_month: Mapped[int] = mapped_column(Integer)
    status: Mapped[PayrollStatus] = mapped_column(
        str_enum(PayrollStatus), default=PayrollStatus.DRAFT
    )
    finalized_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    finalized_at: Mapped[datetime.datetime | None] = mapped_column(UTCDateTime)
    paid_on: Mapped[datetime.date | None] = mapped_column(Date)
    payment_method: Mapped[PaymentMethod | None] = mapped_column(str_enum(PaymentMethod))

    finalizer: Mapped[User | None] = relationship()
    items: Mapped[list["PayrollItem"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="PayrollItem.id",
    )


class PayrollItem(TimestampMixin, Base):
    __tablename__ = "payroll_items"
    __table_args__ = (UniqueConstraint("payroll_run_id", "staff_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    payroll_run_id: Mapped[int] = mapped_column(
        ForeignKey("payroll_runs.id", ondelete="CASCADE"), index=True
    )
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id", ondelete="RESTRICT"), index=True)
    base_salary: Mapped[int] = mapped_column(Integer)
    allowances: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    deductions: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    advance_deduction: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    net_amount: Mapped[int] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(255))

    run: Mapped[PayrollRun] = relationship(back_populates="items")
    staff: Mapped[Staff] = relationship()
