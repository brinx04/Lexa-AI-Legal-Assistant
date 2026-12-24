# backend/app/workers/tasks.py
"""
Background pipeline.

    ingest:   [URL fetch] → extract → segment → persist segments → delete original
    analyse:  LangGraph (understand → detect → verify → assess|gaps → finalize)
              → persist AnalysisRun + Findings + Evidence → index for Ask Lexa

Each stage transition is persisted and published, so the UI shows real
progress and a retry resumes where it failed: if segments already exist, a
retry skips extraction (the original file is gone by then anyway).

Transient model failures (429/5xx) are retried with backoff by Celery; only
when retries are exhausted is the document marked failed, with a message the
owner can act on — never a stack trace. Configuration failures (a rejected
API key, an unknown model) are never retried: they fail at once and say so.
"""
from __future__ import annotations

import hashlib
import logging
import os
import time
from datetime import datetime, timezone

from celery import shared_task

from celery_app import celery_instance  # noqa: F401 — loads broker config
from app.core.config import settings
from app.core.db import SessionLocal
from app.models.analysis import AnalysisRun, CrossAnalysis, Evidence, Finding, SourceSegment
from app.models.document import DocStatus, Document, Stage
from app.services.event_bus import DocumentEvent, publish_document_event
from app.services.ingestion.extract import Extracted, ExtractionError, decode_text, extract, extract_pdf
from app.services.ingestion.segmenter import segment

logger = logging.getLogger("lexa.worker")

MAX_RETRIES = 2

# Covers every LLMConfigError (rejected key, unavailable model, …); the exact
# cause is in the worker log and on the AnalysisRun, not guessed at here.
CONFIG_FAILURE_MESSAGE = (
    "Lexa couldn't analyse this because its AI service isn't set up correctly. "
    "Your text is saved — once an administrator fixes the configuration, "
    "choose 'Analyse again'."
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
        filename=doc.filename,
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
    db.commit()
    publish_document_event(
        DocumentEvent.PROCESSING_FAILED,
        document_id=document_id,
        user_email=doc.user_email,
        filename=doc.filename,
        status=DocStatus.FAILED.value,
        metadata={"stage": stage.value, "error": message[:300]},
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
    _remove_original(doc)
    db.commit()
    return rows


def analyse(db, doc: Document, segments: list[SourceSegment]) -> AnalysisRun:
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
                quote=ev["quote"][:2000], char_start=ev["char_start"], char_end=ev["char_end"],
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
@shared_task(bind=True, name="app.workers.tasks.process_document_pipeline", max_retries=MAX_RETRIES)
def process_document_pipeline(self, document_id: str, reanalyse: bool = False):
    from app.services.llm import LLMConfigError, LLMError

    db = SessionLocal()
    stage_on_error = Stage.EXTRACTION_FAILED
    try:
        doc = db.query(Document).filter(Document.id == document_id).first()
        if not doc:
            return f"Document {document_id} not found."
        if doc.stage == Stage.COMPLETED.value and not reanalyse and self.request.retries == 0:
            return f"Document {document_id} already analysed."  # duplicate delivery (acks_late)

        doc.error_message = None
        if self.request.retries == 0:
            publish_document_event(
                DocumentEvent.PROCESSING_STARTED, document_id=document_id, user_email=doc.user_email,
                filename=doc.filename, status=DocStatus.PROCESSING.value,
            )
        started = time.monotonic()

        segments = ingest(db, doc)
        stage_on_error = Stage.ANALYSIS_FAILED
        doc.status = DocStatus.PROCESSING
        run = analyse(db, doc, segments)
        _index(db, doc, segments)

        doc.status = DocStatus.COMPLETED
        doc.stage = Stage.COMPLETED.value
        doc.pipeline_version = run.pipeline_version
        db.commit()
        publish_document_event(
            DocumentEvent.PROCESSING_COMPLETED, document_id=document_id, user_email=doc.user_email,
            filename=doc.filename, status=DocStatus.COMPLETED.value,
            metadata={
                "duration_seconds": round(time.monotonic() - started, 2),
                "findings": (run.metrics or {}).get("findings"),
                "by_attention": (run.metrics or {}).get("by_attention"),
            },
        )
        return f"Analysed {document_id}"

    except UserFacingError as exc:
        _fail(db, document_id, stage_on_error, str(exc))
        return f"Failed {document_id}: {exc}"
    except ExtractionError as exc:
        _fail(db, document_id, Stage.EXTRACTION_FAILED, str(exc))
        return f"Failed {document_id}: {exc}"
    except LLMConfigError as exc:
        # Permanent until an operator changes .env: retrying only burns time and quota.
        db.rollback()
        logger.error("[worker] analysis of %s stopped, configuration error: %s", document_id, exc)
        _mark_run_failed(db, document_id, str(exc))
        _fail(db, document_id, Stage.ANALYSIS_FAILED, CONFIG_FAILURE_MESSAGE)
        return f"Failed {document_id}: configuration error"
    except LLMError as exc:
        db.rollback()
        _mark_run_failed(db, document_id, str(exc))
        if self.request.retries < MAX_RETRIES:
            logger.warning("[worker] model unavailable for %s, retrying: %s", document_id, exc)
            raise self.retry(exc=exc, countdown=30 * (self.request.retries + 1))
        _fail(db, document_id, Stage.ANALYSIS_FAILED,
              "The analysis service is busy right now. Your text is saved — try 'Analyse again' in a few minutes.")
        return f"Failed {document_id}: {exc}"
    except Exception as exc:  # noqa: BLE001
        logger.exception("[worker] pipeline crashed for %s", document_id)
        _mark_run_failed(db, document_id, repr(exc)[:500])
        _fail(db, document_id, stage_on_error, "Something went wrong while reading this material. Please try again.")
        return f"Failed {document_id}: {exc}"
    finally:
        db.close()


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


@shared_task(bind=True, name="app.workers.tasks.run_cross_analysis", max_retries=1)
def run_cross_analysis(self, cross_id: str):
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
        db.commit()
        publish_document_event(
            DocumentEvent.CROSS_COMPLETED, document_id=cross_id, user_email=cross.user_email,
            status=cross.status,
        )
        return cross.status
    finally:
        db.close()
