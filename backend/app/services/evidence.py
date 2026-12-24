# backend/app/services/evidence.py
"""
Evidence verification — deterministic, no LLM.

Every finding the model proposes must quote the source. Here we check that the
quote exists: exactly, after normalising whitespace, quotes and dashes, or as a
near match that differs only by typing or scanning noise.

"Near" is judged word by word, not by overall similarity. In a long sentence,
"30 days" and "90 days", or "shall" and "shall not", are 95% similar and mean
opposite things. A near match is refused when a number, a negation, a condition
or a party differs. Callers show the matched source text, never the model's
wording, so even an accepted near match displays what the document says.

A quote can also be exact and still mislead, because of what was left out:
"be entitled to a refund" out of "shall not be entitled to a refund". So when the
rest of the sentence holds a negation or a condition, the whole sentence is shown.
"""
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
import re

_TRANSLATE = str.maketrans({
    "“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "‚": "'",
    "–": "-", "—": "-", "‑": "-", " ": " ", "…": "...",
})

FUZZY_ACCEPT = 0.86   # overall similarity needed before the word-level checks
WORD_SIMILAR = 0.8    # "writen" / "written"
_CANDIDATES = 3       # best-looking places in a segment to compare in detail

_SYMBOLS = {"₹": "rs", "$": "usd", "€": "eur", "£": "gbp", "%": "percent"}
_NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
_NEGATIVE_PREFIXES = {"non", "un", "in", "im", "ir", "il", "dis"}
# Words that turn a commitment around. Words mapped to the same value are interchangeable.
_CRITICAL = {
    **{w: w for w in (
        "no", "never", "none", "nor", "neither", "without", "unless", "except", "until", "only", "if", "subject",
        "should", "before", "after", "least", "most", "more", "less", "minimum", "maximum", "or",
    )},
    "not": "not", "cannot": "not",
    "shall": "must", "must": "must", "will": "must",
    "may": "may", "can": "may",
}
# Words the model may add without changing what is claimed.
_FILLER = {
    "the", "a", "an", "of", "to", "and", "in", "on", "for", "by", "is", "are", "be", "that", "this", "such",
    "your", "our", "their", "its", "with", "at", "as",
}


@dataclass
class Located:
    segment_index: int | None
    char_start: int | None
    char_end: int | None
    verified: bool
    score: float
    text: str = ""                              # what to show the reader; always the document's words
    quoted: tuple[int, int] | None = None       # the part the model quoted, before widening


@dataclass
class _Word:
    text: str    # lower-cased, symbols spelled out, punctuation removed
    start: int   # offsets into the original text
    end: int


# Cached: every quote is checked against the same segments.
@lru_cache(maxsize=2048)
def _normalize_with_map(text: str) -> tuple[str, list[int]]:
    """Lower-cased, whitespace-collapsed text plus a map back to original offsets.

    One character can become several ("…" → "...", "İ".lower()), so the map is
    built from the original characters, not from the converted text.
    """
    out, mapping = [], []
    prev_space = True
    for i, original in enumerate(text):
        for ch in original.translate(_TRANSLATE).lower():
            if ch.isspace():
                if prev_space:
                    continue
                ch = " "
            out.append(ch)
            mapping.append(i)
            prev_space = ch == " "
    if out and out[-1] == " ":
        out.pop()
        mapping.pop()
    return "".join(out), mapping


def _clean_quote(quote: str) -> str:
    q = quote.strip().strip('"“”\'‘’').strip()
    q = re.sub(r"^(\.\.\.|…)\s*|\s*(\.\.\.|…)$", "", q)
    return q


# ── exact ────────────────────────────────────────────────────────────────────
def _cuts_a_word(text: str, start: int, end: int) -> bool:
    """True if [start, end) begins or ends inside a word or a number.

    "5,000" is inside "15,000", and "25,000" is inside "1,25,000".
    """
    before, after = text[:start], text[end:]
    if text[start].isalnum() and re.search(r"\w$", before):
        return True
    if text[end - 1].isalnum() and re.match(r"\w", after):
        return True
    return bool(
        (text[start].isdigit() and re.search(r"\d[.,]$", before))
        or (text[end - 1].isdigit() and re.match(r"[.,]\d", after))
    )


def _find_exact(norm_seg: str, norm_q: str) -> int:
    idx = norm_seg.find(norm_q)
    while idx >= 0 and _cuts_a_word(norm_seg, idx, idx + len(norm_q)):
        idx = norm_seg.find(norm_q, idx + 1)
    return idx


# ── near ─────────────────────────────────────────────────────────────────────
@lru_cache(maxsize=2048)
def _words(text: str) -> list[_Word]:
    out = []
    for m in re.finditer(r"\S+", text):
        raw = m.group().translate(_TRANSLATE).lower()
        for symbol, name in _SYMBOLS.items():
            raw = raw.replace(symbol, name)
        word = re.sub(r"[^\w]", "", raw)
        if word:
            out.append(_Word(word, m.start(), m.end()))
    return out


