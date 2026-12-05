"""Create fee_types, fee_plans and student_discounts (P7-01).

Revision ID: 168294d36853
Revises: 354467110d5b
Create Date: 2026-12-05 09:07:21.520167

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "168294d36853"
down_revision: str | Sequence[str] | None = "354467110d5b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fee_types",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column(
            "frequency",
            sa.Enum(
                "monthly", "term", "annual", "one_time", name="feefrequency", native_enum=False
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fee_types")),
        sa.UniqueConstraint("code", name=op.f("uq_fee_types_code")),
    )
    op.create_table(
        "fee_plans",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("academic_year_id", sa.Integer(), nullable=False),
        sa.Column("grade_level_id", sa.Integer(), nullable=False),
        sa.Column("fee_type_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["academic_year_id"],
            ["academic_years.id"],
            name=op.f("fk_fee_plans_academic_year_id_academic_years"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["fee_type_id"],
            ["fee_types.id"],
            name=op.f("fk_fee_plans_fee_type_id_fee_types"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["grade_level_id"],
            ["grade_levels.id"],
            name=op.f("fk_fee_plans_grade_level_id_grade_levels"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fee_plans")),
        sa.UniqueConstraint(
            "academic_year_id",
            "grade_level_id",
            "fee_type_id",
            name=op.f("uq_fee_plans_academic_year_id"),
        ),
    )
    with op.batch_alter_table("fee_plans", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_fee_plans_academic_year_id"), ["academic_year_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_fee_plans_fee_type_id"), ["fee_type_id"], unique=False)
        batch_op.create_index(
            batch_op.f("ix_fee_plans_grade_level_id"), ["grade_level_id"], unique=False
        )

    op.create_table(
        "student_discounts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
        sa.Column("fee_type_id", sa.Integer(), nullable=True),
        sa.Column(
            "kind",
            sa.Enum("percent", "fixed", name="discountkind", native_enum=False),
            nullable=False,
        ),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=False),
        sa.Column("approved_by", sa.Integer(), nullable=False),
        sa.Column("valid_from", sa.Date(), nullable=True),
        sa.Column("valid_to", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.id"],
            name=op.f("fk_student_discounts_approved_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["enrollments.id"],
            name=op.f("fk_student_discounts_enrollment_id_enrollments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["fee_type_id"],
            ["fee_types.id"],
            name=op.f("fk_student_discounts_fee_type_id_fee_types"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_discounts")),
    )
    with op.batch_alter_table("student_discounts", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_student_discounts_approved_by"), ["approved_by"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_student_discounts_enrollment_id"), ["enrollment_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_student_discounts_fee_type_id"), ["fee_type_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("student_discounts", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_student_discounts_fee_type_id"))
        batch_op.drop_index(batch_op.f("ix_student_discounts_enrollment_id"))
        batch_op.drop_index(batch_op.f("ix_student_discounts_approved_by"))

    op.drop_table("student_discounts")
    with op.batch_alter_table("fee_plans", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_fee_plans_grade_level_id"))
        batch_op.drop_index(batch_op.f("ix_fee_plans_fee_type_id"))
        batch_op.drop_index(batch_op.f("ix_fee_plans_academic_year_id"))

    op.drop_table("fee_plans")
    op.drop_table("fee_types")
