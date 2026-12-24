"""The API stays responsive during slow model calls, and delete means delete."""
import inspect
import threading
import time
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.agents.schemas import ChatOut
from app.api import chat
from app.core.db import Base, get_db
from app.main import app
from app.models.analysis import CrossAnalysis, SourceSegment
from app.models.chat import ChatMessage
from app.models.document import DocStatus, Document

ALICE = {"x-api-key": "test-secret", "x-user-email": "alice@example.com"}


@pytest.fixture()
def api(tmp_path, monkeypatch):
    # A file, not :memory:, so each thread gets a real connection of its own.
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    def _db():
        with Session() as db:
            yield db

    from app.core.limiter import limiter

    limiter.enabled = False
    app.dependency_overrides[get_db] = _db
    purged = []
    monkeypatch.setattr("app.services.retrieval.delete_document_vectors", lambda doc_id: purged.append(doc_id) or True)
    monkeypatch.setattr(chat, "hybrid_search", lambda db, d, u, q, segs, top_k=8: segs[:top_k])
    with TestClient(app) as client:
        client.Session, client.engine, client.purged = Session, engine, purged
        yield client
    app.dependency_overrides.clear()


def _document(api, name="d"):
    with api.Session() as db:
        doc = Document(filename=name, user_email="alice@example.com", status=DocStatus.COMPLETED)
        db.add(doc)
        db.flush()
        db.add(SourceSegment(document_id=doc.id, ordinal=0, text="Rent is due on the first.", char_start=0, char_end=25))
        db.commit()
        return str(doc.id)


def test_no_route_does_blocking_work_on_the_event_loop():
    """Every route uses the synchronous database session, so none may be `async def`."""
    from app.api import chat, compare, documents

    routers = (chat.router, compare.router, documents.router, documents.insights)
    offenders = [r.path for router in routers for r in router.routes if inspect.iscoroutinefunction(inspect.unwrap(r.endpoint))]
    assert offenders == []


def test_other_requests_are_served_during_a_slow_answer(api, monkeypatch):
    answering, finish = threading.Event(), threading.Event()

    def slow(*_a, **_k):
        answering.set()
        finish.wait(10)
        return ChatOut(answer="On the first.", citations=[], found_in_document=True), "m"

    monkeypatch.setattr(chat, "generate_structured", slow)
    doc_id, result = _document(api), {}
    ask = threading.Thread(target=lambda: result.update(
        r=api.post("/api/v1/chat", headers=ALICE, json={"document_id": doc_id, "question": "When is rent due?"})))
    ask.start()
    assert answering.wait(5)
    started = time.perf_counter()
    assert api.get("/healthz").status_code == 200
    assert api.get("/api/v1/documents", headers=ALICE).status_code == 200
    elapsed = time.perf_counter() - started
    finish.set()
    ask.join()
    assert elapsed < 2 and result["r"].status_code == 200


def test_no_database_connection_is_held_while_the_model_answers(api, monkeypatch):
    in_use = {"now": 0}
    event.listen(api.engine, "checkout", lambda *_a: in_use.update(now=in_use["now"] + 1))
    event.listen(api.engine, "checkin", lambda *_a: in_use.update(now=in_use["now"] - 1))
    seen = []

    def model(*_a, **_k):
        seen.append(in_use["now"])
        return ChatOut(answer="ok", citations=[], found_in_document=True), "m"

    monkeypatch.setattr(chat, "generate_structured", model)
    body = {"document_id": _document(api), "question": "When is rent due?"}
    assert api.post("/api/v1/chat", headers=ALICE, json=body).status_code == 200
    assert seen == [0]


def test_an_answer_for_a_document_deleted_meanwhile_is_not_saved(api, monkeypatch):
    doc_id = _document(api)

    def model(*_a, **_k):
        api.delete(f"/api/v1/documents/{doc_id}", headers=ALICE)
        return ChatOut(answer="ok", citations=[], found_in_document=True), "m"

    monkeypatch.setattr(chat, "generate_structured", model)
    r = api.post("/api/v1/chat", headers=ALICE, json={"document_id": doc_id, "question": "When is rent due?"})
    assert r.status_code == 404
    with api.Session() as db:
        assert db.query(ChatMessage).count() == 0


def test_too_many_questions_at_once_get_a_clear_answer(api, monkeypatch):
    monkeypatch.setattr(chat, "_answering", threading.BoundedSemaphore(1))
    chat._answering.acquire()
    r = api.post("/api/v1/chat", headers=ALICE, json={"document_id": _document(api), "question": "When is rent due?"})
    assert r.status_code == 503 and "busy" in r.json()["detail"]


def test_deleting_a_document_removes_comparisons_that_quote_it(api):
    a, b, c = _document(api), _document(api), _document(api)
    with api.Session() as db:
        for ids in ([a, b], [b, c]):
            db.add(CrossAnalysis(user_email="alice@example.com", document_ids=ids, status="COMPLETED", result={"quote": "secret"}))
        db.commit()
    assert api.delete(f"/api/v1/documents/{a}", headers=ALICE).status_code == 200
    left = api.get("/api/v1/compare", headers=ALICE).json()
    assert [x["document_ids"] for x in left] == [[b, c]]


def test_vectors_are_purged_later_if_the_vector_store_is_down(api, monkeypatch):
    from app.workers import tasks

    queued = []
    monkeypatch.setattr("app.services.retrieval.delete_document_vectors", lambda _id: False)
    monkeypatch.setattr(tasks, "purge_vectors", SimpleNamespace(delay=queued.append))
    doc_id = _document(api)
    assert api.delete(f"/api/v1/documents/{doc_id}", headers=ALICE).status_code == 200
    assert queued == [doc_id]
    with api.Session() as db:
        assert db.get(Document, UUID(doc_id)) is None
