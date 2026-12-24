"""What Lexa couldn't read or judge must reach the user, not only the log."""
import sys
import types

import pytest
from PIL import Image

from app.agents.nodes import assess, detect, gaps
from app.agents.nodes.finalize import build_findings
from app.api.serializers import coverage
from app.services.ingestion import extract as extraction
from app.services.llm import LLMError


def _segments(n):
    return [{"ordinal": i, "text": "x" * 13_990, "page": None, "section_label": None, "heading": None} for i in range(n)]


def _unavailable(*_a, **_k):
    raise LLMError("503")


def test_detect_records_which_segments_were_not_read(monkeypatch):
    def model(prompt, schema, **_k):
        if "S1–S1" in prompt:
            raise LLMError("503")
        return schema(signals=[]), "m"

    monkeypatch.setattr(detect, "generate_structured", model)
    stats = detect.detect_node({"segments": _segments(3), "overview": {}}, {})["stats"]
    assert stats["window_failures"] == 1 and stats["unread_segments"] == [[1, 1]]


def test_failed_gap_analysis_is_recorded(monkeypatch):
    monkeypatch.setattr(gaps, "generate_structured", _unavailable)
    assert gaps.gaps_node({"segments": _segments(1), "verified": []}, {})["gaps_failed"] is True


def test_a_finding_that_could_not_be_assessed_is_never_ranked_lowest(monkeypatch):
    signal = {
        "category": "financial", "explicitness": "stated", "title": "Pay a penalty", "segment_index": 0, "char_start": 0,
        "char_end": 9, "quote": "penalty x", "match_score": 1.0, "verified": True, "confidence": "high",
    }
    monkeypatch.setattr(assess, "generate_structured", _unavailable)
    result = assess.assess_node({"verified": [signal], "segments": _segments(1), "overview": {}}, {})
    finding = build_findings([signal], result["assessments"], [], ["penalty x"])[0]
    assert finding["attention"] == "review"
    assert finding["severity"] == {}  # unknown, not zero


def test_failures_survive_the_whole_graph(monkeypatch):
    """LangGraph silently drops state keys it doesn't know."""
    from app.agents.graph import lexa_brain
    from app.agents.nodes import understand

    def model(prompt, schema, **_k):
        return schema(signals=[{
            "category": "financial", "title": "Pay rent", "segment": 0, "quote": "Rent of Rs 5,000 is due monthly",
        }]), "m"

    monkeypatch.setattr(detect, "generate_structured", model)
    for node in (understand, assess, gaps):
        monkeypatch.setattr(node, "generate_structured", _unavailable)
    segment = _segments(1)[0] | {"text": "Rent of Rs 5,000 is due monthly on the first."}
    out = lexa_brain.invoke({"document_id": "d", "reader": "", "segments": [segment]}, config={"configurable": {}})
    report = coverage(out["stats"])
    assert report["overview_failed"] and report["gaps_failed"] and report["unassessed"] == 1


def test_coverage_is_complete_for_a_clean_run():
    report = coverage({"windows": 2, "window_failures": 0, "unassessed": 0})
    assert report["complete"] is True


@pytest.mark.parametrize("metrics", [
    {"window_failures": 1},                      # runs from before segments were recorded
    {"window_failures": 1, "unread_segments": [[3, 7]]},
    {"unassessed": 2},
    {"overview_failed": True},
    {"gaps_failed": True},
    {"unread_pages": [4]},
    {"unread_attachments": ["annexure.pdf"]},
])
def test_coverage_reports_every_kind_of_gap(metrics):
    assert coverage(metrics)["complete"] is False


# ── scanned pages ────────────────────────────────────────────────────────────
@pytest.fixture()
def scan(tmp_path, monkeypatch):
    Image.init()  # registers the JPEG writer that PDF output needs
    pages = [Image.new("RGB", (100, 100), "white") for _ in range(3)]
    path = tmp_path / "scan.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:])
    fake = types.SimpleNamespace(convert_from_path=lambda _p, dpi, first_page, last_page, **_k: [first_page])
    monkeypatch.setitem(sys.modules, "pdf2image", fake)
    return str(path)


def test_one_unreadable_page_does_not_hide_the_others(scan, monkeypatch):
    def ocr(page, _langs):
        if page == 2:
            raise RuntimeError("tesseract crashed")
        return f"Text of page {page} which is long enough to count as text."

    monkeypatch.setattr(extraction, "_ocr_image", ocr)
    result = extraction.extract_pdf(scan)
    assert "page 1" in result.text and "page 3" in result.text
    assert result.meta["unread_pages"] == [2] and result.meta["ocr_pages"] == 2


def test_pages_with_no_text_are_reported_as_blank(scan, monkeypatch):
    monkeypatch.setattr(extraction, "_ocr_image", lambda page, _l: "" if page == 3 else "Enough text to be a real page here.")
    result = extraction.extract_pdf(scan)
    assert result.meta["blank_pages"] == [3] and result.meta["unread_pages"] == []


def test_a_scan_with_no_readable_page_fails_clearly(scan, monkeypatch):
    def ocr(*_a):
        raise RuntimeError("tesseract crashed")

    monkeypatch.setattr(extraction, "_ocr_image", ocr)
    with pytest.raises(extraction.ExtractionError, match="scanned"):
        extraction.extract_pdf(scan)
