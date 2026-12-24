"""
Gemini failure handling: permanent configuration errors stop at once, transient
errors keep their retry/backoff, successful calls are unchanged.

No network: the google-genai client is replaced by a fake that raises the same
error objects the SDK raises (google.genai.errors.ClientError / ServerError,
built from the response bodies Google actually returns).
"""
from __future__ import annotations

import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.db import Base
from app.services import llm

FAKE_KEY = "AIzaFAKE-test-key-never-sent-0000000000"


class Out(BaseModel):
    answer: str


def _api_error(code: int, status: str, message: str, reason: str | None = None) -> genai_errors.APIError:
    body = {"error": {"code": code, "message": message, "status": status}}
    if reason:
        body["error"]["details"] = [
            {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason, "domain": "googleapis.com"}
        ]
    cls = genai_errors.ServerError if code >= 500 else genai_errors.ClientError
    return cls(code, body)


def invalid_key() -> genai_errors.APIError:
    # The exact response from the live check: HTTP 400, INVALID_ARGUMENT, API_KEY_INVALID.
    return _api_error(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.", "API_KEY_INVALID")


def unavailable() -> genai_errors.APIError:
    return _api_error(503, "UNAVAILABLE", "The model is overloaded. Please try again later.")


class _Response:
    def __init__(self, text: str):
        self.text = text
        self.usage_metadata = type("Meta", (), {"prompt_token_count": 11, "candidates_token_count": 7})()


class FakeClient:
    """Plays back a script of outcomes (an exception to raise, or response text)."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls: list[str] = []
        self.models = self

    def _next(self):
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def generate_content(self, *, model, contents, config):
        self.calls.append(model)
        return _Response(self._next())

    def embed_content(self, *, model, contents, config):
        self.calls.append(model)
        self._next()
        return type("R", (), {"embeddings": [type("E", (), {"values": [0.0]})() for _ in contents]})()


@pytest.fixture()
def sleeps(monkeypatch):
    slept: list[float] = []
    monkeypatch.setattr(llm.time, "sleep", slept.append)
    return slept


@pytest.fixture()
def use_client(monkeypatch):
    monkeypatch.setattr(llm.settings, "GEMINI_API_KEY", FAKE_KEY)
    monkeypatch.setattr(llm.settings, "LLM_MODEL_PRIMARY", "primary-model")
    monkeypatch.setattr(llm.settings, "LLM_MODEL_FALLBACK", "fallback-model")

    def install(client):
        monkeypatch.setattr(llm, "_client", client)
        return client

    return install


# ── generate_structured ─────────────────────────────────────────────────────
def test_invalid_api_key_is_one_attempt_with_no_retry_or_fallback(use_client, sleeps):
    client = use_client(FakeClient(invalid_key()))
    with pytest.raises(llm.LLMConfigError) as info:
        llm.generate_structured("q", Out, system="s")
    assert client.calls == ["primary-model"]  # one attempt; the fallback shares the key
    assert sleeps == []
    assert "GEMINI_API_KEY" in str(info.value)
    assert FAKE_KEY not in str(info.value) and "AIza" not in str(info.value)


@pytest.mark.parametrize("error", [
    _api_error(401, "UNAUTHENTICATED", "Request had invalid authentication credentials."),
    _api_error(403, "PERMISSION_DENIED", "Method doesn't allow unregistered callers."),
    _api_error(400, "INVALID_ARGUMENT", "API key expired. Please renew the API key."),  # no ErrorInfo detail
])
def test_other_credential_errors_are_permanent(use_client, sleeps, error):
    client = use_client(FakeClient(error))
    with pytest.raises(llm.LLMConfigError):
        llm.generate_structured("q", Out, system="s")
    assert len(client.calls) == 1 and sleeps == []


def test_missing_api_key_is_a_config_error_without_a_call(monkeypatch):
    monkeypatch.setattr(llm, "_client", None)
    monkeypatch.setattr(llm.settings, "GEMINI_API_KEY", "")
    for var in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):  # the SDK falls back to these
        monkeypatch.delenv(var, raising=False)
    with pytest.raises(llm.LLMConfigError):
        llm.generate_structured("q", Out, system="s")
    assert llm._client is None


def test_transient_error_is_retried_with_backoff_then_succeeds(use_client, sleeps):
    client = use_client(FakeClient(unavailable(), unavailable(), '{"answer": "ok"}'))
    out, model = llm.generate_structured("q", Out, system="s")
    assert out.answer == "ok" and model == "primary-model"
    assert client.calls == ["primary-model"] * 3
    assert sleeps == [2, 4]  # existing exponential backoff, unchanged


def test_rate_limit_is_retried(use_client, sleeps):
    rate_limited = _api_error(429, "RESOURCE_EXHAUSTED", "Resource has been exhausted (e.g. check quota).")
    client = use_client(FakeClient(rate_limited, '{"answer": "ok"}'))
    out, _ = llm.generate_structured("q", Out, system="s")
    assert out.answer == "ok" and len(client.calls) == 2 and sleeps == [2]


def test_exhausted_transient_errors_fall_back_then_raise_a_retryable_error(use_client, sleeps):
    client = use_client(FakeClient(unavailable()))
    with pytest.raises(llm.LLMError) as info:
        llm.generate_structured("q", Out, system="s")
    assert not isinstance(info.value, llm.LLMConfigError)  # the worker may retry this one
    assert client.calls == ["primary-model"] * 3 + ["fallback-model"] * 3


def test_unknown_primary_model_falls_back_to_the_next_model(use_client, sleeps):
    client = use_client(FakeClient(_api_error(404, "NOT_FOUND", "models/primary-model is not found."), '{"answer": "ok"}'))
    out, model = llm.generate_structured("q", Out, system="s")
    assert out.answer == "ok" and model == "fallback-model"
    assert client.calls == ["primary-model", "fallback-model"] and sleeps == []


def test_no_configured_model_available_is_a_config_error(use_client, sleeps):
    client = use_client(FakeClient(_api_error(404, "NOT_FOUND", "model is not found.")))
    with pytest.raises(llm.LLMConfigError) as info:
        llm.generate_structured("q", Out, system="s")
    assert client.calls == ["primary-model", "fallback-model"]
    assert "LLM_MODEL_PRIMARY" in str(info.value)


def test_successful_response_is_unchanged(use_client, sleeps):
    client = use_client(FakeClient('{"answer": "fine"}'))
    usage = llm.Usage()
    out, model = llm.generate_structured("q", Out, system="s", usage=usage)
    assert (out, model) == (Out(answer="fine"), "primary-model")
    assert client.calls == ["primary-model"] and sleeps == []
    assert (usage.calls, usage.input_tokens, usage.output_tokens) == (1, 11, 7)


def test_embedding_with_invalid_key_is_one_attempt(use_client, sleeps):
    client = use_client(FakeClient(invalid_key()))
    with pytest.raises(llm.LLMConfigError):
        llm.embed_texts(["a", "b"])
    assert len(client.calls) == 1 and sleeps == []


def test_embedding_transient_error_is_still_retried(use_client, sleeps):
    client = use_client(FakeClient(unavailable(), "ok"))
    assert llm.embed_texts(["a"]) == [[0.0]]
    assert len(client.calls) == 2 and sleeps == [2]


# ── the analysis graph: nodes must not swallow a configuration error ────────
SEGMENTS = [
    {"ordinal": 0, "text": "Your free trial lasts 7 days.", "page": None, "section_label": None, "heading": None},
    {"ordinal": 1, "text": "The plan renews at Rs 999 per month unless cancelled.", "page": None, "section_label": None, "heading": None},
]


def test_graph_stops_after_the_first_rejected_call(use_client, sleeps):
    from app.agents.graph import lexa_brain

    client = use_client(FakeClient(invalid_key()))
    with pytest.raises(llm.LLMConfigError):
        lexa_brain.invoke({"document_id": "t", "reader": "", "segments": SEGMENTS},
                          config={"configurable": {"usage": llm.Usage(), "on_stage": lambda _n: None}})
    assert len(client.calls) == 1  # understand fails → detect/assess/gaps never call the model


# ── the Celery task: what the owner sees, and how often it runs ──────────────
@pytest.fixture()
def worker(monkeypatch):
    from app.models.document import DocStatus, Document
    from app.workers import jobs, tasks

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    monkeypatch.setattr(tasks, "SessionLocal", Session)
    monkeypatch.setattr(jobs, "SessionLocal", Session)
    monkeypatch.setattr(tasks, "publish_document_event", lambda *a, **k: None)
    monkeypatch.setattr(tasks, "ingest", lambda db, doc: [])
    monkeypatch.setattr(tasks, "_index", lambda db, doc, segments: None)

    with Session() as db:
        doc = Document(filename="t.txt", user_email="owner@example.com", status=DocStatus.PENDING)
        db.add(doc)
        db.commit()
        doc_id = doc.id  # UUID object: SQLite needs it (Postgres also accepts the string)

    attempts: list[int] = []

    def run(analyse):
        def counted(db, doc, segments, lease):
            attempts.append(1)
            return analyse(db, doc, segments)

        monkeypatch.setattr(tasks, "analyse", counted)
        result = tasks.process_document_pipeline.apply(args=[doc_id])
        with Session() as db:
            doc = db.query(Document).filter(Document.id == doc_id).one()
            return result, doc, len(attempts)

    return run


def _raises(exc):
    def analyse(db, doc, segments):
        raise exc
    return analyse


def test_worker_does_not_retry_a_configuration_error(worker):
    from app.workers.tasks import CONFIG_FAILURE_MESSAGE

    result, doc, attempts = worker(_raises(llm.LLMConfigError(llm.INVALID_KEY_MESSAGE)))
    assert attempts == 1
    assert result.state == "SUCCESS"  # handled: no Retry raised
    assert doc.status.value == "FAILED" and doc.stage == "ANALYSIS_FAILED"
    assert doc.error_message == CONFIG_FAILURE_MESSAGE
    assert "busy" not in doc.error_message


def test_worker_still_retries_a_transient_model_error(worker):
    from app.workers.jobs import MAX_ATTEMPTS

    busy = _raises(llm.LLMError("Model call failed for SignalsOut: 503 UNAVAILABLE"))
    for expected in range(1, MAX_ATTEMPTS):
        _result, doc, attempts = worker(busy)
        assert attempts == expected and doc.status.value == "PENDING"  # waiting for its next attempt
    _result, doc, attempts = worker(busy)
    assert attempts == MAX_ATTEMPTS
    assert doc.status.value == "FAILED" and doc.stage == "ANALYSIS_FAILED"
    assert "busy" in doc.error_message  # transient → "try again in a few minutes", as before


def test_worker_success_path_is_unchanged(worker):
    from app.models.analysis import AnalysisRun

    run = AnalysisRun(status="COMPLETED", pipeline_version="test", prompt_version="test", metrics={"findings": 0})
    result, doc, attempts = worker(lambda db, d, s: run)
    assert attempts == 1 and result.state == "SUCCESS"
    assert doc.status.value == "COMPLETED" and doc.stage == "COMPLETED" and doc.error_message is None
