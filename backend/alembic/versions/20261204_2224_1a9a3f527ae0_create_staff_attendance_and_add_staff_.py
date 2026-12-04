"""Create staff_attendance and add staff.left_on (P5-03).

Revision ID: 1a9a3f527ae0
Revises: 92146adb02a0
Create Date: 2026-12-04 22:24:28.354711

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "1a9a3f527ae0"
down_revision: str | Sequence[str] | None = "92146adb02a0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "staff_attendance",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("staff_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "present",
                "absent",
                "late",
                "sick",
                "leave",
                name="attendancestatus",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("marked_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["marked_by"],
            ["users.id"],
            name=op.f("fk_staff_attendance_marked_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["staff_id"],
            ["staff.id"],
            name=op.f("fk_staff_attendance_staff_id_staff"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff_attendance")),
        sa.UniqueConstraint("staff_id", "date", name=op.f("uq_staff_attendance_staff_id")),
    )
    with op.batch_alter_table("staff_attendance", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_staff_attendance_marked_by"), ["marked_by"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_staff_attendance_staff_id"), ["staff_id"], unique=False
        )

    with op.batch_alter_table("staff", schema=None) as batch_op:
        batch_op.add_column(sa.Column("left_on", sa.Date(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("staff", schema=None) as batch_op:
        batch_op.drop_column("left_on")

    with op.batch_alter_table("staff_attendance", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_staff_attendance_staff_id"))
        batch_op.drop_index(batch_op.f("ix_staff_attendance_marked_by"))

    op.drop_table("staff_attendance")
