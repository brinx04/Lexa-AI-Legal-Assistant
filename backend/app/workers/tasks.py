# backend/app/workers/tasks.py
"""
Background pipeline.

    ingest:   [URL fetch] → extract → segment → persist segments → delete original
    analyse:  LangGraph (understand → detect → verify → assess|gaps → finalize)
              → persist AnalysisRun + Findings + Evidence → index for Ask Lexa

Each stage transition is persisted and published, so the UI shows real
progress and a retry resumes where it failed: if segments already exist, a
retry skips extraction (the original file is gone by then anyway).

Transient model failures (429/5xx) put the document back in line for a later
attempt; only when its attempts are used up is it marked failed, with a message
the owner can act on, never a stack trace. Configuration failures (a rejected
API key, an unknown model) are never retried: they fail at once and say so.

Crashes, duplicate messages and lost messages are handled in jobs.py.
"""
from __future__ import annotations

import hashlib
import logging
import os
import time
import uuid
from datetime import datetime, timezone

from celery import shared_task
from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy.orm.exc import StaleDataError

from celery_app import celery_instance  # noqa: F401 — loads broker config
from app.core.config import settings
from app.core.db import SessionLocal
from app.models.analysis import AnalysisRun, CrossAnalysis, Evidence, Finding, SourceSegment
from app.models.document import DocStatus, Document, Stage
from app.services.event_bus import DocumentEvent, publish_document_event
from app.services.ingestion.extract import Extracted, ExtractionError, decode_text, extract, extract_pdf
from app.services.ingestion.segmenter import segment
from app.workers import jobs


logger = logging.getLogger("lexa.worker")

# Covers every LLMConfigError (rejected key, unavailable model, …); the exact
# cause is in the worker log and on the AnalysisRun, not guessed at here.
CONFIG_FAILURE_MESSAGE = (
    "Lexa couldn't analyse this because its AI service isn't set up correctly. "
    "Your text is saved — once an administrator fixes the configuration, "
    "choose 'Read again'."
)
CROSS_CONFIG_FAILURE_MESSAGE = (
    "Lexa couldn't compare these documents because its AI service isn't set up "
    "correctly. Once an administrator fixes the configuration, try again."
)


class UserFacingError(RuntimeError):
    """Failure whose message is safe and useful to show to the owner."""


# ── helpers ──────────────────────────────────────────────────────────────────
def _set_stage(db, doc: Document, stage: Stage, *, status: DocStatus | None = None) -> None:
    doc.stage = stage.value
    if status is not None:
        doc.status = status
    db.commit()
    publish_document_event(
        DocumentEvent.STAGE_CHANGED,
        document_id=doc.id,
        user_email=doc.user_email,
        status=doc.status.value if doc.status else None,
        metadata={"stage": stage.value},
    )


def _remove_original(doc: Document) -> None:
    """Originals are not retained once text has been extracted."""
    if doc.s3_path and os.path.exists(doc.s3_path):
        try:
            os.remove(doc.s3_path)
        except OSError as exc:
            logger.warning("[worker] could not delete original for %s: %s", doc.id, exc)
    doc.s3_path = None


def _fail(db, document_id: str, stage: Stage, message: str) -> None:
    db.rollback()
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        return
    if stage == Stage.EXTRACTION_FAILED:
        _remove_original(doc)
    doc.status = DocStatus.FAILED
    doc.stage = stage.value
    doc.error_message = message[:500]
    doc.lease_token = doc.lease_expires_at = None
    db.commit()
    publish_document_event(
        DocumentEvent.PROCESSING_FAILED,
        document_id=document_id,
        user_email=doc.user_email,
        status=DocStatus.FAILED.value,
        metadata={"stage": stage.value},
    )


def _extract_url(doc: Document) -> Extracted:
    from app.services.ingestion.html_text import html_to_text
    from app.services.ingestion.url_fetch import UrlRejected, fetch_public_url

    try:
        fetched = fetch_public_url(
            doc.source_url, max_bytes=settings.URL_FETCH_MAX_BYTES, timeout_s=settings.URL_FETCH_TIMEOUT_S
        )
    except UrlRejected as exc:
        raise UserFacingError(str(exc)) from exc

    if fetched.content_type == "application/pdf":
        tmp = os.path.join(os.getcwd(), "uploads", f"{doc.id}.pdf")
        os.makedirs(os.path.dirname(tmp), exist_ok=True)
        with open(tmp, "wb") as fh:
            fh.write(fetched.body)
        try:
            result = extract_pdf(tmp)
        finally:
            os.remove(tmp)
        result.meta["final_url"] = fetched.final_url
        return result

    raw = decode_text(fetched.body)
    if fetched.content_type == "text/plain":
        return Extracted(text=raw, meta={"final_url": fetched.final_url})
    title, text, links = html_to_text(raw, base_url=fetched.final_url)
    return Extracted(text=text, meta={"final_url": fetched.final_url, "page_title": title, "referenced_links": links})


