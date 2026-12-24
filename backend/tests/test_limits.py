"""Cost and privacy limits. The server enforces them, whatever the page shows."""
import io
import types
import zipfile
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.agents.schemas import ChatOut
from app.api import chat
from app.core import limits
from app.core.config import Settings, settings
from app.core.db import Base, get_db
from app.main import app
from app.models.analysis import SourceSegment
from app.models.document import DocStatus, Document
from app.models.usage import DailyUsage
from app.services import llm
from app.services.ingestion import extract as extraction

TEXT = {"text": "Rent is due on the first of each month."}


def headers(name="alice"):
    return {"x-api-key": "test-secret", "x-user-email": f"{name}@example.com"}


@pytest.fixture()
def api(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)

    def _db():
        with Session() as db:
            yield db

    from app.api import documents
    from app.core.limiter import limiter

    monkeypatch.setattr(limiter, "enabled", False)
    monkeypatch.setattr(documents, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(documents, "_enqueue", lambda db, doc: True)
    app.dependency_overrides[get_db] = _db
    with TestClient(app) as client:
        client.Session = Session
        yield client
    app.dependency_overrides.clear()


def _add(api, who="alice"):
    return api.post("/api/v1/documents/text", headers=headers(who), json=TEXT)


# ── samples only ─────────────────────────────────────────────────────────────
def _settings(**kw):
    return Settings(_env_file=None, POSTGRES_PASSWORD="x", REDIS_PASSWORD="x", GEMINI_API_KEY="x", LEXA_SECRET_API_KEY="k" * 40, **kw)


@pytest.mark.parametrize("env, value, expected", [
    ("production", None, True), ("production", "", True), ("production", "false", False),
    ("development", None, False), ("development", "true", True),
])
def test_production_takes_no_documents_until_told_to(env, value, expected):
    given = {} if value is None else {"SAMPLES_ONLY": value}
    assert _settings(ENVIRONMENT=env, **given).samples_only is expected


def test_samples_only_refuses_every_request_that_would_reach_the_model(api, monkeypatch):
    monkeypatch.setattr(settings, "SAMPLES_ONLY", True)
    some_id = "00000000-0000-0000-0000-000000000000"
    bodies = {
        "/api/v1/documents/upload": {"files": {"file": ("a.txt", b"Some terms to read here.")}},
        "/api/v1/documents/text": {"json": TEXT},
        "/api/v1/documents/url": {"json": {"url": "https://example.com"}},
        "/api/v1/documents/{doc_id}/analyze": {},
        "/api/v1/chat": {"json": {"document_id": some_id, "question": "When is rent due?"}},
        "/api/v1/compare": {"json": {"document_ids": [some_id, some_id]}},
    }
    # Read from the app itself, so a new route can't be forgotten.
    posts = {path for path, ops in app.openapi()["paths"].items() if "post" in ops}
    assert posts == set(bodies)
    for path, body in bodies.items():
        r = api.post(path.replace("{doc_id}", some_id), headers=headers(), **body)
        assert r.status_code == 403 and "sample" in r.json()["detail"], path


# ── daily limits ─────────────────────────────────────────────────────────────
def test_a_user_has_a_daily_document_limit_that_does_not_affect_others(api, monkeypatch):
    monkeypatch.setattr(settings, "DAILY_DOCUMENTS_PER_USER", 2)
    assert [_add(api).status_code for _ in range(3)] == [200, 200, 429]
    assert "2" in _add(api).json()["detail"]
    assert _add(api, "bob").status_code == 200


def test_the_whole_site_has_a_daily_limit(api, monkeypatch):
    monkeypatch.setattr(settings, "DAILY_DOCUMENTS_SITE", 2)
    assert [_add(api, u).status_code for u in ("a", "b", "c")] == [200, 200, 429]
    # The refused request must not use up c's own allowance.
    used = api.get("/api/v1/limits", headers=headers("c")).json()["documents"]["used"]
    assert used == 0


def test_deleting_documents_does_not_give_the_allowance_back(api, monkeypatch):
    monkeypatch.setattr(settings, "DAILY_DOCUMENTS_PER_USER", 1)
    monkeypatch.setattr("app.services.retrieval.delete_document_vectors", lambda _id: True)
    doc_id = _add(api).json()["document_id"]
    api.delete(f"/api/v1/documents/{doc_id}", headers=headers())
    assert _add(api).status_code == 429


def test_the_limit_starts_again_the_next_day(api, monkeypatch):
    monkeypatch.setattr(settings, "DAILY_DOCUMENTS_PER_USER", 1)
    assert [_add(api).status_code for _ in range(2)] == [200, 429]
    monkeypatch.setattr(limits, "today", lambda: date.today() + timedelta(days=40))
    assert _add(api).status_code == 200
    with api.Session() as db:  # and old counters don't pile up
        assert {row.day for row in db.query(DailyUsage)} == {limits.today()}


def test_questions_have_their_own_limit(api, monkeypatch):
    monkeypatch.setattr(settings, "DAILY_QUESTIONS_PER_USER", 1)
    monkeypatch.setattr(chat, "hybrid_search", lambda db, d, u, q, segs, top_k=8: segs)
    monkeypatch.setattr(chat, "generate_structured", lambda *a, **k: (ChatOut(answer="ok", citations=[], found_in_document=True), "m"))
    with api.Session() as db:
        doc = Document(filename="d", user_email="alice@example.com", status=DocStatus.COMPLETED)
        db.add(doc)
        db.flush()
        db.add(SourceSegment(document_id=doc.id, ordinal=0, text=TEXT["text"], char_start=0, char_end=39))
        db.commit()
        body = {"document_id": str(doc.id), "question": "When is rent due?"}
    codes = [api.post("/api/v1/chat", headers=headers(), json=body).status_code for _ in range(2)]
    assert codes == [200, 429]
    assert _add(api).status_code == 200


def test_usage_rows_do_not_contain_the_email(api):
    _add(api)
    with api.Session() as db:
        assert all("alice" not in row.scope for row in db.query(DailyUsage))


# ── file limits ──────────────────────────────────────────────────────────────
def _scan(monkeypatch, pages):
    page = types.SimpleNamespace(extract_text=lambda: "", close=lambda: None, width=612, height=792)
    pdf = types.SimpleNamespace(pages=[page] * pages)

    class Opened:
        def __enter__(self):
            return pdf

        def __exit__(self, *_a):
            return False

    monkeypatch.setitem(__import__("sys").modules, "pdfplumber", types.SimpleNamespace(open=lambda _p: Opened()))


def test_ocr_stops_after_the_page_limit_and_says_so(monkeypatch):
    _scan(monkeypatch, 5)
    monkeypatch.setattr(settings, "MAX_OCR_PAGES", 2)
    monkeypatch.setattr(extraction, "_ocr_page", lambda *_a, **_k: "Readable text from this scanned page.")
    result = extraction.extract_pdf("x.pdf")
    assert result.meta["ocr_pages"] == 2 and result.meta["unread_pages"] == [3, 4, 5]


def test_ocr_stops_when_its_time_is_used_up(monkeypatch):
    _scan(monkeypatch, 4)
    clock = {"t": 0.0}
    monkeypatch.setattr(settings, "OCR_BUDGET_S", 100)
    monkeypatch.setattr(extraction.time, "monotonic", lambda: clock["t"])

    def slow(*_a, **_k):
        clock["t"] += 60
        return "Readable text from this scanned page."

    monkeypatch.setattr(extraction, "_ocr_page", slow)
    assert extraction.extract_pdf("x.pdf").meta["unread_pages"] == [3, 4]


def test_a_pdf_with_too_many_pages_is_refused(monkeypatch):
    _scan(monkeypatch, 6)
    monkeypatch.setattr(settings, "MAX_PAGES", 5)
    with pytest.raises(extraction.ExtractionError, match="6 pages"):
        extraction.extract_pdf("x.pdf")


def test_a_poster_sized_page_is_not_rendered_at_full_resolution():
    assert extraction._dpi(612, 792) == 300
    assert 14400 / 72 * extraction._dpi(14400, 14400) <= extraction._MAX_RENDER_SIDE


def test_a_word_file_that_unpacks_to_something_huge_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "MAX_UNPACKED_MB", 1)
    path = tmp_path / "bomb.docx"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", b"0" * (3 * 1024 * 1024))
    assert path.stat().st_size < 10_000
    with pytest.raises(extraction.ExtractionError, match="too large"):
        extraction.extract_docx(str(path))


