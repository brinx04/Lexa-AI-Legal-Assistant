"""
Run the real reading pipeline on annotated documents and score it. For a free Gemini key.

    cd backend
    python -m evals.run_evals                       # all 16 documents; continues where it stopped
    python -m evals.run_evals --set cuad            # one set
    python -m evals.run_evals employment_offer      # one case

MAKES REAL MODEL CALLS, about 75 for everything. Needs GEMINI_API_KEY, but no Postgres, Redis,
Qdrant or Kafka. Sends only the public or invented texts in this folder.
What the numbers mean: evals/scoring.py. Where the cases come from: evals/README.md.
Limits, progress and which model: scripts/measure/free_key.py.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SETS = {"written": ROOT / "cases", "cuad": ROOT / "cuad"}


def read(text: str, reader: str = "", usage=None) -> tuple[dict, dict]:
    """The pipeline's result and what it used."""
    from app.agents.graph import lexa_brain
    from app.services.ingestion.segmenter import segment
    from app.services.llm import Usage

    usage = usage or Usage()
    segments = segment(text)
    out = lexa_brain.invoke(
        {
            "document_id": "eval",
            "reader": reader,
            "segments": [
                {"ordinal": s.ordinal, "text": s.text, "page": s.page, "section_label": s.section_label, "heading": s.heading}
                for s in segments
            ],
        },
        config={"configurable": {"usage": usage}},
    )
    # Readers are shown the whole sentence when it matters. Score what the model really pointed at.
    for finding in out.get("findings", []):
        for e in finding["evidence"]:
            start, end = e["quoted_range"]
            e["quote"] = segments[e["segment_index"]].text[start:end]
    return out, usage.as_dict()


def show(name: str, o: dict) -> None:
    def pct(x):
        return "-" if x is None else f"{x:.0%}"

    print(f"\n{name}: {o['cases']} cases, {o['failed_cases']} failed, {o['incomplete_cases']} incomplete, {o['expected_items']} expected items")
    print(f"  recall          {pct(o['recall'])}   (passage found under any category: {pct(o['passage_recall'])})")
    print(f"  false alarms    {'-' if o['false_alarms'] is None else o['false_alarms']}   (judged on {o['cases_judged_for_false_alarms']} cases)")
    print(f"  dropped         {o['dropped']} of {o['proposed']} proposed ({pct(o['dropped_share'])})")


def run(cases: dict[str, dict], progress, pause: float, read_once) -> bool:
    """Read every case that isn't done yet. False if the daily limit ended it."""
    from evals.scoring import score
    from free_key import MAX_TRIES, DailyLimit, list_price_usd

    waiting = [(name, 1) for name in cases if name not in progress.done]
    while waiting:
        name, tries = waiting.pop(0)
        case = cases[name]
        try:
            r = read_once(case["text"], case.get("reader", ""))
        except DailyLimit:
            return False
        if r["ok"]:
            out = r["out"]
            progress.done[name] = {
                "case": name, **score(case, out.get("findings", []), out.get("stats", {})), "seconds": r["seconds"],
                "cost_usd_at_list_price": list_price_usd(r["usage"]), **r["usage"],
            }
            s = progress.done[name]
            print(f"{name}: {len(s['hits'])}/{s['expected']} found, {s['findings']} findings, dropped {s['dropped']}, {s['calls']} calls", flush=True)
        else:
            progress.data["interrupted"].append({"case": name, "why": r["why"], "rate_limited": r["usage"]["rate_limited"]})
            print(f"{name}: not read completely ({r['why']}), so not scored", flush=True)
            if tries < MAX_TRIES:
                waiting.append((name, tries + 1))
        progress.save()
        if waiting:
            time.sleep(pause)
    return True


def main(argv: list[str] | None = None) -> int:
    sys.path.insert(0, str(ROOT.parent / "scripts/measure"))
    import free_key  # first: it chooses the model
    from common import save, summary
    from evals.scoring import overall

    parser = argparse.ArgumentParser()
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--set", choices=SETS, dest="only")
    parser.add_argument("--pause", type=float, default=61, help="seconds between documents; a minute empties the per-minute limit")
    args = parser.parse_args(argv)

    sets = {name: sorted(f.stem for f in folder.glob("*.json")) for name, folder in SETS.items()}
    cases = {f.stem: json.loads(f.read_text(encoding="utf-8")) for folder in SETS.values() for f in sorted(folder.glob("*.json"))}
    wanted = {n: c for n, c in cases.items() if (not args.only or n in sets[args.only]) and (not args.cases or n in args.cases)}
    if not wanted:
        print("No such case.")
        return 1

    progress = free_key.Progress("evals")
    if not run(wanted, progress, args.pause, free_key.read_once):
        free_key.stop_for_today(len(progress.done), len(cases))
        return 2
    missing = sorted(set(cases) - set(progress.done))
    if missing:
        print(f"\nNot saved as a result yet. Still to read: {', '.join(missing)}")
        return 2

    done = progress.done
    totals = {name: overall([done[n] for n in names]) for name, names in sets.items()}  # never mixed: labelled by different people
    for name, o in totals.items():
        show(name, o)
    costs = [r["cost_usd_at_list_price"] for r in done.values()]
    save("evals", {
        "what": "Real model calls, one complete reading of each document. See backend/evals/README.md.",
        "model": free_key.MODEL, "answered_by": sorted({m for r in done.values() for m in r["models"]}), "fallback": None,
        "overall": totals,
        "cost_per_document": {"label": "estimated at list price", "usd": summary(costs), "price_per_million_tokens": free_key.LIST_PRICE},
        "interrupted_attempts": progress.data["interrupted"],
        "every_case": {name: [done[n] for n in names] for name, names in sets.items()},
    })
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT.parent))
    sys.exit(main())
