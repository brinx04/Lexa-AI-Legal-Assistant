# backend/app/agents/nodes/detect.py
"""Stage 2 — detect legal signals across the WHOLE text (map over windows).

The old pipeline sent the full raw text in one prompt (unbounded) and then
ran risk detection on the model's *paraphrased* clauses, so "exact quotes"
were quotes of a summary. Here every window sees original text with segment
markers, and every signal must quote it verbatim."""
from concurrent.futures import ThreadPoolExecutor
import logging

from langchain_core.runnables import RunnableConfig

from app.agents.nodes.common import ctx
from app.agents.prompts import DETECT_SYSTEM
from app.agents.render import reader_phrase, render_segments, windows
from app.agents.schemas import SignalsOut
from app.agents.state import AgentState
from app.services.llm import LLMConfigError, LLMError, fence, generate_structured

logger = logging.getLogger("lexa.agents.detect")

MAX_PARALLEL = 4


def detect_node(state: AgentState, config: RunnableConfig) -> dict:
    usage, on_stage = ctx(config)
    on_stage("DETECTING")
    overview = state.get("overview") or {}
    system = DETECT_SYSTEM.replace("{reader}", reader_phrase(state.get("reader", ""), overview))
    context_line = ""
    if overview.get("material_kind") or overview.get("purpose"):
        context_line = f"Context: {overview.get('material_kind', '')} — {overview.get('purpose', '')}\n"

    batches = windows(state["segments"])

    def run(batch):
        first, last = batch[0]["ordinal"], batch[-1]["ordinal"]
        prompt = (
            f"{context_line}Extract legal signals from segments S{first}–S{last}. "
            "Return at most 15, the most consequential first.\n" + fence(render_segments(batch))
        )
        out, _ = generate_structured(prompt, SignalsOut, system=system, usage=usage)
        allowed = {s["ordinal"] for s in batch}
        # A segment number outside the window is a model error; keep the signal —
        # verification will search the whole document for the quote.
        return [sig.model_dump() | {"window": [first, last], "segment_in_window": sig.segment in allowed} for sig in out.signals]

    signals: list[dict] = []
    unread: list[list[int]] = []  # [first, last] segment of every part that failed
    with ThreadPoolExecutor(max_workers=MAX_PARALLEL) as pool:
        for batch, result in zip(batches, pool.map(lambda b: _safe(run, b), batches)):
            if result is None:
                unread.append([batch[0]["ordinal"], batch[-1]["ordinal"]])
            else:
                signals.extend(result)

    if len(unread) == len(batches):
        raise LLMError("Signal detection failed for every part of the document.")
    return {"signals": signals, "stats": {
        "windows": len(batches), "window_failures": len(unread), "unread_segments": unread, "raw_signals": len(signals),
    }}


def _safe(fn, arg):
    try:
        return fn(arg)
    except LLMConfigError:
        raise  # misconfiguration: stop the whole analysis, don't degrade
    except Exception as exc:  # one bad window must not sink the whole analysis
        logger.warning("[detect] window failed: %s", exc)
        return None
