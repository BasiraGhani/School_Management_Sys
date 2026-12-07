"""Create staff_advances, payroll_runs and payroll_items (P7-06).

Revision ID: ec939c3d5a9c
Revises: ebb9b914c2a2
Create Date: 2026-12-07 19:28:27.572663

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "ec939c3d5a9c"
down_revision: str | Sequence[str] | None = "ebb9b914c2a2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "payroll_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("period_year", sa.Integer(), nullable=False),
        sa.Column("period_month", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("draft", "finalized", "paid", name="payrollstatus", native_enum=False),
            nullable=False,
        ),
        sa.Column("finalized_by", sa.Integer(), nullable=True),
        sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_on", sa.Date(), nullable=True),
        sa.Column(
            "payment_method",
            sa.Enum(
                "cash", "bank", "hawala", "mobile_money", name="paymentmethod", native_enum=False
            ),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["finalized_by"],
            ["users.id"],
            name=op.f("fk_payroll_runs_finalized_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_runs")),
        sa.UniqueConstraint(
            "period_year", "period_month", name=op.f("uq_payroll_runs_period_year")
        ),
    )
    with op.batch_alter_table("payroll_runs", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_payroll_runs_finalized_by"), ["finalized_by"], unique=False
        )

    op.create_table(
        "payroll_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("payroll_run_id", sa.Integer(), nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("base_salary", sa.Integer(), nullable=False),
        sa.Column("allowances", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("deductions", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("advance_deduction", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("net_amount", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["payroll_run_id"],
            ["payroll_runs.id"],
            name=op.f("fk_payroll_items_payroll_run_id_payroll_runs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["staff_id"],
            ["staff.id"],
            name=op.f("fk_payroll_items_staff_id_staff"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_payroll_items")),
        sa.UniqueConstraint(
            "payroll_run_id", "staff_id", name=op.f("uq_payroll_items_payroll_run_id")
        ),
    )
    with op.batch_alter_table("payroll_items", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_payroll_items_payroll_run_id"), ["payroll_run_id"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_payroll_items_staff_id"), ["staff_id"], unique=False)

    op.create_table(
        "staff_advances",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("advance_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("settled_amount", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_staff_advances_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["staff_id"],
            ["staff.id"],
            name=op.f("fk_staff_advances_staff_id_staff"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff_advances")),
    )
    with op.batch_alter_table("staff_advances", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_staff_advances_created_by"), ["created_by"], unique=False
        )
        batch_op.create_index(batch_op.f("ix_staff_advances_staff_id"), ["staff_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("staff_advances", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_staff_advances_staff_id"))
        batch_op.drop_index(batch_op.f("ix_staff_advances_created_by"))

    op.drop_table("staff_advances")
    with op.batch_alter_table("payroll_items", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_payroll_items_staff_id"))
        batch_op.drop_index(batch_op.f("ix_payroll_items_payroll_run_id"))

    op.drop_table("payroll_items")
    with op.batch_alter_table("payroll_runs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_payroll_runs_finalized_by"))

    op.drop_table("payroll_runs")
