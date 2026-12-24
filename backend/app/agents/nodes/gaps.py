# backend/app/agents/nodes/gaps.py
"""Stage 4b — what's missing or contradictory across the whole material.
Runs in parallel with `assess`."""
import logging

from langchain_core.runnables import RunnableConfig

from app.agents.nodes.common import ctx
from app.agents.prompts import GAPS_SYSTEM
from app.agents.render import outline, render_segments
from app.agents.schemas import GapsOut
from app.agents.state import AgentState
from app.services.llm import LLMConfigError, fence, generate_structured

logger = logging.getLogger("lexa.agents.gaps")

_FULL_TEXT_LIMIT = 60_000


def gaps_node(state: AgentState, config: RunnableConfig) -> dict:
    usage, _ = ctx(config)
    overview = state.get("overview") or {}
    segments = state["segments"]
    total = sum(len(s["text"]) for s in segments)
    material = render_segments(segments) if total <= _FULL_TEXT_LIMIT else (
        "Outline:\n" + outline(segments) + "\n\n" + render_segments(segments, max_chars=_FULL_TEXT_LIMIT)
    )
    signals = "\n".join(
        f"- S{s['segment_index']} [{s['category']}] {s['title']}" for s in state.get("verified", [])
    ) or "(none)"
    referenced = ", ".join(overview.get("referenced_documents") or []) or "none noted"

    prompt = (
        f"Overview: {overview.get('material_kind', '')} — {overview.get('summary', '')[:1500]}\n"
        f"Documents referenced but not provided: {referenced}\n\n"
        f"Signals already found:\n{signals}\n\n" + fence(material)
    )
    try:
        out, _ = generate_structured(prompt, GapsOut, system=GAPS_SYSTEM, usage=usage)
        return {"gaps": [g.model_dump() for g in out.gaps[:8]]}
    except LLMConfigError:
        raise  # misconfiguration: stop the whole analysis, don't degrade
    except Exception as exc:
        logger.warning("[gaps] failed, continuing without gap analysis: %s", exc)
        return {"gaps": [], "gaps_failed": True}
