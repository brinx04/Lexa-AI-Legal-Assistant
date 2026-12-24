# backend/app/agents/state.py
from typing import Any, TypedDict


class SegmentView(TypedDict, total=False):
    ordinal: int
    text: str
    page: int | None
    section_label: str | None
    heading: str | None


class AgentState(TypedDict, total=False):
    """
    State threaded through the LangGraph pipeline.

        understand → detect → verify ─┬─ assess ─┬─ finalize
                                      └─ gaps ───┘

    Classification is *context*, not a gate: the `overview` informs later
    stages but never restricts what kinds of signal can be found.
    """
    document_id: str
    reader: str                       # perspective supplied by the user, may be empty
    segments: list[SegmentView]

    overview: dict[str, Any]          # understand
    signals: list[dict[str, Any]]     # detect (raw, from all windows)
    verified: list[dict[str, Any]]    # verify (located, deduplicated)
    assessments: dict[int, dict]      # assess, keyed by verified index
    gaps: list[dict[str, Any]]        # gaps
    gaps_failed: bool                 # gaps (LangGraph drops keys not declared here)
    findings: list[dict[str, Any]]    # finalize
    stats: dict[str, Any]
