# backend/app/api/documents.py
"""
Document routes. Every route depends on `current_user` and every query is
filtered by owner — fixes the v1 IDOR where GET/DELETE/status took any
document ID, and the "no identity → list everyone's documents" fallback.
"""
import hashlib
import os
import uuid
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.serializers import document_meta, finding_view, iso, run_view, segment_view
from app.core.config import settings
from app.core.db import get_db
from app.core.limiter import limiter
from app.core.limits import accepts_material, charge
from app.core.security import current_user, get_owned_document
from app.models.analysis import AnalysisRun, CrossAnalysis, Finding, SourceSegment
from app.models.chat import ChatMessage
from app.models.document import DocStatus, Document, Stage
from app.models.feedback import FindingFeedback
from app.services.event_bus import DocumentEvent, publish_document_event
from app.services.ingestion.url_fetch import UrlRejected, validate_url
from app.services.ingestion.validation import UploadRejected, display_name, sniff

router = APIRouter(prefix="/api/v1/documents", tags=["Documents"])

UPLOAD_DIR = os.path.join(os.getcwd(), "uploads")
_CHUNK = 1024 * 1024


def _latest_run(db: Session, doc_id, *, completed_only: bool = True) -> AnalysisRun | None:
    q = db.query(AnalysisRun).filter(AnalysisRun.document_id == doc_id)
    if completed_only:
        q = q.filter(AnalysisRun.status == "COMPLETED")
    return q.order_by(AnalysisRun.created_at.desc()).first()


def _enqueue(db: Session, doc: Document) -> bool:
    from app.workers import jobs

    return jobs.enqueue(db, doc)


def _create(db: Session, user: str, **fields) -> Document:
    doc = Document(user_email=user, status=DocStatus.PENDING, stage=Stage.UPLOADED.value, **fields)
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


def _announce(doc: Document, queued: bool) -> dict:
    publish_document_event(
        DocumentEvent.UPLOADED, document_id=doc.id, user_email=doc.user_email,
        status=doc.status.value, metadata={"queued": queued, "source_kind": doc.source_kind},
    )
    return {"document_id": str(doc.id), "status": doc.status.value, "queued": queued, "duplicate": False}


def _reader_meta(reader: str | None) -> dict:
    reader = (reader or "").strip()[:200]
    return {"reader": reader} if reader else {}


# ── create ───────────────────────────────────────────────────────────────────
@router.post("/upload", dependencies=[Depends(accepts_material)])
@limiter.limit("10/minute")
def upload_document(
    request: Request,
    file: UploadFile = File(...),
    reader: str | None = Form(None),
    user: str = Depends(current_user),
    db: Session = Depends(get_db),
):
    head = file.file.read(4096)
    try:
        kind = sniff(file.filename or "", head)
    except UploadRejected as exc:
        raise HTTPException(status_code=415, detail=str(exc))

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    # Server-generated name: no path traversal, no collisions between users.
    stored = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}.{kind.extension}")
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    digest, size = hashlib.sha256(), 0
    try:
        with open(stored, "wb") as out:
            chunk = head
            while chunk:
                size += len(chunk)
                if size > limit:
                    raise HTTPException(status_code=413, detail=f"Files up to {settings.MAX_UPLOAD_MB} MB can be analysed.")
                digest.update(chunk)
                out.write(chunk)
                chunk = file.file.read(_CHUNK)
    except HTTPException:
        os.remove(stored)
        raise

    sha = digest.hexdigest()
    # Same file, same owner, already analysed → reuse instead of paying twice.
    existing = (
        db.query(Document)
        .filter(Document.user_email == user, Document.sha256 == sha, Document.status == DocStatus.COMPLETED)
        .first()
    )
    if existing:
        os.remove(stored)
        return {"document_id": str(existing.id), "status": existing.status.value, "queued": False, "duplicate": True}

    try:
        charge(db, user, "documents")
    except HTTPException:
        os.remove(stored)
        raise
    source_kind = {"image": "image", "email": "email"}.get(kind.kind, "file")
    doc = _create(
        db, user, filename=display_name(file.filename or "Untitled"), s3_path=stored, source_kind=source_kind,
        mime_type=kind.mime, size_bytes=size, sha256=sha,
        source_meta={"file_kind": kind.kind, **_reader_meta(reader)},
    )
    return _announce(doc, _enqueue(db, doc))


class TextIn(BaseModel):
    text: str = Field(..., min_length=20)
    title: str | None = Field(None, max_length=160)
    reader: str | None = Field(None, max_length=200)


