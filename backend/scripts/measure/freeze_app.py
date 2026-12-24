"""The real API. Only finding passages and the model call are replaced: the model "answers" after 4 s."""
import time

from app.agents.schemas import ChatOut
from app.api import chat
from app.main import app  # noqa: F401

MODEL_S = 4


def slow_model(*_args, **_kwargs):
    time.sleep(MODEL_S)  # blocks its thread, as the real client does while it waits for Google
    return ChatOut(answer="On the first.", citations=[], found_in_document=True), "stand-in"


chat.generate_structured = slow_model
chat.hybrid_search = lambda _db, _doc, _user, _question, segments, top_k=8: segments
