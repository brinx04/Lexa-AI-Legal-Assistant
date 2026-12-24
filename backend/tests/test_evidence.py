import pytest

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


# ── a "verified" quote must mean what the source means ───────────────────────
TERMS = [
    "The Employee shall not be entitled to any bonus after resignation, and unpaid leave will lapse.",
    "Tenant must give 30 days written notice before vacating the premises to the landlord.",
    "The company will pay a relocation allowance of Rs 1,50,000 within 60 days of joining.",
    "Fees already paid are non-refundable once the course has started, whatever the reason given.",
    "The Employee shall indemnify the Employer against all losses arising from any breach of this clause.",
    "You may cancel the plan at any time unless a promotional discount has already been applied to it.",
]


@pytest.mark.parametrize("quote", [
    "The Employee shall be entitled to any bonus after resignation, and unpaid leave will lapse.",       # lost "not"
    "Tenant must give 90 days written notice before vacating the premises to the landlord.",             # 30 → 90
    "Tenant must give 30 months written notice before vacating the premises to the landlord.",           # days → months
    "Tenant may give 30 days written notice before vacating the premises to the landlord.",              # must → may
    "The company will pay a relocation allowance of Rs 1,80,000 within 60 days of joining.",             # amount
    "Fees already paid are refundable once the course has started, whatever the reason given.",          # non- dropped
    "The Employer shall indemnify the Employee against all losses arising from any breach of this clause.",  # parties swapped
    "You may cancel the plan at any time a promotional discount has already been applied to it.",        # lost "unless"
])
def test_a_quote_that_changes_the_meaning_is_rejected(quote):
    assert not locate(quote, TERMS).verified


@pytest.mark.parametrize("quote", [
    "Tenant must give 30 days writen notice before vacating the premises to the landlord",               # typo
    "the company will pay relocation allowance of Rs. 1,50,000 within 60 days of joining",               # article, "Rs."
    "Fees already paid are non refundable once the course has started, whatever the reason given.",      # hyphen
])
def test_harmless_differences_still_match(quote):
    assert locate(quote, TERMS).verified


@pytest.mark.parametrize("quote,source", [
    ("5,000 is payable on signing", "A deposit of Rs 15,000 is payable on signing."),
    ("25,000 is payable on signing", "A deposit of Rs 1,25,000 is payable on signing."),
    ("able to end this agreement", "The tenant is unable to end this agreement early."),
])
def test_an_exact_match_cannot_start_inside_a_number_or_word(quote, source):
    assert not locate(quote, [source]).verified


def test_every_part_of_a_stitched_quote_must_exist():
    source = "Your subscription will automatically renew at the end of each term unless cancelled."
    assert locate("Your subscription will automatically renew … unless cancelled", [source]).verified
    assert not locate("Your subscription will automatically renew … and all fees are refunded", [source]).verified


def test_offsets_are_exact_after_characters_that_change_length():
    text = "Fees… charges… and İstanbul taxes… apply. You must pay the deposit of Rs 5,000 now."
    quote = "You must pay the deposit of Rs 5,000 now."
    loc = locate(quote, [text])
    assert text[loc.char_start : loc.char_end] == quote


def test_a_fuzzy_match_covers_whole_words():
    loc = locate("Tenant must give 30 days writen notice before vacating the premises", TERMS)
    assert TERMS[loc.segment_index][loc.char_start : loc.char_end] == (
        "Tenant must give 30 days written notice before vacating the premises"
    )
