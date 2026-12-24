"""Runs next to the API, in its container. Prints the health check times as JSON."""
import json
import sys
import threading
import time

import httpx

from app.core.config import settings
from app.core.db import SessionLocal
from app.models.analysis import SourceSegment
from app.models.document import DocStatus, Document

RUNS = int(sys.argv[1])
with SessionLocal() as db:
    doc = Document(filename="lease", user_email="freeze@lexa.invalid", status=DocStatus.COMPLETED, stage="COMPLETED")
    db.add(doc)
    db.flush()
    db.add(SourceSegment(document_id=doc.id, ordinal=0, text="Rent is due on the first.", char_start=0, char_end=25))
    db.commit()
    question = {"document_id": str(doc.id), "question": "When is rent due?"}

headers = {"x-api-key": settings.LEXA_SECRET_API_KEY, "x-user-email": "freeze@lexa.invalid"}
health = httpx.Client(base_url="http://127.0.0.1:8000", timeout=60)
asking = httpx.Client(base_url="http://127.0.0.1:8000", timeout=60)


def check() -> float:
    started = time.perf_counter()
    health.get("/healthz").raise_for_status()
    return round(time.perf_counter() - started, 4)


check()
idle, busy = [], []
for _ in range(RUNS):
    idle.append(check())
    answer: list[int] = []
    thread = threading.Thread(target=lambda: answer.append(asking.post("/api/v1/chat", headers=headers, json=question).status_code))
    thread.start()
    time.sleep(0.5)  # the answer is now being waited for
    busy.append(check())
    thread.join()
    assert answer == [200], answer
print(json.dumps({"idle": idle, "during_an_answer": busy}))
