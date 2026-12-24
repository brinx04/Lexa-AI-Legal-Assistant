"""
Build the finished readings shown on the public sample pages.

    python scripts/build_samples.py            # all samples (about 20 model calls)
    python scripts/build_samples.py checkout   # one of them
    python scripts/build_samples.py --requote  # no model calls: only check the saved quotes again, after a change in evidence.py

Runs the real pipeline and saves exactly what the API would return. Nothing is
edited by hand: if a reading is wrong, fix the pipeline and run this again.
Uses an in-memory database, and no Redis, Kafka or Qdrant.
"""
import inspect
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.update(KAFKA_ENABLED="false", OTEL_ENABLED="false", KANOON_API_TOKEN="", REDIS_PORT="1")

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

import app.models  # noqa: E402, F401
from app.api import chat, documents  # noqa: E402
from app.api.serializers import coverage  # noqa: E402
from app.core.db import Base  # noqa: E402
from app.models.analysis import SourceSegment  # noqa: E402
from app.models.document import DocStatus, Document, Stage  # noqa: E402
from app.services.ingestion.segmenter import segment  # noqa: E402
from app.workers import tasks  # noqa: E402

SOURCES = ROOT / "frontend/src/data/sample-sources.json"
OUT = ROOT / "frontend/src/data/samples"
USER = "samples@lexa.invalid"


def patiently(fn, tries: int = 6):
    """A free key allows five calls a minute."""
    for n in range(1, tries + 1):
        try:
            return fn()
        except Exception as exc:
            if n == tries:
                raise
            print(f"  waiting 60 s: {str(exc)[:120]}", flush=True)
            time.sleep(60)


def build(source: dict) -> dict:
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    doc = Document(
        user_email=USER, filename=source["title"], source_kind="text", status=DocStatus.PROCESSING,
        char_count=len(source["text"]), source_meta={"reader": source["reader"]},
    )
    db.add(doc)
    db.flush()
    db.add_all(SourceSegment(
        document_id=doc.id, ordinal=s.ordinal, page=s.page, section_label=s.section_label, heading=s.heading,
        text=s.text, char_start=s.char_start, char_end=s.char_end,
    ) for s in segment(source["text"]))
    db.commit()
    doc_id = doc.id
    segments = db.query(SourceSegment).filter(SourceSegment.document_id == doc_id).order_by(SourceSegment.ordinal).all()

    def read():
        run = tasks.analyse(db, doc, segments, SimpleNamespace(check=lambda _db: None))
        if not coverage(run.metrics)["complete"]:
            raise RuntimeError("the reading is incomplete")
        return run

    run = patiently(read)
    print(f"  {run.model}: {run.metrics['calls']} calls, {run.metrics['input_tokens']} in, {run.metrics['output_tokens']} out")
    doc.status, doc.stage = DocStatus.COMPLETED, Stage.COMPLETED.value
    db.commit()

    # These texts are short enough to give the model all of it, so no vector search is needed.
    chat.hybrid_search = lambda _db, _d, _u, _q, segs, top_k=8: segs
    turns = []
    for question in source["questions"]:
        answer = patiently(lambda: chat._answer(chat.ChatRequest(document_id=doc_id, question=question), USER, db))
        turns += [{"role": "user", "text": question},
                  {"role": "ai", "text": answer["answer"], "citations": answer["citations"],
                   "found_in_document": answer["found_in_document"]}]

    # Past the rate limiter, which needs a real request.
    body = inspect.unwrap(documents.get_document)(None, doc_id, USER, db)
    body["runs"] = body["runs"][:1]
    return {"document": body, "segments": inspect.unwrap(documents.get_source)(None, doc_id, USER, db)["segments"], "chat": turns}


def requote() -> None:
    """The model's answers stay as they are; which words are shown around each quote is decided by evidence.py."""
    from app.services.evidence import locate

    for path in sorted(OUT.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        texts = [s["text"] for s in data["segments"]]
        quotes = [e for f in data["document"]["findings"] for e in f["evidence"]] + [c for turn in data["chat"] for c in turn.get("citations", [])]
        changed = 0
        for q in quotes:
            loc = locate(q["quote"], texts, hint_index=q["segment"])
            if not loc.verified:
                sys.exit(f"{path.stem}: a saved quote is no longer accepted, so build this sample again: {q['quote'][:80]}")
            changed += loc.text != q["quote"]
            q.update(quote=loc.text, segment=loc.segment_index, char_start=loc.char_start, char_end=loc.char_end)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{path.stem}: {changed} of {len(quotes)} quotes changed")


if __name__ == "__main__":
    if sys.argv[1:] == ["--requote"]:
        requote()
        sys.exit()
    wanted = set(sys.argv[1:])
    OUT.mkdir(parents=True, exist_ok=True)
    for source in json.loads(SOURCES.read_text(encoding="utf-8")):
        if wanted and source["id"] not in wanted:
            continue
        print(source["id"], flush=True)
        data = build(source)
        (OUT / f"{source['id']}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
