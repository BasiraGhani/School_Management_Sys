"""Create mark_sheets and marks (P6-02).

Revision ID: ccad91dd5f2a
Revises: edf56ae668f7
Create Date: 2026-12-04 23:49:13.198965

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "ccad91dd5f2a"
down_revision: str | Sequence[str] | None = "edf56ae668f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "mark_sheets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("exam_id", sa.Integer(), nullable=False),
        sa.Column("section_id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("draft", "submitted", "locked", name="sheetstatus", native_enum=False),
            nullable=False,
        ),
        sa.Column("submitted_by", sa.Integer(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.Integer(), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["exam_id"],
            ["exams.id"],
            name=op.f("fk_mark_sheets_exam_id_exams"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["locked_by"],
            ["users.id"],
            name=op.f("fk_mark_sheets_locked_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["sections.id"],
            name=op.f("fk_mark_sheets_section_id_sections"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"],
            ["subjects.id"],
            name=op.f("fk_mark_sheets_subject_id_subjects"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by"],
            ["users.id"],
            name=op.f("fk_mark_sheets_submitted_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mark_sheets")),
        sa.UniqueConstraint(
            "exam_id", "section_id", "subject_id", name=op.f("uq_mark_sheets_exam_id")
        ),
    )
    with op.batch_alter_table("mark_sheets", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_mark_sheets_exam_id"), ["exam_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_mark_sheets_locked_by"), ["locked_by"], unique=False)
        batch_op.create_index(batch_op.f("ix_mark_sheets_section_id"), ["section_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_mark_sheets_subject_id"), ["subject_id"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_mark_sheets_submitted_by"), ["submitted_by"], unique=False
        )

    op.create_table(
        "marks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("mark_sheet_id", sa.Integer(), nullable=False),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
        sa.Column("marks_obtained", sa.Integer(), nullable=True),
        sa.Column("is_absent", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("entered_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["enrollments.id"],
            name=op.f("fk_marks_enrollment_id_enrollments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["entered_by"],
            ["users.id"],
            name=op.f("fk_marks_entered_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["mark_sheet_id"],
            ["mark_sheets.id"],
            name=op.f("fk_marks_mark_sheet_id_mark_sheets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_marks")),
        sa.UniqueConstraint("mark_sheet_id", "enrollment_id", name=op.f("uq_marks_mark_sheet_id")),
    )
    with op.batch_alter_table("marks", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_marks_enrollment_id"), ["enrollment_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_marks_entered_by"), ["entered_by"], unique=False)
        batch_op.create_index(batch_op.f("ix_marks_mark_sheet_id"), ["mark_sheet_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("marks", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_marks_mark_sheet_id"))
        batch_op.drop_index(batch_op.f("ix_marks_entered_by"))
        batch_op.drop_index(batch_op.f("ix_marks_enrollment_id"))

    op.drop_table("marks")
    with op.batch_alter_table("mark_sheets", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_mark_sheets_submitted_by"))
        batch_op.drop_index(batch_op.f("ix_mark_sheets_subject_id"))
        batch_op.drop_index(batch_op.f("ix_mark_sheets_section_id"))
        batch_op.drop_index(batch_op.f("ix_mark_sheets_locked_by"))
        batch_op.drop_index(batch_op.f("ix_mark_sheets_exam_id"))

    op.drop_table("mark_sheets")
