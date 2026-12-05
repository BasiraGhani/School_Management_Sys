"""Invoices and their lines (DATA_MODEL.md: invoices, invoice_lines). Never edited after issue
except for status, void fields and `paid_total` (CLAUDE.md rule 15, ARCHITECTURE.md §11)."""

import datetime
from enum import StrEnum

from sqlalchemy import Date, ForeignKey, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import UTCDateTime, str_enum
from app.modules.enrollments.models import Enrollment
from app.modules.fees.models import FeeType
from app.modules.students.models import Student
from app.modules.users.models import User


class InvoiceStatus(StrEnum):
    UNPAID = "unpaid"
    PARTIAL = "partial"
    PAID = "paid"
    VOID = "void"


class Invoice(TimestampMixin, Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_no: Mapped[str] = mapped_column(String(30), unique=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="RESTRICT"), index=True
    )
    enrollment_id: Mapped[int] = mapped_column(
        ForeignKey("enrollments.id", ondelete="RESTRICT"), index=True
    )
    period_year: Mapped[int | None] = mapped_column(Integer)
    period_month: Mapped[int | None] = mapped_column(Integer)
    issue_date: Mapped[datetime.date] = mapped_column(Date)
    due_date: Mapped[datetime.date] = mapped_column(Date, index=True)
    subtotal: Mapped[int] = mapped_column(Integer)
    discount_total: Mapped[int] = mapped_column(Integer)
    total: Mapped[int] = mapped_column(Integer)
    paid_total: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    status: Mapped[InvoiceStatus] = mapped_column(
        str_enum(InvoiceStatus), default=InvoiceStatus.UNPAID, index=True
    )
    # "M:{enrollment_id}:{year}:{month}" for generated invoices; cleared when voided.
    batch_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    void_reason: Mapped[str | None] = mapped_column(String(500))
    voided_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    voided_at: Mapped[datetime.datetime | None] = mapped_column(UTCDateTime)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)

    student: Mapped[Student] = relationship()
    enrollment: Mapped[Enrollment] = relationship()
    voider: Mapped[User | None] = relationship(foreign_keys=[voided_by])
    creator: Mapped[User] = relationship(foreign_keys=[created_by])
    lines: Mapped[list["InvoiceLine"]] = relationship(
        back_populates="invoice",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="InvoiceLine.id",
    )


class InvoiceLine(TimestampMixin, Base):
    __tablename__ = "invoice_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_id: Mapped[int] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), index=True
    )
    fee_type_id: Mapped[int] = mapped_column(
        ForeignKey("fee_types.id", ondelete="RESTRICT"), index=True
    )
    description: Mapped[str] = mapped_column(String(255))
    amount: Mapped[int] = mapped_column(Integer)
    discount_amount: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    net_amount: Mapped[int] = mapped_column(Integer)

    invoice: Mapped[Invoice] = relationship(back_populates="lines")
    fee_type: Mapped[FeeType] = relationship()
