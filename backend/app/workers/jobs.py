# backend/app/workers/jobs.py
"""
Who is working on which document, and what happens when they stop.

Postgres is the record of unfinished work; the queue only wakes workers up.

    enqueue ─► PENDING ─► claim (lease) ─► PROCESSING ─► COMPLETED / FAILED
                  ▲                            │
                  └──── recover: lease expired ┘   (at most MAX_ATTEMPTS)

A worker holds a short lease on its document and keeps renewing it. If the
worker dies, the lease runs out and `recover` queues the document again. That
covers every way to lose a job (killed process, killed container, lost message,
Redis restart) with one mechanism, and makes duplicate messages harmless: only
one worker can hold the lease. See docs/decisions/002-job-recovery.md.
"""
from __future__ import annotations

import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select

from app.core.db import SessionLocal
from app.models.analysis import AnalysisRun, CrossAnalysis
from app.models.document import DocStatus, Document, Stage
from app.services.event_bus import DocumentEvent, publish_document_event

logger = logging.getLogger("lexa.jobs")

LEASE = timedelta(seconds=60)
RENEW_EVERY_S = 15
SWEEP_EVERY_S = 15
MAX_ATTEMPTS = 3
# A queued document nobody picked up by then is sent again. Harmless if it was only a long queue.
RESEND_AFTER = timedelta(minutes=5)
# Longer than the task time limit, so a comparison this old has no worker.
COMPARISON_ABANDONED_AFTER = timedelta(minutes=20)

GAVE_UP_MESSAGE = (
    "Lexa tried several times but couldn't finish reading this. If you see its text below, "
    "choose 'Read again'. Otherwise, please add it again."
)


class LeaseLost(Exception):
    """The document was deleted, or another worker has taken it over."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def send(document_id) -> None:
    from app.workers.tasks import process_document_pipeline

    process_document_pipeline.delay(str(document_id))


# ── queueing ─────────────────────────────────────────────────────────────────
def enqueue(db, doc: Document) -> bool:
    """Queue a document from the start. False if the queue is down; the sweep will send it."""
    doc.status = DocStatus.PENDING
    doc.error_message = None
    doc.attempts = 0
    doc.lease_token = doc.lease_expires_at = None
    doc.next_attempt_at = _now() + RESEND_AFTER
    db.commit()
    try:
        send(doc.id)
        return True
    except Exception as exc:
        logger.warning("[jobs] queue unavailable, %s will be sent by the sweep: %s", doc.id, exc)
        doc.next_attempt_at = _now()
        db.commit()
        return False


def retry_later(db, doc: Document) -> bool:
    """Put a document back after a temporary failure. False when its attempts are used up."""
    if doc.attempts >= MAX_ATTEMPTS:
        return False
    doc.status = DocStatus.PENDING
    doc.lease_token = doc.lease_expires_at = None
    doc.next_attempt_at = _now() + timedelta(seconds=30 * doc.attempts)
    db.commit()
    return True


# ── leases ───────────────────────────────────────────────────────────────────
class Lease:
    """Held by one worker while it works on one document. Renews itself in the background."""

    def __init__(self, document_id, token: str):
        self.document_id, self.token = document_id, token
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._renew, name="lexa-lease", daemon=True)

    def _mine(self):
        return Document.id == self.document_id, Document.lease_token == self.token

    def _renew(self) -> None:
        while not self._stop.wait(RENEW_EVERY_S):
            try:
                with SessionLocal() as db:
                    held = db.query(Document).filter(*self._mine()).update(
                        {"lease_expires_at": _now() + LEASE}, synchronize_session=False
                    )
                    db.commit()
                if not held:
                    return
            except Exception as exc:  # database briefly away: try again before the lease runs out
                logger.warning("[jobs] could not renew the lease on %s: %s", self.document_id, exc)

    def check(self, db) -> None:
        """Call before saving results, in the same transaction. Locks the row until commit."""
        if db.execute(select(Document.id).where(*self._mine()).with_for_update()).first() is None:
            db.rollback()
            raise LeaseLost(str(self.document_id))

    def __enter__(self) -> "Lease":
        self._thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self._stop.set()


def _unclaimed():
    now = _now()
    return or_(
        Document.status == DocStatus.PENDING,
        (Document.status == DocStatus.PROCESSING)
        & or_(Document.lease_expires_at.is_(None), Document.lease_expires_at < now),
    )


def claim(db, document_id) -> Lease | None:
    """Take the document, or None if it's finished, gone, or someone else has it."""
    document_id = uuid.UUID(str(document_id))
    token = str(uuid.uuid4())
    # One UPDATE decides, so two workers can't both win.
    won = db.query(Document).filter(Document.id == document_id, _unclaimed()).update(
        {
            "status": DocStatus.PROCESSING, "lease_token": token, "lease_expires_at": _now() + LEASE,
            "attempts": Document.attempts + 1, "error_message": None,
        },
        synchronize_session=False,
    )
    if won:
        db.query(AnalysisRun).filter(AnalysisRun.document_id == document_id, AnalysisRun.status == "RUNNING").update(
            {"status": "FAILED", "error": "The worker stopped before finishing.", "finished_at": _now()},
            synchronize_session=False,
        )
    db.commit()
    return Lease(document_id, token) if won else None


