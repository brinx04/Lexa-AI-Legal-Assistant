# backend/app/agents/nodes/understand.py
"""Stage 1 — understand the material: what it is, who is involved, key terms.

Replaces the old 4-way classifier (RENTAL / NDA / EMPLOYMENT / GENERIC) that
looked only at the first 4,000 characters and then steered the whole analysis.
Here the output is descriptive context, never a gate."""
import logging

from langchain_core.runnables import RunnableConfig

from app.agents.nodes.common import ctx
from app.agents.prompts import CONTEXT_SYSTEM
from app.agents.render import outline, render_segments
from app.agents.schemas import ContextOut
from app.agents.state import AgentState
from app.services.llm import LLMConfigError, fence, generate_structured

logger = logging.getLogger("lexa.agents.understand")

_FULL_TEXT_LIMIT = 30_000


def understand_node(state: AgentState, config: RunnableConfig) -> dict:
    usage, on_stage = ctx(config)
    on_stage("UNDERSTANDING")
    segments = state["segments"]
    total = sum(len(s["text"]) for s in segments)

    if total <= _FULL_TEXT_LIMIT:
        material = render_segments(segments)
        note = ""
    else:
        material = render_segments(segments, max_chars=20_000)
        note = f"\nThe material is long ({total:,} characters). Outline of the rest:\n{outline(segments)}\n"

    reader = state.get("reader", "").strip()
    prompt = (
        "Establish context for the material below.\n"
        + (f"The reader says about themselves: \"{reader[:200]}\"\n" if reader else "")
        + "Cite segment numbers for key dates and amounts.\n"
        + note
        + fence(material)
    )
    try:
        out, _model = generate_structured(prompt, ContextOut, system=CONTEXT_SYSTEM, usage=usage)
        overview = out.model_dump()
    except LLMConfigError:
        raise  # misconfiguration: stop the whole analysis, don't degrade
    except Exception as exc:  # context is helpful, not essential — continue without it
        logger.warning("[understand] failed, continuing without overview: %s", exc)
        overview = {"summary": "", "material_kind": "", "parties": [], "error": "context_unavailable"}
    return {"overview": overview}
