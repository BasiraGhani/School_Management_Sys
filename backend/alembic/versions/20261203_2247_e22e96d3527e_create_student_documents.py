"""Create student_documents (P3-03).

Revision ID: e22e96d3527e
Revises: 4dd4f7fef732
Create Date: 2026-12-03 22:47:09.289318

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e22e96d3527e"
down_revision: str | Sequence[str] | None = "4dd4f7fef732"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "student_documents",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "tazkira",
                "birth_certificate",
                "previous_results",
                "transfer_letter",
                "photo",
                "other",
                name="documentkind",
                native_enum=False,
            ),
            nullable=False,
        ),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("original_name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("uploaded_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["students.id"],
            name=op.f("fk_student_documents_student_id_students"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
            name=op.f("fk_student_documents_uploaded_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_student_documents")),
    )
    with op.batch_alter_table("student_documents", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_student_documents_student_id"), ["student_id"], unique=False
        )
        batch_op.create_index(
            batch_op.f("ix_student_documents_uploaded_by"), ["uploaded_by"], unique=False
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("student_documents", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_student_documents_uploaded_by"))
        batch_op.drop_index(batch_op.f("ix_student_documents_student_id"))

    op.drop_table("student_documents")