# ── recovery ─────────────────────────────────────────────────────────────────
def recover(db) -> int:
    """Queue every document that nobody is working on. Safe to run in several places at once."""
    now = _now()
    expired = (Document.status == DocStatus.PROCESSING) & or_(
        Document.lease_expires_at.is_(None), Document.lease_expires_at < now
    )
    due = (Document.status == DocStatus.PENDING) & or_(Document.next_attempt_at.is_(None), Document.next_attempt_at <= now)

    given_up = db.query(Document).filter(expired, Document.attempts >= MAX_ATTEMPTS).all()
    for doc in given_up:
        doc.status, doc.stage, doc.error_message = DocStatus.FAILED, Stage.ANALYSIS_FAILED.value, GAVE_UP_MESSAGE
        doc.lease_token = doc.lease_expires_at = None
        logger.error("[jobs] giving up on %s after %d attempts", doc.id, doc.attempts)
    db.commit()
    for doc in given_up:
        publish_document_event(
            DocumentEvent.PROCESSING_FAILED, document_id=doc.id, user_email=doc.user_email,
            filename=doc.filename, status=DocStatus.FAILED.value,
        )

    sent = 0
    for (document_id,) in db.query(Document.id).filter(or_(expired, due)).limit(100).all():
        # Repeats the condition, so of two sweeps running together only one sends.
        mine = db.query(Document).filter(Document.id == document_id, or_(expired, due)).update(
            {"status": DocStatus.PENDING, "lease_token": None, "lease_expires_at": None, "next_attempt_at": now + RESEND_AFTER},
            synchronize_session=False,
        )
        db.commit()
        if not mine:
            continue
        try:
            send(document_id)
            sent += 1
            logger.info("[jobs] queued %s again", document_id)
        except Exception as exc:
            logger.warning("[jobs] queue unavailable: %s", exc)
            db.query(Document).filter(Document.id == document_id).update({"next_attempt_at": now}, synchronize_session=False)
            db.commit()
            break

    db.query(CrossAnalysis).filter(
        CrossAnalysis.status == "RUNNING", CrossAnalysis.created_at < now - COMPARISON_ABANDONED_AFTER
    ).update(
        {"status": "FAILED", "error": "This comparison was interrupted. Please start it again.", "finished_at": now},
        synchronize_session=False,
    )
    db.commit()
    return sent


def start_sweeping() -> None:
    """Run `recover` for as long as this process lives. Started by every worker."""
    def loop() -> None:
        pause = threading.Event()
        while True:
            try:
                with SessionLocal() as db:
                    recover(db)
            except Exception as exc:  # never let the sweep die
                logger.warning("[jobs] recovery sweep failed: %s", exc)
            pause.wait(SWEEP_EVERY_S)

    threading.Thread(target=loop, name="lexa-recovery", daemon=True).start()
