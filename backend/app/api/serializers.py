# backend/app/api/serializers.py
"""JSON shapes returned to the frontend (kept in one place)."""
from app.models.analysis import AnalysisRun, Finding, SourceSegment
from app.models.document import Document
from app.services.taxonomy import CATEGORIES, EXPLICITNESS


def iso(dt) -> str | None:
    return dt.isoformat() if dt else None


def document_meta(doc: Document, run: AnalysisRun | None = None) -> dict:
    metrics = (run.metrics or {}) if run else {}
    overview = (run.overview or {}) if run else {}
    return {
        "document_id": str(doc.id),
        "filename": doc.filename,
        "status": doc.status.value if doc.status else "PENDING",
        "stage": doc.stage,
        "source_kind": doc.source_kind or "file",
        "created_at": iso(doc.created_at),
        "error_message": doc.error_message,
        "material_kind": overview.get("material_kind") or None,
        "by_attention": metrics.get("by_attention"),
        "incomplete": run is not None and not coverage(metrics)["complete"],
        "legacy": run is None and bool(doc.summary or doc.red_flags),
    }


def coverage(metrics: dict) -> dict:
    """What this reading missed. Shown next to the findings, so an incomplete
    analysis can't be mistaken for a clean one."""
    report = {
        "unread_parts": metrics.get("window_failures") or 0,
        "unread_segments": metrics.get("unread_segments") or [],
        "unread_pages": metrics.get("unread_pages") or [],
        "unread_attachments": metrics.get("unread_attachments") or [],
        "unassessed": metrics.get("unassessed") or 0,
        "overview_failed": bool(metrics.get("overview_failed")),
        "gaps_failed": bool(metrics.get("gaps_failed")),
    }
    # Pages with no text on them aren't a failure, but worth a look.
    return {"complete": not any(report.values()), "blank_pages": metrics.get("blank_pages") or [], **report}


def segment_view(s: SourceSegment) -> dict:
    return {
        "ordinal": s.ordinal,
        "page": s.page,
        "section_label": s.section_label,
        "heading": s.heading,
        "text": s.text,
    }


def finding_view(f: Finding) -> dict:
    cat = CATEGORIES.get(f.category, {})
    return {
        "id": str(f.id),
        "ordinal": f.ordinal,
        "category": f.category,
        "category_plain": cat.get("plain", f.category),
        "category_legal": cat.get("legal", f.category),
        "explicitness": f.explicitness,
        "explicitness_label": EXPLICITNESS.get(f.explicitness, f.explicitness),
        "title": f.title,
        "plain_explanation": f.plain_explanation,
        "why_it_matters": f.why_it_matters,
        "unclear": f.unclear or [],
        "questions": f.questions or [],
        "attributes": f.attributes or {},
        "severity": f.severity or {},
        "attention": f.attention,
        "confidence": f.confidence,
        "legal_context": f.legal_context,
        "related": f.related or [],
        "reported": f.feedback.reason if f.feedback else None,
        "evidence": [
            {
                "segment": e.segment_ordinal,
                "quote": e.quote,
                "char_start": e.char_start,
                "char_end": e.char_end,
                "verified": e.verified,
            }
            for e in sorted(f.evidence, key=lambda e: (e.segment_ordinal or 0, e.char_start or 0))
        ],
    }


def run_view(run: AnalysisRun) -> dict:
    metrics = run.metrics or {}
    return {
        "run_id": str(run.id),
        "status": run.status,
        "created_at": iso(run.created_at),
        "finished_at": iso(run.finished_at),
        "pipeline_version": run.pipeline_version,
        "prompt_version": run.prompt_version,
        "model": run.model,
        "coverage": coverage(metrics),
        "metrics": {
            k: metrics.get(k)
            for k in ("findings", "by_attention", "verified_signals", "dropped_unverified", "pipeline_seconds", "calls")
        },
    }
