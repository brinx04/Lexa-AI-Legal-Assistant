"""Events stay in Kafka after a document is deleted, so they must not identify it or its owner."""
import json

from app.core.security import owner_tag
from app.services import event_bus


class Producer:
    def __init__(self):
        self.sent = []

    def produce(self, **kw):
        self.sent.append(json.loads(kw["value"]))

    def poll(self, _timeout):
        pass


def test_events_carry_no_personal_data(monkeypatch):
    producer = Producer()
    monkeypatch.setattr(event_bus, "_get_producer", lambda: producer)
    event_bus.publish_document_event(event_bus.DocumentEvent.UPLOADED, document_id="d1", user_email="alice@example.com")
    event = producer.sent[0]
    assert "alice" not in json.dumps(event)
    assert event["user_key"] == owner_tag("alice@example.com")


def test_the_user_key_matches_the_frontend():
    # Same value as userKey("alice@example.com") in frontend/src/lib/user-key.ts.
    assert owner_tag("alice@example.com") == "ff8d9819fc0e12bf0d24892e45987e24"
