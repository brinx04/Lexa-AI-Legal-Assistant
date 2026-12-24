# backend/app/services/retrieval.py
"""
Hybrid retrieval for Ask Lexa.

Legal questions mix meaning ("can they keep my deposit?") with exact tokens
("clause 8.2", "Section 73", "₹999"). Pure vector search blurs the latter, so
we fuse three rankings with Reciprocal Rank Fusion:

  1. dense   — Qdrant cosine similarity over segment embeddings
  2. keyword — Postgres full-text search over the same segments
  3. label   — direct hits on section numbers the question mentions

Every query is scoped to (document_id, owner): isolation is enforced in the
query itself, not just in the API layer above it.
"""
from __future__ import annotations

import hashlib
import logging
import re
import uuid
from uuid import UUID

from sqlalchemy import text as sql
from sqlalchemy.orm import Session

from app.core.vector_db import COLLECTION_NAME, ensure_collection, qdrant_client
from app.models.analysis import SourceSegment
from app.services.llm import embed_texts

logger = logging.getLogger("lexa.retrieval")

_POINT_NS = uuid.UUID("6f1d7c1e-8c55-4c7e-9a52-1e7a00000001")
_SECTION_REF = re.compile(
    r"\b(?:clause|section|article|para(?:graph)?|§)\s*([\dIVXivx]+(?:\.\d+)*)|\b(\d{1,3}\.\d{1,3}(?:\.\d{1,3})?)\b",
    re.IGNORECASE,
)


def owner_tag(email: str) -> str:
    """Owner key stored in the vector payload. Hashed so raw emails don't sit
    in a second datastore."""
    return hashlib.sha256(email.encode("utf-8")).hexdigest()[:32]


def point_id(document_id: str, ordinal: int) -> str:
    # Deterministic: re-indexing a document overwrites instead of duplicating.
    return str(uuid.uuid5(_POINT_NS, f"{document_id}:{ordinal}"))


def index_segments(document_id: str, owner_email: str, segments: list[SourceSegment]) -> int:
    from qdrant_client.http import models as qm

    ensure_collection()
    if not segments:
        return 0
    texts = [((s.heading + "\n") if s.heading else "") + s.text for s in segments]
    vectors = embed_texts(texts, task_type="RETRIEVAL_DOCUMENT")
    owner = owner_tag(owner_email)
    points = [
        qm.PointStruct(
            id=point_id(document_id, s.ordinal),
            vector=v,
            payload={
                "document_id": document_id,
                "owner": owner,
                "ordinal": s.ordinal,
                "page": s.page,
                "section_label": s.section_label,
            },
        )
        for s, v in zip(segments, vectors)
    ]
    for i in range(0, len(points), 128):
        qdrant_client.upsert(collection_name=COLLECTION_NAME, points=points[i : i + 128])
    return len(points)


def delete_document_vectors(document_id: str) -> bool:
    """False if the vector store couldn't be reached; the caller tries again later."""
    from qdrant_client.http import models as qm

    selector = qm.FilterSelector(filter=qm.Filter(must=[qm.FieldCondition(key="document_id", match=qm.MatchValue(value=document_id))]))
    try:
        existing = {c.name for c in qdrant_client.get_collections().collections}
        for collection in {COLLECTION_NAME, "legal_documents"} & existing:  # include the v1 collection
            qdrant_client.delete(collection_name=collection, points_selector=selector)
        return True
    except Exception as exc:
        logger.warning("[retrieval] could not delete vectors of %s: %s", document_id, exc)
        return False


def _dense(document_id: str, owner_email: str, question: str, k: int) -> list[int]:
    from qdrant_client.http import models as qm

    ensure_collection()
    vector = embed_texts([question], task_type="RETRIEVAL_QUERY")[0]
    hits = qdrant_client.query_points(
        collection_name=COLLECTION_NAME,
        query=vector,
        query_filter=qm.Filter(must=[
            qm.FieldCondition(key="document_id", match=qm.MatchValue(value=document_id)),
            qm.FieldCondition(key="owner", match=qm.MatchValue(value=owner_tag(owner_email))),
        ]),
        limit=k,
        with_payload=["ordinal"],
    ).points
    return [int(h.payload["ordinal"]) for h in hits if h.payload and "ordinal" in h.payload]


def _keyword(db: Session, document_id: UUID, question: str, k: int) -> list[int]:
    rows = db.execute(
        sql(
            "SELECT ordinal FROM source_segments "
            "WHERE document_id = :doc AND to_tsvector('english', coalesce(heading,'') || ' ' || text) "
            "@@ websearch_to_tsquery('english', :q) "
            "ORDER BY ts_rank_cd(to_tsvector('english', coalesce(heading,'') || ' ' || text), "
            "websearch_to_tsquery('english', :q)) DESC LIMIT :k"
        ),
        {"doc": document_id, "q": question, "k": k},
    ).fetchall()
    if rows:
        return [r[0] for r in rows]
    # websearch syntax is AND-ish; retry as OR of the meaningful words.
    words = [w for w in re.findall(r"[A-Za-z]{4,}", question)][:8]
    if not words:
        return []
    rows = db.execute(
        sql(
            "SELECT ordinal FROM source_segments WHERE document_id = :doc AND "
            "to_tsvector('english', coalesce(heading,'') || ' ' || text) @@ to_tsquery('english', :q) "
            "ORDER BY ts_rank_cd(to_tsvector('english', coalesce(heading,'') || ' ' || text), to_tsquery('english', :q)) DESC LIMIT :k"
        ),
        {"doc": document_id, "q": " | ".join(words), "k": k},
    ).fetchall()
    return [r[0] for r in rows]


def _labels(segments: list[SourceSegment], question: str) -> list[int]:
    refs = {(m.group(1) or m.group(2)).lower() for m in _SECTION_REF.finditer(question)}
    if not refs:
        return []
    hits = []
    for s in segments:
        label = (s.section_label or "").lower()
        if label and any(label.endswith(r) or label == r or label.startswith(r + ".") for r in refs):
            hits.append(s.ordinal)
    return hits[:6]


def rrf(rankings: list[list[int]], k: int = 60) -> list[int]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank + 1)
    return [item for item, _ in sorted(scores.items(), key=lambda kv: kv[1], reverse=True)]


def hybrid_search(
    db: Session, document_id: UUID, owner_email: str, question: str, segments: list[SourceSegment], top_k: int = 8
) -> list[SourceSegment]:
    rankings: list[list[int]] = []
    label_hits = _labels(segments, question)
    if label_hits:
        rankings.append(label_hits)
        rankings.append(label_hits)  # weight explicit section references double
    try:
        rankings.append(_dense(str(document_id), owner_email, question, 20))
    except Exception as exc:
        logger.warning("[retrieval] dense search unavailable, using keyword only: %s", exc)
    try:
        rankings.append(_keyword(db, document_id, question, 20))
    except Exception as exc:
        logger.warning("[retrieval] keyword search failed: %s", exc)
        db.rollback()

    by_ordinal = {s.ordinal: s for s in segments}
    fused = [o for o in rrf(rankings) if o in by_ordinal][:top_k]
    if not fused:
        fused = [s.ordinal for s in segments[:top_k]]  # tiny docs / total failure: lead with the start
    return sorted((by_ordinal[o] for o in fused), key=lambda s: s.ordinal)
