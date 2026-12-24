from sqlalchemy import Column, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.core.db import Base

REASONS = ("not_in_text", "misread", "not_important")


class FindingFeedback(Base):
    """A reader said that a finding is wrong. Holds no text, and goes when the document goes."""
    __tablename__ = "finding_feedback"

    finding_id = Column(UUID(as_uuid=True), ForeignKey("findings.id", ondelete="CASCADE"), primary_key=True)
    reason = Column(String(20), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
