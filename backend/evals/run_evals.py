"""
Lexa evaluation harness — run the real pipeline on annotated cases.

    cd backend && python -m evals.run_evals            # all cases
    python -m evals.run_evals employment_offer         # one case
    python -m evals.run_evals --json results.json      # machine-readable

Needs GEMINI_API_KEY; does NOT need Postgres, Redis, Qdrant or Kafka.

Metrics per case and overall:
  recall          expected signals found (category in the allowed set AND a
                  verified evidence quote containing the expected phrase)
  evidence_ok     share of findings whose evidence was verified in the source
  dropped         model signals rejected because their quote wasn't found
                  (a hallucination indicator)
  false_alarms    high-attention findings beyond the case's `max_high`
  unmatched       findings not tied to any expected item — NOT automatically
                  wrong; review them by hand and extend the annotations
  latency, tokens per case → cost per analysis

These are synthetic cases written by the developers. Before making claims to
customers, add real, anonymised documents annotated by qualified lawyers,
per jurisdiction.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _norm(s: str) -> str:
    return " ".join(s.lower().replace("’", "'").split())


def run_case(name: str, case: dict) -> dict:
    from app.agents.graph import lexa_brain
    from app.services.ingestion.segmenter import segment
    from app.services.llm import Usage

    segs = segment(case["text"])
    usage = Usage()
    started = time.monotonic()
    out = lexa_brain.invoke(
        {
            "document_id": f"eval:{name}",
            "reader": case.get("reader", ""),
            "segments": [
                {"ordinal": s.ordinal, "text": s.text, "page": s.page, "section_label": s.section_label, "heading": s.heading}
                for s in segs
            ],
        },
        config={"configurable": {"usage": usage}},
    )
    seconds = time.monotonic() - started
    findings = out.get("findings", [])

    matched_findings: set[int] = set()
    hits, misses = [], []
    for exp in case["expected"]:
        want = _norm(exp["quote_contains"])
        found = None
        for i, f in enumerate(findings):
            quotes = [_norm(e["quote"]) for e in f["evidence"] if e["verified"]]
            if f["category"] in exp["categories"] and any(want in q or q in want for q in quotes if len(q) > 8):
                found = i
                break
        if found is None:
            # Right passage, different category — report separately; it's a taxonomy disagreement, not a miss of the text.
            for i, f in enumerate(findings):
                if any(want in _norm(e["quote"]) for e in f["evidence"]):
                    misses.append({"id": exp["id"], "near_miss_category": f["category"]})
                    break
            else:
                misses.append({"id": exp["id"]})
        else:
            hits.append(exp["id"])
            matched_findings.add(found)

    evidence_total = sum(len(f["evidence"]) for f in findings) or 1
    evidence_ok = sum(1 for f in findings for e in f["evidence"] if e["verified"]) / evidence_total
    high = sum(1 for f in findings if f["attention"] == "high")
    stats = out.get("stats", {})
    return {
        "case": name,
        "recall": round(len(hits) / max(1, len(case["expected"])), 3),
        "hits": hits,
        "misses": misses,
        "findings": len(findings),
        "evidence_ok": round(evidence_ok, 3),
        "dropped_unverified": stats.get("dropped_unverified", 0),
        "high": high,
        "false_alarms": max(0, high - case.get("max_high", high)),
        "unmatched": [f["title"] for i, f in enumerate(findings) if i not in matched_findings],
        "seconds": round(seconds, 1),
        **usage.as_dict(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("cases", nargs="*")
    parser.add_argument("--json", dest="json_out")
    args = parser.parse_args(argv)

    files = sorted((ROOT / "cases").glob("*.json"))
    if args.cases:
        files = [f for f in files if f.stem in args.cases]
    results = []
    for f in files:
        case = json.loads(f.read_text(encoding="utf-8"))
        print(f"-> {f.stem} ...", flush=True)
        try:
            r = run_case(f.stem, case)
        except Exception as exc:  # keep going; report the failure
            r = {"case": f.stem, "error": str(exc)}
        results.append(r)
        if "error" in r:
            print(f"  ERROR {r['error']}")
        else:
            print(
                f"  recall {r['recall']:.0%}  findings {r['findings']}  evidence_ok {r['evidence_ok']:.0%}  "
                f"dropped {r['dropped_unverified']}  false_alarms {r['false_alarms']}  "
                f"{r['seconds']}s  tokens {r['input_tokens']}+{r['output_tokens']}"
            )
            for m in r["misses"]:
                print(f"    miss: {m}")

    ok = [r for r in results if "error" not in r]
    if ok:
        print("\nOVERALL")
        print(f"  mean recall      {sum(r['recall'] for r in ok) / len(ok):.0%}")
        print(f"  evidence verified {sum(r['evidence_ok'] for r in ok) / len(ok):.0%}")
        print(f"  dropped (halluc.) {sum(r['dropped_unverified'] for r in ok)}")
        print(f"  false alarms      {sum(r['false_alarms'] for r in ok)}")
        print(f"  mean latency      {sum(r['seconds'] for r in ok) / len(ok):.1f}s")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0 if len(ok) == len(results) else 1


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT.parent))
    sys.exit(main())
