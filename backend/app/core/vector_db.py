# backend/app/core/vector_db.py
import logging
import threading

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from app.core.config import settings

logger = logging.getLogger("lexa.vector_db")

qdrant_client = QdrantClient(url=settings.QDRANT_URL, check_compatibility=False)
COLLECTION_NAME = settings.QDRANT_COLLECTION

_ready = False
_lock = threading.Lock()


def ensure_collection() -> None:
    """Create the collection and payload indexes once (lazily — importing this
    module must not require Qdrant to be up)."""
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        existing = {c.name for c in qdrant_client.get_collections().collections}
        if COLLECTION_NAME not in existing:
            logger.info("[Vector DB] creating collection %s", COLLECTION_NAME)
            qdrant_client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=qm.VectorParams(size=settings.EMBEDDING_DIM, distance=qm.Distance.COSINE),
            )
        # Every search filters by document AND owner. Indexed payload keys keep
        # that filter fast and make tenant isolation a property of the query.
        for key in ("document_id", "owner"):
            try:
                qdrant_client.create_payload_index(COLLECTION_NAME, field_name=key, field_schema=qm.PayloadSchemaType.KEYWORD)
            except Exception:  # already exists
                pass
        _ready = True
