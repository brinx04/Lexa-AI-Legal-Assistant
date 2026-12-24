# backend/app/agents/nodes/finalize.py
"""Stage 5 — assemble findings: attach assessments, score attention in code,
verify gap/contradiction quotes, order for reading. Pure apart from the
optional "further reading" lookup."""
import logging

from langchain_core.runnables import RunnableConfig

from app.agents.state import AgentState
from app.services.evidence import locate
from app.services.scoring import ATTENTION_ORDER, attention_level, clamp_dimensions, confidence_level

logger = logging.getLogger("lexa.agents.finalize")

_ATTR_KEYS = ("bound_party", "trigger", "action", "consequence", "deadline", "amount")


def _clean_list(values, limit: int = 5) -> list[str]:
    out = []
    for v in values or []:
        v = str(v).strip()
        if v and v not in out:
            out.append(v)
    return out[:limit]


def build_findings(verified: list[dict], assessments: dict[int, dict], gaps: list[dict], segment_texts: list[str],
                   stats: dict | None = None) -> list[dict]:
    findings: list[dict] = []
    index_map: dict[int, int] = {}

    for i, sig in enumerate(verified):
        a = assessments.get(i) or {}
        dims = clamp_dimensions(a.get("severity"))
        attrs = {k: sig[k] for k in _ATTR_KEYS if sig.get(k)}
        explanation = a.get("plain_explanation") or " ".join(
            x for x in (sig.get("action"), sig.get("consequence")) if x
        )
        index_map[i] = len(findings)
        findings.append({
            "category": sig["category"],
            "explicitness": sig["explicitness"],
            "title": sig["title"].strip(),
            "plain_explanation": explanation,
            "why_it_matters": a.get("why_it_matters", ""),
            "unclear": _clean_list(a.get("unclear")),
            "questions": _clean_list(a.get("questions"), 4),
            "attributes": attrs,
            # Not assessed means unknown, not harmless: ask the reader to look.
            "severity": dims if a else {},
            "attention": attention_level(dims, sig["category"], sig["explicitness"]) if a else "review",
            "confidence": confidence_level(a.get("confidence") or sig.get("confidence"), True, sig["explicitness"]),
            "legal_context": {"note": a.get("legal_note", ""), "references": []} if a.get("legal_note") else None,
            "_related_raw": a.get("related") or [],
            "_assessed": bool(a),
            "evidence": [{
                "segment_index": sig["segment_index"],
                "quote": sig["quote"],
                "quoted_range": sig.get("quoted_range"),
                "char_start": sig["char_start"],
                "char_end": sig["char_end"],
                "verified": True,
                "match_score": sig["match_score"],
            }],
        })

    dropped_gaps = 0
    for gap in gaps:
        category = "contradiction" if str(gap.get("category", "")).startswith("contra") else "missing_information"
        evidence, quoted = [], False
        for seg_key, quote_key in (("segment", "quote"), ("other_segment", "other_quote")):
            quote = (gap.get(quote_key) or "").strip()
            if not quote:
                continue
            quoted = True
            seg = gap.get(seg_key, -1)
            loc = locate(quote, segment_texts, hint_index=seg if isinstance(seg, int) and seg >= 0 else None)
            if loc.verified:
                evidence.append({
                    "segment_index": loc.segment_index,
                    "quote": loc.text, "quoted_range": loc.quoted, "char_start": loc.char_start,
                    "char_end": loc.char_end, "verified": True, "match_score": loc.score,
                })
        # A contradiction is a claim about two passages: without both, drop it.
        # Anything else that quotes the text must quote something that is there.
        if (category == "contradiction" and len(evidence) < 2) or (quoted and not evidence):
            dropped_gaps += 1
            continue
        explicitness = "stated" if category == "contradiction" else "absent"
        dims = clamp_dimensions(gap.get("severity"))
        findings.append({
            "category": category,
            "explicitness": explicitness,
            "title": str(gap.get("title", "")).strip() or "Unstated detail",
            "plain_explanation": gap.get("plain_explanation", ""),
            "why_it_matters": gap.get("why_it_matters", ""),
            "unclear": [],
            "questions": _clean_list(gap.get("questions"), 4),
            "attributes": {},
            "severity": dims,
            "attention": attention_level(dims, category, explicitness),
            "confidence": confidence_level(gap.get("confidence"), bool(evidence), explicitness),
            "legal_context": None,
            "_related_raw": [],
            "_assessed": True,
            "evidence": evidence,
        })

    if stats is not None:
        stats["dropped_gaps"] = dropped_gaps

    # Reading order: what needs attention first, then where it appears in the text.
    def position(f):
        ev = f["evidence"][0] if f["evidence"] else None
        return (ev["segment_index"], ev["char_start"] or 0) if ev else (10**9, 0)

    order = sorted(range(len(findings)), key=lambda k: (ATTENTION_ORDER[findings[k]["attention"]], position(findings[k])))
    new_pos = {old: new for new, old in enumerate(order)}
    result = []
    for new, old in enumerate(order):
        f = findings[old]
        related = []
        for rel in f.pop("_related_raw"):
            target = index_map.get(rel.get("index")) if isinstance(rel, dict) else None
            if target is not None and target != old:
                related.append({"ordinal": new_pos[target], "relation": rel.get("relation") or "same_topic"})
        f["related"] = related
        f["ordinal"] = new
        result.append(f)
    return result


def _further_reading(findings: list[dict], limit: int = 4) -> None:
    """Optional Indian Kanoon lookup for high-attention findings, clearly
    labelled as unverified related reading — never as a citation."""
    from app.services.kanoon_api import kanoon_enabled, search_indian_case_law

    if not kanoon_enabled():
        return
    for f in [f for f in findings if f["attention"] == "high"][:limit]:
        results = search_indian_case_law(f"{f['title']} {f['category'].replace('_', ' ')}", max_results=2)
        if results:
            ctx_ = f["legal_context"] or {"note": "", "references": []}
            ctx_["references"] = [
                {"title": r["title"], "url": r["url"], "source": "Indian Kanoon", "verified": False} for r in results
            ]
            f["legal_context"] = ctx_


def finalize_node(state: AgentState, config: RunnableConfig) -> dict:
    texts = [s["text"] for s in state["segments"]]
    gap_stats: dict = {}
    findings = build_findings(
        state.get("verified", []), state.get("assessments", {}), state.get("gaps", []), texts, gap_stats
    )
    try:
        _further_reading(findings)
    except Exception as exc:  # enrichment is optional
        logger.warning("[finalize] further reading lookup failed: %s", exc)
    stats = {
        **(state.get("stats") or {}),
        **gap_stats,
        "findings": len(findings),
        "overview_failed": bool((state.get("overview") or {}).get("error")),
        "gaps_failed": bool(state.get("gaps_failed")),
        "unassessed": sum(1 for f in findings if not f.pop("_assessed")),
        "by_attention": {k: sum(1 for f in findings if f["attention"] == k) for k in ATTENTION_ORDER},
    }
    return {"findings": findings, "stats": stats}
