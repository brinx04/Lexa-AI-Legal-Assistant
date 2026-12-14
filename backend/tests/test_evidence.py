from app.services.evidence import locate

SEGMENTS = [
    "Welcome to StreamPlus. Your free trial lasts 7 days.",
    "After the trial, your subscription will automatically renew at ₹999 per month unless you cancel at least 24 hours before the renewal date.",
    "We may share certain information with our marketing partners to personalise offers.",
]


def test_exact_quote_is_verified_with_offsets():
    loc = locate("automatically renew at ₹999 per month", SEGMENTS, hint_index=1)
    assert loc.verified and loc.score == 1.0 and loc.segment_index == 1
    assert SEGMENTS[1][loc.char_start : loc.char_end] == "automatically renew at ₹999 per month"


def test_quote_with_typographic_differences_still_matches():
    loc = locate("“unless you cancel at least 24  hours before the renewal date”", SEGMENTS)
    assert loc.verified and loc.segment_index == 1


def test_wrong_segment_hint_is_corrected():
    loc = locate("share certain information with our marketing partners", SEGMENTS, hint_index=0)
    assert loc.verified and loc.segment_index == 2


def test_minor_paraphrase_is_fuzzy_matched():
    loc = locate("your subscription will automaticaly renew at ₹999 per month unless you cancel", SEGMENTS)
    assert loc.verified and loc.score < 1.0


def test_hallucinated_quote_is_rejected():
    loc = locate("The provider will refund all fees within 30 days of cancellation.", SEGMENTS)
    assert not loc.verified


def test_ellipsis_quotes():
    loc = locate("your subscription will automatically renew … before the renewal date", SEGMENTS)
    assert loc.verified


def test_tiny_quotes_are_rejected():
    assert not locate("a", SEGMENTS).verified
