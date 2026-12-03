"""Students and guardians (DATA_MODEL.md: students, guardians, student_guardians)."""

from datetime import date
from enum import StrEnum

from sqlalchemy import (
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import str_enum


class StudentGender(StrEnum):
    MALE = "male"
    FEMALE = "female"


class StudentStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    WITHDRAWN = "withdrawn"
    TRANSFERRED_OUT = "transferred_out"
    GRADUATED = "graduated"


class GuardianRelation(StrEnum):
    FATHER = "father"
    MOTHER = "mother"
    BROTHER = "brother"
    SISTER = "sister"
    UNCLE = "uncle"
    GRANDFATHER = "grandfather"
    OTHER = "other"


class Student(TimestampMixin, Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    admission_no: Mapped[str] = mapped_column(String(30), unique=True)
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str | None] = mapped_column(String(100))
    father_name: Mapped[str] = mapped_column(String(100))
    grandfather_name: Mapped[str | None] = mapped_column(String(100))
    name_en: Mapped[str | None] = mapped_column(String(200))
    gender: Mapped[StudentGender] = mapped_column(str_enum(StudentGender))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    place_of_birth: Mapped[str | None] = mapped_column(String(100))
    tazkira_no: Mapped[str | None] = mapped_column(String(50))
    phone: Mapped[str | None] = mapped_column(String(30))
    province: Mapped[str | None] = mapped_column(String(100))
    district: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(Text)
    previous_school: Mapped[str | None] = mapped_column(String(200))
    admission_date: Mapped[date] = mapped_column(Date)
    status: Mapped[StudentStatus] = mapped_column(
        str_enum(StudentStatus), default=StudentStatus.ACTIVE, index=True
    )
    status_date: Mapped[date | None] = mapped_column(Date)
    status_reason: Mapped[str | None] = mapped_column(String(500))
    photo_path: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text)
    # Names, admission number and phone, normalised (core.text.normalize_search_text);
    # kept up to date by the service on every write.
    search_text: Mapped[str] = mapped_column(String(600), index=True)

    guardian_links: Mapped[list["StudentGuardian"]] = relationship(
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="StudentGuardian.id",
    )


class Guardian(TimestampMixin, Base):
    __tablename__ = "guardians"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str] = mapped_column(String(30), index=True)
    phone_alt: Mapped[str | None] = mapped_column(String(30))
    occupation: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(Text)
    tazkira_no: Mapped[str | None] = mapped_column(String(50))

    student_links: Mapped[list["StudentGuardian"]] = relationship(
        back_populates="guardian", passive_deletes="all", order_by="StudentGuardian.id"
    )


class StudentGuardian(TimestampMixin, Base):
    __tablename__ = "student_guardians"
    __table_args__ = (
        UniqueConstraint("student_id", "guardian_id"),
        # At most one primary guardian per student (partial unique index, SQLite and PostgreSQL).
        Index(
            "uq_student_guardians_primary",
            "student_id",
            unique=True,
            sqlite_where=text("is_primary"),
            postgresql_where=text("is_primary"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    guardian_id: Mapped[int] = mapped_column(
        ForeignKey("guardians.id", ondelete="RESTRICT"), index=True
    )
    relation: Mapped[GuardianRelation] = mapped_column(str_enum(GuardianRelation))
    is_primary: Mapped[bool] = mapped_column(default=False, server_default=false())

    student: Mapped[Student] = relationship(back_populates="guardian_links")
    guardian: Mapped[Guardian] = relationship(back_populates="student_links")
