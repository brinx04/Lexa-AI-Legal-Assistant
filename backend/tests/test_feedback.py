"""Readers can say a finding is wrong; only its owner, and only with a known reason."""
import pytest

from app.models.analysis import AnalysisRun, Finding
from app.models.document import DocStatus, Document
from tests.test_limits import api, headers  # noqa: F401


@pytest.fixture()
def url(api):  # noqa: F811
    with api.Session() as db:
        doc = Document(filename="d", user_email="alice@example.com", status=DocStatus.COMPLETED)
        db.add(doc)
        db.flush()
        run = AnalysisRun(document_id=doc.id, status="COMPLETED", pipeline_version="1", prompt_version="1")
        db.add(run)
        db.flush()
        db.add(Finding(run_id=run.id, document_id=doc.id, ordinal=3, category="financial", explicitness="stated",
                       title="t", attention="info", confidence="high"))
        db.commit()
        return f"/api/v1/documents/{doc.id}"


def test_a_report_is_shown_changed_and_taken_back(api, url):  # noqa: F811
    for reason in ("misread", "not_important", None):
        r = api.put(f"{url}/findings/3/feedback", headers=headers(), json={"reason": reason})
        assert r.status_code == 200
        assert api.get(url, headers=headers()).json()["findings"][0]["reported"] == reason


def test_only_the_owner_can_report_and_only_known_reasons(api, url):  # noqa: F811
    assert api.put(f"{url}/findings/3/feedback", headers=headers("bob"), json={"reason": "misread"}).status_code == 404
    assert api.put(f"{url}/findings/9/feedback", headers=headers(), json={"reason": "misread"}).status_code == 404
    assert api.put(f"{url}/findings/3/feedback", headers=headers(), json={"reason": "my secret text"}).status_code == 422
