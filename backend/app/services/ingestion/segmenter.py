# backend/app/services/ingestion/segmenter.py
"""
Structure-aware segmentation.

Fixed 1,000-character windows cut clauses away from their conditions and
exceptions ("…shall be forfeited" | "unless the tenant gives 30 days' notice").
Instead we split where the *document* splits: numbered clauses, headings and
paragraphs, then merge fragments and split only genuinely oversized blocks at
sentence boundaries.

Each segment keeps exact character offsets into the extracted text, its page
and its section label. Segment text is always an exact slice of the source,
so a quote located inside a segment can be highlighted precisely.
"""
from dataclasses import dataclass
import bisect
import re

MIN_CHARS = 220      # fragments shorter than this are merged with neighbours
TARGET_MAX = 1600    # blocks longer than this are split at sentence boundaries

# "8.", "8.2", "8.2.1", "12)" — top-level or nested numbering at line start
_NUMBERED = re.compile(r"^\s*(?P<label>\d{1,3}(?:\.\d{1,3}){0,3})[.)]?\s+(?=\S)")
# "Clause 5", "Section 3.1", "Article IV", "Schedule A", "Annexure 2"
_NAMED = re.compile(
    r"^\s*(?P<label>(?:clause|section|article|schedule|annex(?:ure)?|appendix|exhibit|part)\s+[\dIVXLCivxlc]+[A-Za-z]?(?:\.\d+)*)\b",
    re.IGNORECASE,
)
# "(a)", "a)", "(iv)" — sub-items stay attached to their parent clause
_SUBITEM = re.compile(r"^\s*\(?([a-z]|[ivx]{1,5})\)\s+", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.;:!?])[\"”’)]?\s+(?=[\"“(A-Z0-9•])")


@dataclass
class Segment:
    ordinal: int
    text: str
    char_start: int
    char_end: int
    page: int | None = None
    section_label: str | None = None
    heading: str | None = None


def _is_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 90 or s.endswith((".", ";", ",")):
        return False
    letters = [c for c in s if c.isalpha()]
    if len(letters) < 3:
        return False
    words = s.split()
    if len(words) > 12:
        return False
    upper_ratio = sum(c.isupper() for c in letters) / len(letters)
    if upper_ratio > 0.85:
        return True                                  # "TERMINATION", "PAYMENT TERMS"
    if _NAMED.match(s) and len(words) <= 8:
        return True                                  # "Article 4 – Confidentiality"
    if _NUMBERED.match(s) and len(words) <= 7 and not s.endswith(":"):
        rest = _NUMBERED.sub("", s)
        return bool(rest) and rest[0].isupper() and sum(w[0].isupper() for w in rest.split() if w[0].isalpha()) >= max(1, len(rest.split()) // 2)
    return s.endswith(":") and len(words) <= 6       # "Fees and charges:"


def _label_of(line: str) -> str | None:
    m = _NAMED.match(line) or _NUMBERED.match(line)
    return m.group("label").strip() if m else None


def _blocks(text: str) -> list[tuple[int, int]]:
    """Split into (start, end) blocks at blank lines and before numbered clauses."""
    blocks: list[tuple[int, int]] = []
    start = None
    pos = 0
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        line_start, pos = pos, pos + len(line)
        if not stripped:
            if start is not None:
                blocks.append((start, line_start))
                start = None
            continue
        starts_clause = bool(_NUMBERED.match(line) or _NAMED.match(line)) or _is_heading(line)
        if start is not None and starts_clause and not _SUBITEM.match(line):
            blocks.append((start, line_start))
            start = None
        if start is None:
            start = line_start
    if start is not None:
        blocks.append((start, len(text)))
    return blocks


def _trim(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _split_long(text: str, start: int, end: int) -> list[tuple[int, int]]:
    if end - start <= TARGET_MAX:
        return [(start, end)]
    pieces, cursor = [], start
    boundaries = [start + m.end() for m in _SENTENCE_END.finditer(text[start:end])] + [end]
    chunk_start = cursor
    last_ok = None
    for b in boundaries:
        if b - chunk_start > TARGET_MAX and last_ok and last_ok > chunk_start:
            pieces.append((chunk_start, last_ok))
            chunk_start = last_ok
        last_ok = b
    pieces.append((chunk_start, end))
    # A single sentence longer than TARGET_MAX: hard-split on whitespace.
    out = []
    for s, e in pieces:
        while e - s > TARGET_MAX * 1.5:
            cut = text.rfind(" ", s, s + TARGET_MAX) or s + TARGET_MAX
            cut = cut if cut > s else s + TARGET_MAX
            out.append((s, cut))
            s = cut
        out.append((s, e))
    return [_trim(text, s, e) for s, e in out if text[s:e].strip()]


def segment(text: str, pages: list[tuple[int, int, int]] | None = None) -> list[Segment]:
    pages = pages or []
    page_starts = [p[1] for p in pages]

    def page_at(offset: int) -> int | None:
        if not pages:
            return None
        i = bisect.bisect_right(page_starts, offset) - 1
        return pages[max(i, 0)][0]

    raw: list[dict] = []
    heading: str | None = None
    heading_label: str | None = None
    # Start of heading lines not yet attached to a segment. A heading stays part of the
    # text that follows it: "NO REFUNDS" looks like a heading, and is a term.
    pending: int | None = None
    for s, e in _blocks(text):
        s, e = _trim(text, s, e)
        if s >= e:
            continue
        block = text[s:e]
        first_line = block.split("\n", 1)[0]
        if "\n" not in block and _is_heading(block):
            heading, heading_label = block.strip(), _label_of(block)
            pending = s if pending is None else pending
            pending_end = e
            continue
        label = _label_of(first_line) or heading_label
        raw.append({"start": s if pending is None else pending, "end": e, "label": label, "heading": heading})
        pending = None
    if pending is not None:  # headings with nothing after them
        raw.append({"start": pending, "end": pending_end, "label": heading_label, "heading": heading})

    # Merge fragments forward (a short line rarely stands alone in meaning),
    # but never across a heading change.
    merged: list[dict] = []
    for blk in raw:
        prev = merged[-1] if merged else None
        distinct_clauses = (
            prev is not None
            and blk["label"] is not None
            and prev["label"] is not None
            and blk["label"] != prev["label"]
        )
        if (
            prev
            and not distinct_clauses  # 8.1 and 8.2 stay separately citable
            and prev["heading"] == blk["heading"]
            and (prev["end"] - prev["start"] < MIN_CHARS or blk["end"] - blk["start"] < 60)
            and blk["end"] - prev["start"] <= TARGET_MAX
        ):
            prev["end"] = blk["end"]
            prev["label"] = prev["label"] or blk["label"]
        else:
            merged.append(dict(blk))

    segments: list[Segment] = []
    for blk in merged:
        for s, e in _split_long(text, blk["start"], blk["end"]):
            segments.append(
                Segment(
                    ordinal=len(segments),
                    text=text[s:e],
                    char_start=s,
                    char_end=e,
                    page=page_at(s),
                    section_label=blk["label"],
                    heading=blk["heading"],
                )
            )

    # Material with no paragraph structure at all (OCR soup) still yields segments.
    if not segments and text.strip():
        s, e = _trim(text, 0, len(text))
        for ps, pe in _split_long(text, s, e):
            segments.append(Segment(len(segments), text[ps:pe], ps, pe, page_at(ps)))
    return segments