def _critical(words: list[str]) -> Counter:
    found = Counter(_CRITICAL[w] for w in words if w in _CRITICAL)
    found["not"] += sum(w.endswith("nt") and w[:-2] in {"do", "does", "did", "wo", "ca", "is", "are", "was", "should", "would", "could", "must"} for w in words)
    return +found


def _numbers(text: str) -> list[str]:
    return [n.replace(",", "") for n in _NUMBER.findall(text)]


def _same_word(a: str, b: str) -> bool:
    """Could `b` be a mistyped or badly scanned `a`, rather than another word?"""
    if a == b:
        return True
    long, short = (a, b) if len(a) >= len(b) else (b, a)
    if long.endswith(short) and long[: -len(short)] in _NEGATIVE_PREFIXES:
        return False                                  # refundable / non-refundable
    x, y = a.removesuffix("s"), b.removesuffix("s")
    if x[:-2] == y[:-2] and {x[-2:] == "ee", y[-2:] == "ee"} == {True, False}:
        return False                                  # employer / employee, lessor / lessee
    return SequenceMatcher(None, a, b, autojunk=False).ratio() >= WORD_SIMILAR


def _compare(source: list[_Word], quote: list[str]) -> tuple[int, int, float] | None:
    """Align the quote inside a slightly larger stretch of source words.

    Returns (first word, last word, similarity), or None if the meaning differs.
    """
    src = [w.text for w in source]
    ops = SequenceMatcher(None, src, quote, autojunk=False).get_opcodes()
    # The stretch has spare words on both sides: trim to what the quote covers.
    first, last = 0, len(src)
    if ops[0][0] == "delete":
        first = ops[0][2]
        ops = ops[1:]
    elif ops[0][0] == "replace":
        tag, i1, i2, j1, j2 = ops[0]
        first = max(i1, i2 - (j2 - j1))
        ops[0] = (tag, first, i2, j1, j2)
    if ops and ops[-1][0] == "delete":
        last = ops[-1][1]
        ops = ops[:-1]
    elif ops and ops[-1][0] == "replace":
        tag, i1, i2, j1, j2 = ops[-1]
        last = min(i2, i1 + (j2 - j1))
        ops[-1] = (tag, i1, last, j1, j2)
    if first >= last:
        return None

    for tag, i1, i2, j1, j2 in ops:
        if tag == "insert" and not all(w in _FILLER for w in quote[j1:j2]):
            return None
        if tag == "replace" and not _same_word("".join(src[i1:i2]), "".join(quote[j1:j2])):
            return None
    if _critical(src[first:last]) != _critical(quote):
        return None
    ratio = SequenceMatcher(None, " ".join(src[first:last]), " ".join(quote), autojunk=False).ratio()
    return (first, last - 1, ratio) if ratio >= FUZZY_ACCEPT else None


def _find_near(segment_text: str, quote: str) -> tuple[int, int, float] | None:
    source, wanted = _words(segment_text), [w.text for w in _words(quote)]
    n = len(wanted)
    if n < 4 or not source:
        return None

    # Rank windows by how many words they share with the quote, then compare only the best few.
    need = Counter(wanted)
    have: Counter = Counter()
    count, shared = 0, []
    for i, word in enumerate(source):
        have[word.text] += 1
        count += have[word.text] <= need[word.text]
        if i >= n:
            gone = source[i - n].text
            count -= have[gone] <= need[gone]
            have[gone] -= 1
        if i >= n - 1 or i == len(source) - 1:
            shared.append((count, -max(0, i - n + 1)))
    best = None
    for count, neg_start in sorted(shared, reverse=True)[:_CANDIDATES]:
        if count < n * 0.6:
            break
        lo, hi = max(0, -neg_start - 3), min(len(source), -neg_start + n + 3)
        hit = _compare(source[lo:hi], wanted)
        if not hit:
            continue
        start, end = source[lo + hit[0]].start, source[lo + hit[1]].end
        if _numbers(segment_text[start:end]) != _numbers(quote):
            continue
        if best is None or hit[2] > best[2]:
            best = (start, end, hit[2])
    if best is None:
        return None
    # Words carry their punctuation: drop what surrounds the passage, keep what is inside it.
    start, end, score = best
    end = start + len(segment_text[start:end].rstrip(".,;:!?\"'”’"))
    start += len(segment_text[start:end]) - len(segment_text[start:end].lstrip("\"'“‘("))
    return start, end, round(min(score, 0.999), 3)   # 1.0 is reserved for exact matches


def _locate_in(segment_text: str, quote: str) -> tuple[int, int, float] | None:
    norm_seg, mapping = _normalize_with_map(segment_text)
    norm_q, _ = _normalize_with_map(quote)
    if not norm_q or not norm_seg:
        return None

    idx = _find_exact(norm_seg, norm_q)
    if idx >= 0:
        return mapping[idx], mapping[idx + len(norm_q) - 1] + 1, 1.0

    # Quotes stitched with an ellipsis: every piece must exist, in order.
    if "..." in norm_q:
        pieces = [p.strip() for p in norm_q.split("...") if p.strip()]
        if len(pieces) < 2 or max(map(len, pieces)) < 15:
            return None
        start, pos = None, 0
        for piece in pieces:
            hit = _locate_in(segment_text[pos:], piece)
            if not hit:
                return None
            start = pos + hit[0] if start is None else start
            pos += hit[1]
        return start, pos, 0.95

    return _find_near(segment_text, quote)


