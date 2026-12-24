import pytest

from app.services.evidence import locate

SEGMENTS = [
    "Welcome to StreamPlus. Your free trial lasts 7 days.",
    "After the trial, your subscription will automatically renew at ₹999 per month unless you cancel at least 24 hours before the renewal date.",
    "We may share certain information with our marketing partners to personalise offers.",
]


def test_exact_quote_is_verified_with_offsets():
    loc = locate("Your free trial lasts 7 days", SEGMENTS, hint_index=0)
    assert loc.verified and loc.score == 1.0 and loc.segment_index == 0
    assert SEGMENTS[0][loc.char_start : loc.char_end] == loc.text == "Your free trial lasts 7 days"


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


# ── a quote is never shown without the words around it that change its meaning ─
@pytest.mark.parametrize("source,quote,must_show", [
    # before the quote
    ("The Employee shall not be entitled to a refund of the deposit.", "be entitled to a refund of the deposit", "shall not be"),
    ("No tenant is entitled to a refund of the deposit.", "tenant is entitled to a refund of the deposit", "No tenant"),
    ("Unless the landlord agrees, the tenant may sublet the flat.", "the tenant may sublet the flat", "Unless the landlord agrees"),
    ("Except in an emergency, the landlord may enter the flat.", "the landlord may enter the flat", "Except in an emergency"),
    ("Only if you give notice, you will get your deposit back.", "you will get your deposit back", "Only if you give notice"),
    ("You can't get a refund of the deposit.", "get a refund of the deposit", "can't get"),
    ("Fees already paid are non-refundable once the course has started.", "refundable once the course has started", "non-refundable"),
    # after the quote
    ("The deposit is refundable, but not after the first month.", "The deposit is refundable", "not after the first month"),
    ("The deposit is refunded in full, with no exceptions for damage.", "The deposit is refunded in full", "no exceptions for damage"),
    ("The tenant may sublet the flat unless the landlord objects.", "The tenant may sublet the flat", "unless the landlord objects"),
    ("All fees are refundable except the joining fee.", "All fees are refundable", "except the joining fee"),
    ("You will get your deposit back only if you give notice.", "You will get your deposit back", "only if you give notice"),
    # joined with "...": the outside, and the part that was skipped
    ("You shall not be entitled to claim a refund of the full deposit.", "be entitled to claim ... refund of the full deposit", "shall not be"),
    ("The tenant is entitled in no event to a refund of the deposit.", "The tenant is entitled ... to a refund of the deposit", "in no event"),
    ("You are entitled to a refund of the full deposit unless you leave early.", "You are entitled to ... refund of the full deposit", "unless you leave early"),
    # a near match
    ("The Employee shall not be entitled to a refund of the whole deposit.", "be entitled to a refnd of the whole deposit", "shall not be"),
])
def test_words_that_change_the_meaning_are_shown_with_the_quote(source, quote, must_show):
    text = f"Rent is due monthly. {source} The keys are returned on the last day."
    loc = locate(quote, [text])
    assert loc.verified and must_show in loc.text
    assert loc.text == text[loc.char_start : loc.char_end]
    assert "Rent is due" not in loc.text and "The keys" not in loc.text


def test_a_quote_is_not_widened_for_another_sentence():
    text = "Pets are not allowed. The rent is Rs 9,000 a month. No smoking."
    assert locate("rent is Rs 9,000 a month", [text]).text == "rent is Rs 9,000 a month"


@pytest.mark.parametrize("before", ["You shall not pay Rs. ", "You need not follow cl. ", "You shall not:\n1. "])
def test_an_abbreviation_or_list_number_does_not_end_the_sentence(before):
    assert "not" in locate("50,000 Rupees to the landlord", [f"{before}50,000 Rupees to the landlord."]).text


def test_the_start_of_a_list_in_an_earlier_segment_is_shown():
    segments = ["8. The tenant shall not:", "8.1 assign the lease to another person;", "8.2 sublet any part of the flat.", "9. Rent is due monthly."]
    loc = locate("sublet any part of the flat", segments)
    assert loc.segment_index == 2 and segments[2][loc.char_start : loc.char_end].startswith("8.2 sublet any part")
    assert loc.text.startswith("8. The tenant shall not:") and "sublet any part of the flat" in loc.text
    assert locate("Rent is due monthly", segments).text == "Rent is due monthly"


def test_an_exception_in_the_next_segment_is_shown():
    segments = ["The deposit is refunded in full", "unless the flat is damaged. Keys are returned."]
    loc = locate("The deposit is refunded in full", segments)
    assert loc.text.endswith("unless the flat is damaged.")


def test_two_findings_in_one_sentence_are_not_mistaken_for_one():
    from app.agents.nodes.verify import verify_signals

    text = "You pay a joining fee of Rs 500 and a late fee of Rs 900 unless we agree otherwise."
    signals = [{"quote": q, "segment": 0, "category": "financial", "title": t} for q, t in
               [("joining fee of Rs 500", "Joining costs money"), ("late fee of Rs 900", "Paying late is expensive")]]
    kept, _ = verify_signals(signals, [text])
    assert len(kept) == 2 and all("unless we agree otherwise" in k["quote"] for k in kept)
