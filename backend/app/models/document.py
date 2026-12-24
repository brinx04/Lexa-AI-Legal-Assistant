# backend/app/models/document.py
"""
A Document is a *source* the user brought to Lexa: a file, pasted text, a web
page or an email. It deliberately carries no notion of "contract type" — Lexa
reads any material for rights, obligations and risks, whatever it is called.
"""
import enum
import uuid

from sqlalchemy import BigInteger, Column, DateTime, Enum, Integer, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.db import Base


class DocStatus(str, enum.Enum):
    """Coarse status — kept for backwards compatibility with existing rows and
    the Kafka event contract. Fine-grained progress lives in `stage`."""
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class Stage(str, enum.Enum):
    """Persisted lifecycle. Every transition is written to the DB so a job can
    be resumed, retried from the failed stage, and audited."""
    UPLOADED = "UPLOADED"
    EXTRACTING = "EXTRACTING"
    SEGMENTING = "SEGMENTING"
    UNDERSTANDING = "UNDERSTANDING"   # context pass
    DETECTING = "DETECTING"           # legal-signal detection
    VERIFYING = "VERIFYING"           # evidence verification
    ASSESSING = "ASSESSING"           # consequences, unclear points, questions
    INDEXING = "INDEXING"             # embeddings for Ask Lexa
    COMPLETED = "COMPLETED"
    EXTRACTION_FAILED = "EXTRACTION_FAILED"
    ANALYSIS_FAILED = "ANALYSIS_FAILED"


class SourceKind(str, enum.Enum):
    FILE = "file"
    TEXT = "text"
    URL = "url"
    EMAIL = "email"
    IMAGE = "image"


class Document(Base):
    __tablename__ = "documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    # Display name only. Never used to build a filesystem path.
    filename = Column(String, index=True)
    # Server-generated storage path (uuid-based). Cleared once text is extracted:
    # originals are not retained after extraction.
    s3_path = Column(String, nullable=True)
    status = Column(Enum(DocStatus), default=DocStatus.PENDING)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # Owner. Every query that touches a document filters on this.
    user_email = Column(String, index=True, nullable=True)

    # ── v2 ingestion metadata ───────────────────────────────────────────
    stage = Column(String(32), nullable=True)
    source_kind = Column(String(16), nullable=True)
    source_url = Column(Text, nullable=True)
    mime_type = Column(String(128), nullable=True)
    size_bytes = Column(BigInteger, nullable=True)
    sha256 = Column(String(64), nullable=True, index=True)
    page_count = Column(Integer, nullable=True)
    char_count = Column(Integer, nullable=True)
    # Human-readable failure reason shown to the owner (never a stack trace).
    error_message = Column(Text, nullable=True)
    pipeline_version = Column(String(32), nullable=True)
    # Extraction-time metadata: OCR page count, email subject, policy links a
    # web page refers to, the reader's stated perspective, etc.
    source_meta = Column(JSON, nullable=True)

    # ── who is working on it (see app/workers/jobs.py) ──────────────────
    attempts = Column(Integer, nullable=False, default=0, server_default="0")
    lease_token = Column(String(36), nullable=True)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True)
    next_attempt_at = Column(DateTime(timezone=True), nullable=True)

    # ── v1 (legacy) results — kept so analyses made before v2 still render ──
    summary = Column(Text, nullable=True)
    extracted_clauses = Column(JSON, nullable=True)
    red_flags = Column(JSON, nullable=True)

    segments = relationship(
        "SourceSegment", back_populates="document", cascade="all, delete-orphan",
        order_by="SourceSegment.ordinal", passive_deletes=True,
    )
    runs = relationship(
        "AnalysisRun", back_populates="document", cascade="all, delete-orphan",
        order_by="AnalysisRun.created_at", passive_deletes=True,
    )
