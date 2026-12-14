# backend/app/agents/render.py
"""Rendering helpers shared by pipeline stages (pure functions)."""
from app.agents.state import SegmentView

WINDOW_CHARS = 14_000


def segment_marker(seg: SegmentView) -> str:
    bits = [f"S{seg['ordinal']}"]
    if seg.get("page"):
        bits.append(f"p.{seg['page']}")
    if seg.get("section_label"):
        bits.append(f"§{seg['section_label']}")
    if seg.get("heading"):
        bits.append(str(seg["heading"])[:80])
    return "[" + " | ".join(bits) + "]"


def render_segments(segments: list[SegmentView], max_chars: int | None = None) -> str:
    out, used = [], 0
    for seg in segments:
        block = f"{segment_marker(seg)}\n{seg['text']}"
        if max_chars is not None and used + len(block) > max_chars:
            out.append(f"[… {len(segments) - len(out)} more segments omitted for length …]")
            break
        out.append(block)
        used += len(block) + 2
    return "\n\n".join(out)


def windows(segments: list[SegmentView], budget: int = WINDOW_CHARS) -> list[list[SegmentView]]:
    """Pack consecutive segments into windows of roughly `budget` characters."""
    result: list[list[SegmentView]] = []
    current: list[SegmentView] = []
    size = 0
    for seg in segments:
        n = len(seg["text"]) + 60
        if current and size + n > budget:
            result.append(current)
            current, size = [], 0
        current.append(seg)
        size += n
    if current:
        result.append(current)
    return result


def outline(segments: list[SegmentView], limit: int = 120) -> str:
    """Headings / section labels only — a cheap map of a long document."""
    seen, lines = set(), []
    for seg in segments:
        key = (seg.get("section_label"), seg.get("heading"))
        if key == (None, None) or key in seen:
            continue
        seen.add(key)
        lines.append(f"S{seg['ordinal']}: {seg.get('section_label') or ''} {seg.get('heading') or ''}".strip())
        if len(lines) >= limit:
            break
    return "\n".join(lines)


def reader_phrase(reader: str, overview: dict | None) -> str:
    if reader.strip():
        return f"the reader, who describes themselves as: {reader.strip()[:200]}"
    guess = (overview or {}).get("reader_position") or ""
    return f"the reader (most likely {guess})" if guess else "the person who would be agreeing to or bound by this material"
