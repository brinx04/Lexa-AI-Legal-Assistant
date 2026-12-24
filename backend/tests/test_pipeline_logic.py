"""Deterministic pipeline stages: verification, de-duplication, assembly."""
from app.agents.nodes.finalize import build_findings
from app.agents.nodes.verify import verify_signals
from app.agents.render import render_segments, windows

SEGMENTS = [
    "Your free trial lasts 7 days.",
    "After the trial, your subscription will automatically renew at ₹999 per month unless you cancel at least 24 hours before the renewal date.",
    "We may share certain information with our marketing partners.",
]


def sig(**kw):
    base = {"category": "auto_renewal", "explicitness": "stated", "title": "Renews automatically", "segment": 1,
            "quote": "your subscription will automatically renew at ₹999 per month", "confidence": "high"}
    return base | kw


def test_unverifiable_signals_are_dropped():
    verified, stats = verify_signals([sig(), sig(quote="We refund you in full at any time, no questions asked.", title="Refunds")], SEGMENTS)
    assert len(verified) == 1 and stats["dropped_unverified"] == 1


def test_overlapping_duplicates_from_windows_are_merged():
    verified, _ = verify_signals([sig(confidence="medium"), sig(quote="automatically renew at ₹999 per month unless you cancel")], SEGMENTS)
    assert len(verified) == 1 and verified[0]["confidence"] == "high"


def test_unknown_category_is_normalised():
    verified, _ = verify_signals([sig(category="Something Weird")], SEGMENTS)
    assert verified[0]["category"] == "obligation"


def test_build_findings_scores_and_orders():
    verified, _ = verify_signals([
        sig(),
        sig(category="data_rights", title="Shares data with partners", segment=2,
            quote="We may share certain information with our marketing partners"),
    ], SEGMENTS)
    assessments = {
        0: {"plain_explanation": "You'll be charged monthly.", "severity": {"financial_exposure": 3}, "confidence": "high",
            "related": [{"index": 1, "relation": "same_topic"}]},
        1: {"plain_explanation": "Your data may go to advertisers.", "severity": {"scope": 1}, "confidence": "medium"},
    }
    gaps = [
        {"category": "missing_information", "title": "Partners aren't named", "severity": {"scope": 2, "duration": 2, "asymmetry": 1},
         "segment": 2, "quote": "marketing partners"},
        {"category": "contradiction", "title": "Made-up conflict", "segment": 0, "quote": "free trial lasts 7 days"},  # only one side → dropped
    ]
    findings = build_findings(verified, assessments, gaps, SEGMENTS)
    assert [f["attention"] for f in findings] == ["high", "review", "info"]
    assert findings[0]["category"] == "auto_renewal" and findings[0]["evidence"][0]["verified"]
    assert all(f["category"] != "contradiction" for f in findings)
    gap = next(f for f in findings if f["category"] == "missing_information")
    assert gap["explicitness"] == "absent" and gap["confidence"] in ("medium", "low")
    assert findings[0]["related"] and findings[0]["related"][0]["ordinal"] != 0
    assert [f["ordinal"] for f in findings] == [0, 1, 2]


def test_unassessed_signal_is_shown_for_review():
    verified, _ = verify_signals([sig(action="Pay ₹999 monthly")], SEGMENTS)
    f = build_findings(verified, {}, [], SEGMENTS)[0]
    assert f["attention"] == "review" and f["plain_explanation"] == "Pay ₹999 monthly"


def test_windows_cover_every_segment_once():
    segs = [{"ordinal": i, "text": "x" * 3000} for i in range(20)]
    packed = windows(segs, budget=14_000)
    assert [s["ordinal"] for w in packed for s in w] == list(range(20))
    assert "[S0]" in render_segments(segs[:1])


def test_findings_show_the_source_text_not_the_models_wording():
    verified, _ = verify_signals([sig(quote="your subscription will automaticaly renew at ₹999 per month")], SEGMENTS)
    f = build_findings(verified, {}, [], SEGMENTS)[0]
    assert f["evidence"][0]["quote"] == (
        "your subscription will automatically renew at ₹999 per month unless you cancel at least 24 hours before the renewal date."
    )


def test_a_gap_resting_on_an_invented_quote_is_dropped_and_counted():
    gaps = [
        {"category": "missing_information", "title": "No refund rule", "segment": 0, "quote": "Refunds are described in Annex C"},
        {"category": "missing_information", "title": "No contact address"},  # nothing quoted, nothing to check
    ]
    stats = {}
    findings = build_findings([], {}, gaps, SEGMENTS, stats)
    assert [f["title"] for f in findings] == ["No contact address"]
    assert stats["dropped_gaps"] == 1
