"""Counters for the daily limits.

Only adds a table; existing rows and results are untouched.

Revision ID: 0004_daily_usage
Revises: 0003_job_leases
Create Date: 2026-12-24
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_daily_usage"
down_revision = "0003_job_leases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "daily_usage",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("scope", sa.String(32), primary_key=True),
        sa.Column("kind", sa.String(16), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("daily_usage")
