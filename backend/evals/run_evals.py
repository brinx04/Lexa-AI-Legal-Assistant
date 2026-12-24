"""
Run the real reading pipeline on annotated documents and score it.

    cd backend
    python -m evals.run_evals                       # everything
    python -m evals.run_evals --set cuad            # one set
    python -m evals.run_evals employment_offer      # one case
    python -m evals.run_evals --pause 60 --save     # free key; keep the result in docs/measurements

MAKES REAL MODEL CALLS. Needs GEMINI_API_KEY, but no Postgres, Redis, Qdrant or Kafka.
What the numbers mean: evals/scoring.py. Where the cases come from: evals/README.md.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SETS = {"written": ROOT / "cases", "cuad": ROOT / "cuad"}


def read(text: str, reader: str = "") -> tuple[dict, dict]:
    """The pipeline's result and what it used."""
    from app.agents.graph import lexa_brain
    from app.services.ingestion.segmenter import segment
    from app.services.llm import Usage

    usage = Usage()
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


def main(argv: list[str] | None = None) -> int:
    from evals.scoring import overall, score

    parser = argparse.ArgumentParser()
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--set", choices=SETS, dest="only")
    parser.add_argument("--pause", type=float, default=0, help="seconds between cases")
    parser.add_argument("--save", action="store_true")
    args = parser.parse_args(argv)

    results: dict[str, list[dict]] = {}
    for name, folder in SETS.items():
        for f in sorted(folder.glob("*.json")):
            if (args.only and name != args.only) or (args.cases and f.stem not in args.cases):
                continue
            case = json.loads(f.read_text(encoding="utf-8"))
            started = time.monotonic()
            try:
                out, usage = read(case["text"], case.get("reader", ""))
                r = {"case": f.stem, **score(case, out.get("findings", []), out.get("stats", {})),
                     "seconds": round(time.monotonic() - started, 1), **usage}
                print(f"{f.stem}: {len(r['hits'])}/{r['expected']} found, {r['findings']} findings, dropped {r['dropped']}, "
                      f"{r['seconds']} s{'  INCOMPLETE' if r['incomplete'] else ''}", flush=True)
                for m in r["misses"]:
                    print(f"    missed: {m}")
                for m in r["other_category"]:
                    print(f"    filed elsewhere: {m['id']} as {m['called']}")
            except Exception as exc:  # keep going, and count it
                r = {"case": f.stem, "error": str(exc)[:300]}
                print(f"{f.stem}: ERROR {r['error']}", flush=True)
            results.setdefault(name, []).append(r)
            time.sleep(args.pause)

    if not results:
        print("No such case.")
        return 1
    totals = {name: overall(rs) for name, rs in results.items()}  # never mixed: they were labelled differently
    for name, o in totals.items():
        show(name, o)
    if args.save:
        sys.path.insert(0, str(ROOT.parent / "scripts/measure"))
        from common import save

        save("evals", {"what": "Real model calls, one run. See backend/evals/README.md.", "overall": totals, "every_case": results})
    return 0 if all(o["failed_cases"] == 0 for o in totals.values()) else 1


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT.parent))
    sys.exit(main())