def test_an_ordinary_word_file_still_opens(tmp_path):
    import docx

    document, buf = docx.Document(), io.BytesIO()
    document.add_paragraph("Rent is due on the first.")
    document.save(buf)
    (tmp_path / "a.docx").write_bytes(buf.getvalue())
    assert "Rent is due" in extraction.extract_docx(str(tmp_path / "a.docx")).text


def test_a_huge_image_is_refused_before_it_is_decoded(tmp_path, monkeypatch):
    from PIL import Image

    monkeypatch.setattr(extraction, "_MAX_IMAGE_PIXELS", 100)
    Image.new("1", (20, 20)).save(tmp_path / "big.png")
    with pytest.raises(extraction.ExtractionError, match="too large"):
        extraction.extract_image(str(tmp_path / "big.png"))


# ── honest usage numbers ─────────────────────────────────────────────────────
def test_usage_counts_thinking_and_records_the_model_that_answered(monkeypatch):
    meta = types.SimpleNamespace(prompt_token_count=100, candidates_token_count=20, thoughts_token_count=300)
    reply = types.SimpleNamespace(
        text='{"answer":"ok","citations":[],"found_in_document":true}', usage_metadata=meta, model_version="gemini-9-real")
    client = types.SimpleNamespace(models=types.SimpleNamespace(generate_content=lambda **_k: reply))
    monkeypatch.setattr(llm, "_get_client", lambda: client)
    usage = llm.Usage()
    _out, model = llm.generate_structured("p", ChatOut, system="s", usage=usage)
    got = usage.as_dict()
    assert model == "gemini-9-real" and got["models"] == ["gemini-9-real"]
    assert (got["input_tokens"], got["output_tokens"], got["thinking_tokens"]) == (100, 320, 300)  # thinking is billed as output
    assert got["by_model"] == {"gemini-9-real": {"calls": 1, "input_tokens": 100, "output_tokens": 320}}
