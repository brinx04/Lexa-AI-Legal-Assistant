# backend/app/services/cross_document.py
"""
Cross-document reading: an offer letter, a handbook and an HR email can each
look reasonable alone and still conflict together.

Input is each document's *verified* findings (not raw text) so the prompt
stays small even for long documents; quotes in the answer are verified
against the right document's segments before being shown.
"""
from __future__ import annotations

import re
from uuid import UUID

from sqlalchemy.orm import Session

from app.agents.prompts import CROSS_SYSTEM
from app.agents.schemas import CrossOut
from app.models.analysis import AnalysisRun, Evidence, Finding, SourceSegment
from app.models.document import Document
from app.services.evidence import locate
from app.services.llm import fence, generate_structured

_REF = re.compile(r"D(\d+)\s*:\s*S(\d+)", re.IGNORECASE)
MAX_FINDINGS_PER_DOC = 40


def latest_run(db: Session, document_id) -> AnalysisRun | None:
    return (
        db.query(AnalysisRun)
        .filter(AnalysisRun.document_id == document_id, AnalysisRun.status == "COMPLETED")
        .order_by(AnalysisRun.created_at.desc())
        .first()
    )


def cross_read(db: Session, user_email: str, document_ids: list[str]) -> dict:
    docs: list[Document] = []
    for raw_id in document_ids:
        doc = db.query(Document).filter(Document.id == UUID(raw_id), Document.user_email == user_email).first()
        if doc:
            docs.append(doc)
    if len(docs) < 2:
        raise ValueError("Need at least two analysed documents you own.")

    blocks, seg_texts = [], {}
    for n, doc in enumerate(docs, start=1):
        run = latest_run(db, doc.id)
        if not run:
            continue
        segs = db.query(SourceSegment).filter(SourceSegment.document_id == doc.id).order_by(SourceSegment.ordinal).all()
        seg_texts[n] = [s.text for s in segs]
        findings = (
            db.query(Finding).filter(Finding.run_id == run.id).order_by(Finding.ordinal).limit(MAX_FINDINGS_PER_DOC).all()
        )
        lines = [f"D{n}: {doc.filename} — {(run.overview or {}).get('material_kind', '')}"]
        for f in findings:
            ev = db.query(Evidence).filter(Evidence.finding_id == f.id).first()
            where = f"S{ev.segment_ordinal}" if ev and ev.segment_ordinal is not None else "S?"
            quote = f' "{ev.quote[:300]}"' if ev else ""
            lines.append(f"  - D{n}:{where} [{f.category}] {f.title}.{quote}")
        blocks.append("\n".join(lines))

    out, _ = generate_structured(
        "Documents and their findings:\n" + fence("\n\n".join(blocks)), CrossOut, system=CROSS_SYSTEM
    )

    items = []
    for item in out.items[:12]:
        refs = []
        for i, ref in enumerate(item.refs[:4]):
            m = _REF.search(ref)
            if not m:
                continue
            d, s = int(m.group(1)), int(m.group(2))
            if d < 1 or d > len(docs) or d not in seg_texts:
                continue
            quote = item.quotes[i] if i < len(item.quotes) else ""
            loc = locate(quote, seg_texts[d], hint_index=s) if quote else None
            if not (loc and loc.verified):
                continue  # same rule as everywhere else: no quote in the source, no reference
            refs.append({
                "document_id": str(docs[d - 1].id),
                "filename": docs[d - 1].filename,
                "segment": loc.segment_index,
                "quote": seg_texts[d][loc.segment_index][loc.char_start : loc.char_end],
                "verified": True,
            })
        # An interaction between documents must point at least at two of them.
        if len({r["document_id"] for r in refs}) < 2 and item.kind != "gap":
            continue
        items.append({
            "kind": item.kind if item.kind in ("conflict", "dependency", "gap", "overlap") else "dependency",
            "title": item.title,
            "explanation": item.explanation,
            "questions": item.questions[:4],
            "attention": item.attention if item.attention in ("high", "review", "info") else "review",
            "refs": refs,
        })

    return {
        "overview": out.overview,
        "documents": [{"document_id": str(d.id), "filename": d.filename, "label": f"D{i}"} for i, d in enumerate(docs, 1)],
        "items": items,
    }
