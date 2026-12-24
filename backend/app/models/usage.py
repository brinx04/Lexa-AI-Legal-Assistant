from sqlalchemy import Column, Date, Integer, String

from app.core.db import Base


class DailyUsage(Base):
    """How much of a daily limit is used. One row per day, scope and kind."""
    __tablename__ = "daily_usage"

    day = Column(Date, primary_key=True)
    scope = Column(String(32), primary_key=True)  # "site", or a user's owner_tag
    kind = Column(String(16), primary_key=True)   # "documents" | "questions"
    count = Column(Integer, nullable=False)
