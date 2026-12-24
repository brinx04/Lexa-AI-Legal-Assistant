"""
Daily limits, per user and for the whole site, and samples-only mode.

The per-minute limits (limiter.py) stop bursts. These cap what a day can cost.
They live in Postgres rather than Redis: a cost limit must not disappear when
Redis restarts, and Redis being down must not block an upload that can wait.
"""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.security import current_user, owner_tag
from app.models.usage import DailyUsage

SITE = "site"
_KEEP_DAYS = 30


def today() -> date:
    return datetime.now(timezone.utc).date()


def _limits(kind: str) -> tuple[int, int]:
    if kind == "documents":
        return settings.DAILY_DOCUMENTS_PER_USER, settings.DAILY_DOCUMENTS_SITE
    return settings.DAILY_QUESTIONS_PER_USER, settings.DAILY_QUESTIONS_SITE


def _take(db: Session, scope: str, kind: str, limit: int) -> int | None:
    """Count one use, or return None if none are left. A single statement, so
    simultaneous requests can't both take the last one."""
    if limit < 1:
        return None
    insert = (sqlite if db.get_bind().dialect.name == "sqlite" else postgresql).insert
    stmt = insert(DailyUsage).values(day=today(), scope=scope, kind=kind, count=1)
    stmt = stmt.on_conflict_do_update(
        index_elements=["day", "scope", "kind"], set_={"count": DailyUsage.count + 1}, where=DailyUsage.count < limit,
    ).returning(DailyUsage.count)
    return db.execute(stmt).scalar()


def charge(db: Session, user: str, kind: str) -> None:
    """Count one document or question against today's limits, or refuse with a 429.
    Call it when the work is about to start, after everything that can be rejected for free."""
    per_user, site = _limits(kind)
    if _take(db, owner_tag(user), kind, per_user) is None:
        db.rollback()
        raise HTTPException(status_code=429, detail=f"You've reached today's limit of {per_user} {kind}. It starts again at midnight UTC.")
    used = _take(db, SITE, kind, site)
    if used is None:
        db.rollback()  # also gives the user's own use back
        raise HTTPException(status_code=429, detail="Lexa has reached its limit for today. Please come back tomorrow.")
    if used == 1:
        db.query(DailyUsage).filter(DailyUsage.day < today() - timedelta(days=_KEEP_DAYS)).delete()
    db.commit()


def accepts_material() -> None:
    """For every route that would send something to the model."""
    if settings.samples_only:
        raise HTTPException(status_code=403, detail="This demo only shows sample documents for now, so it can't take yours.")


router = APIRouter(prefix="/api/v1/limits", tags=["Limits"])


@router.get("")
def show(user: str = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(DailyUsage).filter(DailyUsage.day == today(), DailyUsage.scope == owner_tag(user)).all()
    used = {r.kind: r.count for r in rows}
    return {
        "samples_only": settings.samples_only,
        **{k: {"used": used.get(k, 0), "limit": _limits(k)[0]} for k in ("documents", "questions")},
    }
