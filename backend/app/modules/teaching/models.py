"""Teaching assignments: who teaches which subject in a section (DATA_MODEL.md:
teaching_assignments). The class teacher is `sections.class_teacher_id`."""

from sqlalchemy import ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin
from app.modules.classes.models import Section
from app.modules.staff.models import Staff
from app.modules.subjects.models import Subject


class TeachingAssignment(TimestampMixin, Base):
    __tablename__ = "teaching_assignments"
    __table_args__ = (UniqueConstraint("section_id", "subject_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    section_id: Mapped[int] = mapped_column(
        ForeignKey("sections.id", ondelete="CASCADE"), index=True
    )
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), index=True
    )
    staff_id: Mapped[int] = mapped_column(ForeignKey("staff.id", ondelete="RESTRICT"), index=True)

    section: Mapped[Section] = relationship()
    subject: Mapped[Subject] = relationship()
    staff: Mapped[Staff] = relationship()