def ingest(db, doc: Document) -> list[SourceSegment]:
    """Extract and segment. Idempotent: returns existing segments on retry."""
    existing = db.query(SourceSegment).filter(SourceSegment.document_id == doc.id).order_by(SourceSegment.ordinal).all()
    if existing:
        if doc.s3_path:  # a crash between saving the text and removing the file
            _remove_original(doc)
            db.commit()
        return existing

    _set_stage(db, doc, Stage.EXTRACTING, status=DocStatus.PROCESSING)
    ocr_langs = (doc.source_meta or {}).get("ocr_langs", "eng")
    if doc.source_kind == "url":
        extracted = _extract_url(doc)
    else:
        kind = {"image": "image", "email": "email", "text": "text"}.get(doc.source_kind or "", None)
        if kind is None:  # file uploads: kind recorded at validation time
            kind = (doc.source_meta or {}).get("file_kind") or doc.s3_path.rsplit(".", 1)[-1]
        extracted = extract(doc.s3_path, kind, ocr_langs)

    text = extracted.text.replace("\x00", "")
    if len(text.strip()) < 20:
        raise UserFacingError(
            "Lexa couldn't find readable text in this material. If it's a photo or scan, try a sharper image."
        )
    if len(text) > settings.MAX_TEXT_CHARS:
        raise UserFacingError(
            f"This material is too long to analyse in one go ({len(text):,} characters). "
            "Try splitting it into parts."
        )

    _set_stage(db, doc, Stage.SEGMENTING)
    segs = segment(text, extracted.pages)
    rows = [
        SourceSegment(
            document_id=doc.id, ordinal=s.ordinal, page=s.page, section_label=s.section_label,
            heading=s.heading, text=s.text, char_start=s.char_start, char_end=s.char_end,
        )
        for s in segs
    ]
    db.add_all(rows)
    doc.page_count = extracted.page_count
    doc.char_count = len(text)
    doc.sha256 = doc.sha256 or hashlib.sha256(text.encode("utf-8")).hexdigest()
    doc.source_meta = {**(doc.source_meta or {}), **extracted.meta}
    db.commit()  # save the text before removing the only other copy
    _remove_original(doc)
    db.commit()
    return rows


def analyse(db, doc: Document, segments: list[SourceSegment], lease: jobs.Lease) -> AnalysisRun:
    from app.agents.graph import lexa_brain
    from app.agents.prompts import PIPELINE_VERSION, PROMPT_VERSION
    from app.services.llm import Usage

    usage = Usage()
    run = AnalysisRun(
        document_id=doc.id, status="RUNNING", pipeline_version=PIPELINE_VERSION,
        prompt_version=PROMPT_VERSION, model=settings.LLM_MODEL_PRIMARY,
    )
    db.add(run)
    db.commit()

    started = time.monotonic()
    stage_map = {s.value: s for s in Stage}

    def on_stage(name: str) -> None:
        if name in stage_map:
            _set_stage(db, doc, stage_map[name])

    result = lexa_brain.invoke(
        {
            "document_id": str(doc.id),
            "reader": (doc.source_meta or {}).get("reader", ""),
            "segments": [
                {"ordinal": s.ordinal, "text": s.text, "page": s.page, "section_label": s.section_label, "heading": s.heading}
                for s in segments
            ],
        },
        config={"configurable": {"usage": usage, "on_stage": on_stage}},
    )

    lease.check(db)
    by_ordinal = {s.ordinal: s for s in segments}
    for f in result.get("findings", []):
        finding = Finding(
            run_id=run.id, document_id=doc.id, ordinal=f["ordinal"], category=f["category"],
            explicitness=f["explicitness"], title=f["title"][:500], plain_explanation=f["plain_explanation"],
            why_it_matters=f["why_it_matters"], unclear=f["unclear"], questions=f["questions"],
            attributes=f["attributes"], severity=f["severity"], attention=f["attention"],
            confidence=f["confidence"], legal_context=f["legal_context"], related=f["related"],
        )
        db.add(finding)
        db.flush()
        for ev in f["evidence"]:
            seg = by_ordinal.get(ev["segment_index"])
            db.add(Evidence(
                finding_id=finding.id, segment_id=seg.id if seg else None, segment_ordinal=ev["segment_index"],
                quote=ev["quote"],  # never shortened: the end may hold the "unless"
                char_start=ev["char_start"], char_end=ev["char_end"],
                verified=ev["verified"], match_score=ev["match_score"],
            ))

    overview = result.get("overview") or {}
    links = (doc.source_meta or {}).get("referenced_links")
    if links:
        overview["referenced_links"] = links
    run.overview = overview
    source = doc.source_meta or {}
    run.metrics = {**(result.get("stats") or {}), **usage.as_dict(),
                   "unread_pages": source.get("unread_pages") or [], "blank_pages": source.get("blank_pages") or [],
                   "unread_attachments": source.get("attachments") or [],
                   "pipeline_seconds": round(time.monotonic() - started, 2)}
    run.model = ",".join(usage.as_dict()["models"]) or settings.LLM_MODEL_PRIMARY
    run.status = "COMPLETED"
    run.finished_at = datetime.now(timezone.utc)
    db.commit()
    return run