@router.post("/text", dependencies=[Depends(accepts_material)])
@limiter.limit("10/minute")
def submit_text(request: Request, payload: TextIn, user: str = Depends(current_user), db: Session = Depends(get_db)):
    """Pasted text — a chat message, an email body, terms copied from a page."""
    if len(payload.text) > settings.MAX_TEXT_CHARS:
        raise HTTPException(status_code=413, detail="That's too much text to analyse in one go. Try splitting it.")
    charge(db, user, "documents")
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    stored = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}.txt")
    data = payload.text.encode("utf-8")
    with open(stored, "wb") as out:
        out.write(data)
    first_line = next((ln.strip() for ln in payload.text.splitlines() if ln.strip()), "Pasted text")
    title = payload.title or (first_line[:60] + ("…" if len(first_line) > 60 else ""))
    doc = _create(
        db, user, filename=display_name(title), s3_path=stored, source_kind="text", mime_type="text/plain",
        size_bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), source_meta=_reader_meta(payload.reader),
    )
    return _announce(doc, _enqueue(db, doc))


class UrlIn(BaseModel):
    url: str = Field(..., max_length=2048)
    reader: str | None = Field(None, max_length=200)


@router.post("/url", dependencies=[Depends(accepts_material)])
@limiter.limit("6/minute")
def submit_url(request: Request, payload: UrlIn, user: str = Depends(current_user), db: Session = Depends(get_db)):
    """A public web page — terms, a checkout page, a privacy policy. Fetched
    by the worker with SSRF protection; validated here for fast feedback."""
    url = payload.url.strip()
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    try:
        _scheme, host, _port, _ip = validate_url(url)
    except UrlRejected as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    charge(db, user, "documents")
    doc = _create(
        db, user, filename=display_name(host + (url.split(host, 1)[-1][:80] or "")), source_kind="url",
        source_url=url, mime_type="text/html", source_meta=_reader_meta(payload.reader),
    )
    return _announce(doc, _enqueue(db, doc))


# ── read ─────────────────────────────────────────────────────────────────────
@router.get("")
@limiter.limit("60/minute")
def list_documents(request: Request, user: str = Depends(current_user), db: Session = Depends(get_db)):
    docs = db.query(Document).filter(Document.user_email == user).order_by(Document.created_at.desc()).limit(200).all()
    # One query for all latest runs instead of one per document.
    latest: dict = {}
    if docs:
        runs = (
            db.query(AnalysisRun)
            .filter(AnalysisRun.document_id.in_([d.id for d in docs]), AnalysisRun.status == "COMPLETED")
            .order_by(AnalysisRun.created_at.desc())
            .all()
        )
        for r in runs:
            latest.setdefault(r.document_id, r)
    return [document_meta(d, latest.get(d.id)) for d in docs]


@router.get("/{doc_id}")
@limiter.limit("60/minute")
def get_document(request: Request, doc_id: UUID, user: str = Depends(current_user), db: Session = Depends(get_db)):
    doc = get_owned_document(db, doc_id, user)
    run = _latest_run(db, doc.id)
    body = document_meta(doc, run) | {
        "source_url": doc.source_url,
        "page_count": doc.page_count,
        "char_count": doc.char_count,
        "reader": (doc.source_meta or {}).get("reader"),
        "run": run_view(run) if run else None,
        "overview": (run.overview if run else None),
        "findings": [finding_view(f) for f in run.findings] if run else [],
        "runs": [run_view(r) for r in doc.runs][::-1],
    }
    if run is None and (doc.summary or doc.red_flags):
        # Analysed by v1: render what exists and invite a re-upload.
        body["legacy_result"] = {"summary": doc.summary, "red_flags": doc.red_flags or []}
    return body


@router.get("/{doc_id}/source")
@limiter.limit("60/minute")
def get_source(request: Request, doc_id: UUID, user: str = Depends(current_user), db: Session = Depends(get_db)):
    doc = get_owned_document(db, doc_id, user)
    segs = db.query(SourceSegment).filter(SourceSegment.document_id == doc.id).order_by(SourceSegment.ordinal).all()
    return {"document_id": str(doc.id), "segments": [segment_view(s) for s in segs]}


