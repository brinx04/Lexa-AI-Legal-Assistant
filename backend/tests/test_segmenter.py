from app.services.ingestion.segmenter import segment

CONTRACT = """EMPLOYMENT AGREEMENT

1. Appointment
The Company appoints the Employee as Senior Engineer with effect from 1 January 2027.

8. Intellectual Property
8.1 The Employee assigns to the Company all intellectual property created during the term of employment.
8.2 This clause applies whether or not such work is created using Company resources, and includes work created outside working hours.

11. TERMINATION
Either party may terminate this agreement by giving three (3) months' written notice. The Company may terminate immediately for cause.
(a) Cause includes misconduct.
(b) Cause includes breach of confidentiality.
"""


def test_segments_are_exact_slices_of_source():
    for s in segment(CONTRACT):
        assert CONTRACT[s.char_start : s.char_end] == s.text
        assert s.text == s.text.strip()


def test_numbered_clauses_get_labels_and_headings():
    segs = segment(CONTRACT)
    labels = {s.section_label for s in segs}
    assert "8.1" in labels and "8.2" in labels
    ip = next(s for s in segs if s.section_label == "8.2")
    assert ip.heading and "Intellectual Property" in ip.heading


def test_subitems_stay_with_parent_clause():
    segs = segment(CONTRACT)
    termination = next(s for s in segs if "three (3) months" in s.text)
    assert "(b) Cause includes breach" in termination.text


def test_conditions_are_not_cut_from_their_clause():
    segs = segment(CONTRACT)
    clause = next(s for s in segs if "outside working hours" in s.text)
    assert "whether or not such work is created using Company resources" in clause.text


def test_pages_are_assigned():
    page1, page2 = "1. Rent\nThe rent is Rs. 25,000 per month payable on the 5th.", "2. Deposit\nA deposit of Rs. 1,50,000 is payable."
    text = page1 + "\n\n" + page2
    spans = [(1, 0, len(page1)), (2, len(page1) + 2, len(text))]
    segs = segment(text, spans)
    assert segs[0].page == 1
    assert any(s.page == 2 and "Deposit" in s.text for s in segs)


def test_long_unstructured_text_is_split_at_sentences():
    text = " ".join(f"Sentence number {i} says the provider may change prices at any time." for i in range(200))
    segs = segment(text)
    assert len(segs) > 3
    assert all(len(s.text) <= 2400 for s in segs)
    assert all(text[s.char_start : s.char_end] == s.text for s in segs)


def test_empty_text():
    assert segment("") == []
    assert segment("   \n\n ") == []


def test_no_text_is_lost_even_if_it_looks_like_a_heading():
    text = (
        "Terms of sale\n\nNO REFUNDS OR CANCELLATIONS\n\nALL PAYMENTS ARE FINAL\n\n"
        "Delivery takes five to seven working days from the date we confirm the order.\n\nSIGNED UNDER PROTEST"
    )
    for source in (text, CONTRACT):
        segs = segment(source)
        covered = {i for s in segs for i in range(s.char_start, s.char_end)}
        assert [c for i, c in enumerate(source) if i not in covered and not c.isspace()] == []
        assert all(source[s.char_start : s.char_end] == s.text for s in segs)
