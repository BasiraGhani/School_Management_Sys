"""Create annual_results and annual_result_subjects (P6-03).

Revision ID: 354467110d5b
Revises: ccad91dd5f2a
Create Date: 2026-12-05 06:12:23.909572

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "354467110d5b"
down_revision: str | Sequence[str] | None = "ccad91dd5f2a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "annual_results",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
        sa.Column("section_id", sa.Integer(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("max_total", sa.Integer(), nullable=False),
        sa.Column("percentage_x100", sa.Integer(), nullable=False),
        sa.Column("absence_percent_x100", sa.Integer(), nullable=False),
        sa.Column("failed_subjects", sa.Integer(), nullable=False),
        sa.Column(
            "outcome",
            sa.Enum("pass", "conditional", "fail", "deprived", name="outcome", native_enum=False),
            nullable=False,
        ),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column(
            "final_outcome",
            sa.Enum("pass", "fail", "deprived", name="finaloutcome", native_enum=False),
            nullable=True,
        ),
        sa.Column("override_reason", sa.String(length=500), nullable=True),
        sa.Column("overridden_by", sa.Integer(), nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["enrollments.id"],
            name=op.f("fk_annual_results_enrollment_id_enrollments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["overridden_by"],
            ["users.id"],
            name=op.f("fk_annual_results_overridden_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["sections.id"],
            name=op.f("fk_annual_results_section_id_sections"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_annual_results")),
        sa.UniqueConstraint("enrollment_id", name=op.f("uq_annual_results_enrollment_id")),
    )
    with op.batch_alter_table("annual_results", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_annual_results_overridden_by"), ["overridden_by"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_annual_results_section_id"), ["section_id"], unique=False
        )

    op.create_table(
        "annual_result_subjects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("annual_result_id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("midterm_marks", sa.Integer(), nullable=True),
        sa.Column("final_marks", sa.Integer(), nullable=True),
        sa.Column("retake_marks", sa.Integer(), nullable=True),
        sa.Column("subject_total", sa.Integer(), nullable=False),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("midterm_absent", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("final_absent", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["annual_result_id"],
            ["annual_results.id"],
            name=op.f("fk_annual_result_subjects_annual_result_id_annual_results"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"],
            ["subjects.id"],
            name=op.f("fk_annual_result_subjects_subject_id_subjects"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_annual_result_subjects")),
        sa.UniqueConstraint(
            "annual_result_id",
            "subject_id",
            name=op.f("uq_annual_result_subjects_annual_result_id"),
        ),
    )
    with op.batch_alter_table("annual_result_subjects", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_annual_result_subjects_annual_result_id"),
            ["annual_result_id"],
            unique=False,
        )
        batch_op.create_index(
            batch_op.f("ix_annual_result_subjects_subject_id"), ["subject_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("annual_result_subjects", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_annual_result_subjects_subject_id"))
        batch_op.drop_index(batch_op.f("ix_annual_result_subjects_annual_result_id"))

    op.drop_table("annual_result_subjects")
    with op.batch_alter_table("annual_results", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_annual_results_section_id"))
        batch_op.drop_index(batch_op.f("ix_annual_results_overridden_by"))

    op.drop_table("annual_results")