@router.post("/{doc_id}/analyze", dependencies=[Depends(accepts_material)])
@limiter.limit("4/minute")
def reanalyse(request: Request, doc_id: UUID, user: str = Depends(current_user), db: Session = Depends(get_db)):
    """Run the current pipeline again. The previous run is kept, so results
    can be compared instead of silently changing."""
    doc = get_owned_document(db, doc_id, user)
    has_text = db.query(SourceSegment.id).filter(SourceSegment.document_id == doc.id).first() is not None
    if doc.status in (DocStatus.PENDING, DocStatus.PROCESSING):
        raise HTTPException(status_code=409, detail="This is already being analysed.")
    if not has_text and not doc.source_url:  # a web page can be fetched again
        raise HTTPException(
            status_code=409,
            detail="The original isn't stored (Lexa deletes files after reading them) and no text was saved. Please add it again.",
        )
    charge(db, user, "documents")
    queued = _enqueue(db, doc)
    return {"document_id": str(doc.id), "queued": queued}


# ── feedback ─────────────────────────────────────────────────────────────────
class FeedbackIn(BaseModel):
    reason: Literal["not_in_text", "misread", "not_important"] | None  # null takes the report back


@router.put("/{doc_id}/findings/{ordinal}/feedback")
@limiter.limit("30/minute")
def report_finding(
    request: Request, doc_id: UUID, ordinal: int, payload: FeedbackIn,
    user: str = Depends(current_user), db: Session = Depends(get_db),
):
    """A reader says a finding of the latest reading is wrong. scripts/feedback_report.py adds these up."""
    doc = get_owned_document(db, doc_id, user)
    run = _latest_run(db, doc.id)
    finding = db.query(Finding).filter(Finding.run_id == run.id, Finding.ordinal == ordinal).first() if run else None
    if finding is None:
        raise HTTPException(status_code=404, detail="Finding not found.")
    db.query(FindingFeedback).filter(FindingFeedback.finding_id == finding.id).delete()
    if payload.reason:
        db.add(FindingFeedback(finding_id=finding.id, reason=payload.reason))
    db.commit()
    return {"reported": payload.reason}


# ── delete ───────────────────────────────────────────────────────────────────
@router.delete("/{doc_id}")
@limiter.limit("20/minute")
def delete_document(request: Request, doc_id: UUID, user: str = Depends(current_user), db: Session = Depends(get_db)):
    """Delete everywhere: file, text, findings, chat, vectors, and every
    comparison that quotes this document. A worker still reading it notices
    that its lease is gone and stops (app/workers/jobs.py)."""
    from app.workers.tasks import delete_vectors

    doc = get_owned_document(db, doc_id, user)
    if doc.s3_path and os.path.exists(doc.s3_path):
        try:
            os.remove(doc.s3_path)
        except OSError:
            pass
    for cross in db.query(CrossAnalysis).filter(CrossAnalysis.user_email == user).all():
        if str(doc_id) in cross.document_ids:
            db.delete(cross)
    db.query(ChatMessage).filter(ChatMessage.document_id == doc.id).delete()
    db.delete(doc)
    db.commit()
    delete_vectors(str(doc_id))
    publish_document_event(DocumentEvent.DELETED, document_id=doc_id, user_email=user)
    return {"deleted": str(doc_id)}


# ── cross-document views ─────────────────────────────────────────────────────
insights = APIRouter(prefix="/api/v1", tags=["Insights"])

_TRACKABLE = {"deadline", "auto_renewal", "financial", "termination", "conditional_obligation", "obligation"}


@insights.get("/obligations")
@limiter.limit("30/minute")
def obligations(request: Request, user: str = Depends(current_user), db: Session = Depends(get_db)):
    """Things to keep track of across all the user's documents: deadlines,
    renewals, payments and notice periods, from each document's latest run."""
    out = []
    for doc in db.query(Document).filter(Document.user_email == user, Document.status == DocStatus.COMPLETED).all():
        run = _latest_run(db, doc.id)
        if not run:
            continue
        for f in db.query(Finding).filter(Finding.run_id == run.id).order_by(Finding.ordinal).all():
            attrs = f.attributes or {}
            if f.category in _TRACKABLE and (attrs.get("deadline") or attrs.get("amount") or f.category in ("deadline", "auto_renewal")):
                out.append({
                    "document_id": str(doc.id),
                    "filename": doc.filename,
                    "finding_ordinal": f.ordinal,
                    "title": f.title,
                    "category": f.category,
                    "deadline": attrs.get("deadline"),
                    "amount": attrs.get("amount"),
                    "trigger": attrs.get("trigger"),
                    "attention": f.attention,
                    "analysed_at": iso(run.created_at),
                })
    order = {"high": 0, "review": 1, "info": 2}
    out.sort(key=lambda o: (order.get(o["attention"], 3), o["filename"]))
    return out
