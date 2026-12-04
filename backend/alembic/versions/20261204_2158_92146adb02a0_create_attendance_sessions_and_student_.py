"""Create attendance_sessions and student_attendance (P5-01).

Revision ID: 92146adb02a0
Revises: 4dcda0e76855
Create Date: 2026-12-04 21:58:41.995828

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "92146adb02a0"
down_revision: str | Sequence[str] | None = "4dcda0e76855"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "attendance_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("section_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("taken_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["section_id"],
            ["sections.id"],
            name=op.f("fk_attendance_sessions_section_id_sections"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["taken_by"],
            ["users.id"],
            name=op.f("fk_attendance_sessions_taken_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attendance_sessions")),
        sa.UniqueConstraint("section_id", "date", name=op.f("uq_attendance_sessions_section_id")),
    )
    with op.batch_alter_table("attendance_sessions", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_attendance_sessions_section_id"), ["section_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_attendance_sessions_taken_by"), ["taken_by"], unique=False
        )

    op.create_table(
        "student_attendance",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("enrollment_id", sa.Integer(), nullable=False),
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
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["enrollment_id"],
            ["enrollments.id"],
            name=op.f("fk_student_attendance_enrollment_id_enrollments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["attendance_sessions.id"],
            name=op.f("fk_student_attendance_session_id_attendance_sessions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_attendance")),
        sa.UniqueConstraint(
            "enrollment_id", "date", name=op.f("uq_student_attendance_enrollment_id")
        ),
    )
    with op.batch_alter_table("student_attendance", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_student_attendance_enrollment_id"), ["enrollment_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_student_attendance_session_id"), ["session_id"], unique=False
        )


def downgrade() -> None:
    with op.batch_alter_table("student_attendance", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_student_attendance_session_id"))
        batch_op.drop_index(batch_op.f("ix_student_attendance_enrollment_id"))

    op.drop_table("student_attendance")
    with op.batch_alter_table("attendance_sessions", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_attendance_sessions_taken_by"))
        batch_op.drop_index(batch_op.f("ix_attendance_sessions_section_id"))

    op.drop_table("attendance_sessions")