# ── what was left out ─────────────────────────────────────────────────────────
# Outside the quote but in its sentence, these can turn its meaning around.
_TURNS = re.compile(
    r"\b(?:no|not|never|none|nor|neither|nobody|nothing|cannot|without|unless|until|except|excepting|excluding|excludes?|only|if"
    r"|subject to|provided(?: however)?,? that|providing that|notwithstanding)\b|n['’]t\b",
    re.IGNORECASE,
)
_NEGATIVE_START = re.compile(r"\b(?:non|un|in|dis)[-‑]$", re.IGNORECASE)   # "non-" before "refundable"
_STOP = re.compile(r"[.!?][\"”’')\]]*\s+(?=[\"“‘'(\[]*[^\W_a-z])")          # ". " and then a capital or a number
# A full stop after these doesn't end a sentence. Missing one only shows too much; a wrong stop hides a "not".
_ABBREVIATIONS = {
    "rs", "no", "nos", "mr", "mrs", "ms", "dr", "ltd", "pvt", "inc", "co", "corp", "llc", "vs", "etc", "art", "sec", "cl", "para",
    "st", "approx", "viz", "e.g", "i.e", "u.s", "dept", "govt", "ex", "fig", "pp", "vol",
}
_OPEN_END = re.compile(r"(?:[:;,\-–—]|\b(?:and|or|but))$", re.IGNORECASE)   # a segment that stops mid-sentence
_LEAD_IN_SEGMENTS = 12                                                     # how far back a list may have started


def _sentence_around(text: str, start: int, end: int) -> tuple[int, int]:
    first, last = 0, len(text)
    for m in _STOP.finditer(text):
        word = re.search(r"\S*$", text[: m.start()]).group().lstrip("([\"“'").lower()
        if m.group()[0] == "." and (word in _ABBREVIATIONS or len(word) == 1 or word.replace(".", "").isdigit()):
            continue
        if m.end() <= start:
            first = m.end()
        elif m.end() >= end:
            last = max(end, m.start() + len(m.group().rstrip()))
            break
    return first, last


def _with_context(segments: list[str], i: int, start: int, end: int) -> tuple[int, int, str]:
    """Widen [start, end) to its sentence if what was left out changes the meaning."""
    text = segments[i]
    first, last = _sentence_around(text, start, end)
    first += len(text[first:start]) - len(text[first:start].lstrip())
    last -= len(text[end:last]) - len(text[end:last].rstrip())

    # "The tenant shall not:" / "8.1 assign the lease;" can be separate segments.
    lead: list[str] = []
    if first == 0:
        for n in range(i - 1, max(-1, i - 1 - _LEAD_IN_SEGMENTS), -1):
            before = segments[n].rstrip()
            if not (_OPEN_END.search(before) or text[:1].islower()):
                break
            begin = _sentence_around(before, len(before), len(before))[0]
            lead.insert(0, before[begin:].strip())
            if begin:
                break
        while lead and not _TURNS.search(lead[0]):   # keep the list from where it turns
            lead.pop(0)
    tail = ""
    if last == len(text.rstrip()) and i + 1 < len(segments) and not text.rstrip().endswith((".", "!", "?")):
        following = segments[i + 1].lstrip()
        if following[:1].islower() or _TURNS.match(following):
            tail = following[: _sentence_around(following, 0, 1)[1]].strip()
            tail = tail if _TURNS.search(tail) else ""

    if lead or _TURNS.search(text[first:start]) or _NEGATIVE_START.search(text[:start]):
        start = first
    if tail or _TURNS.search(text[end:last]):
        end = last
    if lead and len(lead) > 1:
        lead = lead[:1]   # the items between the start of the list and this one don't matter
    return start, end, " … ".join([*lead, text[start:end], *([tail] if tail else [])])


def locate(quote: str, segments: list[str], hint_index: int | None = None) -> Located:
    """Find `quote` in the hinted segment first, then anywhere in the document."""
    q = _clean_quote(quote or "")
    if len(q) < 4:
        return Located(None, None, None, False, 0.0)

    order = list(range(len(segments)))
    if hint_index is not None and 0 <= hint_index < len(segments):
        # Hinted segment, then its neighbours (quotes often straddle a boundary), then the rest.
        near = [hint_index, hint_index - 1, hint_index + 1]
        order = [i for i in near if 0 <= i < len(segments)] + [i for i in order if i not in near]

    best: Located | None = None
    for i in order:
        hit = _locate_in(segments[i], q)
        if hit:
            start, end, shown = _with_context(segments, i, hit[0], hit[1])
            loc = Located(i, start, end, True, hit[2], shown, (hit[0], hit[1]))
            if hit[2] == 1.0:
                return loc
            if best is None or loc.score > best.score:
                best = loc
    return best or Located(hint_index, None, None, False, 0.0)
