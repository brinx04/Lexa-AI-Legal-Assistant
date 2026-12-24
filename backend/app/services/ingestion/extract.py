# backend/app/services/ingestion/extract.py
"""
Deterministic text extraction. No LLM is involved here: parsing is a solved
problem and should be cheap, predictable and testable.

Every extractor returns an `Extracted` with the full text plus page spans, so
later stages can say "page 4, section 8.2" instead of "somewhere in the file".
"""
from dataclasses import dataclass, field
import logging
import os
import time
import zipfile

from app.core.config import settings

logger = logging.getLogger("lexa.extract")

# Pages yielding less native text than this are treated as scanned and OCR'd.
_SCANNED_PAGE_THRESHOLD = 40
# After OCR, less than this counts as a page with no text.
_BLANK_PAGE = 5
_OCR_PAGE_TIMEOUT_S = 60
# Pixels on the longer side of a rendered page. A4 at 300 dpi is 3,508.
_MAX_RENDER_SIDE = 5000
_MAX_IMAGE_PIXELS = 60_000_000


class ExtractionError(RuntimeError):
    """Message is safe to show to the document's owner."""


@dataclass
class Extracted:
    text: str
    # (page_number starting at 1, char_start, char_end) — empty for unpaged sources
    pages: list[tuple[int, int, int]] = field(default_factory=list)
    page_count: int | None = None
    meta: dict = field(default_factory=dict)


def _join_pages(page_texts: list[str]) -> Extracted:
    parts, spans, cursor = [], [], 0
    for i, t in enumerate(page_texts, start=1):
        t = (t or "").strip()
        spans.append((i, cursor, cursor + len(t)))
        parts.append(t)
        cursor += len(t) + 2  # account for the "\n\n" separator
    return Extracted(text="\n\n".join(parts), pages=spans, page_count=len(page_texts))


def _ocr_image(image, langs: str) -> str:
    try:
        import pytesseract
    except ImportError as exc:  # pragma: no cover
        raise ExtractionError("Image reading (OCR) isn't available on this server.") from exc
    return pytesseract.image_to_string(image, lang=langs, timeout=_OCR_PAGE_TIMEOUT_S)


def extract_pdf(path: str, ocr_langs: str = "eng") -> Extracted:
    import pdfplumber

    page_texts: list[str] = []
    dpis: list[int] = []
    try:
        with pdfplumber.open(path) as pdf:
            if len(pdf.pages) > settings.MAX_PAGES:
                raise ExtractionError(
                    f"This PDF has {len(pdf.pages)} pages. Lexa reads up to {settings.MAX_PAGES}; try splitting it."
                )
            for page in pdf.pages:
                page_texts.append(page.extract_text() or "")
                dpis.append(_dpi(page.width, page.height))
                page.close()  # frees the page's parsed layout
    except ExtractionError:
        raise
    except Exception as exc:
        msg = str(exc).lower()
        if "password" in msg or "encrypt" in msg:
            raise ExtractionError("This PDF is password-protected. Remove the password and try again.") from exc
        raise ExtractionError("This PDF couldn't be opened — it may be damaged.") from exc

    # Per-page OCR: mixed documents (a typed contract with a scanned signature
    # annex) keep their native text and only the image pages are OCR'd.
    scanned = [i for i, t in enumerate(page_texts) if len(t.strip()) < _SCANNED_PAGE_THRESHOLD]
    unread: list[int] = []  # page numbers, reported to the reader
    deadline = time.monotonic() + settings.OCR_BUDGET_S
    for n, i in enumerate(scanned):
        if n >= settings.MAX_OCR_PAGES or time.monotonic() >= deadline:
            logger.info("OCR limit reached: %d of %d scanned pages read", n, len(scanned))
            unread.extend(j + 1 for j in scanned[n:])
            break
        try:
            page_texts[i] = _ocr_page(path, i + 1, ocr_langs, dpis[i])
        except Exception as exc:
            logger.warning("OCR failed for page %d: %s", i + 1, exc)
            unread.append(i + 1)
    if unread and len(unread) == len(page_texts):
        raise ExtractionError("This looks like a scanned PDF and the text-recognition step failed.")

    result = _join_pages(page_texts)
    result.meta = {
        "ocr_pages": len(scanned) - len(unread),
        "unread_pages": unread,
        "blank_pages": [i + 1 for i in scanned if i + 1 not in unread and len(page_texts[i].strip()) < _BLANK_PAGE],
    }
    return result


