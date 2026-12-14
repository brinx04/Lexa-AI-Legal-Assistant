"""Baseline: the v1 schema that Base.metadata.create_all() used to build at boot.

Idempotent on purpose — existing databases were created by create_all(), so
this revision only creates what is missing and then stamps the version.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-13
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())

    if "documents" not in tables:
        docstatus = postgresql.ENUM("PENDING", "PROCESSING", "COMPLETED", "FAILED", name="docstatus", create_type=False)
        docstatus.create(op.get_bind(), checkfirst=True)
        op.create_table(
            "documents",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("filename", sa.String(), nullable=True),
            sa.Column("s3_path", sa.String(), nullable=True),
            sa.Column("status", docstatus, nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("extracted_clauses", sa.JSON(), nullable=True),
            sa.Column("red_flags", sa.JSON(), nullable=True),
            sa.Column("user_email", sa.String(), nullable=True),
        )
        op.create_index("ix_documents_id", "documents", ["id"])
        op.create_index("ix_documents_filename", "documents", ["filename"])
        op.create_index("ix_documents_user_email", "documents", ["user_email"])

    if "chat_history" not in tables:
        op.create_table(
            "chat_history",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("document_id", postgresql.UUID(as_uuid=True),
                      sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=True),
            sa.Column("role", sa.String(), nullable=True),
            sa.Column("content", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_chat_history_id", "chat_history", ["id"])
        op.create_index("ix_chat_history_document_id", "chat_history", ["document_id"])


def downgrade() -> None:
    op.drop_table("chat_history")
    op.drop_table("documents")
    op.execute("DROP TYPE IF EXISTS docstatus")
