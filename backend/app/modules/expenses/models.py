"""Expense categories and expenses (DATA_MODEL.md: expense_categories, expenses). An expense is
corrected by voiding it and entering it again; only its creator may edit it, on the day it was
entered (CLAUDE.md rule 15)."""

import datetime
from enum import StrEnum

from sqlalchemy import Date, ForeignKey, Integer, String, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import str_enum
from app.modules.users.models import User


class ExpenseStatus(StrEnum):
    VALID = "valid"
    VOID = "void"


class ExpenseCategory(TimestampMixin, Base):
    __tablename__ = "expense_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    is_active: Mapped[bool] = mapped_column(default=True, server_default=true())


class Expense(TimestampMixin, Base):
    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    expense_date: Mapped[datetime.date] = mapped_column(Date, index=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("expense_categories.id", ondelete="RESTRICT"), index=True
    )
    amount: Mapped[int] = mapped_column(Integer)
    payee: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(String(500))
    reference: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[ExpenseStatus] = mapped_column(
        str_enum(ExpenseStatus), default=ExpenseStatus.VALID
    )
    void_reason: Mapped[str | None] = mapped_column(String(500))
    voided_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)

    category: Mapped[ExpenseCategory] = relationship()
    creator: Mapped[User] = relationship(foreign_keys=[created_by])
    voider: Mapped[User | None] = relationship(foreign_keys=[voided_by])