def _index(db, doc: Document, segments: list[SourceSegment]) -> None:
    from app.services.retrieval import index_segments

    _set_stage(db, doc, Stage.INDEXING)
    try:
        index_segments(str(doc.id), doc.user_email or "", segments)
    except Exception as exc:
        # Ask Lexa falls back to keyword search; the analysis itself is complete.
        logger.warning("[worker] vector indexing failed for %s: %s", doc.id, exc)


# ── tasks ────────────────────────────────────────────────────────────────────
@shared_task(name="app.workers.tasks.process_document_pipeline")
def process_document_pipeline(document_id: str, reanalyse: bool = False):
    # `reanalyse` is unused; messages queued by the previous version still carry it.
    db = SessionLocal()
    try:
        lease = jobs.claim(db, document_id)
        if lease is None:
            return f"Nothing to do for {document_id}."  # finished, deleted, or another worker has it
        with lease:
            try:
                return _process(db, document_id, lease)
            except jobs.LeaseLost:
                return _stop(db, document_id)
    finally:
        db.close()


def _process(db, document_id: str, lease: jobs.Lease) -> str:
    from app.services.llm import LLMConfigError, LLMError

    stage_on_error = Stage.EXTRACTION_FAILED
    try:
        doc = db.query(Document).filter(Document.id == lease.document_id).one()
        publish_document_event(
            DocumentEvent.PROCESSING_STARTED, document_id=document_id, user_email=doc.user_email, status=DocStatus.PROCESSING.value,
        )
        started = time.monotonic()

        segments = ingest(db, doc)
        stage_on_error = Stage.ANALYSIS_FAILED
        run = analyse(db, doc, segments, lease)
        _index(db, doc, segments)

        lease.check(db)
        doc.status = DocStatus.COMPLETED
        doc.stage = Stage.COMPLETED.value
        doc.pipeline_version = run.pipeline_version
        doc.lease_token = doc.lease_expires_at = None
        db.commit()
        publish_document_event(
            DocumentEvent.PROCESSING_COMPLETED, document_id=document_id, user_email=doc.user_email, status=DocStatus.COMPLETED.value,
            metadata={
                "duration_seconds": round(time.monotonic() - started, 2),
                "findings": (run.metrics or {}).get("findings"),
                "by_attention": (run.metrics or {}).get("by_attention"),
            },
        )
        return f"Analysed {document_id}"

    except jobs.LeaseLost:
        raise
    except Exception as exc:  # noqa: BLE001
        # Deleting a document makes whatever the worker does next fail. That isn't an error.
        db.rollback()
        lease.check(db)

        if isinstance(exc, (UserFacingError, ExtractionError)):
            _fail(db, lease.document_id, stage_on_error, str(exc))
        elif isinstance(exc, SoftTimeLimitExceeded):
            logger.error("[worker] %s hit the time limit", document_id)
            _mark_run_failed(db, lease.document_id, "time limit")
            _fail(db, lease.document_id, stage_on_error, "This took too long to read. Try splitting it into smaller parts.")
        elif isinstance(exc, LLMConfigError):
            # Permanent until an operator changes .env: retrying only burns time and quota.
            logger.error("[worker] analysis of %s stopped, configuration error: %s", document_id, exc)
            _mark_run_failed(db, lease.document_id, str(exc))
            _fail(db, lease.document_id, Stage.ANALYSIS_FAILED, CONFIG_FAILURE_MESSAGE)
            return f"Failed {document_id}: configuration error"
        elif isinstance(exc, LLMError):
            _mark_run_failed(db, lease.document_id, str(exc))
            doc = db.query(Document).filter(Document.id == lease.document_id).one()
            if jobs.retry_later(db, doc):
                logger.warning("[worker] model unavailable for %s, will retry: %s", document_id, exc)
                return f"Will retry {document_id}"
            _fail(db, lease.document_id, Stage.ANALYSIS_FAILED,
                  "The analysis service is busy right now. Your text is saved — try 'Read again' in a few minutes.")
        else:
            logger.error("[worker] pipeline crashed for %s", document_id, exc_info=exc)
            _mark_run_failed(db, lease.document_id, repr(exc)[:500])
            _fail(db, lease.document_id, stage_on_error, "Something went wrong while reading this material. Please try again.")
        return f"Failed {document_id}: {exc}"


