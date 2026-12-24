"""Runs inside the backend image: add one document, queue it like the API does, print its id."""
from app.core.db import SessionLocal
from app.models.analysis import SourceSegment
from app.models.document import DocStatus, Document
from app.workers import jobs

with SessionLocal() as db:
    doc = Document(filename="measure", user_email="measure@lexa.invalid", status=DocStatus.PENDING, stage="UPLOADED")
    db.add(doc)
    db.flush()
    db.add(SourceSegment(document_id=doc.id, ordinal=0, text="Rent is due.", char_start=0, char_end=12))
    db.commit()
    jobs.enqueue(db, doc)
    print(doc.id)
