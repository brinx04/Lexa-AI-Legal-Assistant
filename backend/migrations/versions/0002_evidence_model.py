"""Evidence-centric model: segments, versioned analysis runs, findings, evidence,
cross-document analyses; ingestion metadata and lifecycle stage on documents.

Revision ID: 0002_evidence_model
Revises: 0001_baseline
Create Date: 2026-12-13
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002_evidence_model"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)

_DOCUMENT_COLUMNS = [
    sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
    sa.Column("stage", sa.String(32), nullable=True),
    sa.Column("source_kind", sa.String(16), nullable=True),
    sa.Column("source_url", sa.Text(), nullable=True),
    sa.Column("mime_type", sa.String(128), nullable=True),
    sa.Column("size_bytes", sa.BigInteger(), nullable=True),
    sa.Column("sha256", sa.String(64), nullable=True),
    sa.Column("page_count", sa.Integer(), nullable=True),
    sa.Column("char_count", sa.Integer(), nullable=True),
    sa.Column("error_message", sa.Text(), nullable=True),
    sa.Column("pipeline_version", sa.String(32), nullable=True),
    sa.Column("source_meta", sa.JSON(), nullable=True),
]


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    existing = {c["name"] for c in inspector.get_columns("documents")}
    for col in _DOCUMENT_COLUMNS:
        if col.name not in existing:
            op.add_column("documents", col)
    op.create_index("ix_documents_sha256", "documents", ["sha256"], if_not_exists=True)
    # Identities are now compared lower-cased; normalise existing owners.
    op.execute("UPDATE documents SET user_email = lower(trim(user_email)) WHERE user_email IS NOT NULL")
    # Pre-v2 rows have no stage; derive one from the coarse status.
    op.execute(
        "UPDATE documents SET stage = CASE status::text WHEN 'COMPLETED' THEN 'COMPLETED' "
        "WHEN 'FAILED' THEN 'ANALYSIS_FAILED' ELSE 'UPLOADED' END WHERE stage IS NULL"
    )

    chat_cols = {c["name"] for c in inspector.get_columns("chat_history")}
    if "citations" not in chat_cols:
        op.add_column("chat_history", sa.Column("citations", sa.JSON(), nullable=True))

    op.create_table(
        "source_segments",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("document_id", UUID, sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=True),
        sa.Column("section_label", sa.String(64), nullable=True),
        sa.Column("heading", sa.Text(), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=False),
        sa.Column("char_end", sa.Integer(), nullable=False),
        if_not_exists=True,
    )
    op.create_index("ix_source_segments_document_id", "source_segments", ["document_id"], if_not_exists=True)
    # Keyword half of hybrid retrieval: exact phrases and section numbers that
    # embeddings tend to blur ("Section 73", "clause 8.2").
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_source_segments_fts ON source_segments "
        "USING GIN (to_tsvector('english', coalesce(heading,'') || ' ' || text))"
    )

    op.create_table(
        "analysis_runs",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("document_id", UUID, sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("pipeline_version", sa.String(32), nullable=False),
        sa.Column("prompt_version", sa.String(32), nullable=False),
        sa.Column("model", sa.String(64), nullable=True),
        sa.Column("overview", sa.JSON(), nullable=True),
        sa.Column("metrics", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        if_not_exists=True,
    )
    op.create_index("ix_analysis_runs_document_id", "analysis_runs", ["document_id"], if_not_exists=True)

    op.create_table(
        "findings",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("run_id", UUID, sa.ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", UUID, sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(40), nullable=False),
        sa.Column("explicitness", sa.String(16), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("plain_explanation", sa.Text(), nullable=True),
        sa.Column("why_it_matters", sa.Text(), nullable=True),
        sa.Column("unclear", sa.JSON(), nullable=True),
        sa.Column("questions", sa.JSON(), nullable=True),
        sa.Column("attributes", sa.JSON(), nullable=True),
        sa.Column("severity", sa.JSON(), nullable=True),
        sa.Column("attention", sa.String(16), nullable=False),
        sa.Column("confidence", sa.String(16), nullable=False),
        sa.Column("legal_context", sa.JSON(), nullable=True),
        sa.Column("related", sa.JSON(), nullable=True),
        if_not_exists=True,
    )
    op.create_index("ix_findings_run_id", "findings", ["run_id"], if_not_exists=True)
    op.create_index("ix_findings_document_id", "findings", ["document_id"], if_not_exists=True)

    op.create_table(
        "evidence",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("finding_id", UUID, sa.ForeignKey("findings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("segment_id", UUID, sa.ForeignKey("source_segments.id", ondelete="CASCADE"), nullable=True),
        sa.Column("segment_ordinal", sa.Integer(), nullable=True),
        sa.Column("quote", sa.Text(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=True),
        sa.Column("char_end", sa.Integer(), nullable=True),
        sa.Column("verified", sa.Boolean(), nullable=False),
        sa.Column("match_score", sa.Float(), nullable=True),
        if_not_exists=True,
    )
    op.create_index("ix_evidence_finding_id", "evidence", ["finding_id"], if_not_exists=True)

    op.create_table(
        "cross_analyses",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("user_email", sa.String(), nullable=False),
        sa.Column("document_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        if_not_exists=True,
    )
    op.create_index("ix_cross_analyses_user_email", "cross_analyses", ["user_email"], if_not_exists=True)


def downgrade() -> None:
    for table in ("cross_analyses", "evidence", "findings", "analysis_runs", "source_segments"):
        op.drop_table(table)
    op.drop_column("chat_history", "citations")
    for col in reversed(_DOCUMENT_COLUMNS):
        op.drop_column("documents", col.name)
