"""What only a real Postgres can show: migrations, keyword search, and requests racing each other.

Set TEST_DATABASE_URL to an empty, throwaway database server. Each run creates its own
database there and drops it again. CI always sets it.
"""
import os
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core import limits
from app.core.config import settings
from app.core.db import Base
from app.models.analysis import AnalysisRun, Evidence, Finding, SourceSegment
from app.models.chat import ChatMessage
from app.models.document import DocStatus, Document
from app.models.feedback import FindingFeedback
from app.services import retrieval
from app.workers import jobs

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture(scope="module")
def Session():
    name = f"lexa_test_{uuid.uuid4().hex[:8]}"
    server = create_engine(URL, isolation_level="AUTOCOMMIT")
    with server.connect() as c:
        c.execute(text(f"CREATE DATABASE {name}"))
    url = make_url(URL).set(database=name)
    env = os.environ | {
        "POSTGRES_HOST": url.host, "POSTGRES_PORT": str(url.port), "POSTGRES_USER": url.username,
        "POSTGRES_PASSWORD": url.password, "POSTGRES_DB": name, "REDIS_PASSWORD": "x", "GEMINI_API_KEY": "x",
    }
    for step in (["upgrade", "head"], ["downgrade", "0002_evidence_model"], ["upgrade", "head"]):
        subprocess.run([sys.executable, "-m", "alembic", *step], cwd=Path(__file__).parents[1], env=env, check=True, capture_output=True)
    engine = create_engine(url)
    yield sessionmaker(bind=engine)
    engine.dispose()
    with server.connect() as c:
        c.execute(text(f"DROP DATABASE {name}"))


CLAUSES = [
    ("1", "Rent", "The monthly rent is ₹25,000, payable on the first day of each month."),
    ("2", "Deposit", "The tenant pays a refundable security deposit of ₹75,000."),
    ("3", "Notice", "Either party may terminate this agreement with sixty days of written notice."),
    ("8.2", "Repairs", "The landlord is responsible for structural repairs."),
]


def _document(db, clauses=CLAUSES, **fields):
    doc = Document(filename="lease", user_email="alice@example.com", **({"status": DocStatus.COMPLETED} | fields))
    db.add(doc)
    db.flush()
    db.add_all(SourceSegment(document_id=doc.id, ordinal=i, section_label=n, heading=h, text=t, char_start=0, char_end=len(t))
               for i, (n, h, t) in enumerate(clauses))
    db.commit()
    return doc


def test_the_migrations_create_what_the_models_describe(Session):
    with Session() as db:
        found = inspect(db.get_bind())
        for table in Base.metadata.sorted_tables:
            assert {c["name"] for c in found.get_columns(table.name)} >= set(table.columns.keys()), table.name


@pytest.mark.parametrize("question, clause", [
    ("How much is the security deposit?", "2"),       # every word matches
    ("Can I get my deposits refunded early?", "2"),   # different word forms, and words that aren't there
    ("How can either of us terminate?", "3"),
])
def test_keyword_search_finds_the_clause(Session, question, clause):
    with Session() as db:
        doc = _document(db)
        best = retrieval._keyword(db, doc.id, question, 5)[0]
        assert CLAUSES[best][0] == clause


def test_keyword_search_stays_inside_the_document(Session):
    with Session() as db:
        mine, other = _document(db, CLAUSES[:1]), _document(db)
        assert retrieval._keyword(db, mine.id, "security deposit", 5) == []
        assert retrieval._keyword(db, other.id, "security deposit", 5) == [1]


@pytest.mark.parametrize("question", ["'; drop table documents; --", "a & | ! ( <->", '"unclosed', "₹₹₹", "clause 8.2 & deposit:*"])
def test_odd_questions_do_not_break_the_search(Session, question):
    with Session() as db:
        doc = _document(db)
        retrieval._keyword(db, doc.id, question, 5)
        assert db.query(Document).filter(Document.id == doc.id).count() == 1


def test_a_question_is_answered_from_keywords_when_the_vector_store_is_down(Session, monkeypatch):
    def down(*_a):
        raise ConnectionError("vector store is down")

    monkeypatch.setattr(retrieval, "_dense", down)
    with Session() as db:
        doc = _document(db)
        segments = db.query(SourceSegment).filter(SourceSegment.document_id == doc.id).order_by(SourceSegment.ordinal).all()
        hits = retrieval.hybrid_search(db, doc.id, "alice@example.com", "What does clause 8.2 say about the deposit?", segments, top_k=2)
        assert {s.section_label for s in hits} == {"8.2", "2"}


def test_only_one_of_many_workers_gets_a_document(Session, monkeypatch):
    monkeypatch.setattr(jobs, "SessionLocal", Session)
    with Session() as db:
        doc_id = str(_document(db, status=DocStatus.PENDING).id)

    def claim(_n):
        with Session() as db:
            lease = jobs.claim(db, doc_id)
            return lease is not None

    with ThreadPoolExecutor(12) as pool:
        assert sum(pool.map(claim, range(24))) == 1


def test_simultaneous_requests_cannot_share_the_last_use(Session, monkeypatch):
    monkeypatch.setattr(settings, "DAILY_DOCUMENTS_PER_USER", 10)

    def charge(_n):
        with Session() as db:
            try:
                limits.charge(db, "race@example.com", "documents")
                return True
            except HTTPException:
                return False

    with ThreadPoolExecutor(12) as pool:
        assert sum(pool.map(charge, range(40))) == 10


def test_deleting_a_document_removes_every_row_about_it(Session):
    with Session() as db:
        doc = _document(db)
        run = AnalysisRun(document_id=doc.id, status="COMPLETED", pipeline_version="1", prompt_version="1")
        db.add(run)
        db.flush()
        finding = Finding(run_id=run.id, document_id=doc.id, ordinal=0, category="financial", explicitness="stated",
                          title="t", attention="info", confidence="high")
        db.add(finding)
        db.flush()
        db.add_all([Evidence(finding_id=finding.id, quote="q", verified=True), FindingFeedback(finding_id=finding.id, reason="misread"),
                    ChatMessage(document_id=doc.id, role="user", content="secret")])
        db.commit()
        doc_id, finding_id, run_id = doc.id, finding.id, run.id
        db.execute(text("DELETE FROM documents WHERE id = :id"), {"id": doc_id})  # the database's own rules, not the ORM's
        db.commit()
        for model, column, value in (
            (SourceSegment, SourceSegment.document_id, doc_id), (AnalysisRun, AnalysisRun.id, run_id), (Finding, Finding.id, finding_id),
            (Evidence, Evidence.finding_id, finding_id), (FindingFeedback, FindingFeedback.finding_id, finding_id),
            (ChatMessage, ChatMessage.document_id, doc_id),
        ):
            assert db.query(model).filter(column == value).count() == 0, model.__name__
