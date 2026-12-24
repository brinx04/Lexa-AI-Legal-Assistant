import pytest

from app.services.ingestion.validation import UploadRejected, display_name, sniff


def test_pdf_requires_pdf_magic():
    assert sniff("a.pdf", b"%PDF-1.7\n...").kind == "pdf"
    with pytest.raises(UploadRejected):
        sniff("a.pdf", b"<html>not a pdf</html>")


def test_docx_requires_zip_magic():
    assert sniff("offer.DOCX", b"PK\x03\x04rest").kind == "docx"
    with pytest.raises(UploadRejected):
        sniff("offer.docx", b"%PDF-1.4")


def test_images_are_sniffed_by_content():
    assert sniff("x.png", b"\x89PNG\r\n\x1a\n....").mime == "image/png"
    assert sniff("x.jpeg", b"\xff\xd8\xff\xe0....").extension == "jpg"
    with pytest.raises(UploadRejected):
        sniff("x.png", b"MZ\x90\x00 executable")


def test_text_and_email():
    assert sniff("notes.txt", "Rent is ₹25,000".encode()).kind == "text"
    assert sniff("thread.eml", b"From: hr@example.com\r\nSubject: Offer\r\n").kind == "email"
    with pytest.raises(UploadRejected):
        sniff("notes.txt", b"\x00\x01\x02binary")


def test_unknown_extension_and_empty():
    with pytest.raises(UploadRejected):
        sniff("payload.exe", b"MZ")
    with pytest.raises(UploadRejected):
        sniff("a.pdf", b"")


def test_display_name_strips_paths_and_odd_chars():
    assert display_name("../../etc/passwd") == "passwd"
    assert display_name("C:\\Users\\me\\Offer Letter (final).pdf") == "Offer Letter (final).pdf"
    assert "<" not in display_name("<script>.pdf")
    assert len(display_name("a" * 500 + ".pdf")) <= 160
    assert display_name("") == "Untitled"
