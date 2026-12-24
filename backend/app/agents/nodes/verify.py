# backend/app/agents/nodes/verify.py
"""Stage 3 — verify evidence (deterministic) and de-duplicate.

A signal survives only if its quote is actually found in the source. Signals
the model "remembered" but cannot be located are dropped and counted, never
shown to the user."""
from difflib import SequenceMatcher

from langchain_core.runnables import RunnableConfig

from app.agents.nodes.common import ctx
from app.agents.state import AgentState
from app.services.evidence import locate
from app.services.taxonomy import normalize_category


def _similar(a: str, b: str) -> bool:
    return SequenceMatcher(None, a.lower(), b.lower()).ratio() > 0.82


def _overlaps(a: dict, b: dict) -> bool:
    if a["segment_index"] != b["segment_index"] or a["char_start"] is None or b["char_start"] is None:
        return False
    # Compare what the model quoted: shown quotes can share a whole sentence and still be about two things.
    (a1, a2), (b1, b2) = a["quoted_range"], b["quoted_range"]
    return a1 < b2 and b1 < a2


def verify_signals(signals: list[dict], segment_texts: list[str]) -> tuple[list[dict], dict]:
    kept: list[dict] = []
    dropped = 0
    fuzzy = 0
    for sig in signals:
        loc = locate(sig.get("quote", ""), segment_texts, hint_index=sig.get("segment"))
        if not loc.verified:
            dropped += 1
            continue
        if loc.score < 1.0:
            fuzzy += 1
        item = dict(sig)
        item["category"] = normalize_category(sig.get("category"))
        item["explicitness"] = "implied" if str(sig.get("explicitness", "")).lower().startswith("impl") else "stated"
        item.update(
            quote=loc.text,  # the source, not the model
            quoted_range=loc.quoted,
            segment_index=loc.segment_index,
            char_start=loc.char_start,
            char_end=loc.char_end,
            match_score=loc.score,
            verified=True,
        )

        duplicate = next(
            (
                k for k in kept
                if k["category"] == item["category"]
                and (
                    _overlaps(k, item)
                    # Same title only counts as a repeat when it's about the same place;
                    # two "late fee" clauses in different sections are both real.
                    or (abs(k["segment_index"] - item["segment_index"]) <= 1 and _similar(k["title"], item["title"]))
                )
            ),
            None,
        )
        if duplicate:
            # Keep the more confident reading; overlapping windows produce repeats.
            rank = {"high": 2, "medium": 1, "low": 0}
            if rank.get(item.get("confidence", "medium"), 1) > rank.get(duplicate.get("confidence", "medium"), 1):
                kept[kept.index(duplicate)] = item
            continue
        kept.append(item)

    kept.sort(key=lambda s: (s["segment_index"], s["char_start"] or 0))
    return kept, {"verified_signals": len(kept), "dropped_unverified": dropped, "fuzzy_matches": fuzzy}


def verify_node(state: AgentState, config: RunnableConfig) -> dict:
    _usage, on_stage = ctx(config)
    on_stage("VERIFYING")
    texts = [s["text"] for s in state["segments"]]
    verified, stats = verify_signals(state.get("signals", []), texts)
    return {"verified": verified, "stats": {**(state.get("stats") or {}), **stats}}
