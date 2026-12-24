"""
How long does Lexa take to read a contract of about 10 pages, and what would it cost?

    python backend/scripts/measure/reading_time.py            # 30 runs; continues where it stopped

MAKES REAL MODEL CALLS, about 210. The contract is a public one (CUAD).

Uses the real pipeline in this process: finding the clauses, reading, checking quotes and
assessing. Leaves out uploading, the queue and search indexing. A run in which Google's limit
was hit, or any call had to wait and be repeated, is left out of the times and counted.
Limits, progress and which model: free_key.py.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import free_key  # first: it chooses the model
from common import ROOT, save, summary

sys.path.insert(0, str(ROOT / "backend"))
CONTRACT = Path(__file__).with_name("contract_10_pages.json")


def result(runs: list[dict]) -> dict:
    clean = [r for r in runs if r["ok"] and not r["retries"]]
    read = [r for r in runs if r["ok"]]
    return {
        "attempted": len(runs),
        "excluded_from_times": {
            "rate_limited": sum(r["rate_limited"] > 0 for r in runs),
            "other_retry_or_failure": sum(r["rate_limited"] == 0 and (r["retries"] > 0 or not r["ok"]) for r in runs),
        },
        "seconds": summary([r["seconds"] for r in clean]) if clean else None,
        "cost_per_document": {
            "label": "estimated at list price", "price_per_million_tokens": free_key.LIST_PRICE,
            "usd": summary([r["cost_usd_at_list_price"] for r in read]) if read else None,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--pause", type=float, default=61, help="seconds between runs, not counted; a minute empties the per-minute limit")
    args = parser.parse_args()
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    progress = free_key.Progress("reading-time")
    done = progress.done
    while len(done) < args.runs:
        try:
            r = free_key.read_once(contract["text"])
        except free_key.DailyLimit:
            free_key.stop_for_today(len(done), args.runs)
            return 2
        done[str(len(done) + 1)] = {
            "seconds": r["seconds"], "ok": r["ok"], "why": r["why"], "cost_usd_at_list_price": free_key.list_price_usd(r["usage"]), **r["usage"],
        }
        progress.save()
        print(len(done), f"{r['seconds']} s, {r['usage']['calls']} calls, retries {r['usage']['retries']}", r["why"] or "", flush=True)
        if len(done) < args.runs:
            time.sleep(args.pause)
    runs = list(done.values())
    found = result(runs)
    print(json.dumps(found, indent=1))
    save("reading-time", {
        "what": f"Seconds to read one contract of {len(contract['text'].split())} words. Runs with a rate limit or a repeated call are left out of the times.",
        "model": free_key.MODEL, "answered_by": sorted({m for r in runs for m in r["models"]}), "fallback": None,
        "contract": contract["source"], **found, "every_run": runs,
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