def _dpi(width: float, height: float) -> int:
    """300, or less for a page so large that 300 would use up the memory. Sizes are in points (1/72 inch)."""
    return max(1, min(300, int(_MAX_RENDER_SIDE * 72 / max(width, height, 1))))


def _ocr_page(path: str, number: int, langs: str, dpi: int = 300) -> str:
    from pdf2image import convert_from_path

    images = convert_from_path(path, dpi=dpi, first_page=number, last_page=number, timeout=_OCR_PAGE_TIMEOUT_S)
    if not images:
        raise RuntimeError("page could not be rendered")
    return _ocr_image(images[0], langs)


def extract_docx(path: str) -> Extracted:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        with zipfile.ZipFile(path) as z:  # reading never unpacks more than the size declared here
            unpacked = sum(entry.file_size for entry in z.infolist())
        if unpacked > settings.MAX_UNPACKED_MB * 1024 * 1024:
            raise ExtractionError("This Word document is too large once unpacked. Try removing its images, or save it as PDF.")
        document = docx.Document(path)
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError("This Word document couldn't be opened — it may be damaged.") from exc

    # Walk the body in order so tables (fee schedules, notice periods…) stay
    # where they appear instead of being silently dropped.
    blocks: list[str] = []
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            text = Paragraph(child, document).text.strip()
            if text:
                blocks.append(text)
        elif tag == "tbl":
            for row in Table(child, document).rows:
                cells = []
                for cell in row.cells:
                    value = " ".join(cell.text.split())
                    if value and (not cells or cells[-1] != value):  # merged cells repeat
                        cells.append(value)
                if cells:
                    blocks.append(" | ".join(cells))
    return Extracted(text="\n".join(blocks))


def decode_text(data: bytes) -> str:
    has_utf16_bom = data[:2] in (b"\xff\xfe", b"\xfe\xff")
    candidates = ("utf-16",) if has_utf16_bom else ("utf-8-sig", "cp1252")
    for encoding in candidates:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def extract_text_file(path: str) -> Extracted:
    with open(path, "rb") as fh:
        return Extracted(text=decode_text(fh.read()))


def extract_email(path: str) -> Extracted:
    """Emails are where commitments get made informally: "as discussed, we'll
    proceed on these terms…". Keep sender/recipient/date — they matter."""
    from email import policy
    from email.parser import BytesParser

    from app.services.ingestion.html_text import html_to_text

    with open(path, "rb") as fh:
        msg = BytesParser(policy=policy.default).parse(fh)

    header_lines = []
    for name in ("From", "To", "Cc", "Date", "Subject"):
        if msg.get(name):
            header_lines.append(f"{name}: {msg.get(name)}")

    body = ""
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is not None:
        content = part.get_content()
        body = html_to_text(content)[1] if part.get_content_subtype() == "html" else content

    attachments = [a.get_filename() for a in msg.iter_attachments() if a.get_filename()]
    if attachments:
        header_lines.append("Attachments (not analysed): " + ", ".join(attachments))

    return Extracted(
        text="\n".join(header_lines) + "\n\n" + body.strip(),
        meta={"subject": str(msg.get("Subject") or ""), "attachments": attachments},
    )


def extract_image(path: str, ocr_langs: str = "eng") -> Extracted:
    try:
        from PIL import Image

        with Image.open(path) as img:
            if img.width * img.height > _MAX_IMAGE_PIXELS:  # known before any pixel is decoded
                raise ExtractionError("This image is too large to read. Try a smaller version.")
            text = _ocr_image(img.convert("RGB"), ocr_langs)
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError("Lexa couldn't read text from this image.") from exc
    return Extracted(text=text, pages=[(1, 0, len(text))], page_count=1, meta={"ocr_pages": 1})


def extract(path: str, kind: str, ocr_langs: str = "eng") -> Extracted:
    if not os.path.exists(path):
        raise ExtractionError("The uploaded file is no longer available. Please upload it again.")
    if kind == "pdf":
        return extract_pdf(path, ocr_langs)
    if kind == "docx":
        return extract_docx(path)
    if kind == "email":
        return extract_email(path)
    if kind == "image":
        return extract_image(path, ocr_langs)
    if kind == "text":
        return extract_text_file(path)
    raise ExtractionError("Unsupported file type.")
