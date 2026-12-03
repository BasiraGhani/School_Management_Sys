"""Scanned documents of a student (DATA_MODEL.md: student_documents). The photo is
`students.photo_path`."""

from enum import StrEnum

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.core.types import str_enum
from app.modules.users.models import User


class DocumentKind(StrEnum):
    TAZKIRA = "tazkira"
    BIRTH_CERTIFICATE = "birth_certificate"
    PREVIOUS_RESULTS = "previous_results"
    TRANSFER_LETTER = "transfer_letter"
    PHOTO = "photo"
    OTHER = "other"


class StudentDocument(TimestampMixin, Base):
    __tablename__ = "student_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("students.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[DocumentKind] = mapped_column(str_enum(DocumentKind))
    # Relative to the storage root, random name (core.storage); never built from user input.
    file_path: Mapped[str] = mapped_column(String(500))
    original_name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    uploaded_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )

    uploader: Mapped[User] = relationship()
