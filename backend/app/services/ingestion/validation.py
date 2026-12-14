# backend/app/services/ingestion/validation.py
"""
Upload validation — never trust the extension or the client's Content-Type.

We sniff the leading bytes to decide what a file *is*, and accept it only if
that matches what its extension claims. Pure functions, no I/O beyond the
bytes handed in, so they are trivially unit-testable.
"""
from dataclasses import dataclass
import re
import unicodedata

# extension → canonical kind
ALLOWED_EXTENSIONS = {
    "pdf": "pdf",
    "docx": "docx",
    "txt": "text",
    "md": "text",
    "eml": "email",
    "png": "image",
    "jpg": "image",
    "jpeg": "image",
    "webp": "image",
}

MIME_BY_KIND = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "text": "text/plain",
    "email": "message/rfc822",
}


class UploadRejected(ValueError):
    """Raised with a message that is safe to show to the user."""


@dataclass(frozen=True)
class SniffResult:
    kind: str        # pdf | docx | text | email | image
    extension: str   # normalized extension we will store under
    mime: str


def _sniff_image(head: bytes) -> str | None:
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None


def _looks_like_text(head: bytes) -> bool:
    if head[:2] in (b"\xff\xfe", b"\xfe\xff"):  # UTF-16 with BOM (Windows Notepad)
        return True
    if b"\x00" in head:
        return False
    try:
        head.decode("utf-8")
        return True
    except UnicodeDecodeError:
        # A multibyte char may be cut at the boundary of the sample; retry shorter.
        try:
            head[:-4].decode("utf-8")
            return True
        except UnicodeDecodeError:
            # Latin-1 text with no control chars other than whitespace.
            return all(b >= 0x20 or b in (9, 10, 13) for b in head)


def sniff(filename: str, head: bytes) -> SniffResult:
    """Validate `filename`'s extension against the content in `head` (first ≥ 2 KiB)."""
    ext = (filename.rsplit(".", 1)[-1] if "." in filename else "").lower()
    kind = ALLOWED_EXTENSIONS.get(ext)
    if kind is None:
        raise UploadRejected(
            "Lexa can read PDF, Word (.docx), text, email (.eml) and image files (PNG, JPG, WebP)."
        )
    if not head:
        raise UploadRejected("That file is empty.")

    if kind == "pdf":
        # The PDF header may be preceded by junk bytes; spec allows it within 1 KiB.
        if b"%PDF-" not in head[:1024]:
            raise UploadRejected("That file is named .pdf but isn't a PDF.")
        return SniffResult("pdf", "pdf", MIME_BY_KIND["pdf"])

    if kind == "docx":
        if not head.startswith(b"PK\x03\x04"):
            raise UploadRejected("That file is named .docx but isn't a Word document.")
        return SniffResult("docx", "docx", MIME_BY_KIND["docx"])

    if kind == "image":
        mime = _sniff_image(head)
        if not mime:
            raise UploadRejected("That image format isn't supported, or the file is damaged.")
        return SniffResult("image", mime.split("/")[1].replace("jpeg", "jpg"), mime)

    # text / email
    if not _looks_like_text(head):
        raise UploadRejected("That file doesn't look like readable text.")
    return SniffResult(kind, "eml" if kind == "email" else "txt", MIME_BY_KIND[kind])


_SAFE_NAME = re.compile(r"[^\w\s.\-()&,+'\[\]]", re.UNICODE)


def display_name(filename: str, max_len: int = 160) -> str:
    """A filename that is safe to *display*. It is never used as a path."""
    name = unicodedata.normalize("NFC", filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = _SAFE_NAME.sub("_", name).strip(" .") or "Untitled"
    if len(name) > max_len:
        stem, _, ext = name.rpartition(".")
        name = (stem[: max_len - len(ext) - 2] + "…." + ext) if stem else name[:max_len]
    return name
