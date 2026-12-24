"""A document must never be lost or stuck, whatever happens to the worker."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.db import Base
from app.models.analysis import AnalysisRun, CrossAnalysis, SourceSegment
from app.models.document import DocStatus, Document
from app.services.llm import LLMError
from app.workers import jobs, tasks

NOW = datetime.now(timezone.utc)
PAST, FUTURE = NOW - timedelta(minutes=5), NOW + timedelta(minutes=5)


@pytest.fixture()
def session(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(tasks, "SessionLocal", Session)
    monkeypatch.setattr(jobs, "SessionLocal", Session)
    monkeypatch.setattr(tasks, "_index", lambda *a: None)
    with Session() as db:
        yield db


@pytest.fixture()
def sent(monkeypatch):
    ids = []
    monkeypatch.setattr(jobs, "send", lambda doc_id: ids.append(str(doc_id)))
    return ids


def _doc(db, **fields):
    doc = Document(**{"filename": "d", "user_email": "a@example.com", "status": DocStatus.PENDING, "attempts": 0} | fields)
    db.add(doc)
    db.flush()
    db.add(SourceSegment(document_id=doc.id, ordinal=0, text="Rent is due monthly.", char_start=0, char_end=20))
    db.commit()
    return doc


def _reload(db, doc):
    db.expire_all()
    return db.get(Document, doc.id)


def _finishes(db, doc, segments, lease):
    run = AnalysisRun(document_id=doc.id, status="COMPLETED", pipeline_version="t", prompt_version="t", metrics={})
    db.add(run)
    db.commit()
    return run


# ── recovery ─────────────────────────────────────────────────────────────────
def test_a_document_whose_worker_died_is_queued_again(session, sent):
    doc = _doc(session, status=DocStatus.PROCESSING, attempts=1, lease_token="dead", lease_expires_at=PAST)
    jobs.recover(session)
    assert sent == [str(doc.id)]
    assert _reload(session, doc).status == DocStatus.PENDING


def test_a_document_still_being_worked_on_is_left_alone(session, sent):
    _doc(session, status=DocStatus.PROCESSING, attempts=1, lease_token="alive", lease_expires_at=FUTURE)
    jobs.recover(session)
    assert sent == []


def test_a_file_that_keeps_killing_workers_is_given_up_on(session, sent):
    doc = _doc(session, status=DocStatus.PROCESSING, attempts=jobs.MAX_ATTEMPTS, lease_token="dead", lease_expires_at=PAST)
    jobs.recover(session)
    doc = _reload(session, doc)
    assert sent == [] and doc.status == DocStatus.FAILED and "Read again" in doc.error_message


def test_a_document_stuck_before_this_fix_is_recovered(session, sent):
    doc = _doc(session, status=DocStatus.PROCESSING, lease_token=None, lease_expires_at=None)
    jobs.recover(session)
    assert sent == [str(doc.id)]


def test_a_message_the_queue_lost_is_sent_again_but_only_once_per_sweep(session, sent):
    doc = _doc(session, next_attempt_at=PAST)
    jobs.recover(session)
    jobs.recover(session)
    assert sent == [str(doc.id)]


def test_a_queue_outage_during_upload_only_delays_the_document(session, monkeypatch, sent):
    doc = _doc(session)
    monkeypatch.setattr(jobs, "send", lambda _id: (_ for _ in ()).throw(ConnectionError("redis down")))
    assert jobs.enqueue(session, doc) is False
    monkeypatch.setattr(jobs, "send", lambda doc_id: sent.append(str(doc_id)))
    jobs.recover(session)
    assert sent == [str(doc.id)]


def test_an_abandoned_comparison_is_closed(session, sent):
    cross = CrossAnalysis(user_email="a@example.com", document_ids=[], status="RUNNING", created_at=NOW - timedelta(hours=1))
    session.add(cross)
    session.commit()
    jobs.recover(session)
    session.expire_all()
    assert session.get(CrossAnalysis, cross.id).status == "FAILED"


# ── claiming ─────────────────────────────────────────────────────────────────
def test_the_same_job_delivered_twice_runs_once(session):
    doc = _doc(session)
    assert jobs.claim(session, doc.id) is not None
    assert jobs.claim(session, doc.id) is None


def test_a_finished_document_is_not_analysed_again(session, monkeypatch):
    doc = _doc(session, status=DocStatus.COMPLETED)
    monkeypatch.setattr(tasks, "analyse", lambda *a: pytest.fail("must not run"))
    tasks.process_document_pipeline.apply(args=[str(doc.id)])


def test_claiming_closes_the_run_the_dead_worker_left(session):
    doc = _doc(session)
    run = AnalysisRun(document_id=doc.id, status="RUNNING", pipeline_version="t", prompt_version="t")
    session.add(run)
    session.commit()
    jobs.claim(session, doc.id)
    session.expire_all()
    assert session.get(AnalysisRun, run.id).status == "FAILED"


# ── the task ─────────────────────────────────────────────────────────────────
def test_success_releases_the_lease(session, monkeypatch):
    doc = _doc(session)
    monkeypatch.setattr(tasks, "analyse", _finishes)
    tasks.process_document_pipeline.apply(args=[str(doc.id)])
    doc = _reload(session, doc)
    assert doc.status == DocStatus.COMPLETED and doc.lease_token is None


def test_a_busy_model_is_retried_later_then_reported(session, monkeypatch, sent):
    doc = _doc(session)

    def busy(*_a):
        raise LLMError("503")

    monkeypatch.setattr(tasks, "analyse", busy)
    for attempt in range(1, jobs.MAX_ATTEMPTS):
        tasks.process_document_pipeline.apply(args=[str(doc.id)])
        waiting = _reload(session, doc)
        assert waiting.status == DocStatus.PENDING and waiting.attempts == attempt
        assert waiting.next_attempt_at.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc)
    tasks.process_document_pipeline.apply(args=[str(doc.id)])
    assert _reload(session, doc).status == DocStatus.FAILED


def test_a_worker_that_lost_its_lease_saves_nothing(session, monkeypatch):
    """It froze, another worker took over, then it woke up."""
    doc = _doc(session)

    def slow(db, document, segments, lease):
        db.query(Document).filter(Document.id == document.id).update({"lease_token": "another-worker"})
        db.commit()
        lease.check(db)
        pytest.fail("must stop at the check")

    monkeypatch.setattr(tasks, "analyse", slow)
    tasks.process_document_pipeline.apply(args=[str(doc.id)])
    doc = _reload(session, doc)
    assert doc.status == DocStatus.PROCESSING and doc.lease_token == "another-worker"


def test_deleting_a_document_mid_analysis_stops_quietly(session, monkeypatch, caplog):
    monkeypatch.setattr("app.services.retrieval.delete_document_vectors", lambda _id: True)
    doc = _doc(session)

    def deleted_meanwhile(db, document, segments, lease):
        db.query(SourceSegment).delete()
        db.query(Document).delete()
        db.commit()
        lease.check(db)

    monkeypatch.setattr(tasks, "analyse", deleted_meanwhile)
    result = tasks.process_document_pipeline.apply(args=[str(doc.id)])
    assert "stopped" in result.result
    assert not [r for r in caplog.records if r.levelname == "ERROR"]


def test_a_deletion_survives_the_vector_store_and_the_queue_both_being_down(monkeypatch):
    from app.workers import tasks

    monkeypatch.setattr("app.services.retrieval.delete_document_vectors", lambda _id: False)
    tasks.delete_vectors("some-id")  # nothing listens on the test Redis either; must not raise
