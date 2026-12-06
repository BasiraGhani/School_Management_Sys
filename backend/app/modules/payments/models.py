"""Payments and their allocations to invoices (DATA_MODEL.md: payments, payment_allocations).
Never edited after issue except for status and void fields (CLAUDE.md rule 15,
ARCHITECTURE.md §11)."""

import datetime
from enum import StrEnum

from sqlalchemy import Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import UTCDateTime, str_enum
from app.modules.invoices.models import Invoice
from app.modules.students.models import Student
from app.modules.users.models import User


class PaymentMethod(StrEnum):
    CASH = "cash"
    BANK = "bank"
    HAWALA = "hawala"
    MOBILE_MONEY = "mobile_money"


class PaymentStatus(StrEnum):
    VALID = "valid"
    VOID = "void"


class Payment(TimestampMixin, Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    receipt_no: Mapped[str] = mapped_column(String(30), unique=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), index=True
    )
    paid_on: Mapped[datetime.date] = mapped_column(Date, index=True)
    amount: Mapped[int] = mapped_column(Integer)
    method: Mapped[PaymentMethod] = mapped_column(str_enum(PaymentMethod))
    reference: Mapped[str | None] = mapped_column(String(100))
    note: Mapped[str | None] = mapped_column(String(255))
    received_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[PaymentStatus] = mapped_column(
        str_enum(PaymentStatus), default=PaymentStatus.VALID, index=True
    )
    void_reason: Mapped[str | None] = mapped_column(String(500))
    voided_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    voided_at: Mapped[datetime.datetime | None] = mapped_column(UTCDateTime)

    student: Mapped[Student] = relationship()
    receiver: Mapped[User] = relationship(foreign_keys=[received_by])
    voider: Mapped[User | None] = relationship(foreign_keys=[voided_by])
    allocations: Mapped[list["PaymentAllocation"]] = relationship(
        back_populates="payment",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="PaymentAllocation.id",
    )


class PaymentAllocation(TimestampMixin, Base):
    __tablename__ = "payment_allocations"
    __table_args__ = (UniqueConstraint("payment_id", "invoice_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    payment_id: Mapped[int] = mapped_column(
        ForeignKey("payments.id", ondelete="CASCADE"), index=True
    )
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="RESTRICT"), index=True
    )
    amount: Mapped[int] = mapped_column(Integer)

    payment: Mapped[Payment] = relationship(back_populates="allocations")
    invoice: Mapped[Invoice] = relationship()
