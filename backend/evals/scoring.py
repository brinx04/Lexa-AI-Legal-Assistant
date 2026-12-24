"""
Compare a reading with what a case says should be found. No model calls, no database.

An expected item is found when a finding quotes the passage it points to:
  quote_contains   words the quote must contain (or be part of)
  passages         stretches of the document, any one of which must overlap with the quote

  passage_recall   found, whatever Lexa called it
  recall           found, and filed under one of the allowed categories
  false_alarms     high-attention findings beyond the case's `max_high`; None if the case doesn't set one
  dropped          share of what the model proposed that was thrown away because the quote isn't in the text
"""


def norm(s: str) -> str:
    return " ".join(s.lower().replace("’", "'").replace("“", '"').replace("”", '"').split())


def _span(text: str, part: str) -> tuple[int, int] | None:
    start = text.find(part)
    return None if start < 0 else (start, start + len(part))


def _points_to(item: dict, quote: str, text: str) -> bool:
    if "quote_contains" in item:
        want = norm(item["quote_contains"])
        return want in quote or (len(quote) > 8 and quote in want)
    q = _span(text, quote)
    for passage in item["passages"]:
        p = _span(text, norm(passage))
        if q and p:
            shared = min(q[1], p[1]) - max(q[0], p[0])
            # Touching at the edge doesn't count: half of the shorter one, or a good sentence of it.
            if shared >= min(80, (q[1] - q[0]) / 2, (p[1] - p[0]) / 2) and shared > 8:
                return True
    return False


def score(case: dict, findings: list[dict], stats: dict) -> dict:
    text = norm(case["text"])
    quotes = [[norm(e["quote"]) for e in f["evidence"] if e["verified"]] for f in findings]
    hits, other_category, misses, matched = [], [], [], set()
    for item in case["expected"]:
        found = [i for i, qs in enumerate(quotes) if any(_points_to(item, q, text) for q in qs)]
        matched.update(found)
        if any(findings[i]["category"] in item["categories"] for i in found):
            hits.append(item["id"])
        elif found:
            other_category.append({"id": item["id"], "called": findings[found[0]]["category"]})
        else:
            misses.append(item["id"])
    high = sum(f["attention"] == "high" for f in findings)
    kept, dropped = stats.get("verified_signals", 0), stats.get("dropped_unverified", 0)
    return {
        "expected": len(case["expected"]), "hits": hits, "other_category": other_category, "misses": misses,
        "findings": len(findings), "high": high,
        "false_alarms": max(0, high - case["max_high"]) if "max_high" in case else None,
        "proposed": kept + dropped, "dropped": dropped,
        "incomplete": bool(stats.get("window_failures") or stats.get("unassessed") or stats.get("gaps_failed")),
        # Not automatically wrong: read them, and add what is right to the case.
        "unmatched": [f["title"] for i, f in enumerate(findings) if i not in matched],
    }


def _share(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def overall(results: list[dict]) -> dict:
    """Pooled over all expected items, so a case with one item doesn't weigh as much as one with ten."""
    ok = [r for r in results if "error" not in r]
    expected = sum(r["expected"] for r in ok)
    hits, other = sum(len(r["hits"]) for r in ok), sum(len(r["other_category"]) for r in ok)
    judged = [r for r in ok if r["false_alarms"] is not None]
    proposed, dropped = sum(r["proposed"] for r in ok), sum(r["dropped"] for r in ok)
    return {
        "cases": len(ok), "failed_cases": len(results) - len(ok), "incomplete_cases": sum(r["incomplete"] for r in ok),
        "expected_items": expected, "recall": _share(hits, expected), "passage_recall": _share(hits + other, expected),
        "false_alarms": sum(r["false_alarms"] for r in judged) if judged else None, "cases_judged_for_false_alarms": len(judged),
        "proposed": proposed, "dropped": dropped, "dropped_share": _share(dropped, proposed),
    }
