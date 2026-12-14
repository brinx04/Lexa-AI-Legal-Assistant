# backend/app/services/evidence.py
"""
Evidence verification — deterministic, no LLM.

Every finding the model proposes must quote the source. Here we check that the
quote actually exists: exactly, after normalising whitespace/quotes/dashes, or
— failing that — as a close fuzzy match. A quote that cannot be located is
marked unverified, and the finding's confidence is lowered accordingly. This is
the single most important guard against hallucinated findings.
"""
from dataclasses import dataclass
from difflib import SequenceMatcher
import re

_TRANSLATE = str.maketrans({
    "“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "‚": "'",
    "–": "-", "—": "-", "‑": "-", " ": " ", "…": "...",
})

FUZZY_ACCEPT = 0.86   # ratio needed to accept a fuzzy match as verified


@dataclass
class Located:
    segment_index: int | None
    char_start: int | None
    char_end: int | None
    verified: bool
    score: float


def _normalize_with_map(text: str) -> tuple[str, list[int]]:
    """Lower-cased, whitespace-collapsed text plus a map back to original offsets."""
    out, mapping = [], []
    prev_space = True
    for i, ch in enumerate(text.translate(_TRANSLATE)):
        if ch.isspace():
            if prev_space:
                continue
            out.append(" ")
            mapping.append(i)
            prev_space = True
        else:
            out.append(ch.lower())
            mapping.append(i)
            prev_space = False
    if out and out[-1] == " ":
        out.pop()
        mapping.pop()
    return "".join(out), mapping


def _clean_quote(quote: str) -> str:
    q = quote.strip().strip('"“”\'‘’').strip()
    q = re.sub(r"^(\.\.\.|…)\s*|\s*(\.\.\.|…)$", "", q)
    return q


def _locate_in(segment_text: str, quote: str) -> tuple[int, int, float] | None:
    norm_seg, mapping = _normalize_with_map(segment_text)
    norm_q, _ = _normalize_with_map(quote)
    if not norm_q or not norm_seg:
        return None

    idx = norm_seg.find(norm_q)
    if idx >= 0:
        return mapping[idx], mapping[idx + len(norm_q) - 1] + 1, 1.0

    # Quotes stitched with an ellipsis: locate the longest piece.
    if "..." in norm_q:
        pieces = sorted((p.strip() for p in norm_q.split("...")), key=len, reverse=True)
        if pieces and len(pieces[0]) >= 25:
            hit = _locate_in(segment_text, pieces[0])
            if hit:
                return hit[0], hit[1], 0.95

    # Fuzzy: slide a window the length of the quote over the segment.
    if len(norm_q) < 20:
        return None
    best = (0.0, 0, 0)
    matcher = SequenceMatcher(autojunk=False)
    matcher.set_seq2(norm_q)
    window = len(norm_q)
    step = max(1, window // 8)
    for start in range(0, max(1, len(norm_seg) - window + 1), step):
        cand = norm_seg[start : start + window]
        matcher.set_seq1(cand)
        if matcher.real_quick_ratio() < FUZZY_ACCEPT or matcher.quick_ratio() < FUZZY_ACCEPT:
            continue
        r = matcher.ratio()
        if r > best[0]:
            best = (r, start, start + window)
    if best[0] >= FUZZY_ACCEPT:
        s, e = best[1], min(best[2], len(mapping)) - 1
        return mapping[s], mapping[e] + 1, round(best[0], 3)
    return None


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
            loc = Located(i, hit[0], hit[1], True, hit[2])
            if hit[2] == 1.0:
                return loc
            if best is None or loc.score > best.score:
                best = loc
    return best or Located(hint_index, None, None, False, 0.0)
