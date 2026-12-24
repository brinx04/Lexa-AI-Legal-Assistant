"""Job leases on documents, so work survives a crashed worker.

Only adds columns; existing rows and results are untouched.

Revision ID: 0003_job_leases
Revises: 0002_evidence_model
Create Date: 2026-12-24
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_job_leases"
down_revision = "0002_evidence_model"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("documents", sa.Column("lease_token", sa.String(36), nullable=True))
    op.add_column("documents", sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True))
    # The recovery sweep only ever looks at unfinished documents, which are few.
    op.create_index(
        "ix_documents_unfinished", "documents", ["next_attempt_at", "lease_expires_at"],
        postgresql_where=sa.text("status IN ('PENDING', 'PROCESSING')"),
    )


def downgrade() -> None:
    op.drop_index("ix_documents_unfinished", table_name="documents")
    for name in ("next_attempt_at", "lease_expires_at", "lease_token", "attempts"):
        op.drop_column("documents", name)