def _stop(db, document_id: str) -> str:
    """The document was deleted, or another worker has it. Leave nothing behind."""

    db.rollback()
    if db.query(Document.id).filter(Document.id == uuid.UUID(str(document_id))).first() is None:
        # It may have been deleted while indexing.
        delete_vectors(str(document_id))
    logger.info("[worker] stopped working on %s: deleted or taken over", document_id)
    return f"{document_id}: stopped"


def _mark_run_failed(db, document_id: str, error: str) -> None:
    try:
        db.rollback()
        run = (
            db.query(AnalysisRun)
            .filter(AnalysisRun.document_id == document_id, AnalysisRun.status == "RUNNING")
            .order_by(AnalysisRun.created_at.desc())
            .first()
        )
        if run:
            run.status = "FAILED"
            run.error = error[:1000]
            run.finished_at = datetime.now(timezone.utc)
            db.commit()
    except Exception:  # bookkeeping only
        db.rollback()


def delete_vectors(document_id: str) -> None:
    """Delete now, or queue it for later if the vector store is down."""
    from app.services.retrieval import delete_document_vectors

    if delete_document_vectors(document_id):
        return
    try:
        purge_vectors.delay(document_id)
    except Exception as exc:  # the queue is down too; everything readable is gone already
        logger.error("[worker] vectors of %s still need deleting: %s", document_id, exc)


@shared_task(bind=True, name="app.workers.tasks.purge_vectors", max_retries=12)
def purge_vectors(self, document_id: str):
    """Finish a deletion that couldn't reach the vector store. The vectors hold no text,
    only numbers derived from it, but deleted has to mean deleted."""
    from app.services.retrieval import delete_document_vectors

    if not delete_document_vectors(document_id):
        raise self.retry(countdown=min(60 * 2 ** self.request.retries, 3000))  # under Redis' one-hour redelivery


@shared_task(name="app.workers.tasks.run_cross_analysis")
def run_cross_analysis(cross_id: str):
    from app.services.cross_document import cross_read
    from app.services.llm import LLMConfigError

    db = SessionLocal()
    try:
        cross = db.query(CrossAnalysis).filter(CrossAnalysis.id == cross_id).first()
        if not cross:
            return "missing"
        try:
            cross.result = cross_read(db, cross.user_email, cross.document_ids)
            cross.status = "COMPLETED"
        except LLMConfigError as exc:
            logger.error("[worker] cross analysis %s stopped, configuration error: %s", cross_id, exc)
            cross.status = "FAILED"
            cross.error = CROSS_CONFIG_FAILURE_MESSAGE
        except Exception as exc:  # noqa: BLE001
            logger.warning("[worker] cross analysis %s failed: %s", cross_id, exc)
            cross.status = "FAILED"
            cross.error = "Lexa couldn't compare these documents right now. Please try again."
        cross.finished_at = datetime.now(timezone.utc)
        try:
            db.commit()
        except StaleDataError:
            return "deleted"  # one of its documents was deleted meanwhile, and the comparison with it
        publish_document_event(
            DocumentEvent.CROSS_COMPLETED, document_id=cross_id, user_email=cross.user_email,
            status=cross.status,
        )
        return cross.status
    finally:
        db.close()
