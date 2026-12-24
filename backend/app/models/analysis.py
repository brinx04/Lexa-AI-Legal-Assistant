# backend/app/models/analysis.py
"""
Evidence-centric data model.

    Document ─┬─ SourceSegment   (page / section / paragraph of the original text)
              └─ AnalysisRun     (one versioned execution of the pipeline)
                    └─ Finding   (a right, obligation, restriction, risk, gap …)
                          └─ Evidence  (exact quote → segment, verified or not)

A finding is never just a string an LLM produced: it carries the quote that
supports it, whether that quote was actually found in the source, how sure
Lexa is, and what remains unclear.
"""
import uuid

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.db import Base


class SourceSegment(Base):
    __tablename__ = "source_segments"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False)
    ordinal = Column(Integer, nullable=False)           # 0-based reading order; also the public "S{n}" handle
    page = Column(Integer, nullable=True)
    section_label = Column(String(64), nullable=True)   # "8.2", "Article IV", "Clause 11"
    heading = Column(Text, nullable=True)
    text = Column(Text, nullable=False)
    char_start = Column(Integer, nullable=False)
    char_end = Column(Integer, nullable=False)

    document = relationship("Document", back_populates="segments")


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False)
    status = Column(String(16), nullable=False, default="RUNNING")   # RUNNING | COMPLETED | FAILED
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    finished_at = Column(DateTime(timezone=True), nullable=True)

    # Versioning — an old result never silently changes when prompts/models do.
    pipeline_version = Column(String(32), nullable=False)
    prompt_version = Column(String(32), nullable=False)
    model = Column(String(64), nullable=True)

    # Context pass output: what this material is, who is involved, key terms.
    overview = Column(JSON, nullable=True)
    # Durations, counts, verification stats — useful for evals and cost tracking.
    metrics = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)

    document = relationship("Document", back_populates="runs")
    findings = relationship(
        "Finding", back_populates="run", cascade="all, delete-orphan",
        order_by="Finding.ordinal", passive_deletes=True,
    )


class Finding(Base):
    __tablename__ = "findings"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id = Column(UUID(as_uuid=True), ForeignKey("analysis_runs.id", ondelete="CASCADE"), index=True, nullable=False)
    document_id = Column(UUID(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False)
    ordinal = Column(Integer, nullable=False)

    category = Column(String(40), nullable=False)        # see app.services.taxonomy
    explicitness = Column(String(16), nullable=False)    # stated | implied | absent
    title = Column(Text, nullable=False)
    plain_explanation = Column(Text, nullable=True)
    why_it_matters = Column(Text, nullable=True)
    unclear = Column(JSON, nullable=True)                # list[str]
    questions = Column(JSON, nullable=True)              # list[str] — what to ask the other party
    attributes = Column(JSON, nullable=True)             # trigger / action / consequence / deadline / amount / parties
    severity = Column(JSON, nullable=True)               # per-dimension 0–3 scores
    attention = Column(String(16), nullable=False)       # high | review | info
    confidence = Column(String(16), nullable=False)      # high | medium | low
    legal_context = Column(JSON, nullable=True)          # {note, references:[{title,url,verified:false}]}
    related = Column(JSON, nullable=True)                # [{ordinal, relation}] within the same run

    run = relationship("AnalysisRun", back_populates="findings")
    evidence = relationship("Evidence", back_populates="finding", cascade="all, delete-orphan", passive_deletes=True)
    feedback = relationship("FindingFeedback", uselist=False, cascade="all, delete-orphan", passive_deletes=True)


class Evidence(Base):
    __tablename__ = "evidence"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    finding_id = Column(UUID(as_uuid=True), ForeignKey("findings.id", ondelete="CASCADE"), index=True, nullable=False)
    segment_id = Column(UUID(as_uuid=True), ForeignKey("source_segments.id", ondelete="CASCADE"), nullable=True)
    segment_ordinal = Column(Integer, nullable=True)
    quote = Column(Text, nullable=False)
    # Offsets of the quote inside the segment text, when located.
    char_start = Column(Integer, nullable=True)
    char_end = Column(Integer, nullable=True)
    verified = Column(Boolean, nullable=False, default=False)
    match_score = Column(Float, nullable=True)

    finding = relationship("Finding", back_populates="evidence")


class CrossAnalysis(Base):
    """Multi-document reading: contradictions, dependencies and gaps across
    several of one user's documents."""
    __tablename__ = "cross_analyses"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_email = Column(String, index=True, nullable=False)
    document_ids = Column(JSON, nullable=False)
    status = Column(String(16), nullable=False, default="RUNNING")
    result = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    finished_at = Column(DateTime(timezone=True), nullable=True)
