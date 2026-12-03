"""Create subjects and grade_subjects (P2-04).

Revision ID: a9f720d48169
Revises: 6ade03315867
Create Date: 2026-12-03 20:40:44.485527

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a9f720d48169"
down_revision: str | Sequence[str] | None = "6ade03315867"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "subjects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_subjects")),
        sa.UniqueConstraint("code", name=op.f("uq_subjects_code")),
    )
    op.create_table(
        "grade_subjects",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("grade_level_id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("counts_in_total", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["grade_level_id"],
            ["grade_levels.id"],
            name=op.f("fk_grade_subjects_grade_level_id_grade_levels"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["subject_id"],
            ["subjects.id"],
            name=op.f("fk_grade_subjects_subject_id_subjects"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_grade_subjects")),
        sa.UniqueConstraint(
            "grade_level_id", "subject_id", name=op.f("uq_grade_subjects_grade_level_id")
        ),
    )
    with op.batch_alter_table("grade_subjects", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_grade_subjects_grade_level_id"), ["grade_level_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_grade_subjects_subject_id"), ["subject_id"], unique=False
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("grade_subjects", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_grade_subjects_subject_id"))
        batch_op.drop_index(batch_op.f("ix_grade_subjects_grade_level_id"))

    op.drop_table("grade_subjects")
    op.drop_table("subjects")
