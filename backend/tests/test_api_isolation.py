"""
Tenant isolation through the real FastAPI routes (SQLite stands in for
Postgres; the queue is stubbed). These are regression tests for the v1 bugs:

  * GET/DELETE /documents/{id} ignored the owner (IDOR);
  * a request with no identity listed every user's documents;
  * chat answered about any document ID.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import Base, get_db
import app.models  # noqa: F401
from app.models.document import DocStatus, Document

KEY = {"x-api-key": "test-secret"}
ALICE = {**KEY, "x-user-email": "alice@example.com"}
BOB = {**KEY, "x-user-email": "bob@example.com"}


@pytest.fixture()
def client(monkeypatch, tmp_path):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    from app.main import app
    from app.api import documents as documents_api
    from app.core.limiter import limiter

    def _db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    limiter.enabled = False
    app.dependency_overrides[get_db] = _db
    monkeypatch.setattr(documents_api, "_enqueue", lambda db, doc: True)
    monkeypatch.setattr(documents_api, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr("app.services.retrieval.delete_document_vectors", lambda _id: True)

    with Session() as db:
        doc = Document(filename="alice-offer.pdf", user_email="alice@example.com", status=DocStatus.COMPLETED)
        db.add(doc)
        db.commit()
        alice_doc = str(doc.id)

    c = TestClient(app)
    c.alice_doc, c.Session = alice_doc, Session
    yield c
    app.dependency_overrides.clear()


def test_requests_without_api_key_are_rejected(client):
    assert client.get("/api/v1/documents", headers={"x-user-email": "alice@example.com"}).status_code == 401
    assert client.get("/api/v1/documents", headers={"x-api-key": "wrong", "x-user-email": "a@b.c"}).status_code == 401


def test_missing_identity_does_not_list_everything(client):
    r = client.get("/api/v1/documents", headers=KEY)
    assert r.status_code == 401


def test_list_is_scoped_to_owner(client):
    assert [d["filename"] for d in client.get("/api/v1/documents", headers=ALICE).json()] == ["alice-offer.pdf"]
    assert client.get("/api/v1/documents", headers=BOB).json() == []


def test_other_users_cannot_read_or_delete(client):
    doc = client.alice_doc
    assert client.get(f"/api/v1/documents/{doc}", headers=BOB).status_code == 404
    assert client.get(f"/api/v1/documents/{doc}/source", headers=BOB).status_code == 404
    assert client.post(f"/api/v1/documents/{doc}/analyze", headers=BOB).status_code == 404
    assert client.delete(f"/api/v1/documents/{doc}", headers=BOB).status_code == 404
    assert client.get(f"/api/v1/chat/{doc}", headers=BOB).status_code == 404
    assert client.post("/api/v1/chat", headers=BOB, json={"document_id": doc, "question": "what is the salary?"}).status_code == 404
    # …and the owner still can.
    assert client.get(f"/api/v1/documents/{doc}", headers=ALICE).status_code == 200
    assert client.delete(f"/api/v1/documents/{doc}", headers=ALICE).status_code == 200


def test_comparisons_and_obligations_stay_with_their_owner(client):
    from app.models.analysis import AnalysisRun, CrossAnalysis, Finding

    with client.Session() as db:
        doc_id = db.query(Document.id).scalar()
        run = AnalysisRun(document_id=doc_id, status="COMPLETED", pipeline_version="1", prompt_version="1")
        bobs = Document(filename="bob.pdf", user_email="bob@example.com", status=DocStatus.COMPLETED)
        cross = CrossAnalysis(user_email="alice@example.com", document_ids=[str(doc_id)], status="COMPLETED", result={"summary": "secret"})
        db.add_all([run, bobs, cross])
        db.flush()
        db.add(Finding(run_id=run.id, document_id=doc_id, ordinal=0, category="deadline", explicitness="stated", title="Reply by Friday",
                       attention="info", confidence="high"))
        db.commit()
        bob_doc, cross_id = str(bobs.id), str(cross.id)

    assert client.get(f"/api/v1/compare/{cross_id}", headers=ALICE).json()["result"] == {"summary": "secret"}
    assert client.get(f"/api/v1/compare/{cross_id}", headers=BOB).status_code == 404
    assert client.get("/api/v1/compare", headers=BOB).json() == []
    assert client.post("/api/v1/compare", headers=BOB, json={"document_ids": [bob_doc, client.alice_doc]}).status_code == 422
    assert [o["title"] for o in client.get("/api/v1/obligations", headers=ALICE).json()] == ["Reply by Friday"]
    assert client.get("/api/v1/obligations", headers=BOB).json() == []


def test_email_header_is_case_insensitive_for_ownership(client):
    headers = {**KEY, "x-user-email": "  Alice@Example.COM "}
    assert len(client.get("/api/v1/documents", headers=headers).json()) == 1


def test_upload_rejects_spoofed_extension(client):
    r = client.post("/api/v1/documents/upload", headers=ALICE, files={"file": ("terms.pdf", b"MZ\x90 not a pdf", "application/pdf")})
    assert r.status_code == 415


def test_upload_stores_under_generated_name(client, tmp_path):
    r = client.post(
        "/api/v1/documents/upload", headers=ALICE,
        files={"file": ("../../evil name.txt", b"The tenant shall pay rent of Rs 20,000 monthly.", "text/plain")},
    )
    assert r.status_code == 200, r.text
    stored = list(tmp_path.iterdir())
    assert len(stored) == 1 and "evil" not in stored[0].name and stored[0].suffix == ".txt"
    doc = client.get(f"/api/v1/documents/{r.json()['document_id']}", headers=ALICE).json()
    assert doc["filename"] == "evil name.txt"


def test_url_submission_blocks_internal_targets(client):
    r = client.post("/api/v1/documents/url", headers=ALICE, json={"url": "http://localhost:6333/collections"})
    assert r.status_code == 422


def test_paste_text(client):
    r = client.post("/api/v1/documents/text", headers=ALICE, json={"text": "By continuing you agree to share your contacts with partners.", "reader": "I'm the app user"})
    assert r.status_code == 200
