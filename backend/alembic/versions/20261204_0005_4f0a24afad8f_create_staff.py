"""Create staff (P4-01).

Revision ID: 4f0a24afad8f
Revises: e22e96d3527e
Create Date: 2026-12-04 00:05:19.678236

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4f0a24afad8f"
down_revision: str | Sequence[str] | None = "e22e96d3527e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "staff",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("staff_no", sa.String(length=30), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False),
        sa.Column("last_name", sa.String(length=100), nullable=True),
        sa.Column("father_name", sa.String(length=100), nullable=True),
        sa.Column(
            "gender",
            sa.Enum("male", "female", name="staffgender", native_enum=False),
            nullable=False,
        ),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("tazkira_no", sa.String(length=50), nullable=True),
        sa.Column(
            "staff_type",
            sa.Enum("teacher", "administrative", "support", name="stafftype", native_enum=False),
            nullable=False,
        ),
        sa.Column("qualification", sa.String(length=200), nullable=True),
        sa.Column("hire_date", sa.Date(), nullable=True),
        sa.Column("base_salary", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "status",
            sa.Enum("active", "on_leave", "left", name="staffstatus", native_enum=False),
            nullable=False,
        ),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("photo_path", sa.String(length=500), nullable=True),
        sa.Column("search_text", sa.String(length=400), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_staff_user_id_users"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff")),
        sa.UniqueConstraint("staff_no", name=op.f("uq_staff_staff_no")),
        sa.UniqueConstraint("user_id", name=op.f("uq_staff_user_id")),
    )
    with op.batch_alter_table("staff", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_staff_search_text"), ["search_text"], unique=False)
        batch_op.create_index(batch_op.f("ix_staff_staff_type"), ["staff_type"], unique=False)
        batch_op.create_index(batch_op.f("ix_staff_status"), ["status"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("staff", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_staff_status"))
        batch_op.drop_index(batch_op.f("ix_staff_staff_type"))
        batch_op.drop_index(batch_op.f("ix_staff_search_text"))

    op.drop_table("staff")
