# backend/app/agents/nodes/assess.py
"""Stage 4a — assess each verified signal: consequences, what's unclear, what
to ask, and independent severity dimensions (scored into attention by code)."""
from concurrent.futures import ThreadPoolExecutor
import json
import logging

from langchain_core.runnables import RunnableConfig

from app.agents.nodes.common import ctx
from app.agents.prompts import ASSESS_SYSTEM
from app.agents.render import reader_phrase, segment_marker
from app.agents.schemas import AssessOut
from app.agents.state import AgentState
from app.services.llm import LLMConfigError, fence, generate_structured

logger = logging.getLogger("lexa.agents.assess")

BATCH = 18


def _signal_line(i: int, s: dict) -> dict:
    return {
        "index": i,
        "category": s["category"],
        "explicitness": s["explicitness"],
        "title": s["title"],
        "segment": s["segment_index"],
        "quote": s["quote"],
        **{k: s[k] for k in ("bound_party", "trigger", "action", "consequence", "deadline", "amount") if s.get(k)},
    }


def assess_node(state: AgentState, config: RunnableConfig) -> dict:
    usage, on_stage = ctx(config)
    on_stage("ASSESSING")
    verified = state.get("verified", [])
    if not verified:
        return {"assessments": {}}

    overview = state.get("overview") or {}
    system = ASSESS_SYSTEM.replace("{reader}", reader_phrase(state.get("reader", ""), overview))
    segments = state["segments"]
    all_titles = [f"{i}: [{s['category']}] {s['title']}" for i, s in enumerate(verified)]

    def run(start: int) -> dict[int, dict]:
        batch = list(enumerate(verified))[start : start + BATCH]
        # Give the assessor the full surrounding segment, not just the quote —
        # conditions and exceptions usually sit right next to the obligation.
        seg_ids = sorted({s["segment_index"] for _, s in batch})
        context = "\n\n".join(f"{segment_marker(segments[i])}\n{segments[i]['text']}" for i in seg_ids)
        prompt = (
            f"Material: {overview.get('material_kind', 'unknown')}. Summary: {overview.get('summary', '')[:1200]}\n\n"
            f"All signals found (for `related`):\n" + "\n".join(all_titles) + "\n\n"
            f"Assess these signals (return one assessment per index):\n"
            + json.dumps([_signal_line(i, s) for i, s in batch], ensure_ascii=False, indent=1)
            + "\n\nSurrounding text:\n" + fence(context)
        )
        out, _ = generate_structured(prompt, AssessOut, system=system, usage=usage)
        valid = {i for i, _ in batch}
        return {a.index: a.model_dump() for a in out.assessments if a.index in valid}

    assessments: dict[int, dict] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for result in pool.map(lambda s: _safe(run, s), range(0, len(verified), BATCH)):
            assessments.update(result or {})
    return {"assessments": assessments}


def _safe(fn, arg):
    try:
        return fn(arg)
    except LLMConfigError:
        raise  # misconfiguration: stop the whole analysis, don't degrade
    except Exception as exc:
        logger.warning("[assess] batch failed, findings fall back to defaults: %s", exc)
        return None
