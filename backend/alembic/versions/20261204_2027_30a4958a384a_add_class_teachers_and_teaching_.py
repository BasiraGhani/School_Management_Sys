"""Add sections.class_teacher_id and teaching_assignments (P4-02).

Revision ID: 30a4958a384a
Revises: 4f0a24afad8f
Create Date: 2026-12-04 20:27:05.950641

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "30a4958a384a"
down_revision: str | Sequence[str] | None = "4f0a24afad8f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "teaching_assignments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("section_id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["sections.id"],
            name=op.f("fk_teaching_assignments_section_id_sections"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["staff_id"],
            ["staff.id"],
            name=op.f("fk_teaching_assignments_staff_id_staff"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"],
            ["subjects.id"],
            name=op.f("fk_teaching_assignments_subject_id_subjects"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_teaching_assignments")),
        sa.UniqueConstraint(
            "section_id", "subject_id", name=op.f("uq_teaching_assignments_section_id")
        ),
    )
    with op.batch_alter_table("teaching_assignments", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_teaching_assignments_section_id"), ["section_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_teaching_assignments_staff_id"), ["staff_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_teaching_assignments_subject_id"), ["subject_id"], unique=False
        )

    with op.batch_alter_table("sections", schema=None) as batch_op:
        batch_op.add_column(sa.Column("class_teacher_id", sa.Integer(), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_sections_class_teacher_id"), ["class_teacher_id"], unique=False
        )
        batch_op.create_foreign_key(
            batch_op.f("fk_sections_class_teacher_id_staff"),
            "staff",
            ["class_teacher_id"],
            ["id"],
            ondelete="RESTRICT",
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("sections", schema=None) as batch_op:
        batch_op.drop_constraint(
            batch_op.f("fk_sections_class_teacher_id_staff"), type_="foreignkey"
        )
        batch_op.drop_index(batch_op.f("ix_sections_class_teacher_id"))
        batch_op.drop_column("class_teacher_id")

    with op.batch_alter_table("teaching_assignments", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_teaching_assignments_subject_id"))
        batch_op.drop_index(batch_op.f("ix_teaching_assignments_staff_id"))
        batch_op.drop_index(batch_op.f("ix_teaching_assignments_section_id"))

    op.drop_table("teaching_assignments")
